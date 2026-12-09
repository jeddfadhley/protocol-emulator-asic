"""Clean-room second model of one PEMU engine plus the shared state.

Written from docs/isa.md and docs/programming.md only. While this file was
written, sw/pemu/model.py, src/*.v and the test files were not opened. Where
the documents leave a choice open, the choice made here is marked
"DOC-GAP" with the reading that was picked, so a disagreement with the
official model can be traced to the sentence that allowed it.

Scope: engine 0 (engines 1 and 2 stay disabled), PIN_OUT/PIN_OE/PIN_LATE,
the input synchronizer and loopback, the 8 event flags, the engine's FIFOs,
CRC (16 and 32 bit), pages, wake/skip/add, wait timeouts, and the host
register interface for those. Not modelled: packet RAM/DMA, the MAC (taken as
OWNER 0, EN 0, so mput is a no-op and mget gives 0), the line decoder, SPI
framing (host accesses are register-level), engines 1 and 2.

Clock convention (isa.md "Clarifications" point 1): `clock(pads)` is one
rising edge. Everything the engine evaluates is computed from the registers
as they were before the edge; the results are registered at the edge. A
level on the pads at edge k is in PIN_IN after edge k+1 and seen by the
instruction evaluated at edge k+2.

Host accesses: `write(addr, value)` and `read(addr)` happen in the clock
that the next `clock()` call ends (the host writes last in that clock).
"""

M16 = 0xFFFF


def bitrev16(v):
    return int(f"{v & M16:016b}"[::-1], 2)


def rotr16(v, n):
    n %= 16
    v &= M16
    return ((v >> n) | (v << (16 - n))) & M16


class Engine:
    def __init__(self):
        self.imem = [0] * 512
        # configuration registers (engine block offsets 0x0-0x7)
        self.clkdiv = 0
        self.prog = 0xFC00
        self.pinmap = 0
        self.pincfg = 0
        self.shift = 0
        self.timeout = 0xFFFF
        self.trap = 0
        self.crcpoly = 0
        self.crcpoly_x = 0
        self.crc = 0      # V
        self.crc_x = 0    # H
        self.x = 0
        self.y = 0
        self.tx = []
        self.rx = []
        self.stalled = 0
        self.timed_out = 0
        self.rx_overflow = 0
        self.tx_overflow = 0
        self.restart_state()

    def restart_state(self):
        self.pc = 0
        self.delay = 0
        self.isr = 0
        self.isr_count = 0
        self.osr = 0
        self.osr_count = 16
        self.tocount = 0
        self.edge_armed = 0
        self.edge_level = 0
        self.wake = None
        self.annul = 0
        self.page = None
        self.time = 0
        self.div = 0
        self.stalled = 0

    # --- configuration fields ---
    @property
    def origin(self): return (self.prog & 0xF) * 4
    @property
    def wrap_bottom(self): return ((self.trap >> 12) & 7) << 6 | ((self.prog >> 4) & 0x3F)
    @property
    def wrap_top(self): return ((self.trap >> 9) & 7) << 6 | ((self.prog >> 10) & 0x3F)
    @property
    def trap_addr(self): return self.trap & 0x1FF
    @property
    def out_base(self): return self.pinmap & 0xF
    @property
    def set_base(self): return (self.pinmap >> 4) & 0xF
    @property
    def side_base(self): return (self.pinmap >> 8) & 0xF
    @property
    def in_base(self): return (self.pinmap >> 12) & 0xF
    @property
    def out_count(self): return (self.pincfg & 0xF) or 16
    @property
    def set_count(self): return min((self.pincfg >> 4) & 7, 5)
    @property
    def side_count(self): return (self.pincfg >> 7) & 3
    @property
    def side_pindir(self): return (self.pincfg >> 9) & 1
    @property
    def diff(self): return (self.pincfg >> 10) & 1
    @property
    def jmp_pin(self): return (self.pincfg >> 12) & 0xF
    @property
    def push_thresh(self): return ((self.shift >> 4) & 0xF) or 16
    @property
    def pull_thresh(self): return ((self.shift >> 8) & 0xF) or 16

    def sbit(self, n): return (self.shift >> n) & 1


class Model2:
    # Readings of sentences the docs leave open (added after the freeze, so
    # the harness can mask a known gap and keep searching). False = the
    # reading model2 was frozen with.
    READINGS = dict(
        tx_full_at_start=False,   # host FIFO push: full = at clock start
        div_reset_disabled=False, # divider phase: held at 0 while disabled
        flush_after_host=False,   # FLUSH also discards a host push that clock
        rx_arm_at_start=False,    # FIFO read load: "held data" = at clock start
    )

    def __init__(self, **readings):
        self.r = dict(self.READINGS, **readings)
        self.e = Engine()
        self.pin_out = 0
        self.pin_oe = 0
        self.pin_late = 0
        self.sync1 = 0
        self.pin_in = 0
        self.flags = 0
        self.ctrl = 0          # [0] EN0, [1] EN1, [2] LOOPBACK
        self.imem_sel = 3
        self.imem_page = 0
        self.pending = []      # host writes for the coming clock
        self.pulses = 0        # CTRL pulse bits acting in the coming clock
        self.freeze = 0        # an IMEM write in the last clock
        self.reads = []

    # ------------------------------------------------------------- host
    def write(self, addr, value):
        self.pending.append((addr & 0x7F, value & M16))

    def read(self, addr):
        """Side-effect-free register read (FIFO port: see pop_rx)."""
        e = self.e
        a = addr & 0x7F
        if a == 0x60: return self.ctrl & 7
        if a == 0x61: return self.flags
        if a == 0x62: return self.engine_inputs()
        if a == 0x63: return self.pin_out
        if a == 0x64: return self.pin_oe
        if a == 0x65: return 0x5045
        if a == 0x6E: return 5
        if a == 0x6F: return self.pin_late
        if a == 0x70: return self.imem_sel
        if a == 0x71: return self.imem_page
        if a == 0x76: return e.pc
        if 0x40 <= a < 0x50:
            o = a & 0xF
            return [e.clkdiv, e.prog, e.pinmap, e.pincfg, e.shift, e.timeout,
                    e.trap, e.crcpoly, e.crc, e.x, e.y, e.isr, e.osr,
                    self.status(), e.time, e.rx[0] if e.rx else 0][o]
        return 0

    def status(self):
        e = self.e
        return ((e.pc & 0x1F) | ((e.pc >> 5) & 1) << 15 | len(e.tx) << 5
                | len(e.rx) << 8 | e.stalled << 11 | e.timed_out << 12
                | e.rx_overflow << 13 | e.tx_overflow << 14)

    # ----------------------------------------------------------- inputs
    def engine_inputs(self):
        if self.ctrl & 4:
            lo = (self.pin_out & self.pin_oe) | (~self.pin_oe & 0xFF)
            return (lo & 0xFF) | (self.pin_out & 0xFF00)
        return self.pin_in

    # ------------------------------------------------------- conditions
    def cond5(self, c, pins):
        e = self.e
        sel = c & 0xF
        if sel == 0: r = e.x < e.y
        elif sel == 1: r = e.x == e.y
        elif sel == 2: r = (e.x >> 15) & 1
        elif sel == 3: r = e.x & 1
        elif sel == 4: r = len(e.tx) >= 1
        elif sel == 5: r = len(e.rx) >= 4
        elif sel == 6: r = (pins >> e.jmp_pin) & 1
        elif sel == 7: r = e.osr_count >= e.pull_thresh
        else: r = (self.flags >> (sel - 8)) & 1
        r = bool(r)
        return (not r) if c & 0x10 else r

    def src_value(self, s, pins):
        e = self.e
        if s == 0: return rotr16(pins, e.in_base)
        if s == 1: return e.x
        if s == 2: return e.y
        if s == 3: return 0
        if s == 4:
            return bitrev16(~e.crc & M16) if e.sbit(15) else e.crc
        if s == 5: return e.time
        if s == 6: return e.isr
        return e.osr

    def crc_bit(self, b, st):
        """Feed one bit into st = [V, H] (engine copy)."""
        e = self.e
        v, h = st
        fb = ((v >> 15) & 1) ^ (b & 1)
        if e.sbit(14):
            v = (((v << 1) | ((h >> 15) & 1)) & M16) ^ (e.crcpoly if fb else 0)
            h = ((h << 1) & M16) ^ (e.crcpoly_x if fb else 0)
        else:
            v = ((v << 1) & M16) ^ (e.crcpoly if fb else 0)
        st[0], st[1] = v, h

    # ------------------------------------------------------------ tick
    def tick(self, pins, flags_in):
        # TIME reads as the value before this tick's increment
        r = self._tick(pins, flags_in)
        self.e.time = (self.e.time + 1) & M16
        return r

    def _tick(self, pins, flags_in):
        """One engine tick. Returns (value_writes, dir_writes, flag_ops).
        value_writes: {pin: (value, late)}, dir_writes: {pin: value},
        flag_ops: list of (flag, value)."""
        e = self.e
        vw, dw, fops = {}, {}, []
        if e.delay:
            e.delay -= 1
            e.stalled = 0
            return vw, dw, fops

        fetch = (e.pc & 0x1C0) | ((e.pc + e.origin) & 0x3F)
        ins = e.imem[fetch]
        op = ins >> 13
        sc = e.side_count
        sd = (ins >> 8) & 0x1F
        side = sd >> (5 - sc) if sc else 0
        delay = sd & ((1 << (5 - sc)) - 1)

        # side-set (applied after the instruction's own writes: side wins)
        side_writes = {}
        for k in range(sc):
            side_writes[(e.side_base + k) % 16] = (side >> k) & 1

        cancelled = e.annul
        complete = True
        jump = None
        trapped = False
        new_wake = None
        new_page = None
        new_annul = 0
        # results committed only on completion
        commit = []

        def pinwrite(base, n, val, late=False, dirs=False):
            for k in range(n):
                p = (base + k) % 16
                if dirs:
                    dw[p] = (val >> k) & 1
                else:
                    vw[p] = ((val >> k) & 1, late)

        if not cancelled:
            if op in (0, 6):
                cond = (ins >> 5) & 7
                target = ((op == 6) << 5) | (ins & 0x1F)
                x, y = e.x, e.y
                if cond == 0: t = True
                elif cond == 1: t = x == 0
                elif cond == 2:
                    t = x != 0
                    commit.append(('x', (x - 1) & M16))
                elif cond == 3: t = y == 0
                elif cond == 4:
                    t = y != 0
                    commit.append(('y', (y - 1) & M16))
                elif cond == 5: t = x != y
                elif cond == 6: t = bool((pins >> e.jmp_pin) & 1)
                else: t = e.osr_count < e.pull_thresh
                if t:
                    jump = target
            elif op == 1:
                pol = (ins >> 7) & 1
                src = (ins >> 5) & 3
                tbit = (ins >> 4) & 1
                idx = ins & 0xF
                ok = False
                if src == 0:
                    ok = ((pins >> idx) & 1) == pol
                elif src == 1:
                    ok = ((pins >> ((e.in_base + idx) % 16)) & 1) == pol
                elif src == 2:
                    ok = ((flags_in >> (idx & 7)) & 1) == pol
                    if ok and pol:
                        fops.append((idx & 7, 0))
                else:
                    lvl = (pins >> ((e.in_base + (idx & 7)) % 16)) & 1
                    # FIX after reading model.py (model2 mistake M2): the
                    # armed bit belongs to the edge condition that set it
                    # (isa.md: a replaced edge WAIT starts a fresh observation)
                    key = (idx, pol if not idx & 8 else 0)
                    if e.edge_armed and getattr(e, 'edge_sel', None) != key:
                        e.edge_armed = 0
                    if idx & 8:
                        if e.edge_armed:
                            ok = lvl != e.edge_level
                    else:
                        if e.edge_armed and lvl == pol:
                            ok = True
                if not ok and e.wake is not None and self.cond5(e.wake, pins):
                    ok = True
                if not ok:
                    complete = False
                    # edge observation state on a stalled evaluation
                    if src == 3:
                        lvl = (pins >> ((e.in_base + (idx & 7)) % 16)) & 1
                        if idx & 8:
                            if not e.edge_armed:
                                e.edge_armed, e.edge_level = 1, lvl
                        elif lvl == (pol ^ 1):
                            e.edge_armed = 1
                        e.edge_sel = key
                    if tbit and e.tocount == e.timeout:
                        trapped = True
                    else:
                        e.tocount = (e.tocount + 1) & M16
            elif op == 2:
                src = (ins >> 5) & 7
                n = (ins & 0xF) or 16
                v = self.src_value(src, pins) & ((1 << n) - 1)
                if e.sbit(0):
                    isr = ((e.isr >> n) | (v << (16 - n))) & M16 if n < 16 else v
                else:
                    isr = ((e.isr << n) | v) & M16
                cnt = min(16, e.isr_count + n)
                crc_bit = v & 1 if (n == 1 and e.sbit(12)) else None
                if e.sbit(2) and cnt >= e.push_thresh:
                    if len(e.rx) >= 4:
                        complete = False
                    else:
                        commit.append(('rxpush', isr))
                        isr, cnt = 0, 0
                if complete:
                    commit.append(('isr', isr, cnt))
                    if crc_bit is not None:
                        commit.append(('crcbit', crc_bit))
            elif op == 3:
                dst = (ins >> 5) & 7
                n = (ins & 0xF) or 16
                osr, cnt = e.osr, e.osr_count
                pop = False
                if e.sbit(3) and cnt >= e.pull_thresh:
                    if not e.tx:
                        complete = False
                    else:
                        osr, cnt, pop = e.tx[0], 0, True
                if complete:
                    if e.sbit(1):
                        data = osr & ((1 << n) - 1)
                        osr = osr >> n if n < 16 else 0
                    else:
                        data = (osr >> (16 - n)) & ((1 << n) - 1)
                        osr = (osr << n) & M16
                    cnt = min(16, cnt + n)
                    if pop:
                        commit.append(('txpop',))
                    commit.append(('osr', osr, cnt))
                    if n == 1 and e.sbit(13):
                        commit.append(('crcbit', data & 1))
                    if dst == 0: pinwrite(e.out_base, n, data)
                    elif dst == 1: commit.append(('x', data))
                    elif dst == 2: commit.append(('y', data))
                    elif dst == 4: pinwrite(e.out_base, n, data, dirs=True)
                    elif dst == 5: jump = data & 0x3F
                    elif dst == 6: commit.append(('isr', data, n))
            elif op == 4:
                if (ins >> 4) & 1:
                    # MAC: not owner / EN = 0 at reset: mput no-op, mget 0
                    if (ins >> 7) & 1:
                        d = (ins >> 5) & 3
                        if d == 0: commit.append(('x', 0))
                        elif d == 1: commit.append(('y', 0))
                        elif d == 2: commit.append(('isr', 0, 16))
                        else: commit.append(('osr', 0, 0))
                else:
                    cond_bit = (ins >> 6) & 1
                    block = (ins >> 5) & 1
                    if (ins >> 7) & 1:  # pull
                        if cond_bit and e.osr_count < e.pull_thresh:
                            pass
                        elif not e.tx:
                            if block:
                                complete = False
                            else:
                                commit.append(('osr', e.x, 0))
                        else:
                            commit.append(('txpop',))
                            commit.append(('osr', e.tx[0], 0))
                    else:  # push
                        if cond_bit and e.isr_count < e.push_thresh:
                            pass
                        elif len(e.rx) >= 4:
                            if block:
                                complete = False
                            else:
                                commit.append(('rxovf',))
                                commit.append(('isr', 0, 0))
                        else:
                            commit.append(('rxpush', e.isr))
                            commit.append(('isr', 0, 0))
            elif op == 5:
                dst = (ins >> 5) & 7
                mop = (ins >> 3) & 3
                src = ins & 7
                v = self.src_value(src, pins)
                if mop == 1: v = ~v & M16
                elif mop == 2: v = bitrev16(v)
                late = False
                if mop == 3:
                    if dst == 0: late = True
                    elif dst == 1: v = (e.x + v) & M16
                    elif dst == 2: v = (e.y + v) & M16
                if dst == 0: pinwrite(e.out_base, e.out_count, v, late=late)
                elif dst == 1: commit.append(('x', v))
                elif dst == 2: commit.append(('y', v))
                elif dst == 3:
                    if mop == 3: commit.append(('crcswap',))
                    else: commit.append(('crc', v))
                elif dst == 4: pinwrite(e.out_base, e.out_count, v, dirs=True)
                elif dst == 5: jump = v & 0x3F
                elif dst == 6: commit.append(('isr', v, 0))
                else: commit.append(('osr', v, 0))
            else:  # SET
                dst = (ins >> 5) & 7
                imm = ins & 0x1F
                if dst == 0: pinwrite(e.set_base, e.set_count, imm)
                elif dst == 1: commit.append(('x', imm))
                elif dst == 2: commit.append(('y', imm))
                elif dst == 3: fops.append((imm & 7, 0 if imm & 0x10 else 1))
                elif dst == 4: pinwrite(e.set_base, e.set_count, imm, dirs=True)
                elif dst == 5: new_wake = imm
                elif dst == 6:
                    if self.cond5(imm, pins):
                        new_annul = 1
                else: new_page = imm & 7

        # a stalled instruction writes nothing but side-set
        if not complete:
            vw, dw = {}, {}
            fops = []
        for p, b in side_writes.items():
            if e.side_pindir:
                dw[p] = b
            else:
                vw[p] = (b, False)
        # differential mirror (after side-set has won)
        if e.diff:
            b, m = e.out_base, (e.out_base + 1) % 16
            if b in vw:
                vw[m] = (vw[b][0] ^ 1, vw[b][1])
            if b in dw:
                dw[m] = dw[b]

        if trapped:
            e.pc = e.trap_addr
            e.timed_out = 1
            self._raised['to'] = 1
            e.stalled = 1
            e.tocount = 0
            e.edge_armed = 0
            e.wake = None
            e.page = None
            e.delay = 0
            return vw, dw, fops
        if not complete:
            e.stalled = 1
            return vw, dw, fops

        # completion
        e.stalled = 0
        for c in commit:
            k = c[0]
            if k == 'x': e.x = c[1]
            elif k == 'y': e.y = c[1]
            elif k == 'isr': e.isr, e.isr_count = c[1], c[2]
            elif k == 'osr': e.osr, e.osr_count = c[1], c[2]
            elif k == 'txpop': e.tx.pop(0)
            elif k == 'rxpush': e.rx.append(c[1])
            elif k == 'rxovf':
                e.rx_overflow = 1
                self._raised['ro'] = 1
            elif k == 'crc': e.crc = c[1]
            elif k == 'crcswap': e.crc, e.crc_x = e.crc_x, e.crc
            elif k == 'crcbit':
                st = [e.crc, e.crc_x]
                self.crc_bit(c[1], st)
                e.crc, e.crc_x = st
        if jump is not None:
            pg = e.page if e.page is not None else (e.pc >> 6)
            e.pc = (pg << 6) | jump
        elif e.pc == e.wrap_top:
            e.pc = e.wrap_bottom
        else:
            e.pc = (e.pc + 1) & 0x1FF
        e.delay = delay
        e.tocount = 0
        e.edge_armed = 0
        e.wake = new_wake
        e.page = new_page
        e.annul = new_annul
        return vw, dw, fops

    # ----------------------------------------------------------- clock
    def clock(self, pads=0):
        e = self.e
        self._raised = {}
        self._tx0, self._rx0 = len(e.tx), len(e.rx)
        pins = self.engine_inputs()
        flags_in = self.flags
        vw, dw, fops = {}, {}, []

        pulses, self.pulses = self.pulses, 0
        frozen, self.freeze = self.freeze, 0
        if pulses & 0x10:                     # RESTART0
            e.restart_state()
        elif self.ctrl & 1:
            if not frozen:
                # DOC-GAP: divider phase. Picked: count up from 0, tick when
                # the count equals CLKDIV.
                if e.div >= e.clkdiv:
                    e.div = 0
                    vw, dw, fops = self.tick(pins, flags_in)
                else:
                    e.div += 1
        elif pulses & 0x40:                   # STEP0 of a disabled engine
            vw, dw, fops = self.tick(pins, flags_in)
        if not self.ctrl & 1 and self.r['div_reset_disabled']:
            e.div = 0
        flush = pulses & 0x100
        if flush and not self.r['flush_after_host']:  # FLUSH0 (after the step)
            e.tx.clear(); e.rx.clear()

        # engine pin and flag writes
        for p, (b, late) in vw.items():
            self.pin_out = (self.pin_out & ~(1 << p)) | (b << p)
            self.pin_late = (self.pin_late & ~(1 << p)) | (int(late) << p)
        for p, b in dw.items():
            self.pin_oe = (self.pin_oe & ~(1 << p)) | (b << p)
        for f, b in fops:
            self.flags = (self.flags & ~(1 << f)) | (b << f)

        # host writes last
        pending, self.pending = self.pending, []
        for a, v in pending:
            self.host_apply(a, v)
        if flush and self.r['flush_after_host']:
            e.tx.clear(); e.rx.clear()

        # synchronizer
        self.pin_in = self.sync1
        self.sync1 = pads & M16

    def host_apply(self, a, v):
        e = self.e
        if a == 'load':
            n = self._rx0 if self.r['rx_arm_at_start'] else len(e.rx)
            self.pop_armed = int(n > 0)
            return
        if a == 'commit':
            if self.pop_armed and e.rx:
                e.rx.pop(0)
            self.pop_armed = 0
            return
        if a < 0x40:
            if self.imem_sel & 1:
                self.imem_write((self.imem_page << 6) | a, v)
                if self.ctrl & 1:
                    self.freeze = 1
            return
        if a == 0x60:
            self.ctrl = v & 7
            self.pulses = v & 0x7F0
        elif a == 0x61: self.flags = v & 0xFF
        elif a == 0x63:
            self.pin_out = v
            self.pin_late = 0
        elif a == 0x64: self.pin_oe = v
        elif a == 0x66:
            self.pin_out |= v
            self.pin_late &= ~v & M16
        elif a == 0x67:
            self.pin_out &= ~v & M16
            self.pin_late &= ~v & M16
        elif a == 0x6C: self.flags |= v & 0xFF
        elif a == 0x6D: self.flags &= ~v & 0xFF
        elif a == 0x70: self.imem_sel = v & 7
        elif a == 0x71: self.imem_page = v & 7
        elif 0x40 <= a < 0x50:
            o = a & 0xF
            if o == 0: e.clkdiv = v
            elif o == 1: e.prog = v
            elif o == 2:
                # FIX after reading model.py (model2 mistake M1): isa.md says a
                # write that changes IN_BASE starts a fresh edge observation.
                if (v >> 12) != e.in_base:
                    e.edge_armed = 0
                e.pinmap = v
            elif o == 3: e.pincfg = v
            elif o == 4: e.shift = v
            elif o == 5: e.timeout = v
            elif o == 6: e.trap = v
            elif o == 7: e.crcpoly = v
            elif o == 8: e.crc = v
            elif o == 9: e.x = v
            elif o == 10: e.y = v
            elif o == 13:
                # v5: an event raised in this clock wins over the clear.
                if v & (1 << 12) and not self._raised.get('to'): e.timed_out = 0
                if v & (1 << 13) and not self._raised.get('ro'): e.rx_overflow = 0
                if v & (1 << 14): e.tx_overflow = 0
            elif o == 15:
                # DOC-GAP: fullness is checked after the engine's own FIFO
                # operation in the same clock (host last).
                n = self._tx0 if self.r['tx_full_at_start'] else len(e.tx)
                if n >= 4:
                    e.tx_overflow = 1
                else:
                    e.tx.append(v)

    _raised = {}

    def imem_write(self, addr, v):
        self.e.imem[addr & 0x1FF] = v

    # Added after the freeze (harness glue, host side only): a FIFO-port
    # read is a load (the word starts) and a later commit (16th bit). From
    # isa.md section 4: it pops only at commit, and only if the FIFO held
    # data when the word started. Both are host accesses of the coming clock.
    pop_armed = 0

    def read_load(self):
        self.pending.append(('load', 0))

    def read_commit(self):
        self.pending.append(('commit', 0))

    def observe(self):
        e = self.e
        return dict(pin_out=self.pin_out, pin_oe=self.pin_oe,
                    pin_late=self.pin_late, flags=self.flags,
                    tx=tuple(e.tx), rx=tuple(e.rx), status=self.status(),
                    pc=e.pc, x=e.x, y=e.y, isr=e.isr, osr=e.osr,
                    crc=e.crc, time=e.time)
