"""Plain-PIO arm (stranger/ABLATION-PIO-PREREG.md): the study-only rule.

STUDY ONLY. Nothing else in the repository imports this file, and it changes
no shared tool: the assembler, the model, the benches, the judges and every
earlier round's harness are untouched. It only *reads* what a hand-in does.
It stands alone (it is also copied into the programmers' sandboxes).

The rule keeps the part of Chronium that has a counterpart in one RP2040
PIO state machine and fails a hand-in that uses anything else. It decides
from two things alone:

  1. every 16-bit word the hand-in writes into instruction memory
     (host writes to addresses 0x00-0x3F), and
  2. every host register write and read the hand-in makes.

The five features of the earlier ablation study (same tests as
stranger/ablation/features.py):

    T  wait timeouts     a WAIT word with its T bit (bit 4) set
    C  CRC unit          SHIFT bits 15:12; a non-zero write to CRCPOLY, CRC,
                         CRCPOLY_X or CRC_X; a host read of CRCPOLY or CRC;
                         IN or MOV with source CRC; MOV with destination CRC
    L  line decoder      a non-zero write to LINECFG, BITINC, LINEPH, LINESTAT
    H  half-clock edges  MOV with destination PINS and op 3 (`late`)
    R  packet RAM + DMA  any host access of RAM_DATA; DMA0/DMA1 with a COUNT;
                         a non-zero DMAn_COUNT

and everything else with no counterpart in a PIO state machine:

    S  skip              SET with destination 6 (`skip cond`)
    W  wake              SET with destination 5 (`wake cond`)
    A  add               MOV with destination X or Y and op 3 (`mov x, x + src`)
    I  TIME              IN or MOV with source TIME; a host read of TIME
    E  edge waits        WAIT with source 3 (`wait ... edge`, `wait any edge`)
    M  multiply unit     any `mput` or `mget` word (PUSH/PULL opcode with bit
                         4 set); a non-zero write to MAC_CTRL; a host read of
                         MAC_ACC0 or MAC_ACC1
    P  pages             SET with destination 7 (`page n`); the second JMP
                         opcode (110, targets 32-63 of the page); a non-zero
                         write to IMEM_PAGE; TRAP bits 14:9 (the wrap points'
                         page bits)
    Z  program size      an instruction word written to an address above 31;
                         PROG with ORIGIN not 0, or WRAP_TOP or WRAP_BOTTOM
                         above 31; an instruction-memory write that reaches
                         an engine after that engine was first enabled (a
                         program is loaded once: swapping programs during a
                         run would be a way round the 32 words)
    N  other             MOV with destination PINDIRS (not in the RP2040's
                         PIO); MOV op 3 with any other destination; OUT with
                         destination 7; PINCFG.DIFF (differential pairs); a
                         STEP pulse in CTRL or CTRL2; a host read of an
                         engine's X, Y, ISR or OSR register (a PIO state
                         machine has no register readback)

So each engine's program is at most 32 words, at addresses 0-31 of page 0,
loaded once. What stays is listed in PLAINPIO.md.
"""

OP_JMP, OP_WAIT, OP_IN, OP_OUT, OP_PP, OP_MOV, OP_JMP_HI, OP_SET = range(8)

FIVE = ("T", "C", "L", "H", "R")
MORE = ("S", "W", "A", "I", "E", "M", "P", "Z", "N")
FEATURES = FIVE + MORE
NAMES = {"T": "wait timeouts", "C": "CRC unit", "L": "line decoder",
         "H": "half-clock edges", "R": "packet RAM + DMA",
         "S": "skip", "W": "wake", "A": "add (mov x, x + src)", "I": "TIME",
         "E": "edge waits", "M": "multiply unit", "P": "pages",
         "Z": "program size (32 words, loaded once)", "N": "other non-PIO"}
MAX_WORDS = 32

# registers (docs/isa.md, "Register map")
A_CTRL, A_RAM_DATA, A_DMA0, A_DMA1 = 0x60, 0x69, 0x6A, 0x6B
A_DMA_COUNTS = (0x73, 0x75)
A_IMEM_SEL, A_IMEM_PAGE, A_BANK, A_CTRL2, A_MAC_CTRL = 0x70, 0x71, 0x78, 0x79, 0x7A
A_MAC_ACC = (0x7B, 0x7C)
R_PROG, R_PINCFG, R_SHIFT, R_TRAP, R_CRCPOLY, R_CRC = 0x1, 0x3, 0x4, 0x6, 0x7, 0x8
R_X, R_Y, R_ISR, R_OSR, R_TIME = 0x9, 0xA, 0xB, 0xC, 0xE
X_LINE = (0x0, 0x1, 0x2, 0x3)
REGNAME = {R_X: "X", R_Y: "Y", R_ISR: "ISR", R_OSR: "OSR"}


def word_features(w):
    """The set of banned features one instruction word uses."""
    w &= 0xFFFF
    op, lo = w >> 13, w & 0xFF
    f = set()
    if op == OP_WAIT:
        if lo & 0x10:
            f.add("T")
        if (lo >> 5) & 3 == 3:
            f.add("E")
    elif op == OP_IN:
        s = lo >> 5
        if s == 4:
            f.add("C")
        if s == 5:
            f.add("I")
    elif op == OP_OUT:
        if lo >> 5 == 7:
            f.add("N")
    elif op == OP_PP:
        if lo & 0x10:
            f.add("M")
    elif op == OP_MOV:
        dst, mop, src = lo >> 5, (lo >> 3) & 3, lo & 7
        if dst == 3 or src == 4:
            f.add("C")
        if src == 5:
            f.add("I")
        if dst == 4:
            f.add("N")
        if mop == 3:
            f.add("H" if dst == 0 else "A" if dst in (1, 2) else "C" if dst == 3 else "N")
    elif op == OP_JMP_HI:
        f.add("P")
    elif op == OP_SET:
        d = lo >> 5
        if d == 5:
            f.add("W")
        elif d == 6:
            f.add("S")
        elif d == 7:
            f.add("P")
    return f


def words_report(code):
    """{feature: [word index, ...]} for a list of words."""
    f = {}
    for i, w in enumerate(code):
        for k in word_features(w):
            f.setdefault(k, []).append(i)
    return f


class Rule:
    """Feeds on a hand-in's host accesses in order; keeps what it found.
    `uses` maps a feature to the list of findings (strings)."""

    def __init__(self):
        self.bank = 0
        self.sel = 3                 # IMEM_SEL resets to 3
        self.page = 0
        self.started = set()         # engines that have been enabled or stepped
        self.uses = {}
        self.imem_words = 0          # instruction-memory writes, all engines
        self.words = {0: set(), 1: set(), 2: set()}   # addresses written, per engine
        self.block = set()           # (IMEM_SEL, page, address): one PIO block's count

    def _hit(self, k, what):
        v = self.uses.setdefault(k, [])
        if len(v) < 40:
            v.append(what)

    def _engine(self, addr):
        e = (addr - 0x40) >> 4
        return e + 2 if self.bank & 1 else e

    def write(self, addr, value, when=None):
        addr &= 0x7F
        value &= 0xFFFF
        t = f" at clock {when}" if when is not None else ""
        if addr < 0x40:
            self.imem_words += 1
            for k in word_features(value):
                self._hit(k, f"instruction word {value:#06x} written to IMEM[{addr}]{t}")
            if addr >= MAX_WORDS:
                self._hit("Z", f"instruction word written to IMEM[{addr}] (above 31){t}")
            if self.page:
                self._hit("P", f"instruction word written to page {self.page}{t}")
            self.block.add((self.sel, self.page, addr))
            for e in range(3):
                if self.sel >> e & 1:
                    self.words[e].add((self.page, addr))
                    if e in self.started:
                        self._hit("Z", f"IMEM[{addr}] of engine {e} written after the engine was enabled{t}")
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
                if off in (R_CRCPOLY, R_CRC) and value:
                    self._hit("C", f"{'CRCPOLY' if off == R_CRCPOLY else 'CRC'} <- {value:#06x}{t}")
                if off == R_PROG:
                    if value & 15:
                        self._hit("Z", f"PROG <- {value:#06x}: ORIGIN is not 0{t}")
                    if (value >> 10) & 63 >= MAX_WORDS or (value >> 4) & 63 >= MAX_WORDS:
                        self._hit("Z", f"PROG <- {value:#06x}: a wrap point above word 31{t}")
                if off == R_TRAP and value & 0x7E00:
                    self._hit("P", f"TRAP <- {value:#06x}: wrap points outside page 0{t}")
                if off == R_PINCFG and value & 0x400:
                    self._hit("N", f"PINCFG <- {value:#06x}: DIFF{t}")
        elif addr == A_CTRL:
            for e in (0, 1):
                if value >> e & 1 or value >> (6 + e) & 1:
                    self.started.add(e)
            if value & 0xC0:
                self._hit("N", f"CTRL <- {value:#06x}: STEP{t}")
        elif addr == A_CTRL2:
            if value & 0x41:
                self.started.add(2)
            if value & 0x40:
                self._hit("N", f"CTRL2 <- {value:#06x}: STEP{t}")
        elif addr == A_IMEM_SEL:
            self.sel = value & 7
        elif addr == A_IMEM_PAGE:
            self.page = value & 7
            if self.page:
                self._hit("P", f"IMEM_PAGE <- {value:#06x}{t}")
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
        elif addr == A_MAC_CTRL:
            if value:
                self._hit("M", f"MAC_CTRL <- {value:#06x}{t}")

    def read(self, addr, when=None):
        addr &= 0x7F
        t = f" at clock {when}" if when is not None else ""
        if addr == A_RAM_DATA:
            self._hit("R", f"host read RAM_DATA{t}")
        elif addr in A_MAC_ACC:
            self._hit("M", f"host read MAC_ACC{t}")
        elif 0x40 <= addr < 0x60 and not self.bank & 2:
            off = addr & 15
            if off == R_TIME:
                self._hit("I", f"host read TIME of engine {self._engine(addr)}{t}")
            elif off in REGNAME:
                self._hit("N", f"host read {REGNAME[off]} of engine {self._engine(addr)}{t}")
            elif off in (R_CRCPOLY, R_CRC):
                self._hit("C", f"host read {'CRCPOLY' if off == R_CRCPOLY else 'CRC'}{t}")

    def sizes(self):
        """Words loaded per engine, and the count for one shared PIO block
        (a word written to several engines by one write counts once)."""
        return {"engine": {e: len(self.words[e]) for e in range(3)}, "block": len(self.block)}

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
