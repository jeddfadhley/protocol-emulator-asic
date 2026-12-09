"""Cycle-accurate reference model of the PEMU core.

This is the executable form of docs/isa.md. The RTL core (src/pe_core.v) is
checked against it clock by clock, so any behaviour change must be made in
both places.

A `Core` advances one clock per `clock()` call. The host bus is the parallel
register interface that sits behind the SPI slave. Per clock it carries at
most one of: a write (`we`), a read load (`re`: read data is captured) or a
read commit (`rc`: the word has been fully clocked out). A FIFO port read
pops the RX FIFO at commit, and only if the FIFO was non-empty at load, so
an aborted or speculative read never loses data.

v5: the memories are single-port synchronous SRAMs. A read of RAM_DATA
needs a pre-read (`pre`) at RAM_DATA at least two clocks before its load, as the
SPI slave issues it. The read helpers supply rising-edge bus strobes. A host write to an
instruction memory takes its port, so an enabled engine that fetches from it
freezes on the following edge, then reloads the two vector words and current instruction. A TX DMA transfer
reads the RAM in one clock and its word lands in the TX FIFO at the end of
the second following clock. Memory contents are undefined at power-up on the chip; the model
starts them at zero, as the testbenches do, unless PEMU_MEMINIT says
random:<seed> (see power_up_words).
"""

import itertools
import os
import random
from dataclasses import dataclass, field

M16 = 0xFFFF
FIFO_DEPTH = 4
RAM_WORDS = 128      # the packet RAM window RAM_ADDR and the DMA registers reach (v4)
PRAM_WORDS = 1024    # v5: the packet RAM SRAM
IMEM_WORDS = 64      # per engine: one page, all an engine fetches from yet
IMEM_PAGES = 8       # v5: pages of 64 words in each 512-word instruction SRAM

# Global register addresses
(A_CTRL, A_FLAGS, A_PIN_IN, A_PIN_OUT, A_PIN_OE, A_ID, A_PIN_SET, A_PIN_CLR,
 A_RAM_ADDR, A_RAM_DATA, A_DMA0, A_DMA1, A_FLAG_SET, A_FLAG_CLR, A_VERSION,
 A_PIN_LATE, A_IMEM_SEL, A_IMEM_PAGE, A_DMA0_ADDR, A_DMA0_COUNT, A_DMA1_ADDR, A_DMA1_COUNT,
 A_PC0, A_PC1, A_BANK) = range(0x60, 0x79)
A_CTRL2 = 0x79       # v5 stage 4: CTRL's layout for engines 2/3
A_MAC_CTRL, A_MAC_ACC0, A_MAC_ACC1 = 0x7A, 0x7B, 0x7C  # v5 stage 3
A_FEATURES = 0x7D
CHIP_ID = 0x5045
VERSION = 0x0005
ENGINES = 3          # v5 stage 4: the chip's engine count
# FEATURES (v5 1b): [0] CRC32, [1] MAC, [2] LINE, [5:3] engines, [7:6] RAM (0 = 1,024 words)
FEATURES = ENGINES << 3 | 1 << 1 | 1 | 4  # S2: CRC32; S3: MAC; S4: engines; S5: LINE
DMA_FOREVER = 0x7FF

# Engine register offsets
(R_CLKDIV, R_PROG, R_PINMAP, R_PINCFG, R_SHIFT, R_TIMEOUT, R_TRAP, R_CRCPOLY,
 R_CRC, R_X, R_Y, R_ISR, R_OSR, R_STATUS, R_TIME, R_FIFO) = range(16)

PINCFG_MASK = 0xF7FF
SHIFT_MASK = 0xFFFF   # v5 S2: [14] CRC32, [15] CRC_FCS (v4: 0x3FFF)


def engine_base(e):
    """The register block of engine e: engines 2/3 share 0x40/0x50 with
    engines 0/1 and are reached with BANK.ENG = 1 (see bank_of)."""
    return 0x40 + 16 * (e & 1)


def bank_of(e):
    """BANK value that makes engine e's block (and its DMA/PC registers) visible."""
    return e >> 1


def is_port(addr, bank=0, engines=ENGINES):
    """Streaming ports: an SPI burst does not advance the address past them."""
    addr &= 0x7F
    if addr == A_RAM_DATA:
        return True
    engine = (bank & 1) * 2 + ((addr >> 4) & 1)
    return (addr & 0x6F) == 0x40 + R_FIFO and not (bank & 2) and engine < engines


def dma_word(addr, count, rx):
    """Legacy DMAn register value: [6:0] ADDR, [14:7] COUNT (words), [15] DIR (1 = RX)."""
    return (addr & 127) | (count & 255) << 7 | int(bool(rx)) << 15


@dataclass
class DmaChannel:
    """v5 1b: one channel. A channel set up through its legacy register keeps
    v4's 128-word window (ADDR wraps at 128) and COUNT 255 means forever;
    DMAn_ADDR/DMAn_COUNT reach the whole RAM, COUNT 0x7FF forever."""
    addr: int = 0
    count: int = 0
    rx: int = 0
    legacy: int = 0

    def legacy_word(self):
        c = 255 if self.count == DMA_FOREVER else min(self.count, 254)
        return (self.addr & 127) | c << 7 | self.rx << 15

    def write_legacy(self, w):
        c = (w >> 7) & 255
        self.addr, self.count, self.rx, self.legacy = w & 127, DMA_FOREVER if c == 255 else c, w >> 15 & 1, 1

    def advance(self):
        if self.count != DMA_FOREVER:
            self.count -= 1
        self.addr = (self.addr & ~127) | ((self.addr + 1) & 127) if self.legacy else (self.addr + 1) & 1023


def rotl(v, s):
    s &= 15
    return ((v << s) | (v >> (16 - s))) & M16


def rotr(v, s):
    s &= 15
    return ((v >> s) | (v << (16 - s))) & M16


def bitrev16(v):
    return int(f"{v & M16:016b}"[::-1], 2)


def mask_n(n):
    return (1 << n) - 1


def nfield(v):
    """Decode a 4-bit count field where 0 means 16."""
    v &= 15
    return 16 if v == 0 else v


# Condition codes shared by SKIP and WAKE (v4): [4] negate, [3:0] select.
COND_X_LT_Y, COND_X_EQ_Y, COND_XNEG, COND_XODD, COND_TXDATA, COND_RXFULL, \
    COND_PIN, COND_OSRE = range(8)
COND_FLAG0 = 8  # 8-15: event flag 0-7 is set
COND_NOT = 16


def crc_step(crc, poly, bit):
    fb = ((crc >> 15) & 1) ^ (bit & 1)
    crc = (crc << 1) & M16
    return crc ^ poly if fb else crc


# ----- v5 stage 3: the shared multiply-accumulate unit (src/pe_mac.v) -----

# mput command indexes and mget result indexes (docs/isa.md section 8)
(MAC_PA, MAC_PB, MAC_PW, MAC_CFG, MAC_BIAS, MAC_RUN, MAC_WR, MAC_INC, MAC_RD,
 MAC_MULA, MAC_MUL, MAC_MACC, MAC_LOG, MAC_GIVE) = range(14)
MACQ_RES, MACQ_ACC0, MACQ_ACC1, MACQ_ACC2, MACQ_RDQ, MACQ_LGQ = range(6)
_IDLE, _REQ, _GAP, _TAIL = range(4)
_T_BLO, _T_BHI, _T_A, _T_B, _T_INC, _T_RD = range(6)
M40 = (1 << 40) - 1


def lg8(x):
    """8 * msb(x) + the 3 bits below the MSB (0 for x = 0): the MAC's LOG."""
    if x <= 0:
        return 0
    e = x.bit_length() - 1
    return 8 * e + (((x << 3) >> e) & 7)


def _sx(v, bits):
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >> (bits - 1) else v


def mac_res(acc, s, clamp):
    """RES: acc >>> S (acc 40-bit two's complement), low 16 bits, or 0..255."""
    t = _sx(acc, 40) >> s
    if not clamp:
        return t & M16
    return 0 if t < 0 else min(t, 255)


class Mac:
    """One step matches one pe_mac clock. It receives this clock's RAM grant,
    the registered response to a read granted two clocks ago and the owner's
    command. Given command controls and grants, operand values do not change
    the issue or completion schedule."""

    def __init__(self):
        self.owner = self.en = 0
        self.pa = self.pb = self.pw = self.ta = self.cfg = 0
        self.acc = self.opa = self.opb = self.prod = 0
        self.tmp = self.rdq = self.lgq = self.resq = 0
        self.cmd = 0
        self.ph = _IDLE
        self.tl = self.cnt = self.slot = self.ab = self.bb = 0
        self.rv = self.rtag = self.rbyte = self.mv = self.macc = self.pv = self.pacc = 0
        self.issued = self.issue_tag = self.issue_byte = 0
        self.raw = self.rdata = 0      # SRAM output, then its response register

    @property
    def busy(self):
        return int(self.ph != _IDLE)

    def ctrl_word(self):
        return self.busy << 15 | self.en << 2 | self.owner

    def q(self, idx):
        a = self.acc
        return [self.resq, a & M16, (a >> 16) & M16, _sx(a >> 32, 8) & M16, self.rdq, self.lgq
                ][idx] if idx < 6 else 0

    def request(self):
        """(req, we, addr, wdata) for this clock: from the sequencer only."""
        if self.ph != _REQ:
            return False, False, 0, 0
        c = self.cmd
        we = c == MAC_WR or (c == MAC_INC and self.cnt == 0)
        addr = (self.pa if c == MAC_BIAS else (self.pb if self.slot else self.pa) if c == MAC_RUN
                else self.pw if c == MAC_WR else self.ta)
        return True, we, addr, self.tmp

    def _operand(self, w, b8, hi, u):
        if b8:
            b = (w >> 8) & 255 if hi else w & 255
            return b if u else _sx(b, 8)
        return w if u else _sx(w, 16)

    def step(self, gnt, ram, cmd=None, ctrl=None):
        """One clock. gnt: the RAM port is ours (we asked); ram: the RAM
        list (a write goes in place; the caller copies it first); cmd: (idx,
        data) accepted this clock, or None; ctrl: a MAC_CTRL write."""
        cfg = self.cfg
        S, A8, B8, UA, UB = cfg & 31, cfg >> 5 & 1, cfg >> 6 & 1, cfg >> 8 & 1, cfg >> 9 & 1
        if ctrl is not None:
            cmd = None
        req, we, addr, wd = self.request()
        g = req and gnt
        rdata = self.rdata     # the read granted two clocks ago
        # next acc and CFG
        acc = self.acc
        if self.pv:
            acc = ((acc if self.pacc else 0) + self.prod) & M40
        if self.rv and self.rtag == _T_BHI:
            acc = _sx(rdata << 16 | self.tmp, 32) & M40
        if cmd and cmd[0] == MAC_BIAS and cmd[1] & 1:
            acc = 0
        ncfg = cmd[1] & 1023 if cmd and cmd[0] == MAC_CFG else cfg
        n = dict(acc=acc, cfg=ncfg, resq=mac_res(acc, ncfg & 31, ncfg >> 7 & 1))
        # pipeline
        n.update(issued=0, rv=self.issued, rtag=self.issue_tag, rbyte=self.issue_byte,
                 rdata=self.raw, mv=0, pv=self.mv, pacc=self.macc)
        if self.mv:
            n["prod"] = self.opa * self.opb
        if self.rv:
            t = self.rtag
            if t == _T_BLO:
                n["tmp"] = rdata
            elif t == _T_A:
                n["opa"] = self._operand(rdata, A8, self.rbyte, UA)
            elif t == _T_B:
                n.update(opb=self._operand(rdata, B8, self.rbyte, UB), mv=1, macc=1)
            elif t == _T_INC:
                n["tmp"] = rdata if rdata == M16 else rdata + 1
            elif t == _T_RD:
                n["rdq"] = rdata
        # sequencer
        if self.ph == _REQ and g:
            c = self.cmd
            if c == MAC_BIAS:
                n.update(issued=1, issue_tag=_T_BLO if self.cnt & 2 else _T_BHI, pa=(self.pa + 1) & 1023,
                         cnt=self.cnt - 1)
                if self.cnt == 1:
                    n.update(ph=_TAIL, tl=2)
            elif c == MAC_RUN:
                last = self.cnt == 1
                n.update(issued=1, issue_tag=_T_B if self.slot else _T_A, issue_byte=self.bb if self.slot else self.ab,
                         slot=1 - self.slot)
                if not self.slot:
                    if not A8 or self.ab or last:
                        n["pa"] = (self.pa + 1) & 1023
                    n["ab"] = int(bool(A8) and not self.ab and not last)
                else:
                    if not B8 or self.bb or last:
                        n["pb"] = (self.pb + 1) & 1023
                    n["bb"] = int(bool(B8) and not self.bb and not last)
                    n["cnt"] = self.cnt - 1
                    if last:
                        n.update(ph=_TAIL, tl=4)
            elif c == MAC_WR:
                n.update(pw=(self.pw + 1) & 1023, ph=_TAIL, tl=1)
            elif c == MAC_INC:
                if self.cnt:
                    n.update(issued=1, issue_tag=_T_INC, cnt=0, ph=_GAP)
                else:
                    n["ph"] = _IDLE
            else:
                n.update(issued=1, issue_tag=_T_RD, ph=_TAIL, tl=2)
            if we:
                ram[addr] = wd
            else:
                n["raw"] = ram[addr]
        elif self.ph == _GAP and self.rv:
            n["ph"] = _REQ
        elif self.ph == _TAIL:
            if self.cmd == MAC_LOG:
                n["lgq"] = lg8(self.tmp)
            n["tl"] = self.tl - 1
            if self.tl == 1:
                n["ph"] = _IDLE
        # a new command
        if cmd:
            i, d = cmd
            n["cmd"] = i
            if i == MAC_PA:
                n["pa"] = d & 1023
            elif i == MAC_PB:
                n["pb"] = d & 1023
            elif i == MAC_PW:
                n["pw"] = d & 1023
            elif i == MAC_BIAS:
                n.update(ph=_TAIL if d & 1 else _REQ, tl=2, cnt=2)
            elif i == MAC_RUN:
                n.update(ph=_REQ if d & 1023 else _TAIL, tl=4, cnt=d & 1023, slot=0, ab=0, bb=0)
            elif i == MAC_WR:
                n.update(tmp=d, ph=_REQ)
            elif i == MAC_INC:
                n.update(ta=d & 1023, cnt=1, ph=_REQ)
            elif i == MAC_RD:
                n.update(ta=d & 1023, ph=_REQ)
            elif i == MAC_MULA:
                n["opa"] = d if UA else _sx(d, 16)
            elif i in (MAC_MUL, MAC_MACC):
                n.update(opb=d if UB else _sx(d, 16), mv=1, macc=int(i == MAC_MACC), ph=_TAIL, tl=2)
            elif i == MAC_LOG:
                n.update(tmp=d, ph=_TAIL, tl=1)
            elif i == MAC_GIVE:       # hand the unit to engine d[1:0]
                n["owner"] = d & 3
        if ctrl is not None:
            n.update(owner=ctrl & 3, en=ctrl >> 2 & 1, ph=_IDLE, issued=0, rv=0, mv=0, pv=0)
        for k, v in n.items():
            setattr(self, k, v)
        return g


def crc_step32(v, h, poly, polyx, w32, bit):
    """v5 S2: one bit into the CRC {V, H}. With w32 = 0 it is crc_step on V
    and H holds; the feedback tap is V[15] ^ bit in both modes."""
    fb = ((v >> 15) & 1) ^ (bit & 1)
    nv = ((v << 1) & M16) | ((h >> 15) & 1 if w32 else 0)
    if fb:
        nv ^= poly
    if not w32:
        return nv, h
    nh = (h << 1) & M16
    return nv, nh ^ polyx if fb else nh


@dataclass
class Effects:
    """What one engine does to shared state during one clock."""
    out_mask: int = 0
    out_val: int = 0
    oe_mask: int = 0
    oe_val: int = 0
    late_val: int = 0     # of the pins in out_mask: written late (half a clock)
    flag_set: int = 0
    flag_clr: int = 0
    tx_pop: bool = False
    rx_push: int | None = None
    mac_cmd: tuple | None = None   # v5 stage 3: (index, data) of an accepted mput
    ev_timed_out: bool = False  # v5 S2: the engine raised a sticky bit this clock
    ev_rx_ovf: bool = False

    def mirror(self, base):
        """Differential pair: pin base+1 follows pin base, value inverted."""
        b, m = 1 << (base & 15), 1 << ((base + 1) & 15)
        if self.out_mask & b:
            self.out_mask |= m
            self.out_val = (self.out_val & ~m) | (0 if self.out_val & b else m)
            self.late_val = (self.late_val & ~m) | (m if self.late_val & b else 0)
        if self.oe_mask & b:
            self.oe_mask |= m
            self.oe_val = (self.oe_val & ~m) | (m if self.oe_val & b else 0)

    def write_pins(self, dirs, base, n, value, late=False):
        m = rotl(mask_n(n), base)
        v = rotl(value & mask_n(n), base)
        if dirs:
            self.oe_mask |= m
            self.oe_val = (self.oe_val & ~m) | v
        else:
            self.out_mask |= m
            self.out_val = (self.out_val & ~m) | v
            self.late_val = (self.late_val & ~m) | (m if late else 0)


@dataclass
class Engine:
    # configuration
    clkdiv: int = 0
    prog: int = 0xFC00
    pinmap: int = 0
    pincfg: int = 0
    shift: int = 0
    timeout: int = 0xFFFF
    trap: int = 0         # v5 1b: [8:0] address, [11:9] WRAP_TOP, [14:12] WRAP_BOTTOM high bits
    crcpoly: int = 0
    crcpoly_x: int = 0    # v5 S2: the polynomial's low half (extension register 7)
    # architectural state
    crc: int = 0
    crc_x: int = 0        # v5 S2: the CRC's hidden low half H (extension register 8)
    x: int = 0
    y: int = 0
    pc: int = 0
    delay: int = 0
    isr: int = 0
    isr_cnt: int = 0
    osr: int = 0
    osr_cnt: int = 16
    armed: int = 0
    edge_sel: int = 0
    edge_lvl: int = 0
    to_cnt: int = 0
    time: int = 0
    divcnt: int = 0
    stalled: int = 0
    timed_out: int = 0
    rx_ovf: int = 0
    tx_ovf: int = 0
    pop_armed: int = 0
    wake: int = 0         # armed WAKE condition: 0 = none, else 32 | code
    annul: int = 0        # a SKIP's condition held: cancel the next instruction
    page: int = 0         # v5 1b: armed `page`: 0 = none, else 8 | page
    iv: int = 0           # v5 pipe: the instruction register holds the word at PC
    iq: int = 0           # word in the executor input register
    trap_iq: int = 0
    trap_fill: int = 1    # SRAM output is the configured trap instruction
    bottom_iq: int = 0
    bottom_fill: int = 0
    page_prefix: bool = False
    imem_q: int = None    # SRAM read result; reset reads address zero
    now: int = 0
    txf: list = field(default_factory=list)
    rxf: list = field(default_factory=list)

    # decoded configuration fields
    @property
    def origin(self): return (self.prog & 15) << 2   # in units of 4 words
    @property
    def wrap_bottom(self): return ((self.trap >> 12) & 7) << 6 | (self.prog >> 4) & 63
    @property
    def wrap_top(self): return ((self.trap >> 9) & 7) << 6 | (self.prog >> 10) & 63
    @property
    def trap_addr(self): return self.trap & 511

    def fetch_index(self, pc=None):
        """ORIGIN offsets within the page (v5 1b), as v4 within its 64 words."""
        pc = self.pc if pc is None else pc
        return (pc & ~63) | ((self.origin + pc) & 63)
    @property
    def out_base(self): return self.pinmap & 15
    @property
    def set_base(self): return (self.pinmap >> 4) & 15
    @property
    def side_base(self): return (self.pinmap >> 8) & 15
    @property
    def in_base(self): return (self.pinmap >> 12) & 15
    @property
    def out_count(self): return nfield(self.pincfg)
    @property
    def set_count(self): return min((self.pincfg >> 4) & 7, 5)
    @property
    def side_count(self): return (self.pincfg >> 7) & 3
    @property
    def side_pindir(self): return (self.pincfg >> 9) & 1
    @property
    def diff(self): return (self.pincfg >> 10) & 1
    @property
    def jmp_pin(self): return (self.pincfg >> 12) & 15
    @property
    def in_right(self): return self.shift & 1
    @property
    def out_right(self): return (self.shift >> 1) & 1
    @property
    def autopush(self): return (self.shift >> 2) & 1
    @property
    def autopull(self): return (self.shift >> 3) & 1
    @property
    def push_thresh(self): return nfield(self.shift >> 4)
    @property
    def pull_thresh(self): return nfield(self.shift >> 8)
    @property
    def crc_in(self): return (self.shift >> 12) & 1
    @property
    def crc_out(self): return (self.shift >> 13) & 1
    @property
    def crc32(self): return (self.shift >> 14) & 1
    @property
    def crc_fcs(self): return (self.shift >> 15) & 1

    @property
    def crc_view(self):
        """Source CRC as firmware reads it: with CRC_FCS, bitrev16(~V)."""
        return bitrev16(~self.crc & M16) if self.crc_fcs else self.crc

    def crc_feed(self, bit):
        self.crc, self.crc_x = crc_step32(self.crc, self.crc_x, self.crcpoly, self.crcpoly_x,
                                          self.crc32, bit)

    def status(self):
        # PC bits 4:0 at [4:0] and bit 5 at [15], so the v2 layout still holds
        return ((self.pc & 31) | len(self.txf) << 5 | len(self.rxf) << 8 | self.stalled << 11
                | (self.pc >> 5 & 1) << 15
                | self.timed_out << 12 | self.rx_ovf << 13 | self.tx_ovf << 14)

    def restart(self):
        self.pc = self.delay = self.isr = self.isr_cnt = self.osr = 0
        self.osr_cnt = 16
        self.armed = self.edge_lvl = self.to_cnt = self.time = self.divcnt = self.stalled = 0
        self.wake = self.annul = self.page = 0
        self.page_prefix = False
        self.iv = 0  # v5 pipe: the instruction register refills

    def source(self, src, pin_in):
        return [rotr(pin_in, self.in_base), self.x, self.y, 0,
                self.crc_view, self.now, self.isr, self.osr][src]

    def cond(self, code, pin_in, flags):
        """Evaluate a SKIP/WAKE condition code (docs/isa.md, conditions)."""
        sel = code & 15
        if sel == COND_X_LT_Y:
            r = self.x < self.y
        elif sel == COND_X_EQ_Y:
            r = self.x == self.y
        elif sel == COND_XNEG:
            r = self.x >> 15 & 1
        elif sel == COND_XODD:
            r = self.x & 1
        elif sel == COND_TXDATA:
            r = len(self.txf) > 0
        elif sel == COND_RXFULL:
            r = len(self.rxf) >= FIFO_DEPTH
        elif sel == COND_PIN:
            r = pin_in >> self.jmp_pin & 1
        elif sel == COND_OSRE:
            r = self.osr_cnt >= self.pull_thresh
        else:
            r = flags >> (sel - COND_FLAG0) & 1
        return bool(r) != bool(code & COND_NOT)

    def next_pc(self, pc):
        return self.wrap_bottom if pc == self.wrap_top else (pc + 1) & 511

    def execute(self, pin_in, flags, fx, mac=None, en=True):
        """Run one tick. Mutates self; side effects on shared state go in fx.
        Report the instruction source for the next tick on retirement."""
        self.now = self.time  # TIME as read by this tick's instruction
        self.time = (self.time + 1) & M16
        if self.delay:
            self.delay -= 1
            self.stalled = 0
            return

        ins = self.iq
        jpage = (self.page & 7 if self.page else self.pc >> 6) << 6  # jumps stay in the page
        op = ins >> 13
        sc = self.side_count
        sd = (ins >> 8) & 31
        dly = sd & mask_n(5 - sc)
        pin = lambda i: (pin_in >> (i & 15)) & 1
        rel = lambda i: pin(self.in_base + i)

        done = True
        trapped = False
        jump = None
        skip = False
        wake = 0   # the WAKE condition armed by this instruction
        page = 0   # v5 1b: the page armed by this instruction
        pins = Effects()  # instruction's own pin writes, merged under side-set
        cancelled, self.annul = self.annul, 0
        wait_sel = (ins & 15) | (16 if ins & 0x80 and not ins & 8 else 0)
        edge_armed = self.armed and self.edge_sel == wait_sel
        self.armed = 0

        if cancelled:
            pass  # skipped: no operation, but side-set and delay as usual

        elif op in (0, 6):  # JMP; op 6 reaches the upper 32 words
            cond, addr = (ins >> 5) & 7, (ins & 31) | (32 if op == 6 else 0)
            take = [True, self.x == 0, self.x != 0, self.y == 0, self.y != 0,
                    self.x != self.y, pin(self.jmp_pin) == 1,
                    self.osr_cnt < self.pull_thresh][cond]
            if cond == 2:
                self.x = (self.x - 1) & M16
            if cond == 4:
                self.y = (self.y - 1) & M16
            if take:
                jump = jpage | addr

        elif op == 1:  # WAIT
            pol, src, tmo, idx = (ins >> 7) & 1, (ins >> 5) & 3, (ins >> 4) & 1, ins & 15
            if src == 0:
                done = pin(idx) == pol
            elif src == 1:
                done = rel(idx) == pol
            elif src == 2:
                done = ((flags >> (idx & 7)) & 1) == pol
                if done and pol:
                    fx.flag_clr |= 1 << (idx & 7)
            elif idx & 8:  # any edge: a change from the level first seen
                p = rel(idx & 7)
                done = edge_armed and p != self.edge_lvl
                self.armed = 1
                if not edge_armed:
                    self.edge_lvl = p
            else:
                p = rel(idx & 7)
                done = edge_armed and p == pol
                self.armed = int(p != pol)
            # An armed WAKE condition also finishes the wait
            if not done and self.wake and self.cond(self.wake, pin_in, flags):
                done = True
            trapped = not done and tmo and self.to_cnt == self.timeout

        elif op == 2:  # IN
            src, n = (ins >> 5) & 7, nfield(ins)
            data = self.source(src, pin_in) & mask_n(n)
            if self.in_right:
                nisr = ((self.isr >> n) | (data << (16 - n))) & M16
            else:
                nisr = ((self.isr << n) | data) & M16
            ncnt = min(self.isr_cnt + n, 16)
            if self.autopush and ncnt >= self.push_thresh:
                if len(self.rxf) >= FIFO_DEPTH:
                    done = False
                else:
                    fx.rx_push = nisr
                    self.isr, self.isr_cnt = 0, 0
            else:
                self.isr, self.isr_cnt = nisr, ncnt
            if done and self.crc_in and n == 1:
                self.crc_feed(data)

        elif op == 3:  # OUT
            dst, n = (ins >> 5) & 7, nfield(ins)
            if self.autopull and self.osr_cnt >= self.pull_thresh:
                if not self.txf:
                    done = False
                else:
                    src, base = self.txf[0], 0
                    fx.tx_pop = True
            else:
                src, base = self.osr, self.osr_cnt
            if done:
                if self.out_right:
                    data = src & mask_n(n)
                    self.osr = src >> n
                else:
                    data = src >> (16 - n)
                    self.osr = (src << n) & M16
                self.osr_cnt = min(base + n, 16)
                if dst == 0:
                    pins.write_pins(0, self.out_base, n, data)
                elif dst == 1:
                    self.x = data
                elif dst == 2:
                    self.y = data
                elif dst == 4:
                    pins.write_pins(1, self.out_base, n, data)
                elif dst == 5:
                    jump = jpage | data & 63
                elif dst == 6:
                    self.isr, self.isr_cnt = data, n
                if self.crc_out and n == 1:
                    self.crc_feed(data)

        elif op == 4 and ins & 16:  # v5 stage 3: MPUT / MGET (the MAC; mac=None: not the owner)
            if mac is not None and mac.busy:
                done = False
            elif not ins & 128:
                fx.mac_cmd = (ins & 15, [self.x, self.y, self.now, self.isr][(ins >> 5) & 3])
            else:
                v = mac.q(ins & 15) if mac is not None else 0
                dst = (ins >> 5) & 3
                if dst == 0:
                    self.x = v
                elif dst == 1:
                    self.y = v
                elif dst == 2:
                    self.isr, self.isr_cnt = v, 16
                else:
                    self.osr, self.osr_cnt = v, 0

        elif op == 4:  # PUSH / PULL
            is_pull, cond, block = (ins >> 7) & 1, (ins >> 6) & 1, (ins >> 5) & 1
            if not is_pull:
                if cond and self.isr_cnt < self.push_thresh:
                    pass
                elif len(self.rxf) >= FIFO_DEPTH:
                    if block:
                        done = False
                    else:
                        self.isr, self.isr_cnt = 0, 0
                        self.rx_ovf = 1
                        fx.ev_rx_ovf = True
                else:
                    fx.rx_push = self.isr
                    self.isr, self.isr_cnt = 0, 0
            else:
                if cond and self.osr_cnt < self.pull_thresh:
                    pass
                elif not self.txf:
                    if block:
                        done = False
                    else:
                        self.osr, self.osr_cnt = self.x, 0
                else:
                    self.osr, self.osr_cnt = self.txf[0], 0
                    fx.tx_pop = True

        elif op == 5:  # MOV
            dst, mop, src = (ins >> 5) & 7, (ins >> 3) & 3, ins & 7
            v = self.source(src, pin_in)
            if mop == 1:
                v = ~v & M16
            elif mop == 2:
                v = bitrev16(v)
            if dst == 0:
                pins.write_pins(0, self.out_base, self.out_count, v, late=mop == 3)
            elif dst == 1:
                self.x = (self.x + v) & M16 if mop == 3 else v  # op 3: add
            elif dst == 2:
                self.y = (self.y + v) & M16 if mop == 3 else v
            elif dst == 3:
                if mop == 3:  # v5 S2: `mov crc, crc swap` exchanges V and H
                    self.crc, self.crc_x = self.crc_x, self.crc
                else:
                    self.crc = v
            elif dst == 4:
                pins.write_pins(1, self.out_base, self.out_count, v)
            elif dst == 5:
                jump = jpage | v & 63
            elif dst == 6:
                self.isr, self.isr_cnt = v, 0
            elif dst == 7:
                self.osr, self.osr_cnt = v, 0

        elif op == 7:  # SET
            dst, imm = (ins >> 5) & 7, ins & 31
            if dst == 0:
                pins.write_pins(0, self.set_base, self.set_count, imm)
            elif dst == 1:
                self.x = imm
            elif dst == 2:
                self.y = imm
            elif dst == 3:
                if imm & 16:
                    fx.flag_clr |= 1 << (imm & 7)
                else:
                    fx.flag_set |= 1 << (imm & 7)
            elif dst == 4:
                pins.write_pins(1, self.set_base, self.set_count, imm)
            elif dst == 5:  # WAKE: the next WAIT also finishes on this condition
                wake = 32 | imm
            elif dst == 6:  # SKIP: cancel the next instruction if the condition holds
                skip = self.cond(imm, pin_in, flags)
            elif dst == 7:  # PAGE (v5 1b; a NOP in v4): the next jump goes to page imm[2:0]
                page = 8 | imm & 7

        # Instruction pin writes, then side-set on top (side-set wins).
        fx.out_mask, fx.out_val, fx.late_val = pins.out_mask, pins.out_val, pins.late_val
        fx.oe_mask, fx.oe_val = pins.oe_mask, pins.oe_val
        if sc:
            fx.write_pins(self.side_pindir, self.side_base, sc, sd >> (5 - sc))
        if self.diff:
            fx.mirror(self.out_base)

        # Fast targets are a property of the encoding, PC and configuration.
        # Even an annulled PAGE counts as a prefix for refill scheduling.
        successor = "sram"
        refetch = op in (3, 5) and (ins >> 5) & 7 == 5
        if op in (0, 6):
            target = (self.pc & ~63) | ((op & 2) << 4) | (ins & 31)
            if self.page_prefix or target not in (self.pc, self.next_pc(self.pc),
                                                  self.trap_addr, self.wrap_bottom):
                refetch = True
            elif jump is not None:
                if target == self.trap_addr:
                    successor = "trap"
                elif target == self.wrap_bottom:
                    successor = "bottom"
                elif target == self.pc:
                    successor = "self"
        if refetch and en and self.clkdiv == 0:
            dly = max(1, dly)
        if done:
            if jump is not None:
                self.pc = jump
            else:
                self.pc = self.next_pc(self.pc)
            self.delay = dly
            self.to_cnt = 0
            self.armed = 0
            self.stalled = 0
            self.wake = wake
            self.page = page
            self.annul = int(skip)
        elif trapped:
            self.pc = self.trap_addr
            self.page = 0
            self.delay = 0
            self.to_cnt = 0
            self.armed = 0
            self.timed_out = 1
            fx.ev_timed_out = True
            self.stalled = 1
            self.wake = 0
        else:
            self.to_cnt = (self.to_cnt + 1) & M16
            if self.armed:
                self.edge_sel = wait_sel
            self.stalled = 1
        if done or trapped:
            self.page_prefix = op == 7 and (ins >> 5) & 7 == 7
            return "trap" if trapped else "refill" if refetch else successor
        return None


@dataclass
class Line:
    """v5 stage 5: one engine's receive line decoder and clock recovery
    (src/pe_line.v). With LINECFG.EN its outputs replace the engine's view
    of pins 12-14: RX_BIT, RX_CLK (toggles per delivered bit or event),
    RX_EVT. Registers: extension offsets 0-3 (docs/isa.md)."""
    cfg: int = 0          # LINECFG
    bitinc: int = 0       # BITINC
    sample_at: int = 0    # LINEPH.SAMPLE
    stat: int = 0         # LINESTAT [2:0]
    phase: int = 0
    prev_in: int = 0
    prev_lvl: int = 0
    man_lvl: int = 0
    man_pending: int = 0
    man_valid: int = 0
    man_due: int = 0
    man_start: int = 1
    man_hunt: int = 1
    seen: int = 0
    unlocked: int = 1
    quiet: int = 15
    run_val: int = 0
    run_len: int = 0
    stuff_pend: int = 0
    hold: int = 1         # destuffing waits for the first 0 after an event
    rx_bit: int = 0
    rx_clk: int = 0
    rx_evt: int = 0

    @property
    def en(self): return self.cfg >> 4 & 1

    @property
    def locked(self):
        # an edge within the last 8 samples; Manchester/biphase also need no
        # violation at the last sample (NRZ/NRZI have none)
        return int(not ((self.cfg >> 6 & 1) and self.unlocked) and self.quiet < 8)

    def view(self, pin_in):
        """The engine's pin view."""
        if not self.en:
            return pin_in
        return (pin_in & ~0x7000) | self.rx_bit << 12 | self.rx_clk << 13 | self.rx_evt << 14

    def read(self, off):
        return [self.cfg, self.bitinc, self.sample_at, self.locked << 3 | self.stat][off & 3]

    def step(self, pin_in, w_off=None, wdata=0):
        """One clock: `pin_in` is what the engines see this clock; a host
        write to offset w_off (0-3) lands last."""
        cfg = self.cfg
        rx_pin, code, inv = cfg & 15, cfg >> 5 & 3, cfg >> 7 & 1
        stuff_n, ones, se0_on, sync_fall = cfg >> 8 & 7, cfg >> 11 & 1, cfg >> 12 & 1, cfg >> 13 & 1
        lvl = (pin_in >> rx_pin & 1) ^ inv
        edge = lvl != self.prev_in
        fall = self.prev_in and not lvl
        in_win = (self.phase >> 15 ^ self.phase >> 14) & 1
        bil = code >= 2
        if code == 2:
            accept, resync = edge and (in_win or self.man_hunt), 0x8000
        elif code == 3:
            accept, resync = edge and (not in_win or self.unlocked), 0
        else:
            accept, resync = edge and (not sync_fall or fall), 0
        base = resync if accept else self.phase
        nxt = base + self.bitinc
        thr = self.sample_at << 8
        sample_phase = thr if base < thr else thr + 0x10000
        sample = nxt >= sample_phase
        mid_target = 0x80 <= self.sample_at < 0xC0
        window_end = 0xC000 if base < 0xC000 else 0x1C000
        end_window = nxt >= window_end
        pending = code == 2 and self.man_pending
        seen_now = self.seen or (accept and bil)
        valid = seen_now
        if code == 2:
            # A result belongs to its edge (or empty window). SAMPLE is
            # live but cannot change the identity of the oldest result.
            hit = sample
            miss = end_window and not self.seen
            miss_due = mid_target or (hit and sample_phase >= window_end)
            first_miss = (self.man_start and thr < 0x8000 and hit and
                          (not end_window or sample_phase < window_end))
            edge_due = hit or thr == 0x8000 or (mid_target and thr <= self.phase < 0xC000)
            if accept:
                sample = pending or edge_due
            else:
                sample = (pending and (self.man_due or hit or miss)) or first_miss or (miss and miss_due)
            sample = bool(self.bitinc and sample)
            valid = self.man_valid if pending else accept
        viol = bil and not valid
        se0 = se0_on and not (pin_in >> rx_pin & 1) and not (pin_in >> ((rx_pin + 1) & 15) & 1)
        raw = int(lvl == self.prev_lvl) if code in (1, 3) else lvl
        if pending:
            raw = self.man_lvl
        drop = stuff_n != 0 and self.stuff_pend and not self.hold
        serr = drop and raw == self.run_val
        # The first zero after an event starts a fresh stuff run in every code.
        same_run = raw == self.run_val and self.run_len != 7 and not self.hold
        len_n = self.run_len + 1 if same_run else 1
        pend_n = stuff_n != 0 and len_n == stuff_n and (not ones or raw) and not (self.hold and raw)
        en = self.en
        ev_se0 = en and sample and se0
        ev_viol = en and sample and not se0 and viol
        ev_serr = en and sample and not se0 and not viol and serr
        deliver = en and sample and not se0 and not viol and not drop

        recode = en and w_off == 0 and wdata & 0x10 and ((wdata >> 5) & 3) != code
        seed_lvl = ((pin_in >> (wdata & 15)) ^ (wdata >> 7)) & 1 if recode else lvl
        self.prev_in = seed_lvl
        if not en or recode:
            self.phase, self.prev_lvl, self.seen, self.unlocked, self.quiet = 0, seed_lvl, 0, 1, 15
            self.man_pending = self.man_valid = self.man_due = 0
            self.man_start = self.man_hunt = 1
            self.run_val = self.run_len = self.stuff_pend = 0
            self.hold = 1
        else:
            self.phase = nxt & M16
            if code != 2:
                self.man_pending = self.man_due = 0
                self.man_start = self.man_hunt = 1
            else:
                if accept or end_window or sample:
                    self.man_start = 0
                if accept:
                    self.man_hunt = 0
                elif sample and viol:
                    self.man_hunt = 1
                if self.bitinc:
                    if accept:
                        self.man_lvl = lvl
                        self.man_valid = 1
                        self.man_pending = int(pending or not edge_due)
                        self.man_due = int(pending and edge_due)
                    elif miss:
                        self.man_valid = 0
                        self.man_pending = int(pending or first_miss or not miss_due)
                        self.man_due = int((pending or first_miss) and miss_due)
                    elif sample:
                        self.man_pending = self.man_due = 0
            if ev_se0 or ev_viol or ev_serr:
                self.hold = 1
            elif deliver and not raw:
                self.hold = 0
            if accept:
                self.quiet = 0
            elif sample and self.quiet != 15:
                self.quiet += 1
            if code == 2:
                self.seen = int(bool((seen_now and not end_window) and (not accept or self.bitinc)))
            else:
                self.seen = int(bool(not sample and seen_now))
            if sample:
                if bil:
                    self.unlocked = int(bool(viol))
                if se0:
                    self.prev_lvl = int(not (code == 1 and inv))
                    self.run_val, self.run_len, self.stuff_pend = 0, 0, 0
                else:
                    self.prev_lvl = lvl
                    if not viol:
                        self.run_val = raw
                        self.run_len = 1 if drop else len_n
                        self.stuff_pend = 0 if drop else int(bool(pend_n))
        if deliver:
            self.rx_bit, self.rx_clk, self.rx_evt = raw, self.rx_clk ^ 1, 0
        elif ev_se0 or ev_viol or ev_serr:
            self.rx_clk, self.rx_evt = self.rx_clk ^ 1, 1
        clr = wdata & 7 if w_off == 3 else 0
        self.stat = (self.stat & ~clr) | int(bool(ev_se0)) << 2 | int(bool(ev_viol)) << 1 | int(bool(ev_serr))
        if w_off == 0:
            self.cfg = wdata & 0x3FFF
        elif w_off == 1:
            self.bitinc = wdata
        elif w_off == 2:
            self.sample_at = wdata & 0xFF


_power_ups = itertools.count(1)


def power_up_words(n):
    """n words of SRAM contents at power-up. Zero, as the tests were written
    for, unless the environment variable PEMU_MEMINIT is random:<seed>: then
    seeded random words, different at every power-up, as real SRAM powers up
    (test/rtl_bench.py does the same to the RTL and gate-level SRAMs). A
    program or host that reads a word before writing it then misbehaves."""
    v = os.environ.get("PEMU_MEMINIT", "").strip().lower()
    if not v.startswith("random"):
        return [0] * n
    rng = random.Random(f"pemu-model-meminit:{v}:{next(_power_ups)}:{n}")
    return [rng.randrange(1 << 16) for _ in range(n)]


class Core:
    """The PEMU core: engines (v5 stage 4: three) with their instruction
    memories, pins and flags. `engines` = 2 models a two-engine build."""

    def __init__(self, strap=0, engines=ENGINES):
        self.n = engines
        self.imem = [power_up_words(IMEM_WORDS * IMEM_PAGES) for _ in range(engines)]
        self.ram = power_up_words(PRAM_WORDS)
        self.pram_raw = self.pram_rdata = None  # macro DOUT and response register
        self.pram_dout = None  # most recent host response
        self._reset_registers(strap)

    @property
    def features(self):
        return (FEATURES & ~(7 << 3)) | self.n << 3

    def reset(self, strap=0):
        """One reset clock with the host bus idle. `strap` is ui_in[7]: when 1, the
        dedicated outputs uo_out[6:0] (pins 8-14) start high (v4)."""
        self.clock(ui_in=0x80 if strap else 0, rst_n=False)

    def _reset_registers(self, strap):
        ne = self.n
        self.imem_sel = 3   # IMEM_SEL: memories a host write reaches
        self.imem_page = 0  # IMEM_PAGE (v5): the page the 0x00-0x3F window writes
        self.freeze = [0] * ne  # v5: the engine's memory was written last clock
        self.host_pre_q = False
        self.dma_pending = [None] * ne  # TX read from the preceding clock
        self.dma_land = [None] * ne     # TX response landing at this edge
        self.ram_addr = 0
        self.dch = [DmaChannel() for _ in range(ne)]  # v5 1b
        self.bank = 0       # v5 1b BANK: [0] ENG, [1] EXT
        self.engines = [Engine() for _ in range(ne)]
        self.mac = Mac()    # v5 stage 3
        self.lines = [Line() for _ in range(ne)]  # v5 S5: receive line decoders
        self.ctrl = 0
        self.ctrl2 = 0      # v5 stage 4 CTRL2: [0] EN2, [1] EN3
        self.flags = 0
        self.pin_out = 0x7F00 if strap else 0
        self.pin_oe = 0
        self.pin_late = 0
        self.gpio_release = 0
        self.pin_prev = self.pin_out  # PIN_OUT one clock ago: what late pins show first
        self.sync1 = 0
        self.sync2 = 0
        self.pulses = ([0] * ne, [0] * ne, [0] * ne)  # restart, step, flush, written last clock

    # ----- combinational views -----

    @property
    def dma(self):
        """The legacy register views (DMA0/DMA1 are the first two)."""
        return [ch.legacy_word() for ch in self.dch]

    def enabled(self, i):
        return (self.ctrl >> i) & 1 if i < 2 else (self.ctrl2 >> (i - 2)) & 1

    def reg_engine(self, addr):
        """The engine whose register block (or, with BANK.EXT, extension
        registers) the host address 0x40-0x5F reaches under BANK.ENG (None:
        no such engine)."""
        i = (self.bank & 1) * 2 + ((addr >> 4) & 1)
        return i if i < self.n else None

    def block_engine(self, addr):
        """The engine whose register block the host address 0x40-0x5F
        reaches under BANK (None: an extension register or no such engine)."""
        if self.bank & 2:
            return None
        return self.reg_engine(addr)

    @property
    def loopback(self):
        return (self.ctrl >> 2) & 1

    def pin_in(self):
        if self.loopback:
            low = ((self.pin_out & self.pin_oe) | ~self.pin_oe) & 0xFF
            return (self.pin_out & 0xFF00) | low
        return self.sync2

    def outputs(self):
        """(uio_out, uio_oe, uo_out[6:0]) after the falling edge."""
        return self.pin_out & 0xFF, self.pin_oe & 0xFF, (self.pin_out >> 8) & 0x7F

    def pad_early(self):
        """Pin values in the first half of the current clock: pins written
        late and GPIOs releasing OE hold their value until the falling edge."""
        delayed = self.pin_late | self.gpio_release
        return ((self.pin_prev & delayed) | (self.pin_out & ~delayed)) & M16

    def read(self, addr):
        addr &= 0x7F
        if addr < 0x40:
            return 0  # instruction memory is write-only
        if addr < 0x60:
            i = self.reg_engine(addr)
            if i is None:
                return 0  # an absent engine
            e = self.engines[i]
            off = addr & 15
            if self.bank & 2:  # extension registers (v5 S5: 0-3, S2: 7, 8)
                if off < 4:
                    return self.lines[i].read(off)
                return {R_CRCPOLY: e.crcpoly_x, R_CRC: e.crc_x}.get(off, 0)
            return {
                R_CLKDIV: e.clkdiv, R_PROG: e.prog, R_PINMAP: e.pinmap,
                R_PINCFG: e.pincfg, R_SHIFT: e.shift, R_TIMEOUT: e.timeout,
                R_TRAP: e.trap, R_CRCPOLY: e.crcpoly, R_CRC: e.crc, R_X: e.x,
                R_Y: e.y, R_ISR: e.isr, R_OSR: e.osr, R_STATUS: e.status(),
                R_TIME: e.time, R_FIFO: e.rxf[0] if e.rxf else 0,
            }[off]
        return {
            A_CTRL: self.ctrl & 7, A_FLAGS: self.flags, A_PIN_IN: self.pin_in(),
            A_PIN_OUT: self.pin_out, A_PIN_OE: self.pin_oe, A_ID: CHIP_ID,
            A_RAM_ADDR: self.ram_addr, A_RAM_DATA: self.pram_dout or 0,
            A_DMA0: self.dma[0], A_DMA1: self.dma[1], A_VERSION: VERSION,
            A_PIN_LATE: self.pin_late, A_IMEM_SEL: self.imem_sel,
            A_IMEM_PAGE: self.imem_page, A_BANK: self.bank, A_FEATURES: self.features,
            A_CTRL2: self.ctrl2,
            A_MAC_CTRL: self.mac.ctrl_word(), A_MAC_ACC0: self.mac.acc & M16,
            A_MAC_ACC1: (self.mac.acc >> 16) & M16,
            **self._banked_reads(),
        }.get(addr, 0)

    def _banked_reads(self):
        """DMAn_ADDR/COUNT and PCn: channels/engines 0/1, or 2/3 with BANK.ENG."""
        out = {}
        for k in range(2):
            i = (self.bank & 1) * 2 + k
            if i < self.n:
                ch = self.dch[i]
                out[A_DMA0_ADDR + 2 * k] = ch.rx << 15 | ch.addr
                out[A_DMA0_COUNT + 2 * k] = ch.count
                out[A_PC0 + k] = self.engines[i].pc
        return out

    # ----- one clock -----

    def _dma_grant(self, host_push, host_commit):
        """First channel able to transfer, when the host leaves the RAM port free."""
        for c, ch in enumerate(self.dch):
            if ch.count == 0:
                continue
            e = self.engines[c]
            if ch.rx:
                if e.rxf and host_commit != c:
                    return c
            elif host_push != c and (len(e.txf) + (self.dma_pending[c] is not None)
                                     + (self.dma_land[c] is not None) < FIFO_DEPTH):
                return c
        return None

    def clock(self, ui_in=0, uio_in=0, we=False, re=False, addr=0, wdata=0, rc=False, pre=False,
              rst_n=True):
        """Advance one clock. Returns the read data for this cycle's bus address.
        `pre` is the SPI slave's pre-read, issued at least two clocks before a RAM_DATA load.
        With rst_n low the SRAM still samples its granted read."""
        addr &= 0x7F
        wdata &= M16
        rdata = self.read(addr)
        # pe_core clocks a granted packet SRAM read even on a reset edge.
        # A selected write holds the output even when reset suppresses the write.
        fifo_eng = self.block_engine(addr) if (addr & 0x6F) == 0x40 + R_FIFO else None
        ram_we = we and addr == A_RAM_DATA
        ram_pre = pre and addr == A_RAM_DATA
        dma_sel = None if ram_we or ram_pre else self._dma_grant(
            fifo_eng if we else None, fifo_eng if rc else None)
        mreq, mwe, maddr, _ = self.mac.request()
        mac_gnt = mreq and not (ram_we or ram_pre) and dma_sel is None
        self.pram_rdata = self.pram_raw
        if rst_n and self.host_pre_q:
            self.pram_dout = self.pram_rdata
        self.host_pre_q = rst_n and ram_pre and not ram_we
        if ram_pre and not ram_we:
            self.pram_raw = self.ram[self.ram_addr]
        elif dma_sel is not None and not self.dch[dma_sel].rx:
            self.pram_raw = self.ram[self.dch[dma_sel].addr]
        elif mac_gnt and not mwe:
            self.pram_raw = self.ram[maddr]
        if not rst_n:
            previous, released = self.pin_out, self.pin_oe & 0xFF
            self._reset_registers(ui_in & 0x80)
            self.pin_prev, self.gpio_release = previous, released
            return rdata

        pin_in = self.pin_in()
        # CTRL/CTRL2 pulses act on the clock after the write. CTRL[10]/[11]
        # restart engines 2/3, so one CTRL write restarts every engine.
        restart, step, flush = self.pulses
        ne = self.n
        p = [[0] * ne, [0] * ne, [0] * ne]
        if we and addr == A_CTRL:
            for i in range(ne):
                if i < 2:
                    for j, b in enumerate((4, 6, 8)):
                        p[j][i] = (wdata >> (b + i)) & 1
                else:
                    p[0][i] = (wdata >> (10 + i - 2)) & 1
        elif we and addr == A_CTRL2:
            for i in range(2, ne):
                for j, b in enumerate((4, 6, 8)):
                    p[j][i] = (wdata >> (b + i - 2)) & 1
        self.pulses = tuple(p)

        fxs = []
        for i, e in enumerate(self.engines):
            fx = Effects()
            fxs.append(fx)
            en = self.enabled(i)
            if e.imem_q is None:
                # Core starts just after reset, when the SRAM read word zero.
                e.imem_q = self.imem[i][0]
            filling_trap, filling_bottom = e.trap_fill, e.bottom_fill
            if filling_bottom and not self.freeze[i]:
                e.bottom_iq = e.imem_q
            e.bottom_fill = int(filling_trap and not self.freeze[i])
            if filling_trap and not self.freeze[i]:
                e.trap_iq = e.imem_q
            e.trap_fill = int(self.freeze[i])
            if restart[i]:
                if not e.iv:
                    e.iq = e.imem_q
                e.restart()
                continue
            # v5 pipe: an evaluation needs the instruction register full; if
            # it is refilling, the engine stands still (no tick, divider held)
            bubble = not e.iv and e.delay == 0
            if en and self.freeze[i]:
                tick = False  # v5: the instruction SRAM was busy with a host write
            elif en:
                tick = e.divcnt >= e.clkdiv
                if tick and bubble:
                    tick = False
                else:
                    e.divcnt = 0 if tick else (e.divcnt + 1) & M16
            else:
                e.divcnt = 0
                tick = step[i] and not bubble
            refill = None
            if tick:
                own = self.mac.en and self.mac.owner == i
                # v5 S5: with LINECFG.EN, pins 12-14 are the line decoder's
                refill = e.execute(self.lines[i].view(pin_in), self.flags, fx,
                                     self.mac if own else None, en)
                if not own:
                    fx.mac_cmd = None
            # v5 pipe: a freeze (the port went to a host write) or a redirect
            # empties the instruction register; otherwise it is (re)filled
            if refill == "trap":
                e.iq = e.trap_iq
            elif refill == "bottom":
                e.iq = e.bottom_iq
            elif not e.iv or refill in ("sram", "refill"):
                e.iq = e.imem_q
            e.iv = int(not (self.freeze[i] or filling_trap or filling_bottom or refill == "refill"))

        # Shared state: engine 0, then 1, then 2, then the host.
        pin_out, pin_oe, flags = self.pin_out, self.pin_oe, self.flags
        pin_late = self.pin_late
        for fx in fxs:
            pin_late = (pin_late & ~fx.out_mask) | (fx.late_val & fx.out_mask)
            pin_out = (pin_out & ~fx.out_mask) | (fx.out_val & fx.out_mask)
            pin_oe = (pin_oe & ~fx.oe_mask) | (fx.oe_val & fx.oe_mask)
            flags = (flags & ~fx.flag_clr) | fx.flag_set

        # A TX word reserves FIFO space until it lands two clocks after grant.
        dma_push, dma_pop = self.dma_land, [False] * ne
        land = [None] * ne
        dch = [DmaChannel(**vars(ch)) for ch in self.dch]
        ram = self.ram
        if dma_sel is not None:
            c = dma_sel
            ch = self.dch[c]
            if ch.rx:
                ram = list(ram)
                ram[ch.addr] = self.engines[c].rxf[0]
                dma_pop[c] = True
            else:
                land[c] = self.pram_raw
            dch[c].advance()

        # v5 stage 3: the MAC has the RAM port last, when nobody above uses it
        cmd = next((fx.mac_cmd for fx in fxs if fx.mac_cmd is not None), None)
        if mac_gnt and mwe:
            ram = list(ram)
        self.mac.step(mac_gnt, ram, cmd, wdata if (we and addr == A_MAC_CTRL) else None)

        # FIFOs
        for i, (e, fx) in enumerate(zip(self.engines, fxs)):
            port = fifo_eng == i  # v5 1b: BANK moves the block
            tx_push = we and port
            rx_load = re and port
            rx_commit = rc and port
            txf, rxf = e.txf, e.rxf
            rx_pop = rx_commit and e.pop_armed and len(rxf) > 0
            if rx_load:
                e.pop_armed = int(len(rxf) > 0)
            elif rx_commit:
                e.pop_armed = 0
            if dma_pop[i] or flush[i]:
                e.pop_armed = 0
            ntx = txf[1:] if fx.tx_pop else list(txf)
            if tx_push:
                # v5: a DMA word landing in the same clock wins
                if len(txf) + (self.dma_pending[i] is not None) < FIFO_DEPTH and dma_push[i] is None:
                    ntx.append(wdata)
                else:
                    e.tx_ovf = 1
            if dma_push[i] is not None:
                ntx.append(dma_push[i])
            nrx = rxf[1:] if ((rx_pop or dma_pop[i]) and rxf) else list(rxf)
            if fx.rx_push is not None:
                nrx.append(fx.rx_push)
            if flush[i]:
                ntx, nrx = [], []
            e.txf, e.rxf = ntx, nrx

        self.ram, self.dch = ram, dch
        self.dma_land, self.dma_pending = self.dma_pending, land
        if rc and addr == A_RAM_DATA:
            self.ram_addr = (self.ram_addr + 1) % PRAM_WORDS

        # Host writes override everything else this cycle.
        self.freeze = [0] * ne
        if we:
            if addr < 0x40:
                for i in range(ne):
                    if self.imem_sel >> i & 1:
                        self.imem[i][self.imem_page * IMEM_WORDS + addr] = wdata
                        self.freeze[i] = 1
            elif addr < 0x60:
                i = self.reg_engine(addr)
                # absent engines: writes go nowhere
                e = Engine() if i is None else self.engines[i]
                off = addr & 15
                if self.bank & 2:  # extension registers (v5 S2: 7, 8)
                    if off == R_CRCPOLY:
                        e.crcpoly_x = wdata
                    elif off == R_CRC:
                        e.crc_x = wdata
                    e, off = Engine(), -1  # nothing else
                if off in (R_PROG, R_TRAP):
                    e.iv, e.trap_fill, e.bottom_fill = 0, 1, 0  # reload the configured target words
                if off == R_CLKDIV: e.clkdiv = wdata
                elif off == R_PROG: e.prog = wdata
                elif off == R_PINMAP:
                    if wdata >> 12 != e.in_base:
                        e.armed = 0
                    e.pinmap = wdata
                elif off == R_PINCFG: e.pincfg = wdata & PINCFG_MASK
                elif off == R_SHIFT: e.shift = wdata & SHIFT_MASK
                elif off == R_TIMEOUT: e.timeout = wdata
                elif off == R_TRAP: e.trap = wdata & 0x7FFF
                elif off == R_CRCPOLY: e.crcpoly = wdata
                elif off == R_CRC: e.crc = wdata
                elif off == R_X: e.x = wdata
                elif off == R_Y: e.y = wdata
                elif off == R_STATUS:
                    if wdata >> 12 & 1: e.timed_out = 0
                    if wdata >> 13 & 1: e.rx_ovf = 0
                    if wdata >> 14 & 1: e.tx_ovf = 0
            elif addr == A_CTRL:
                self.ctrl = wdata & 7
            elif addr == A_CTRL2:
                self.ctrl2 = wdata & ((1 << max(ne - 2, 0)) - 1)
            elif addr == A_IMEM_SEL:
                self.imem_sel = wdata & ((1 << ne) - 1)
            elif addr == A_IMEM_PAGE:
                self.imem_page = wdata & 7
            elif addr == A_FLAGS:
                flags = wdata & 0xFF
            elif addr == A_PIN_OUT:
                pin_out, pin_late = wdata, 0
            elif addr == A_PIN_OE:
                pin_oe = wdata
            elif addr == A_PIN_SET:
                pin_out |= wdata
                pin_late &= ~wdata
            elif addr == A_PIN_CLR:
                pin_out &= ~wdata & M16
                pin_late &= ~wdata
            elif addr == A_RAM_ADDR:
                self.ram_addr = wdata % PRAM_WORDS
            elif addr == A_RAM_DATA:
                self.ram = list(self.ram)
                self.ram[self.ram_addr] = wdata
                self.ram_addr = (self.ram_addr + 1) % PRAM_WORDS
            elif addr in (A_DMA0, A_DMA1):
                self.dch[addr - A_DMA0].write_legacy(wdata)
            elif addr in (A_DMA0_ADDR, A_DMA1_ADDR, A_DMA0_COUNT, A_DMA1_COUNT):
                c = (self.bank & 1) * 2 + ((addr - A_DMA0_ADDR) >> 1)  # BANK.ENG: channels 2/3
                if c < ne:
                    ch = self.dch[c]
                    if (addr - A_DMA0_ADDR) & 1:
                        ch.count = wdata & DMA_FOREVER
                    else:
                        ch.addr, ch.rx, ch.legacy = wdata & 1023, wdata >> 15 & 1, 0
            elif addr == A_BANK:
                self.bank = wdata & 3
            elif addr == A_FLAG_SET:
                flags |= wdata & 0xFF
            elif addr == A_FLAG_CLR:
                flags &= ~wdata & 0xFF

        # v5 S5: the line decoders see this clock's pins; a host write to
        # their registers lands last
        for i, ln in enumerate(self.lines):
            hit = (we and 0x40 <= addr < 0x60 and self.bank & 2
                   and self.reg_engine(addr) == i and addr & 15 < 4)
            ln.step(pin_in, (addr & 3) if hit else None, wdata)

        # v5 S2: an event raised this clock lands after a write-1 clear
        for i, (e, fx) in enumerate(zip(self.engines, fxs)):
            # A write occupied the SRAM this edge; otherwise read PC on a
            # refill, or the sequential successor of the PC in iq.
            if not self.freeze[i]:
                if e.trap_fill:
                    fetch_pc = e.trap_addr
                elif e.bottom_fill:
                    fetch_pc = e.wrap_bottom
                else:
                    fetch_pc = e.next_pc(e.pc) if e.iv else e.pc
                e.imem_q = self.imem[i][e.fetch_index(fetch_pc)]
            if fx.ev_timed_out:
                e.timed_out = 1
            if fx.ev_rx_ovf:
                e.rx_ovf = 1

        self.gpio_release = self.pin_oe & ~pin_oe & 0xFF
        self.pin_prev = self.pin_out
        self.pin_out, self.pin_oe, self.flags = pin_out, pin_oe, flags
        self.pin_late = pin_late & M16
        self.sync2 = self.sync1
        self.sync1 = ((ui_in & 0xFF) << 8) | (uio_in & 0xFF)
        return rdata
