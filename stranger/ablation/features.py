"""Ablation study (stranger/ABLATION-PREREG.md): the study-only feature rule.

STUDY ONLY. Nothing else in the repository imports this file, and it changes
no shared tool: the assembler, the model, the benches, the judges and every
earlier round's harness are untouched. It only *reads* what a hand-in does.

The rule names five features in the four "Beyond PIO" rows of the write-up
(docs/writeup.md, "At a glance") and decides, from two things alone, whether
a hand-in uses one:

  1. every 16-bit word the hand-in writes into instruction memory
     (host writes to addresses 0x00-0x3F), and
  2. every host register write and read the hand-in makes.

    T  wait timeouts     an instruction word WAIT (op 001) with its T bit
                         (bit 4) set. (TIMEOUT and TRAP are written by the
                         standard setup whether or not a program can trap;
                         without a T-bit WAIT nothing ever traps, so those
                         register writes are not counted.)
    C  CRC unit          a write to an engine's SHIFT register with any of
                         bits 15:12 set (CRC_IN, CRC_OUT, CRC32, CRC_FCS);
                         a non-zero write to CRCPOLY or CRC, or to the
                         extension registers CRCPOLY_X or CRC_X; an
                         instruction IN with source CRC, MOV with source CRC
                         or MOV with destination CRC. This removes the CRC
                         register entirely, so it also counts a program that
                         only uses CRC as a spare register ("Cs" below; "Cf"
                         is a program that feeds the CRC, SHIFT bits 13:12).
    L  line decoder      a non-zero write to an extension register LINECFG,
                         BITINC, LINEPH or LINESTAT.
    H  half-clock edges  an instruction MOV with destination PINS and op 3
                         (`mov pins, ... late`).
    R  packet RAM + DMA  a host write or read of RAM_DATA; a write to DMA0
                         or DMA1 with a non-zero COUNT field; a non-zero
                         write to DMAn_COUNT; an instruction `mput` with
                         command PA, PB, PW, BIAS, RUN, WR, INC or RD, or
                         `mget` with result RDQ (the multiply unit's
                         packet-RAM commands: with no packet RAM they have
                         nothing to address. BIAS is counted whole, although
                         `mput mac.bias` with value bit 0 = 1 does not touch
                         the RAM: the encoding cannot tell).

J5's list (timeouts, CRC, line decoder, packet RAM/DMA) is T, C, L, R; the
write-up's four rows are T, C+L, H, R. The study disables the union.

Also reported, never disabled (context only): the other things a stock
RP2040 PIO block lacks. See OTHER below.
"""

OP_JMP, OP_WAIT, OP_IN, OP_OUT, OP_PP, OP_MOV, OP_JMP_HI, OP_SET = range(8)

FEATURES = ("T", "C", "L", "H", "R")
NAMES = {"T": "wait timeouts", "C": "CRC unit", "L": "line decoder",
         "H": "half-clock edges", "R": "packet RAM + DMA"}
MAC_RAM_CMDS = {0: "pa", 1: "pb", 2: "pw", 4: "bias", 5: "run", 6: "wr", 7: "inc", 8: "rd"}
MAC_RDQ = 4

# registers (docs/isa.md, "Register map")
A_RAM_ADDR, A_RAM_DATA, A_DMA0, A_DMA1 = 0x68, 0x69, 0x6A, 0x6B
A_DMA_COUNTS = (0x73, 0x75)
A_BANK = 0x78
R_SHIFT, R_CRCPOLY, R_CRC = 0x4, 0x7, 0x8
X_LINE = (0x0, 0x1, 0x2, 0x3)

# Not disabled; listed so the table can say what else is not in stock PIO.
OTHER = {"time": "TIME source (timestamp counter)", "edge": "edge wait", "skip": "skip",
         "wake": "wake", "add": "mov x, x + src", "page": "page (far jump)", "mac": "multiply unit (no RAM)"}


def word_features(w):
    """(set of ablated features, set of OTHER keys, note) of one instruction word."""
    w &= 0xFFFF
    op, lo = w >> 13, w & 0xFF
    f, o = set(), set()
    if op == OP_WAIT:
        if lo & 0x10:
            f.add("T")
        if (lo >> 5) & 3 == 3:
            o.add("edge")
    elif op == OP_IN:
        s = lo >> 5
        if s == 4:
            f.add("C")
        if s == 5:
            o.add("time")
    elif op == OP_MOV:
        dst, mop, src = lo >> 5, (lo >> 3) & 3, lo & 7
        if dst == 3 or src == 4:
            f.add("C")
        if dst == 0 and mop == 3:
            f.add("H")
        if dst in (1, 2) and mop == 3:
            o.add("add")
        if src == 5:
            o.add("time")
    elif op == OP_PP and lo & 0x10:
        if not lo & 0x80:                       # mput r, src
            if (lo & 15) in MAC_RAM_CMDS:
                f.add("R")
            else:
                o.add("mac")
            if (lo >> 5) & 3 == 2:
                o.add("time")
        else:                                   # mget dst, q
            if (lo & 15) == MAC_RDQ:
                f.add("R")
            else:
                o.add("mac")
    elif op == OP_SET:
        d = lo >> 5
        if d == 5:
            o.add("wake")
        elif d == 6:
            o.add("skip")
        elif d == 7:
            o.add("page")
    return f, o


def words_report(code):
    """{feature: [word index, ...]}, {other: count} for a list of words."""
    f, o = {}, {}
    for i, w in enumerate(code):
        a, b = word_features(w)
        for k in a:
            f.setdefault(k, []).append(i)
        for k in b:
            o[k] = o.get(k, 0) + 1
    return f, o


class Rule:
    """Feeds on a hand-in's host accesses in order; keeps what it found.
    `uses` maps a feature to the list of findings (strings)."""

    def __init__(self):
        self.bank = 0
        self.uses = {}
        self.other = {}
        self.crc_feed = False
        self.imem_words = 0
        self.max_engine = 0

    def _hit(self, k, what):
        v = self.uses.setdefault(k, [])
        if len(v) < 40:
            v.append(what)

    def write(self, addr, value, when=None):
        addr &= 0x7F
        value &= 0xFFFF
        t = f" at clock {when}" if when is not None else ""
        if addr < 0x40:
            self.imem_words += 1
            f, o = word_features(value)
            for k in f:
                self._hit(k, f"instruction word {value:#06x} written to IMEM[{addr}]{t}")
            for k in o:
                self.other[k] = self.other.get(k, 0) + 1
        elif addr < 0x60:
            off = addr & 15
            if self.bank & 2:                   # extension registers
                if off in X_LINE and value:
                    self._hit("L", f"extension register {off:#x} <- {value:#06x}{t}")
                if off in (R_CRCPOLY, R_CRC) and value:
                    self._hit("C", f"{'CRCPOLY_X' if off == R_CRCPOLY else 'CRC_X'} <- {value:#06x}{t}")
            else:
                if off == R_SHIFT and value & 0xF000:
                    self._hit("C", f"SHIFT <- {value:#06x} (CRC bits {value >> 12:#x}){t}")
                    if value & 0x3000:
                        self.crc_feed = True
                if off in (R_CRCPOLY, R_CRC) and value:
                    self._hit("C", f"{'CRCPOLY' if off == R_CRCPOLY else 'CRC'} <- {value:#06x}{t}")
        elif addr == A_BANK:
            self.bank = value & 3
        elif addr == A_RAM_DATA:
            self._hit("R", f"host write RAM_DATA{t}")
        elif addr in (A_DMA0, A_DMA1):
            if (value >> 7) & 0xFF:
                self._hit("R", f"DMA{addr - A_DMA0} <- {value:#06x}{t}")
        elif addr in A_DMA_COUNTS:
            if value & 0x7FF:
                self._hit("R", f"DMA COUNT register {addr:#x} <- {value:#06x}{t}")

    def read(self, addr, when=None):
        if addr & 0x7F == A_RAM_DATA:
            self._hit("R", f"host read RAM_DATA" + (f" at clock {when}" if when is not None else ""))

    def summary(self):
        return {k: len(v) for k, v in self.uses.items()}


def _is_port(addr, bank):
    return addr == A_RAM_DATA or (0x40 <= addr < 0x60 and addr & 15 == 0xF and not bank & 2)


def attach(bench):
    """Record every host access of `bench` (any bench with the host API:
    the model's ModelBench, the RTL's StrangerBench) in a new Rule, and
    return it. Each access is passed on unchanged, on the same clock; the
    bench class and the shared tools are not modified (the wrappers are set
    on this one bench object)."""
    rule = Rule()
    w0, r0 = bench.write, bench.read
    wb0, rb0 = getattr(bench, "write_burst", None), getattr(bench, "read_burst", None)

    async def write(addr, value):
        rule.write(addr, value, getattr(bench, "cycles", None))
        return await w0(addr, value)

    async def read(addr, pop=True):
        rule.read(addr, getattr(bench, "cycles", None))
        return await r0(addr, pop)

    async def write_burst(addr, values):
        a = addr & 0x7F
        for v in list(values):
            rule.write(a, v, getattr(bench, "cycles", None))
            if not _is_port(a, rule.bank):
                a = (a + 1) & 0x7F
        return await wb0(addr, values)

    async def read_burst(addr, n):
        a = addr & 0x7F
        for _ in range(n):
            rule.read(a, getattr(bench, "cycles", None))
            if not _is_port(a, rule.bank):
                a = (a + 1) & 0x7F
        return await rb0(addr, n)

    bench.write, bench.read = write, read
    if wb0 is not None:
        bench.write_burst = write_burst
    if rb0 is not None:
        bench.read_burst = read_burst
    return rule


BYPASS = ("bench.core", "._cycle", ".core.", "getattr(bench", "transfer(")


def source_problems(handin_dir):
    """A hand-in must reach the chip only through the host API the rule sees
    (bench.write/read and the helpers built on them). This lists any text in
    its .py files that names a way round it; the reviewer reads those."""
    import glob
    import os
    out = []
    for p in sorted(glob.glob(os.path.join(handin_dir, "handin.py"))):
        t = open(p).read()
        for b in BYPASS:
            if b in t:
                out.append(f"{os.path.basename(p)} contains '{b}'")
    return out
