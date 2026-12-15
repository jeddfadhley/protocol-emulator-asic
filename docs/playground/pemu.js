// PEMU in JavaScript: the assembler (sw/pemu/asm.py) and the cycle-accurate
// model (sw/pemu/model.py), translated line for line for the browser
// playground. sw/tests/test_playground.py runs both against the Python
// originals (random programs, random host traffic, every clock compared), so
// a change to either Python file must be made here too.
(function (root) {
  "use strict";

  const M16 = 0xffff;
  const FIFO_DEPTH = 4;
  const RAM_WORDS = 128;    // the window RAM_ADDR and the DMA registers reach
  const PRAM_WORDS = 1024;  // v5: the packet RAM SRAM
  const IMEM_WORDS = 64;    // one page
  const IMEM_PAGES = 8;     // v5: pages in each 512-word instruction SRAM
  const [A_CTRL, A_FLAGS, A_PIN_IN, A_PIN_OUT, A_PIN_OE, A_ID, A_PIN_SET, A_PIN_CLR,
    A_RAM_ADDR, A_RAM_DATA, A_DMA0, A_DMA1, A_FLAG_SET, A_FLAG_CLR, A_VERSION,
    A_PIN_LATE, A_IMEM_SEL, A_IMEM_PAGE, A_DMA0_ADDR, A_DMA0_COUNT, A_DMA1_ADDR, A_DMA1_COUNT,
    A_PC0, A_PC1, A_BANK] = Array.from({ length: 25 }, (_, i) => 0x60 + i);
  const A_CTRL2 = 0x79;     // v5 stage 4: CTRL's layout for engines 2/3
  const A_MAC_CTRL = 0x7a, A_MAC_ACC0 = 0x7b, A_MAC_ACC1 = 0x7c;  // v5 stage 3
  const A_FEATURES = 0x7d;
  const CHIP_ID = 0x5045;
  const VERSION = 0x0005;
  const ENGINES = 3;        // v5 stage 4
  const FEATURES = (ENGINES << 3) | (1 << 1) | 1 | 4;  // v5 1b: [5:3] engines; S2: [0] CRC32; S3: [1] MAC; S5: [2] LINE
  const DMA_FOREVER = 0x7ff;
  // v5 1b: one DMA channel (see model.py DmaChannel)
  class DmaChannel {
    constructor(o = {}) { this.addr = o.addr || 0; this.count = o.count || 0; this.rx = o.rx || 0; this.legacy = o.legacy || 0; }
    legacyWord() {
      const c = this.count === DMA_FOREVER ? 255 : Math.min(this.count, 254);
      return (this.addr & 127) | (c << 7) | (this.rx << 15);
    }
    writeLegacy(w) {
      const c = (w >> 7) & 255;
      this.addr = w & 127; this.count = c === 255 ? DMA_FOREVER : c; this.rx = (w >> 15) & 1; this.legacy = 1;
    }
    advance() {
      if (this.count !== DMA_FOREVER) this.count -= 1;
      this.addr = this.legacy ? (this.addr & ~127) | ((this.addr + 1) & 127) : (this.addr + 1) & 1023;
    }
  }
  const [R_CLKDIV, R_PROG, R_PINMAP, R_PINCFG, R_SHIFT, R_TIMEOUT, R_TRAP, R_CRCPOLY,
    R_CRC, R_X, R_Y, R_ISR, R_OSR, R_STATUS, R_TIME, R_FIFO] = Array.from({ length: 16 }, (_, i) => i);
  const PINCFG_MASK = 0xf7ff;
  const SHIFT_MASK = 0xffff;  // v5 S2: [14] CRC32, [15] CRC_FCS

  // engines 2/3 share 0x40/0x50 with 0/1, behind BANK.ENG (v5 stage 4)
  const engineBase = (e) => 0x40 + 16 * (e & 1);
  const bankOf = (e) => e >> 1;
  const isPort = (addr, bank = 0, engines = ENGINES) => {
    addr &= 0x7f;
    if (addr === A_RAM_DATA) return true;
    const engine = (bank & 1) * 2 + ((addr >> 4) & 1);
    return (addr & 0x6f) === 0x40 + R_FIFO && !(bank & 2) && engine < engines;
  };
  const dmaWord = (addr, count, rx) => (addr & 127) | ((count & 255) << 7) | ((rx ? 1 : 0) << 15);
  const rotl = (v, s) => { s &= 15; return ((v << s) | (v >>> (16 - s))) & M16; };
  const rotr = (v, s) => { s &= 15; return ((v >>> s) | (v << (16 - s))) & M16; };
  const bitrev16 = (v) => { let r = 0; for (let i = 0; i < 16; i++) r |= ((v >> i) & 1) << (15 - i); return r; };
  const maskN = (n) => (n >= 32 ? -1 : (1 << n) - 1);
  const nfield = (v) => { v &= 15; return v === 0 ? 16 : v; };
  const crcStep = (crc, poly, bit) => {
    const fb = ((crc >> 15) & 1) ^ (bit & 1);
    crc = (crc << 1) & M16;
    return fb ? crc ^ poly : crc;
  };
  // v5 S2: one bit into the CRC {V, H}; with w32 = 0, crcStep on V and H holds
  const crcStep32 = (v, h, poly, polyx, w32, bit) => {
    const fb = ((v >> 15) & 1) ^ (bit & 1);
    let nv = ((v << 1) & M16) | (w32 ? (h >> 15) & 1 : 0);
    if (fb) nv ^= poly;
    if (!w32) return [nv, h];
    const nh = (h << 1) & M16;
    return [nv, fb ? nh ^ polyx : nh];
  };

  class Effects {
    constructor() {
      this.out_mask = 0; this.out_val = 0; this.oe_mask = 0; this.oe_val = 0;
      this.late_val = 0; this.flag_set = 0; this.flag_clr = 0; this.mac_cmd = null;
      this.ev_timed_out = false; this.ev_rx_ovf = false;  // v5 S2
      this.tx_pop = false; this.rx_push = null;
    }
    mirror(base) {
      const b = 1 << (base & 15), m = 1 << ((base + 1) & 15);
      if (this.out_mask & b) {
        this.out_mask |= m;
        this.out_val = (this.out_val & ~m) | (this.out_val & b ? 0 : m);
        this.late_val = (this.late_val & ~m) | (this.late_val & b ? m : 0);
      }
      if (this.oe_mask & b) {
        this.oe_mask |= m;
        this.oe_val = (this.oe_val & ~m) | (this.oe_val & b ? m : 0);
      }
    }
    writePins(dirs, base, n, value, late = false) {
      const m = rotl(maskN(n) & M16, base);
      const v = rotl(value & maskN(n) & M16, base);
      if (dirs) {
        this.oe_mask |= m;
        this.oe_val = (this.oe_val & ~m) | v;
      } else {
        this.out_mask |= m;
        this.out_val = (this.out_val & ~m) | v;
        this.late_val = (this.late_val & ~m) | (late ? m : 0);
      }
    }
  }


  // ----- v5 stage 3: the shared MAC (model.py Mac, clock for clock) -----
  const MAC_PA = 0, MAC_PB = 1, MAC_PW = 2, MAC_CFG = 3, MAC_BIAS = 4, MAC_RUN = 5, MAC_WR = 6,
    MAC_INC = 7, MAC_RD = 8, MAC_MULA = 9, MAC_MUL = 10, MAC_MACC = 11, MAC_LOG = 12, MAC_GIVE = 13;
  const P_IDLE = 0, P_REQ = 1, P_GAP = 2, P_TAIL = 3;
  const T_BLO = 0, T_BHI = 1, T_A = 2, T_B = 3, T_INC = 4, T_RD = 5;
  const M40 = (1n << 40n) - 1n;
  const sxN = (v, bits) => { v = BigInt(v) & ((1n << BigInt(bits)) - 1n); return v >> BigInt(bits - 1) ? v - (1n << BigInt(bits)) : v; };
  const sx = (v, bits) => { v &= (1 << bits) - 1; return v >> (bits - 1) ? v - (1 << bits) : v; };
  const lg8 = (x) => { if (x <= 0) return 0; const e = 31 - Math.clz32(x); return 8 * e + (((x << 3) >> e) & 7); };
  function macRes(acc, s, clamp) {
    const t = sxN(acc, 40) >> BigInt(s);
    if (!clamp) return Number(t & 0xffffn);
    return t < 0n ? 0 : Number(t > 255n ? 255n : t);
  }
  class Mac {
    constructor() {
      this.owner = 0; this.en = 0;
      this.pa = 0; this.pb = 0; this.pw = 0; this.ta = 0; this.cfg = 0;
      this.acc = 0n; this.opa = 0; this.opb = 0; this.prod = 0n;
      this.tmp = 0; this.rdq = 0; this.lgq = 0; this.resq = 0;
      this.cmd = 0; this.ph = P_IDLE;
      this.tl = 0; this.cnt = 0; this.slot = 0; this.ab = 0; this.bb = 0;
      this.rv = 0; this.rtag = 0; this.rbyte = 0; this.mv = 0; this.macc = 0; this.pv = 0; this.pacc = 0;
      this.rdata = 0;
    }
    get busy() { return this.ph !== P_IDLE ? 1 : 0; }
    ctrlWord() { return (this.busy << 15) | (this.en << 2) | this.owner; }
    q(idx) {
      const a = this.acc;
      switch (idx) {
        case 0: return this.resq;
        case 1: return Number(a & 0xffffn);
        case 2: return Number((a >> 16n) & 0xffffn);
        case 3: return sx(Number((a >> 32n) & 0xffn), 8) & M16;
        case 4: return this.rdq;
        case 5: return this.lgq;
        default: return 0;
      }
    }
    request() {
      if (this.ph !== P_REQ) return [false, false, 0, 0];
      const c = this.cmd;
      const we = c === MAC_WR || (c === MAC_INC && this.cnt === 0);
      const addr = c === MAC_BIAS ? this.pa : c === MAC_RUN ? (this.slot ? this.pb : this.pa)
        : c === MAC_WR ? this.pw : this.ta;
      return [true, we, addr, this.tmp];
    }
    operand(w, b8, hi, u) {
      if (b8) { const b = hi ? (w >> 8) & 255 : w & 255; return u ? b : sx(b, 8); }
      return u ? w : sx(w, 16);
    }
    step(gnt, ram, cmd = null, ctrl = null) {
      const cfg = this.cfg;
      const A8 = (cfg >> 5) & 1, B8 = (cfg >> 6) & 1, UA = (cfg >> 8) & 1, UB = (cfg >> 9) & 1;
      if (ctrl !== null) cmd = null;
      const [req, we, addr, wd] = this.request();
      const g = req && gnt;
      const rdata = this.rdata;
      let acc = this.acc;
      if (this.pv) acc = ((this.pacc ? acc : 0n) + this.prod) & M40;
      if (this.rv && this.rtag === T_BHI) acc = sxN((rdata << 16) | this.tmp, 32) & M40;
      if (cmd && cmd[0] === MAC_BIAS && (cmd[1] & 1)) acc = 0n;
      const ncfg = cmd && cmd[0] === MAC_CFG ? cmd[1] & 1023 : cfg;
      const n = { acc, cfg: ncfg, resq: macRes(acc, ncfg & 31, (ncfg >> 7) & 1) };
      n.rv = 0; n.mv = 0; n.pv = this.mv; n.pacc = this.macc;
      if (this.mv) n.prod = BigInt(this.opa) * BigInt(this.opb);
      if (this.rv) {
        const t = this.rtag;
        if (t === T_BLO) n.tmp = rdata;
        else if (t === T_A) n.opa = this.operand(rdata, A8, this.rbyte, UA);
        else if (t === T_B) { n.opb = this.operand(rdata, B8, this.rbyte, UB); n.mv = 1; n.macc = 1; }
        else if (t === T_INC) n.tmp = rdata === M16 ? rdata : rdata + 1;
        else if (t === T_RD) n.rdq = rdata;
      }
      let rnext = null;
      if (this.ph === P_REQ && g) {
        const c = this.cmd;
        if (c === MAC_BIAS) {
          Object.assign(n, { rv: 1, rtag: this.cnt & 2 ? T_BLO : T_BHI, pa: (this.pa + 1) & 1023, cnt: this.cnt - 1 });
          if (this.cnt === 1) Object.assign(n, { ph: P_TAIL, tl: 1 });
        } else if (c === MAC_RUN) {
          const last = this.cnt === 1;
          Object.assign(n, { rv: 1, rtag: this.slot ? T_B : T_A, rbyte: this.slot ? this.bb : this.ab, slot: 1 - this.slot });
          if (!this.slot) {
            if (!A8 || this.ab || last) n.pa = (this.pa + 1) & 1023;
            n.ab = A8 && !this.ab && !last ? 1 : 0;
          } else {
            if (!B8 || this.bb || last) n.pb = (this.pb + 1) & 1023;
            n.bb = B8 && !this.bb && !last ? 1 : 0;
            n.cnt = this.cnt - 1;
            if (last) Object.assign(n, { ph: P_TAIL, tl: 3 });
          }
        } else if (c === MAC_WR) {
          Object.assign(n, { pw: (this.pw + 1) & 1023, ph: P_TAIL, tl: 1 });
        } else if (c === MAC_INC) {
          if (this.cnt) Object.assign(n, { rv: 1, rtag: T_INC, cnt: 0, ph: P_GAP });
          else n.ph = P_IDLE;
        } else {
          Object.assign(n, { rv: 1, rtag: T_RD, ph: P_TAIL, tl: 1 });
        }
        if (we) ram[addr] = wd;
        else rnext = ram[addr];
      } else if (this.ph === P_GAP) {
        n.ph = P_REQ;
      } else if (this.ph === P_TAIL) {
        if (this.cmd === MAC_LOG) n.lgq = lg8(this.tmp);
        n.tl = this.tl - 1;
        if (this.tl === 1) n.ph = P_IDLE;
      }
      if (cmd) {
        const [i, d] = cmd;
        n.cmd = i;
        if (i === MAC_PA) n.pa = d & 1023;
        else if (i === MAC_PB) n.pb = d & 1023;
        else if (i === MAC_PW) n.pw = d & 1023;
        else if (i === MAC_BIAS) Object.assign(n, { ph: d & 1 ? P_TAIL : P_REQ, tl: 1, cnt: 2 });
        else if (i === MAC_RUN) Object.assign(n, { ph: d & 1023 ? P_REQ : P_TAIL, tl: 3, cnt: d & 1023, slot: 0, ab: 0, bb: 0 });
        else if (i === MAC_WR) Object.assign(n, { tmp: d, ph: P_REQ });
        else if (i === MAC_INC) Object.assign(n, { ta: d & 1023, cnt: 1, ph: P_REQ });
        else if (i === MAC_RD) Object.assign(n, { ta: d & 1023, ph: P_REQ });
        else if (i === MAC_MULA) n.opa = UA ? d : sx(d, 16);
        else if (i === MAC_MUL || i === MAC_MACC) Object.assign(n, { opb: UB ? d : sx(d, 16), mv: 1, macc: i === MAC_MACC ? 1 : 0, ph: P_TAIL, tl: 2 });
        else if (i === MAC_LOG) Object.assign(n, { tmp: d, ph: P_TAIL, tl: 1 });
        else if (i === MAC_GIVE) n.owner = d & 3;
      }
      if (ctrl !== null) Object.assign(n, { owner: ctrl & 3, en: (ctrl >> 2) & 1, ph: P_IDLE, rv: 0, mv: 0, pv: 0 });
      if (rnext !== null) this.rdata = rnext;
      Object.assign(this, n);
      return g;
    }
  }

  class Engine {
    constructor() {
      this.clkdiv = 0; this.prog = 0xfc00; this.pinmap = 0; this.pincfg = 0; this.shift = 0;
      this.timeout = 0xffff; this.trap = 0; this.crcpoly = 0; this.crcpoly_x = 0;
      this.crc = 0; this.crc_x = 0; this.x = 0; this.y = 0; this.pc = 0; this.delay = 0;
      this.isr = 0; this.isr_cnt = 0; this.osr = 0; this.osr_cnt = 16;
      this.armed = 0; this.edge_sel = 0; this.edge_lvl = 0; this.to_cnt = 0; this.time = 0; this.divcnt = 0;
      this.stalled = 0; this.timed_out = 0; this.rx_ovf = 0; this.tx_ovf = 0; this.pop_armed = 0;
      this.wake = 0; this.annul = 0; this.now = 0; this.page = 0;
      this.txf = []; this.rxf = [];
    }
    get origin() { return (this.prog & 15) << 2; }
    get wrap_bottom() { return (((this.trap >> 12) & 7) << 6) | ((this.prog >> 4) & 63); }
    get wrap_top() { return (((this.trap >> 9) & 7) << 6) | ((this.prog >> 10) & 63); }
    get trap_addr() { return this.trap & 511; }
    fetchIndex() { return (this.pc & ~63) | ((this.origin + this.pc) & 63); }
    get out_base() { return this.pinmap & 15; }
    get set_base() { return (this.pinmap >> 4) & 15; }
    get side_base() { return (this.pinmap >> 8) & 15; }
    get in_base() { return (this.pinmap >> 12) & 15; }
    get out_count() { return nfield(this.pincfg); }
    get set_count() { return Math.min((this.pincfg >> 4) & 7, 5); }
    get side_count() { return (this.pincfg >> 7) & 3; }
    get side_pindir() { return (this.pincfg >> 9) & 1; }
    get diff() { return (this.pincfg >> 10) & 1; }
    get jmp_pin() { return (this.pincfg >> 12) & 15; }
    get in_right() { return this.shift & 1; }
    get out_right() { return (this.shift >> 1) & 1; }
    get autopush() { return (this.shift >> 2) & 1; }
    get autopull() { return (this.shift >> 3) & 1; }
    get push_thresh() { return nfield(this.shift >> 4); }
    get pull_thresh() { return nfield(this.shift >> 8); }
    get crc_in() { return (this.shift >> 12) & 1; }
    get crc_out() { return (this.shift >> 13) & 1; }
    get crc32() { return (this.shift >> 14) & 1; }
    get crc_fcs() { return (this.shift >> 15) & 1; }
    get crc_view() { return this.crc_fcs ? bitrev16(~this.crc & M16) : this.crc; }
    crcFeed(bit) {
      [this.crc, this.crc_x] = crcStep32(this.crc, this.crc_x, this.crcpoly, this.crcpoly_x, this.crc32, bit);
    }

    status() {
      return ((this.pc & 31) | (this.txf.length << 5) | (this.rxf.length << 8) | (this.stalled << 11)
        | (((this.pc >> 5) & 1) << 15) | (this.timed_out << 12) | (this.rx_ovf << 13) | (this.tx_ovf << 14));
    }
    restart() {
      this.pc = this.delay = this.isr = this.isr_cnt = this.osr = 0;
      this.osr_cnt = 16;
      this.armed = this.edge_lvl = this.to_cnt = this.time = this.divcnt = this.stalled = 0;
      this.wake = this.annul = this.page = 0;
    }
    source(src, pinIn) {
      switch (src) {
        case 0: return rotr(pinIn, this.in_base);
        case 1: return this.x;
        case 2: return this.y;
        case 3: return 0;
        case 4: return this.crc_view;
        case 5: return this.now;
        case 6: return this.isr;
        default: return this.osr;
      }
    }
    cond(code, pinIn, flags) {
      const sel = code & 15;
      let r;
      if (sel === 0) r = this.x < this.y;
      else if (sel === 1) r = this.x === this.y;
      else if (sel === 2) r = (this.x >> 15) & 1;
      else if (sel === 3) r = this.x & 1;
      else if (sel === 4) r = this.txf.length > 0;
      else if (sel === 5) r = this.rxf.length >= FIFO_DEPTH;
      else if (sel === 6) r = (pinIn >> this.jmp_pin) & 1;
      else if (sel === 7) r = this.osr_cnt >= this.pull_thresh;
      else r = (flags >> (sel - 8)) & 1;
      return Boolean(r) !== Boolean(code & 16);
    }
    nextPc(pc) { return pc === this.wrap_top ? this.wrap_bottom : (pc + 1) & 511; }

    execute(pinIn, flags, imem, fx, mac = null) {
      this.now = this.time;
      this.time = (this.time + 1) & M16;
      if (this.delay) {
        this.delay -= 1;
        this.stalled = 0;
        return;
      }
      const ins = imem[this.fetchIndex()];
      const jpage = (this.page ? this.page & 7 : this.pc >> 6) << 6;  // jumps stay in the page
      const op = ins >> 13;
      const sc = this.side_count;
      const sd = (ins >> 8) & 31;
      const dly = sd & maskN(5 - sc);
      const pin = (i) => (pinIn >> (i & 15)) & 1;
      const rel = (i) => pin(this.in_base + i);

      let done = true, trapped = false, jump = null, skip = false, wake = 0, page = 0;
      const pins = new Effects();
      const cancelled = this.annul;
      this.annul = 0;
      const waitSel = (ins & 15) | ((ins & 0x80) && !(ins & 8) ? 16 : 0);
      const edgeArmed = this.armed && this.edge_sel === waitSel;
      this.armed = 0;

      if (cancelled) {
        // skipped: no operation, but side-set and delay as usual
      } else if (op === 0 || op === 6) { // JMP
        const cond = (ins >> 5) & 7, addr = (ins & 31) | (op === 6 ? 32 : 0);
        const take = [true, this.x === 0, this.x !== 0, this.y === 0, this.y !== 0,
          this.x !== this.y, pin(this.jmp_pin) === 1, this.osr_cnt < this.pull_thresh][cond];
        if (cond === 2) this.x = (this.x - 1) & M16;
        if (cond === 4) this.y = (this.y - 1) & M16;
        if (take) jump = jpage | addr;
      } else if (op === 1) { // WAIT
        const pol = (ins >> 7) & 1, src = (ins >> 5) & 3, tmo = (ins >> 4) & 1, idx = ins & 15;
        if (src === 0) done = pin(idx) === pol;
        else if (src === 1) done = rel(idx) === pol;
        else if (src === 2) {
          done = ((flags >> (idx & 7)) & 1) === pol;
          if (done && pol) fx.flag_clr |= 1 << (idx & 7);
        } else if (idx & 8) {
          const p = rel(idx & 7);
          done = edgeArmed && p !== this.edge_lvl;
          this.armed = 1;
          if (!edgeArmed) this.edge_lvl = p;
        } else {
          const p = rel(idx & 7);
          done = edgeArmed && p === pol;
          this.armed = p !== pol ? 1 : 0;
        }
        if (!done && this.wake && this.cond(this.wake, pinIn, flags)) done = true;
        trapped = !done && tmo && this.to_cnt === this.timeout;
      } else if (op === 2) { // IN
        const src = (ins >> 5) & 7, n = nfield(ins);
        const data = this.source(src, pinIn) & maskN(n) & M16;
        const nisr = this.in_right ? ((this.isr >>> n) | (data << (16 - n))) & M16
          : ((this.isr << n) | data) & M16;
        const ncnt = Math.min(this.isr_cnt + n, 16);
        if (this.autopush && ncnt >= this.push_thresh) {
          if (this.rxf.length >= FIFO_DEPTH) done = false;
          else { fx.rx_push = nisr; this.isr = 0; this.isr_cnt = 0; }
        } else {
          this.isr = nisr; this.isr_cnt = ncnt;
        }
        if (done && this.crc_in && n === 1) this.crcFeed(data);
      } else if (op === 3) { // OUT
        const dst = (ins >> 5) & 7, n = nfield(ins);
        let src, base;
        if (this.autopull && this.osr_cnt >= this.pull_thresh) {
          if (!this.txf.length) done = false;
          else { src = this.txf[0]; base = 0; fx.tx_pop = true; }
        } else {
          src = this.osr; base = this.osr_cnt;
        }
        if (done) {
          let data;
          if (this.out_right) {
            data = src & maskN(n) & M16;
            this.osr = src >>> n;
          } else {
            data = src >>> (16 - n);
            this.osr = (src << n) & M16;
          }
          this.osr_cnt = Math.min(base + n, 16);
          if (dst === 0) pins.writePins(0, this.out_base, n, data);
          else if (dst === 1) this.x = data;
          else if (dst === 2) this.y = data;
          else if (dst === 4) pins.writePins(1, this.out_base, n, data);
          else if (dst === 5) jump = jpage | (data & 63);
          else if (dst === 6) { this.isr = data; this.isr_cnt = n; }
          if (this.crc_out && n === 1) this.crcFeed(data);
        }
      } else if (op === 4 && (ins & 16)) { // v5 stage 3: mput / mget (mac null: not the owner)
        if (mac !== null && mac.busy) {
          done = false;
        } else if (!(ins & 128)) {
          fx.mac_cmd = [ins & 15, [this.x, this.y, this.now, this.isr][(ins >> 5) & 3] & M16];
        } else {
          const v = mac !== null ? mac.q(ins & 15) : 0;
          const dst = (ins >> 5) & 3;
          if (dst === 0) this.x = v;
          else if (dst === 1) this.y = v;
          else if (dst === 2) { this.isr = v; this.isr_cnt = 16; }
          else { this.osr = v; this.osr_cnt = 0; }
        }
      } else if (op === 4) { // PUSH / PULL
        const isPull = (ins >> 7) & 1, cond = (ins >> 6) & 1, block = (ins >> 5) & 1;
        if (!isPull) {
          if (cond && this.isr_cnt < this.push_thresh) { /* nothing */ }
          else if (this.rxf.length >= FIFO_DEPTH) {
            if (block) done = false;
            else { this.isr = 0; this.isr_cnt = 0; this.rx_ovf = 1; fx.ev_rx_ovf = true; }
          } else {
            fx.rx_push = this.isr; this.isr = 0; this.isr_cnt = 0;
          }
        } else {
          if (cond && this.osr_cnt < this.pull_thresh) { /* nothing */ }
          else if (!this.txf.length) {
            if (block) done = false;
            else { this.osr = this.x; this.osr_cnt = 0; }
          } else {
            this.osr = this.txf[0]; this.osr_cnt = 0; fx.tx_pop = true;
          }
        }
      } else if (op === 5) { // MOV
        const dst = (ins >> 5) & 7, mop = (ins >> 3) & 3, src = ins & 7;
        let v = this.source(src, pinIn);
        if (mop === 1) v = ~v & M16;
        else if (mop === 2) v = bitrev16(v);
        if (dst === 0) pins.writePins(0, this.out_base, this.out_count, v, mop === 3);
        else if (dst === 1) this.x = mop === 3 ? (this.x + v) & M16 : v;
        else if (dst === 2) this.y = mop === 3 ? (this.y + v) & M16 : v;
        else if (dst === 3) {
          if (mop === 3) [this.crc, this.crc_x] = [this.crc_x, this.crc];  // v5 S2: swap
          else this.crc = v;
        }
        else if (dst === 4) pins.writePins(1, this.out_base, this.out_count, v);
        else if (dst === 5) jump = jpage | (v & 63);
        else if (dst === 6) { this.isr = v; this.isr_cnt = 0; }
        else if (dst === 7) { this.osr = v; this.osr_cnt = 0; }
      } else if (op === 7) { // SET
        const dst = (ins >> 5) & 7, imm = ins & 31;
        if (dst === 0) pins.writePins(0, this.set_base, this.set_count, imm);
        else if (dst === 1) this.x = imm;
        else if (dst === 2) this.y = imm;
        else if (dst === 3) {
          if (imm & 16) fx.flag_clr |= 1 << (imm & 7);
          else fx.flag_set |= 1 << (imm & 7);
        } else if (dst === 4) pins.writePins(1, this.set_base, this.set_count, imm);
        else if (dst === 5) wake = 32 | imm;
        else if (dst === 6) skip = this.cond(imm, pinIn, flags);
        else if (dst === 7) page = 8 | (imm & 7);  // v5 1b: PAGE
      }

      fx.out_mask = pins.out_mask; fx.out_val = pins.out_val; fx.late_val = pins.late_val;
      fx.oe_mask = pins.oe_mask; fx.oe_val = pins.oe_val;
      if (sc) fx.writePins(this.side_pindir, this.side_base, sc, sd >> (5 - sc));
      if (this.diff) fx.mirror(this.out_base);

      if (done) {
        this.pc = jump !== null ? jump : this.nextPc(this.pc);
        this.delay = dly;
        this.to_cnt = 0; this.armed = 0; this.stalled = 0;
        this.wake = wake;
        this.page = page;
        this.annul = skip ? 1 : 0;
      } else if (trapped) {
        this.pc = this.trap_addr; this.delay = 0; this.to_cnt = 0; this.armed = 0;
        this.timed_out = 1; fx.ev_timed_out = true; this.stalled = 1; this.wake = 0; this.page = 0;
      } else {
        this.to_cnt = (this.to_cnt + 1) & M16;
        if (this.armed) this.edge_sel = waitSel;
        this.stalled = 1;
      }
    }
  }

  // v5 S5: one engine's receive line decoder (src/pe_line.v, model.py Line)
  class Line {
    constructor() {
      this.cfg = 0; this.bitinc = 0; this.sample_at = 0; this.stat = 0;
      this.phase = 0; this.prev_in = 0; this.prev_lvl = 0; this.seen = 0; this.unlocked = 1;
      this.man_lvl = 0; this.man_pending = 0; this.man_valid = 0; this.man_due = 0;
      this.man_start = 1; this.man_hunt = 1;
      this.quiet = 15; this.run_val = 0; this.run_len = 0; this.stuff_pend = 0; this.hold = 1;
      this.rx_bit = 0; this.rx_clk = 0; this.rx_evt = 0;
    }
    get en() { return (this.cfg >> 4) & 1; }
    get locked() { return !(((this.cfg >> 6) & 1) && this.unlocked) && this.quiet < 8 ? 1 : 0; }
    view(pinIn) {
      if (!this.en) return pinIn;
      return (pinIn & ~0x7000) | (this.rx_bit << 12) | (this.rx_clk << 13) | (this.rx_evt << 14);
    }
    read(off) { return [this.cfg, this.bitinc, this.sample_at, (this.locked << 3) | this.stat][off & 3]; }
    step(pinIn, wOff, wdata) {
      const cfg = this.cfg;
      const rxPin = cfg & 15, code = (cfg >> 5) & 3, inv = (cfg >> 7) & 1;
      const stuffN = (cfg >> 8) & 7, ones = (cfg >> 11) & 1, se0On = (cfg >> 12) & 1, syncFall = (cfg >> 13) & 1;
      const lvl = ((pinIn >> rxPin) & 1) ^ inv;
      const edge = lvl !== this.prev_in;
      const fall = this.prev_in && !lvl;
      const inWin = ((this.phase >> 15) ^ (this.phase >> 14)) & 1;
      const bil = code >= 2;
      let accept, resync = 0;
      if (code === 2) { accept = edge && (inWin || this.man_hunt); resync = 0x8000; }
      else if (code === 3) accept = edge && (!inWin || this.unlocked);
      else accept = edge && (!syncFall || fall);
      const base = accept ? resync : this.phase;
      const nxt = base + this.bitinc;
      const thr = this.sample_at << 8;
      const samplePhase = base < thr ? thr : thr + 0x10000;
      const hit = nxt >= samplePhase;
      const windowEnd = base < 0xc000 ? 0xc000 : 0x1c000;
      const endWindow = nxt >= windowEnd;
      const pending = code === 2 && this.man_pending;
      const seenNow = this.seen || (accept && bil);
      let sample = hit, valid = seenNow;
      let miss, missDue, firstMiss, edgeDue;
      if (code === 2) {
        // A live SAMPLE write changes the deadline. The oldest edge or
        // missed window still supplies the result delivered at that deadline.
        const midTarget = this.sample_at >= 0x80 && this.sample_at < 0xc0;
        miss = endWindow && !this.seen;
        missDue = midTarget || (hit && samplePhase >= windowEnd);
        firstMiss = this.man_start && thr < 0x8000 && hit && (!endWindow || samplePhase < windowEnd);
        edgeDue = hit || thr === 0x8000 || (midTarget && thr <= this.phase && this.phase < 0xc000);
        sample = this.bitinc !== 0 && (accept ? pending || edgeDue
          : (pending && (this.man_due || hit || miss)) || firstMiss || (miss && missDue));
        valid = pending ? this.man_valid : accept;
      }
      const viol = bil && !valid;
      const se0 = se0On && !((pinIn >> rxPin) & 1) && !((pinIn >> ((rxPin + 1) & 15)) & 1);
      let raw = code === 1 || code === 3 ? (lvl === this.prev_lvl ? 1 : 0) : lvl;
      if (pending) raw = this.man_lvl;
      const drop = stuffN !== 0 && this.stuff_pend && !this.hold;
      const serr = drop && raw === this.run_val;
      const sameRun = raw === this.run_val && this.run_len !== 7 && !(code === 2 && this.hold);
      const lenN = sameRun ? this.run_len + 1 : 1;
      const pendN = stuffN !== 0 && lenN === stuffN && (!ones || raw) && !(this.hold && raw);
      const en = this.en;
      const evSe0 = en && sample && se0;
      const evViol = en && sample && !se0 && viol;
      const evSerr = en && sample && !se0 && !viol && serr;
      const deliver = en && sample && !se0 && !viol && !drop;
      this.prev_in = lvl;
      if (!en) {
        this.phase = 0; this.prev_lvl = lvl; this.seen = 0; this.unlocked = 1; this.quiet = 15;
        this.man_pending = this.man_valid = this.man_due = 0;
        this.man_start = this.man_hunt = 1;
        this.run_val = 0; this.run_len = 0; this.stuff_pend = 0; this.hold = 1;
      } else {
        this.phase = nxt & M16;
        if (code !== 2) {
          this.man_pending = this.man_due = 0;
          this.man_start = this.man_hunt = 1;
        } else {
          if (accept || endWindow || sample) this.man_start = 0;
          if (accept) this.man_hunt = 0;
          else if (sample && viol) this.man_hunt = 1;
          if (this.bitinc) {
            if (accept) {
              this.man_lvl = lvl;
              this.man_valid = 1;
              this.man_pending = pending || !edgeDue ? 1 : 0;
              this.man_due = pending && edgeDue ? 1 : 0;
            } else if (miss) {
              this.man_valid = 0;
              this.man_pending = pending || firstMiss || !missDue ? 1 : 0;
              this.man_due = (pending || firstMiss) && missDue ? 1 : 0;
            } else if (sample) {
              this.man_pending = this.man_due = 0;
            }
          }
        }
        if (evSe0 || evViol || evSerr) this.hold = 1;
        else if (deliver && !raw) this.hold = 0;
        if (accept) this.quiet = 0;
        else if (sample && this.quiet !== 15) this.quiet += 1;
        if (code === 2) this.seen = seenNow && !endWindow && (!accept || this.bitinc) ? 1 : 0;
        else this.seen = !sample && seenNow ? 1 : 0;
        if (sample) {
          if (bil) this.unlocked = viol ? 1 : 0;
          if (se0) {
            this.prev_lvl = code === 1 && inv ? 0 : 1;
            this.run_val = 0; this.run_len = 0; this.stuff_pend = 0;
          } else {
            this.prev_lvl = lvl;
            if (!viol) {
              this.run_val = raw;
              this.run_len = drop ? 1 : lenN;
              this.stuff_pend = drop ? 0 : (pendN ? 1 : 0);
            }
          }
        }
      }
      if (deliver) { this.rx_bit = raw; this.rx_clk ^= 1; this.rx_evt = 0; }
      else if (evSe0 || evViol || evSerr) { this.rx_clk ^= 1; this.rx_evt = 1; }
      const clr = wOff === 3 ? wdata & 7 : 0;
      this.stat = (this.stat & ~clr) | ((evSe0 ? 1 : 0) << 2) | ((evViol ? 1 : 0) << 1) | (evSerr ? 1 : 0);
      if (wOff === 0) this.cfg = wdata & 0x3fff;
      else if (wOff === 1) this.bitinc = wdata;
      else if (wOff === 2) this.sample_at = wdata & 0xff;
    }
  }

  class Core {
    constructor(strap = 0, engines = ENGINES) {
      this.n = engines;
      this.imem = Array.from({ length: engines }, () => new Array(IMEM_WORDS * IMEM_PAGES).fill(0));
      this.ram = new Array(PRAM_WORDS).fill(0);
      this.pram_dout = null;     // unknown until the first packet RAM read
      this.resetRegisters(strap);
    }
    get features() { return (FEATURES & ~(7 << 3)) | (this.n << 3); }
    reset(strap = 0) {
      this.clock(strap ? 0x80 : 0, 0, { rst_n: false });
    }
    resetRegisters(strap) {
      const many = (f) => Array.from({ length: this.n }, f);
      this.imem_sel = 3;
      this.imem_page = 0;
      this.freeze = many(() => 0);      // v5: the engine's memory was written last clock
      this.dma_land = many(() => null);  // v5: TX word read last clock, landing now
      this.ram_addr = 0;
      this.dch = many(() => new DmaChannel());  // v5 1b
      this.bank = 0;
      this.engines = many(() => new Engine());
      this.lines = many(() => new Line());  // v5 S5
      this.ctrl = 0; this.ctrl2 = 0; this.flags = 0;
      this.mac = new Mac();  // v5 stage 3
      this.pin_out = strap ? 0x7f00 : 0;
      this.pin_oe = 0; this.pin_late = 0;
      this.pin_prev = this.pin_out;
      this.sync1 = 0; this.sync2 = 0;
      this.pulses = [many(() => 0), many(() => 0), many(() => 0)];  // restart, step, flush
    }
    get dma() { return this.dch.map((ch) => ch.legacyWord()); }
    enabled(i) { return i < 2 ? (this.ctrl >> i) & 1 : (this.ctrl2 >> (i - 2)) & 1; }
    // the engine whose block 0x40-0x5F reaches under BANK (null: none)
    regEngine(addr) {  // the engine a block address reaches under BANK.ENG (EXT or not)
      const i = (this.bank & 1) * 2 + ((addr >> 4) & 1);
      return i < this.n ? i : null;
    }
    blockEngine(addr) {
      if (this.bank & 2) return null;
      return this.regEngine(addr);
    }
    get loopback() { return (this.ctrl >> 2) & 1; }
    pinIn() {
      if (this.loopback) {
        const low = ((this.pin_out & this.pin_oe) | ~this.pin_oe) & 0xff;
        return (this.pin_out & 0xff00) | low;
      }
      return this.sync2;
    }
    padEarly() { return ((this.pin_prev & this.pin_late) | (this.pin_out & ~this.pin_late)) & M16; }

    read(addr) {
      addr &= 0x7f;
      if (addr < 0x40) return 0;
      if (addr < 0x60) {
        const ei = this.regEngine(addr);
        if (ei === null) return 0;  // an absent engine
        const e = this.engines[ei];
        if (this.bank & 2) {  // extension registers (v5 S5: 0-3, S2: 7, 8)
          if ((addr & 15) < 4) return this.lines[ei].read(addr & 15);
          if ((addr & 15) === R_CRCPOLY) return e.crcpoly_x;
          return (addr & 15) === R_CRC ? e.crc_x : 0;
        }
        switch (addr & 15) {
          case R_CLKDIV: return e.clkdiv;
          case R_PROG: return e.prog;
          case R_PINMAP: return e.pinmap;
          case R_PINCFG: return e.pincfg;
          case R_SHIFT: return e.shift;
          case R_TIMEOUT: return e.timeout;
          case R_TRAP: return e.trap;
          case R_CRCPOLY: return e.crcpoly;
          case R_CRC: return e.crc;
          case R_X: return e.x;
          case R_Y: return e.y;
          case R_ISR: return e.isr;
          case R_OSR: return e.osr;
          case R_STATUS: return e.status();
          case R_TIME: return e.time;
          default: return e.rxf.length ? e.rxf[0] : 0;
        }
      }
      switch (addr) {
        case A_CTRL: return this.ctrl & 7;
        case A_FLAGS: return this.flags;
        case A_PIN_IN: return this.pinIn();
        case A_PIN_OUT: return this.pin_out;
        case A_PIN_OE: return this.pin_oe;
        case A_ID: return CHIP_ID;
        case A_RAM_ADDR: return this.ram_addr;
        case A_RAM_DATA: return this.pram_dout || 0;
        case A_DMA0: return this.dma[0];
        case A_DMA1: return this.dma[1];
        case A_VERSION: return VERSION;
        case A_PIN_LATE: return this.pin_late;
        case A_IMEM_SEL: return this.imem_sel;
        case A_IMEM_PAGE: return this.imem_page;
        case A_BANK: return this.bank;
        case A_FEATURES: return this.features;
        case A_CTRL2: return this.ctrl2;
        case A_MAC_CTRL: return this.mac.ctrlWord();
        case A_MAC_ACC0: return Number(this.mac.acc & 0xffffn);
        case A_MAC_ACC1: return Number((this.mac.acc >> 16n) & 0xffffn);
        default: break;
      }
      // DMAn_ADDR/COUNT and PCn: channels/engines 0/1, or 2/3 with BANK.ENG
      if (addr >= A_DMA0_ADDR && addr <= A_PC1) {
        const k = addr >= A_PC0 ? addr - A_PC0 : (addr - A_DMA0_ADDR) >> 1;
        const i = (this.bank & 1) * 2 + k;
        if (i >= this.n) return 0;
        const ch = this.dch[i];
        if (addr >= A_PC0) return this.engines[i].pc;
        return (addr - A_DMA0_ADDR) & 1 ? ch.count : (ch.rx << 15) | ch.addr;
      }
      return 0;
    }

    dmaGrant(hostPush, hostCommit) {
      for (let c = 0; c < this.n; c++) {
        const ch = this.dch[c], e = this.engines[c];
        if (!ch.count) continue;
        if (ch.rx) {
          if (e.rxf.length && hostCommit !== c) return c;
        } else if (hostPush !== c && e.txf.length + Number(this.dma_land[c] !== null) < FIFO_DEPTH) {
          return c;
        }
      }
      return null;
    }

    // One clock. bus: {we, re, rc, pre, addr, wdata, rst_n}. Returns this cycle's read data.
    // v5: pre is the SPI slave's pre-read, the clock before a read load.
    clock(ui_in = 0, uio_in = 0, bus = null) {
      const we = !!(bus && bus.we), re = !!(bus && bus.re), rc = !!(bus && bus.rc);
      const pre = !!(bus && bus.pre);
      const addr = bus ? (bus.addr || 0) & 0x7f : 0;
      const wdata = bus ? (bus.wdata || 0) & M16 : 0;
      const rdata = this.read(addr);
      const ramWe = we && addr === A_RAM_DATA;
      const ramPre = pre && addr === A_RAM_DATA;
      const fifoEng = (addr & 0x6f) === 0x40 + R_FIFO ? this.blockEngine(addr) : null;
      const dmaSel = ramWe || ramPre ? null : this.dmaGrant(we ? fifoEng : null, rc ? fifoEng : null);
      // On a reset edge the packet SRAM still samples a granted read.
      // A selected write holds the SRAM output and reset suppresses the write.
      const [mreq, mwe, maddr] = this.mac.request();
      const macGnt = mreq && !(ramWe || ramPre) && dmaSel === null;
      if (ramPre && !ramWe) this.pram_dout = this.ram[this.ram_addr];
      else if (dmaSel !== null && !this.dch[dmaSel].rx) this.pram_dout = this.ram[this.dch[dmaSel].addr];
      else if (macGnt && !mwe) this.pram_dout = this.ram[maddr];
      if (bus && !(bus.rst_n ?? true)) {
        this.resetRegisters(ui_in & 0x80);
        return rdata;
      }
      const pinIn = this.pinIn();
      // CTRL/CTRL2 pulses act on the clock after the write; CTRL[10]/[11]
      // restart engines 2/3, so one CTRL write restarts every engine
      const ne = this.n;
      const [restart, step, flush] = this.pulses;
      const np = [0, 1, 2].map(() => new Array(ne).fill(0));
      if (we && addr === A_CTRL) {
        for (let i = 0; i < ne; i++) {
          if (i < 2) [4, 6, 8].forEach((b, j) => { np[j][i] = (wdata >> (b + i)) & 1; });
          else np[0][i] = (wdata >> (10 + i - 2)) & 1;
        }
      } else if (we && addr === A_CTRL2) {
        for (let i = 2; i < ne; i++) [4, 6, 8].forEach((b, j) => { np[j][i] = (wdata >> (b + i - 2)) & 1; });
      }
      this.pulses = np;

      const fxs = [];
      for (let i = 0; i < ne; i++) {
        const e = this.engines[i];
        const fx = new Effects();
        fxs.push(fx);
        const en = this.enabled(i);
        if (restart[i]) { e.restart(); continue; }
        let tick;
        if (en && this.freeze[i]) {
          tick = 0;  // v5: the instruction SRAM was busy with a host write
        } else if (en) {
          tick = e.divcnt >= e.clkdiv;
          e.divcnt = tick ? 0 : (e.divcnt + 1) & M16;
        } else {
          e.divcnt = 0;
          tick = step[i];
        }
        const own = this.mac.en && this.mac.owner === i;
        if (tick) e.execute(this.lines[i].view(pinIn), this.flags, this.imem[i], fx, own ? this.mac : null);
        if (!own) fx.mac_cmd = null;
      }

      let pinOut = this.pin_out, pinOe = this.pin_oe, flags = this.flags, pinLate = this.pin_late;
      for (const fx of fxs) {
        pinLate = (pinLate & ~fx.out_mask) | (fx.late_val & fx.out_mask);
        pinOut = (pinOut & ~fx.out_mask) | (fx.out_val & fx.out_mask);
        pinOe = (pinOe & ~fx.oe_mask) | (fx.oe_val & fx.oe_mask);
        flags = (flags & ~fx.flag_clr) | fx.flag_set;
      }

      // A granted TX word lands in the FIFO on the following clock.
      const dmaPush = this.dma_land, dmaPop = new Array(ne).fill(false);
      const land = new Array(ne).fill(null);
      const dch = this.dch.map((ch) => new DmaChannel(ch));
      let ram = this.ram;
      if (dmaSel !== null) {
        const c = dmaSel, ch = this.dch[c];
        if (ch.rx) {
          ram = ram.slice();
          ram[ch.addr] = this.engines[c].rxf[0];
          dmaPop[c] = true;
        } else {
          land[c] = this.pram_dout;
        }
        dch[c].advance();
      }
      // v5 stage 3: the MAC has the RAM port last, when nobody above uses it
      const mcmd = (fxs.find((fx) => fx.mac_cmd !== null) || { mac_cmd: null }).mac_cmd;
      if (macGnt && mwe) ram = ram.slice();
      this.mac.step(macGnt, ram, mcmd, we && addr === A_MAC_CTRL ? wdata : null);

      for (let i = 0; i < ne; i++) {
        const e = this.engines[i], fx = fxs[i];
        const port = fifoEng === i;
        const txPush = we && port;
        const rxLoad = re && port;
        const rxCommit = rc && port;
        const txf = e.txf, rxf = e.rxf;
        const rxPop = rxCommit && e.pop_armed && rxf.length > 0;
        if (rxLoad) e.pop_armed = rxf.length > 0 ? 1 : 0;
        else if (rxCommit) e.pop_armed = 0;
        if (dmaPop[i] || flush[i]) e.pop_armed = 0;
        let ntx = fx.tx_pop ? txf.slice(1) : txf.slice();
        if (txPush) {
          if (txf.length < FIFO_DEPTH && dmaPush[i] === null) ntx.push(wdata);
          else e.tx_ovf = 1;  // v5: a DMA word landing in the same clock wins
        }
        if (dmaPush[i] !== null) ntx.push(dmaPush[i]);
        let nrx = (rxPop || dmaPop[i]) && rxf.length ? rxf.slice(1) : rxf.slice();
        if (fx.rx_push !== null) nrx.push(fx.rx_push);
        if (flush[i]) { ntx = []; nrx = []; }
        e.txf = ntx; e.rxf = nrx;
      }

      this.ram = ram; this.dch = dch; this.dma_land = land;
      if (rc && addr === A_RAM_DATA) this.ram_addr = (this.ram_addr + 1) % PRAM_WORDS;

      this.freeze = new Array(ne).fill(0);
      if (we) {
        if (addr < 0x40) {
          for (let i = 0; i < ne; i++) {
            if ((this.imem_sel >> i) & 1) {
              this.imem[i][this.imem_page * IMEM_WORDS + addr] = wdata;
              this.freeze[i] = 1;
            }
          }
        } else if (addr < 0x60) {
          const ei = this.regEngine(addr);
          let e = ei === null ? new Engine() : this.engines[ei];  // absent: writes go nowhere
          let off = addr & 15;
          if (this.bank & 2) {  // extension registers (v5 S2: 7, 8)
            if (off === R_CRCPOLY) e.crcpoly_x = wdata;
            else if (off === R_CRC) e.crc_x = wdata;
            e = new Engine(); off = -1;
          }
          switch (off) {
            case R_CLKDIV: e.clkdiv = wdata; break;
            case R_PROG: e.prog = wdata; break;
            case R_PINMAP:
              if ((wdata >> 12) !== e.in_base) e.armed = 0;
              e.pinmap = wdata; break;
            case R_PINCFG: e.pincfg = wdata & PINCFG_MASK; break;
            case R_SHIFT: e.shift = wdata & SHIFT_MASK; break;
            case R_TIMEOUT: e.timeout = wdata; break;
            case R_TRAP: e.trap = wdata & 0x7fff; break;
            case R_CRCPOLY: e.crcpoly = wdata; break;
            case R_CRC: e.crc = wdata; break;
            case R_X: e.x = wdata; break;
            case R_Y: e.y = wdata; break;
            case R_STATUS:
              if ((wdata >> 12) & 1) e.timed_out = 0;
              if ((wdata >> 13) & 1) e.rx_ovf = 0;
              if ((wdata >> 14) & 1) e.tx_ovf = 0;
              break;
            default: break;
          }
        } else if (addr === A_CTRL) this.ctrl = wdata & 7;
        else if (addr === A_CTRL2) this.ctrl2 = wdata & ((1 << Math.max(ne - 2, 0)) - 1);
        else if (addr === A_IMEM_SEL) this.imem_sel = wdata & ((1 << ne) - 1);
        else if (addr === A_IMEM_PAGE) this.imem_page = wdata & 7;
        else if (addr === A_FLAGS) flags = wdata & 0xff;
        else if (addr === A_PIN_OUT) { pinOut = wdata; pinLate = 0; }
        else if (addr === A_PIN_OE) pinOe = wdata;
        else if (addr === A_PIN_SET) { pinOut |= wdata; pinLate &= ~wdata; }
        else if (addr === A_PIN_CLR) { pinOut &= ~wdata & M16; pinLate &= ~wdata; }
        else if (addr === A_RAM_ADDR) this.ram_addr = wdata % PRAM_WORDS;
        else if (addr === A_RAM_DATA) {
          this.ram = this.ram.slice();
          this.ram[this.ram_addr] = wdata;
          this.ram_addr = (this.ram_addr + 1) % PRAM_WORDS;
        } else if (addr === A_DMA0 || addr === A_DMA1) this.dch[addr - A_DMA0].writeLegacy(wdata);
        else if (addr >= A_DMA0_ADDR && addr <= A_DMA1_COUNT) {
          const c = (this.bank & 1) * 2 + ((addr - A_DMA0_ADDR) >> 1);  // BANK.ENG: channels 2/3
          if (c < ne) {
            const ch = this.dch[c];
            if ((addr - A_DMA0_ADDR) & 1) ch.count = wdata & DMA_FOREVER;
            else { ch.addr = wdata & 1023; ch.rx = (wdata >> 15) & 1; ch.legacy = 0; }
          }
        } else if (addr === A_BANK) this.bank = wdata & 3;
        else if (addr === A_FLAG_SET) flags |= wdata & 0xff;
        else if (addr === A_FLAG_CLR) flags &= ~wdata & 0xff;
      }

      // v5 S5: the line decoders see this clock's pins; a host write lands last
      for (let i = 0; i < this.n; i++) {
        const hit = we && addr >= 0x40 && addr < 0x60 && (this.bank & 2) && this.regEngine(addr) === i && (addr & 15) < 4;
        this.lines[i].step(pinIn, hit ? addr & 3 : null, wdata);
      }

      // v5 S2: an event raised this clock lands after a write-1 clear
      for (let i = 0; i < this.n; i++) {
        if (fxs[i].ev_timed_out) this.engines[i].timed_out = 1;
        if (fxs[i].ev_rx_ovf) this.engines[i].rx_ovf = 1;
      }

      this.pin_prev = this.pin_out;
      this.pin_out = pinOut & M16; this.pin_oe = pinOe & M16; this.flags = flags & 0xff;
      this.pin_late = pinLate & M16;
      this.sync2 = this.sync1;
      this.sync1 = ((ui_in & 0xff) << 8) | (uio_in & 0xff);
      return rdata;
    }
  }

  // ------------------------------------------------------------ assembler

  const JMP_CONDS = { "": 0, "!x": 1, "x--": 2, "!y": 3, "y--": 4, "x!=y": 5, "pin": 6, "!osre": 7 };
  const WAIT_SRCS = { gpio: 0, pin: 1, flag: 2, edge: 3 };
  const SOURCES = { pins: 0, x: 1, y: 2, null: 3, crc: 4, time: 5, isr: 6, osr: 7 };
  const OUT_DSTS = { pins: 0, x: 1, y: 2, null: 3, pindirs: 4, pc: 5, isr: 6 };
  const MOV_DSTS = { pins: 0, x: 1, y: 2, crc: 3, pindirs: 4, pc: 5, isr: 6, osr: 7 };
  const SET_DSTS = { pins: 0, x: 1, y: 2, pindirs: 4 };
  const SET_WAKE = 5, SET_SKIP = 6, SET_PAGE = 7;
  const MAC_CMDS = { pa: 0, pb: 1, pw: 2, cfg: 3, bias: 4, run: 5, wr: 6, inc: 7, rd: 8, mula: 9, mul: 10, macc: 11, log: 12, give: 13 };
  const MAC_RESULTS = { res: 0, acc0: 1, acc1: 2, acc2: 3, rdq: 4, lgq: 5 };
  const MPUT_SRCS = { x: 0, y: 1, time: 2, isr: 3 };
  const MGET_DSTS = { x: 0, y: 1, isr: 2, osr: 3 };
  const CONDS = { "x<y": 0, "x==y": 1, "xneg": 2, "xodd": 3, "txdata": 4, "rxfull": 5, "pin": 6, "osre": 7 };
  const COND_ALIASES = { "x>=y": "!x<y", "x!=y": "!x==y" };
  const MAX_WORDS = 512;  // v5: 8 pages of 64 words
  const PAGE_WORDS = 64;

  class AsmError extends Error {}
  const has = (o, k) => Object.prototype.hasOwnProperty.call(o, k);
  const lookup = (o, k) => {
    if (!has(o, k)) throw new AsmError(`'${k}'`);
    return o[k];
  };
  const pyStrip = (s) => s.replace(/^\s+|\s+$/g, "");
  const pySplit = (s) => pyStrip(s).split(/\s+/).filter((t) => t.length);

  function parseInt0(tok) {
    // Python int(tok, 0)
    const m = /^([+-]?)(0[xX](?:_?[0-9a-fA-F])+|0[bB](?:_?[01])+|0[oO](?:_?[0-7])+|0(?:_?0)*|[1-9](?:_?[0-9])*)$/.exec(tok);
    if (!m) return null;
    let body = m[2].replace(/_/g, "");
    let v;
    if (/^0[xX]/.test(body)) v = parseInt(body.slice(2), 16);
    else if (/^0[bB]/.test(body)) v = parseInt(body.slice(2), 2);
    else if (/^0[oO]/.test(body)) v = parseInt(body.slice(2), 8);
    else v = parseInt(body, 10);
    return m[1] === "-" ? -v : v;
  }

  function num(tok, defines, labels = null) {
    tok = pyStrip(tok);
    if (labels !== null && has(labels, tok)) return labels[tok];
    if (has(defines, tok)) return defines[tok];
    const v = parseInt0(tok);
    if (v === null) throw new AsmError(`bad number or unknown symbol '${tok}'`);
    return v;
  }

  function count(tok, defines, what) {
    const n = num(tok, defines);
    if (!(n >= 1 && n <= 16)) throw new AsmError(`${what} bit count must be 1-16, got ${n}`);
    return n & 15;
  }

  function cond(text, defines) {
    let t = pySplit(text).join(" ");
    const key = t.replace(/ /g, "").toLowerCase();
    if (has(COND_ALIASES, key)) t = COND_ALIASES[key];
    const neg = t.startsWith("!");
    if (neg) t = pyStrip(t.slice(1));
    let code;
    if (t.toLowerCase().startsWith("flag")) {
      const idx = num(t.slice(4), defines);
      if (!(idx >= 0 && idx < 8)) throw new AsmError("flag index must be 0-7");
      code = 8 + idx;
    } else if (has(CONDS, t.replace(/ /g, "").toLowerCase())) {
      code = CONDS[t.replace(/ /g, "").toLowerCase()];
    } else {
      throw new AsmError(`unknown condition '${text}'`);
    }
    return code | (neg ? 16 : 0);
  }

  function condName(code) {
    const sel = code & 15;
    let name = sel >= 8 ? `flag ${sel - 8}` : Object.keys(CONDS).find((k) => CONDS[k] === sel);
    if (code & 16) return { "x<y": "x>=y", "x==y": "x!=y" }[name] || "!" + name;
    return name;
  }

  function assemble(source, name = null) {
    const defines = {}, labels = {};
    let sideCount = 0, sidePindir = false, wrapBottom = null, wrapTop = null, trapLabel = null;
    let progName = name || "program";
    const lines = [];
    const rawLines = source.split(/\r\n|\r|\n/);
    if (rawLines.length && rawLines[rawLines.length - 1] === "") rawLines.pop();
    rawLines.forEach((raw, i) => {
      const lineno = i + 1;
      let text = pyStrip(raw.split(/;|\/\//)[0]);
      if (!text) return;
      try {
        for (;;) {
          const m = /^([A-Za-z_]\w*):\s*(.*)$/.exec(text);
          if (!m) break;
          if (has(labels, m[1])) throw new AsmError(`duplicate label '${m[1]}'`);
          labels[m[1]] = lines.length;
          text = m[2];
        }
        if (!text) return;
        if (text.startsWith(".") && !text.toLowerCase().startsWith(".word")) {
          const parts = pySplit(text);
          const need = (k) => { if (parts.length <= k) throw new AsmError("list index out of range"); return parts[k]; };
          const d = parts[0].toLowerCase();
          if (d === ".program") progName = need(1);
          else if (d === ".side_set") {
            sideCount = num(need(1), defines);
            if (!(sideCount >= 0 && sideCount <= 3)) throw new AsmError("side_set count must be 0-3");
            sidePindir = parts.length > 2 && parts[2].toLowerCase() === "pindirs";
          } else if (d === ".define") {
            const k = need(1);
            defines[k] = num(need(2), defines);
          } else if (d === ".wrap_target") wrapBottom = lines.length;
          else if (d === ".wrap") {
            if (!lines.length) throw new AsmError(".wrap before any instruction");
            wrapTop = lines.length - 1;
          } else if (d === ".trap") trapLabel = need(1);
          else throw new AsmError(`unknown directive ${d}`);
          return;
        }
        lines.push([lineno, text]);
        if (pyStrip(text).split(/\s+/)[0].toLowerCase() === "ljmp") lines.push([lineno, null]);  // two words
      } catch (exc) {
        if (exc instanceof AsmError) { const e = new AsmError(`line ${lineno}: ${exc.message}`); e.line = lineno; throw e; }
        throw exc;
      }
    });
    if (lines.length > MAX_WORDS) {
      throw new AsmError(`program is ${lines.length} instructions; the limit is ${MAX_WORDS}`);
    }
    const code = [];
    for (const [lineno, text] of lines) {
      if (text === null) continue;
      try {
        code.push(...encode(text, defines, labels, sideCount, code.length));
      } catch (exc) {
        if (exc instanceof AsmError) { const e = new AsmError(`line ${lineno}: ${exc.message}: '${text}'`); e.line = lineno; throw e; }
        throw exc;
      }
    }
    const trap = trapLabel === null ? 0 : num(trapLabel, defines, labels);
    return {
      name: progName, code, labels,
      wrap_bottom: wrapBottom === null ? 0 : wrapBottom,
      wrap_top: wrapTop === null ? code.length - 1 : wrapTop,
      side_count: sideCount, side_pindir: sidePindir, trap, defines,
      lines: lines.map((l) => l[0]),
    };
  }

  function progReg(program, origin) {
    return ((origin >> 2) & 15) | ((program.wrap_bottom & 63) << 4) | ((program.wrap_top & 63) << 10);
  }

  // v5: TRAP with the wrap points' page bits (just the trap address for <= 64 words)
  function trapReg(program) {
    return program.trap | ((program.wrap_top >> 6) << 9) | ((program.wrap_bottom >> 6) << 12);
  }

  function encode(text, defines, labels, sideCount, here = 0) {
    if (text.toLowerCase().startsWith(".word")) {
      const w = num(text.slice(5), defines);
      if (!(w >= 0 && w < 65536)) throw new AsmError(".word value out of range");
      return [w];
    }
    let delay = 0;
    let m = /\[([^\]]+)\]\s*$/.exec(text);
    if (m) { delay = num(m[1], defines); text = pyStrip(text.slice(0, m.index)); }
    let side = null;
    m = /\bside\s+(\S+)\s*$/.exec(text);
    if (m) { side = num(m[1], defines); text = pyStrip(text.slice(0, m.index)); }
    m = /\[([^\]]+)\]\s*$/.exec(text);
    if (m) { delay = num(m[1], defines); text = pyStrip(text.slice(0, m.index)); }
    const maxDelay = (1 << (5 - sideCount)) - 1;
    if (!(delay >= 0 && delay <= maxDelay)) throw new AsmError(`delay ${delay} out of range 0-${maxDelay}`);
    let sd;
    if (sideCount) {
      if (side === null) throw new AsmError("side-set value required (.side_set is in use)");
      if (!(side >= 0 && side < (1 << sideCount))) throw new AsmError(`side value ${side} does not fit in ${sideCount} bits`);
      sd = (side << (5 - sideCount)) | delay;
    } else {
      if (side !== null) throw new AsmError("'side' used without .side_set");
      sd = delay;
    }
    const sp = text.indexOf(" ");
    const mnem = (sp < 0 ? text : text.slice(0, sp)).toLowerCase();
    const rest = sp < 0 ? "" : text.slice(sp + 1);
    const args = pyStrip(rest) ? rest.split(",").map(pyStrip) : [];
    if (mnem === "ljmp") {  // v5: page + jmp
      if (!args.length) throw new AsmError("list index out of range");
      const addr = num(args[args.length - 1], defines, labels);
      if (!(addr >= 0 && addr < MAX_WORDS)) throw new AsmError("jump target out of range");
      const [op, operand] = operands("jmp", args.slice(0, -1).concat([String(addr & 63)]), "", defines, {}, here);
      const page = (7 << 13) | ((sd & ~((1 << (5 - sideCount)) - 1)) << 8) | (SET_PAGE << 5) | (addr >> 6);
      return [page, (op << 13) | (sd << 8) | operand];
    }
    const [op, operand] = operands(mnem, args, pyStrip(rest), defines, labels, here);
    return [(op << 13) | (sd << 8) | operand];
  }

  function arg(args, i) {
    if (i >= args.length) throw new AsmError("list index out of range");
    return args[i];
  }

  function operands(mnem, args, rest, defines, labels, here = 0) {
    if (mnem === "nop") return [5, (MOV_DSTS.y << 5) | SOURCES.y];
    if (mnem === "jmp") {
      let c, target;
      if (args.length === 1) { c = ""; target = args[0]; }
      else { c = arg(args, 0).toLowerCase().replace(/ /g, ""); target = arg(args, 1); }
      if (!has(JMP_CONDS, c)) throw new AsmError(`unknown jmp condition '${c}'`);
      let addr = num(target, defines, labels);
      if (has(labels, target)) {  // v5: a label must be in the jump's own page
        if (addr >> 6 !== here >> 6) throw new AsmError("jump target in another page (use ljmp)");
        addr &= 63;
      }
      if (!(addr >= 0 && addr < PAGE_WORDS)) throw new AsmError("jump target out of range");
      return [addr & 32 ? 6 : 0, (JMP_CONDS[c] << 5) | (addr & 31)];
    }
    if (mnem === "wait") {
      let toks = pySplit(rest.replace(/,/g, " "));
      if (!toks.length) throw new AsmError("list index out of range");
      const timeout = toks[toks.length - 1].toLowerCase() === "timeout";
      if (timeout) toks = toks.slice(0, -1);
      if (toks.length !== 3) throw new AsmError("expected 'wait <0|1|any> <gpio|pin|flag|edge> <index> [timeout]'");
      const src = lookup(WAIT_SRCS, toks[1].toLowerCase());
      let idx = num(toks[2], defines);
      if (!(idx >= 0 && idx < (src === 2 || src === 3 ? 8 : 16))) throw new AsmError("wait index out of range");
      let pol;
      if (toks[0].toLowerCase() === "any") {
        if (src !== 3) throw new AsmError("'any' only applies to edge waits");
        pol = 0; idx |= 8;
      } else {
        pol = num(toks[0], defines);
        if (pol !== 0 && pol !== 1) throw new AsmError("wait polarity must be 0 or 1");
      }
      return [1, (pol << 7) | (src << 5) | ((timeout ? 1 : 0) << 4) | idx];
    }
    if (mnem === "in") return [2, (lookup(SOURCES, arg(args, 0).toLowerCase()) << 5) | count(arg(args, 1), defines, "in")];
    if (mnem === "out") return [3, (lookup(OUT_DSTS, arg(args, 0).toLowerCase()) << 5) | count(arg(args, 1), defines, "out")];
    if (mnem === "push" || mnem === "pull") {
      const toks = pySplit(rest).map((t) => t.toLowerCase());
      const condWord = mnem === "push" ? "iffull" : "ifempty";
      let block = 1, c = 0;
      for (const t of toks) {
        if (t === condWord) c = 1;
        else if (t === "block") block = 1;
        else if (t === "noblock") block = 0;
        else throw new AsmError(`unexpected '${t}'`);
      }
      return [4, ((mnem === "pull" ? 1 : 0) << 7) | (c << 6) | (block << 5)];
    }
    if (mnem === "mput" || mnem === "mget") { // v5 stage 3: the shared MAC
      if (args.length !== 2) throw new AsmError(`bad ${mnem}`);
      const put = mnem === "mput";
      const reg = put ? args[0] : args[1], other = put ? args[1] : args[0];
      const names = put ? MAC_CMDS : MAC_RESULTS;
      let r = reg.toLowerCase();
      if (r.startsWith("mac.")) r = r.slice(4);
      const idx = has(names, r) ? names[r] : num(reg, defines);
      if (!(idx >= 0 && idx < 16)) throw new AsmError("MAC index must be 0-15");
      const regs = put ? MPUT_SRCS : MGET_DSTS;
      if (!has(regs, other.toLowerCase())) throw new AsmError(`bad ${mnem} register`);
      return [4, ((put ? 0 : 1) << 7) | (regs[other.toLowerCase()] << 5) | 16 | idx];
    }
    if (mnem === "page") {
      const n = num(rest, defines);
      if (!(n >= 0 && n < MAX_WORDS / PAGE_WORDS)) throw new AsmError("page must be 0-7");
      return [7, (SET_PAGE << 5) | n];
    }
    if (mnem === "skip" || mnem === "wake") {
      if (!rest) throw new AsmError(`${mnem} needs a condition`);
      return [7, ((mnem === "skip" ? SET_SKIP : SET_WAKE) << 5) | cond(rest, defines)];
    }
    if (mnem === "mov") {
      const dst = lookup(MOV_DSTS, arg(args, 0).toLowerCase());
      let src = arg(args, 1).replace(/ /g, "").toLowerCase();
      let mop = 0;
      const m = /^([xy])\+(\w+)$/.exec(src);
      if (m) {
        if (m[1] !== args[0].toLowerCase()) throw new AsmError("add form is 'mov x, x + src' or 'mov y, y + src'");
        return [5, (dst << 5) | (3 << 3) | lookup(SOURCES, m[2])];
      }
      if (args[0].toLowerCase() === "crc" && src === "crcswap") return [5, (dst << 5) | (3 << 3) | SOURCES.crc];
      if (src.endsWith("late")) {
        if (args[0].toLowerCase() !== "pins") throw new AsmError("'late' only applies to mov pins");
        return [5, (dst << 5) | (3 << 3) | lookup(SOURCES, src.slice(0, -4))];
      }
      if (src.startsWith("::")) { mop = 2; src = src.slice(2); }
      else if (src.slice(0, 1) === "~" || src.slice(0, 1) === "!") { mop = 1; src = src.slice(1); }
      return [5, (dst << 5) | (mop << 3) | lookup(SOURCES, src)];
    }
    if (mnem === "set" || mnem === "clr") {
      if (arg(args, 0).toLowerCase() === "flag") {
        const idx = num(arg(args, 1), defines);
        if (!(idx >= 0 && idx < 8)) throw new AsmError("flag index must be 0-7");
        return [7, (3 << 5) | ((mnem === "clr" ? 1 : 0) << 4) | idx];
      }
      if (mnem === "clr") throw new AsmError("clr only applies to flags");
      const imm = num(arg(args, 1), defines);
      if (!(imm >= 0 && imm < 32)) throw new AsmError("set value must be 0-31");
      return [7, (lookup(SET_DSTS, args[0].toLowerCase()) << 5) | imm];
    }
    throw new AsmError(`unknown instruction '${mnem}'`);
  }

  const inv = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [v, k]));
  const JMP_NAMES = inv(JMP_CONDS), WAIT_NAMES = inv(WAIT_SRCS), SRC_NAMES = inv(SOURCES);
  const OUT_NAMES = inv(OUT_DSTS), MOV_NAMES = inv(MOV_DSTS), SET_NAMES = inv(SET_DSTS);
  const hex4 = (w) => "0x" + w.toString(16).padStart(4, "0");

  function disassemble(word, sideCount = 0) {
    word &= 0xffff;
    const op = word >> 13, sd = (word >> 8) & 31;
    const side = sideCount ? sd >> (5 - sideCount) : null;
    const delay = sd & ((1 << (5 - sideCount)) - 1);
    const raw = `.word ${hex4(word)}`;
    const n = (word & 15) || 16;
    let text;
    if (op === 0 || op === 6) {
      const c = JMP_NAMES[(word >> 5) & 7];
      text = `jmp ${c ? c + ", " : ""}${(word & 31) | (op === 6 ? 32 : 0)}`;
    } else if (op === 1) {
      const src = (word >> 5) & 3;
      text = `wait ${(word >> 7) & 1} ${WAIT_NAMES[src]} ${word & 15}`;
      if (src === 2 && word & 8) return raw;
      if (src === 3 && word & 8) {
        if (word & 128) return raw;
        text = `wait any edge ${word & 7}`;
      } else if (src === 3) text = `wait ${(word >> 7) & 1} edge ${word & 7}`;
      if (word & 16) text += " timeout";
    } else if (op === 2) {
      if (word & 16) return raw;
      text = `in ${SRC_NAMES[(word >> 5) & 7]}, ${n}`;
    } else if (op === 3) {
      if (word & 16 || ((word >> 5) & 7) === 7) return raw;
      text = `out ${OUT_NAMES[(word >> 5) & 7]}, ${n}`;
    } else if (op === 4 && (word & 16)) { // v5 stage 3
      const idx = word & 15, r = (word >> 5) & 3;
      const nameOf = (o, v) => Object.keys(o).find((k) => o[k] === v);
      if (word & 128) {
        const q = nameOf(MAC_RESULTS, idx);
        text = `mget ${nameOf(MGET_DSTS, r)}, ` + (q !== undefined ? `mac.${q}` : `${idx}`);
      } else {
        const c = nameOf(MAC_CMDS, idx);
        text = "mput " + (c !== undefined ? `mac.${c}` : `${idx}`) + `, ${nameOf(MPUT_SRCS, r)}`;
      }
    } else if (op === 4) {
      if (word & 31) return raw;
      const isPull = (word >> 7) & 1, c = (word >> 6) & 1, block = (word >> 5) & 1;
      text = isPull ? "pull" : "push";
      if (c) text += isPull ? " ifempty" : " iffull";
      text += block ? " block" : " noblock";
    } else if (op === 5) {
      const mop = (word >> 3) & 3;
      if (mop === 3) {
        const dst = (word >> 5) & 7;
        if (dst === 0) text = `mov pins, ${SRC_NAMES[word & 7]} late`;
        else if (dst === 1 || dst === 2) {
          const r = MOV_NAMES[dst];
          text = `mov ${r}, ${r} + ${SRC_NAMES[word & 7]}`;
        } else if (dst === 3 && (word & 7) === 4) text = "mov crc, crc swap";
        else return raw;
      } else {
        text = `mov ${MOV_NAMES[(word >> 5) & 7]}, ${["", "~", "::"][mop]}${SRC_NAMES[word & 7]}`;
      }
    } else if (op === 7) {
      const dst = (word >> 5) & 7, imm = word & 31;
      if (dst === 3) {
        if (imm & 8) return raw;
        text = `${imm & 16 ? "clr" : "set"} flag, ${imm & 7}`;
      } else if (has(SET_NAMES, dst)) text = `set ${SET_NAMES[dst]}, ${imm}`;
      else if (dst === SET_SKIP || dst === SET_WAKE) text = `${dst === SET_SKIP ? "skip" : "wake"} ${condName(imm)}`;
      else if (dst === SET_PAGE && imm < 8) text = `page ${imm}`;
      else return raw;
    } else return raw;
    if (side !== null) text += ` side ${side}`;
    if (delay) text += ` [${delay}]`;
    return text;
  }

  const api = {
    M16, FIFO_DEPTH, RAM_WORDS, IMEM_WORDS, CHIP_ID, VERSION,
    A_CTRL, A_FLAGS, A_PIN_IN, A_PIN_OUT, A_PIN_OE, A_ID, A_PIN_SET, A_PIN_CLR, A_RAM_ADDR,
    A_RAM_DATA, A_DMA0, A_DMA1, A_FLAG_SET, A_FLAG_CLR, A_VERSION, A_PIN_LATE, A_IMEM_SEL, A_IMEM_PAGE, A_DMA0_ADDR, A_DMA0_COUNT, A_DMA1_ADDR,
    A_DMA1_COUNT, A_PC0, A_PC1, A_BANK, A_CTRL2, A_FEATURES, FEATURES, ENGINES,
    R_CLKDIV, R_PROG, R_PINMAP, R_PINCFG, R_SHIFT, R_TIMEOUT, R_TRAP, R_CRCPOLY, R_CRC, R_X,
    R_Y, R_ISR, R_OSR, R_STATUS, R_TIME, R_FIFO,
    engineBase, bankOf, isPort, dmaWord, Core, Engine, Line, AsmError, assemble, disassemble, progReg, trapReg, condName,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.PEMU = api;
})(typeof window !== "undefined" ? window : globalThis);
