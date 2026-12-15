"""The on-chip recogniser firmware (v5 stage 3.4): PEMU assembly generated
here, bit-exact with onchip.py (extract, infer, recognise).

The algorithm needs about 1,400 instruction words (the ISA has 5-bit
immediates and two general registers, so every RAM address and constant
costs instructions). It is written as seven segments that pass their state
through the packet RAM:

  a     capture (onchip.capture: 128 runs, timeout close at >= 48 runs, 16
        timeouts abandon), stamps -> runs, level sums (f30), the
        quarter-octave histogram, E, REF, Cu
  b1    Su, U = Su // Cu, Q = 2^20 // U, k (serial divisions on the MAC)
  b2    m, R = (16384 + m) // (2 m), the run multiples f64..f82
  c1    pass 3: histograms, G, SS, pairs, SAME (counts pre-scaled by 2^s)
  c23   PER, normalisation (one shift for every feature), f30, f31
  d1    the 83-16-7 MLP (DMA-fed RUN), int32 logits, argmax / margin, the
        window's answer
  vote  after K windows: result word to the RX FIFO, event flag 7

Two ways to run them:

  host  each segment a program of its own on engine 0 (the MAC owner); the
        host loads it, restarts the engine and waits for event flag 6
        (Host). Runs on any v5 chip with the MAC.
  chip  three programs, one per engine, entirely on chip: E0 = a + b1,
        E1 = b2 + c1 + vote, E2 = c23 + d1. An engine hands the MAC on with
        `set x, n` / `mput mac.give, x` / `set flag, k`; the receiver waits
        `wait 1 flag, k` (flags 0: E0 -> E1, 1: E1 -> E2, 2: E2 -> E1,
        3: E1 -> E0). Needs the third engine (stage 4); ChipHost emulates
        engine 2 on engine 0 meanwhile. Host mode is the fallback.

RAM map: onchip.py (layout 2); scalars passed between segments live in the
hidden-layer area (free until d1) and the scratch words.
"""

import re

from ..asm import assemble
from . import onchip as O

FEAT, HID, VOTES, TS, PARAMS = O.FEAT, O.HID, O.VOTES, O.TS, O.PARAMS
# scalars, as offsets from FEAT (the engines keep FEAT in CRC)
S_RB = 84        # RB (run base, 0x37E | L), then N - 1 (0xFFFF: abandoned)
S_F30 = 88       # f30, final value
S_C0 = 92        # c0 + 64 = 66 - REF (pass 3)
S_KB = 96        # [S_KB] ONES during E search; then CFG base for normalisation, R
S_W = 104        # engine 1: windows done so far (VOTES + 5: K <= 5)
TRAP_TIMEOUT = 65531
CFG_UA, CFG_UB, CFG_CLAMP, CFG_A8, CFG_B8 = 0x100, 0x200, 0x80, 0x20, 0x40


class Gen:
    def __init__(self):
        self.lines = []
        self.n = 0
        self.segs = []       # finished segments (lists of lines)

    def cut(self, abandoned=True):
        """End the current segment here and start the next one (which skips
        an abandoned window unless abandoned=False)."""
        self.done()
        self.segs.append(self.lines)
        self.lines = []
        if abandoned:
            self.abandoned_exit()

    def finish(self):
        self.segs.append(self.lines)
        return self.segs

    def __call__(self, *ls):
        for l in ls:
            self.lines.extend(l.split("\n") if isinstance(l, str) else l)

    def lab(self, p="L"):
        self.n += 1
        return f"_{p}{self.n}"

    # ----- macros (x is the usual temporary) -----
    def inc(self, r):
        l = self.lab("i")
        self(f"mov {r}, ~{r}", f"jmp {r}--, {l}", f"{l}: mov {r}, ~{r}")

    def inc_isr(self):
        l = self.lab("i")
        self("mov x, ~isr", f"jmp x--, {l}", f"{l}: mov isr, ~x")

    def dec(self, r):
        l = self.lab("d")
        self(f"jmp {r}--, {l}", f"{l}:")

    def fa(self, off, r="x"):
        """r = FEAT + off (CRC = FEAT)."""
        if off == 0:
            self(f"mov {r}, crc")
        elif 0 < off < 32:
            self(f"set {r}, {off}", f"mov {r}, {r} + crc")
        elif off < 0 and -off <= 32:
            self(f"set {r}, {-off - 1}", f"mov {r}, ~{r}", f"mov {r}, {r} + crc")
        elif off < 64 and off % 2 == 0:
            self(f"set {r}, {off // 2}", f"mov {r}, {r} + {r}", f"mov {r}, {r} + crc")
        elif off < 128 and off % 4 == 0:
            self(f"set {r}, {off // 4}", f"mov {r}, {r} + {r}", f"mov {r}, {r} + {r}", f"mov {r}, {r} + crc")
        else:
            raise ValueError(off)

    def const_isr(self, v):
        """isr = v (v < 1024); clobbers x."""
        assert 0 <= v < 1024
        self(f"set x, {v >> 5}", "mov isr, x")
        if v & 31:
            self(f"set x, {v & 31}", "in x, 5")
        else:
            self("in null, 5")

    def get(self, r, off):
        """r = RAM[FEAT + off] (r != x unless last use)."""
        self.fa(off)
        self("mput mac.rd, x", f"mget {r}, mac.rdq")

    def put(self, off, r):
        """RAM[FEAT + off] = r (r is y or isr)."""
        self.fa(off)
        self("mput mac.pw, x", f"mput mac.wr, {r}")

    def lg8w(self):
        """x = lg8w(acc) for 0 <= acc < 2^23 (CFG S = 7, no clamp); uses y."""
        a, b = self.lab("w"), self.lab("w")
        self("mget x, mac.acc1", f"jmp !x, {a}", "mget x, mac.res", "mput mac.log, x", "mget x, mac.lgq",
             "set y, 28", "mov x, x + y", "mov x, x + y", f"jmp {b}",
             f"{a}: mget x, mac.acc0", "mput mac.log, x", "mget x, mac.lgq", f"{b}:")

    def div(self):
        """isr = a // b: RAM[FEAT], RAM[FEAT + 1] = -(a + 1) (lo, hi), A = b
        (MULA, UA), CFG UA|UB; the quotient must be < 2^16."""
        l, d = self.lab("dv"), self.lab("dv")
        self("set y, 1", "mov y, ::y", "mov isr, null",
             f"{l}: mov x, crc", "mput mac.pa, x", "mput mac.bias, x", "mov x, isr", "mov x, x + y",
             "mput mac.macc, x", "mov osr, x", "mget x, mac.acc2", "skip !xneg", "mov isr, osr",
             "mov osr, y", "out null, 1", "mov y, osr", f"jmp !y, {d}", f"jmp {l}", f"{d}:")

    def runs(self):
        """isr = RB, y = N - 1 (acc clobbered)."""
        self.fa(S_RB)
        self("mput mac.pa, x", "mput mac.bias, x", "mget isr, mac.acc0", "mget y, mac.acc1")

    def done(self):
        """End of a segment (the builders below add what follows it)."""
        self("done:")

    def abandoned_exit(self):
        """An abandoned window (N - 1 = 0xFFFF): nothing to do in this phase."""
        self.runs()
        self("mov x, ~y", "jmp !x, done")

    def runs_isr(self):
        """isr = RB (acc kept)."""
        self.fa(S_RB)
        self("mput mac.rd, x", "mget isr, mac.rdq")

    def loop_tail(self, top):
        """Counter at FEAT + 30: if nonzero, decrement, isr += 1, jump to top."""
        d, c = self.lab("lt"), self.lab("lt")
        self("set y, 30", "mov y, y + crc", "mput mac.rd, y", "mput mac.pw, y", "mget y, mac.rdq",
             f"jmp !y, {d}", f"jmp y--, {c}", f"{c}: mput mac.wr, y")
        self.inc_isr()
        self(f"jmp {top}", f"{d}:")

    def cfg(self, v):
        self.const_isr(v)
        self("mput mac.cfg, isr")


def phase_a():
    g = Gen()
    # x = 0: capture from the pin; x = L + 1: the stamps are already in RAM
    # (tests), y = 127 - N
    g("start: jmp x--, tentry")
    # ---------------- capture (onchip.capture): 4 ticks per edge
    g.const_isr(TS)
    g("mput mac.pw, isr", "mov osr, isr", "out y, 7")          # y = 127
    g.const_isr(79)
    g("mov x, isr", "mov osr, null",                            # x = 79, no timeouts yet
      "wait any edge 0", "mput mac.wr, time", "mov isr, pins [1]",
      "cl: wait any edge 0 timeout", "mput mac.wr, time", "jmp y--, cl [1]", "jmp close",
      # a timeout (TIMEOUT 65531: 65,536 ticks since the last edge, and every
      # 65,536 ticks after): close if >= 48 runs (y <= 79), else count it
      "trap: out null, 1", "skip x<y", "jmp close", "jmp !osre, cl",
      "mov y, ~null", "jmp store",                              # 16 timeouts: abandoned
      "tentry: mov isr, x",
      # ---------------- close: RB = 0x37E | L, N - 1 = 126 - y
      "close: mov osr, isr", "set x, 13", "mov isr, x", "set x, 31", "in x, 5", "in osr, 1",
      "mov osr, ~null", "out x, 7", "mov y, ~y", "mov y, y + x")
    g("store:")
    g.fa(S_RB)
    g("mput mac.pw, x", "mput mac.wr, isr", "mput mac.wr, y", "mov x, ~y", "jmp !x, done",
      "mput mac.pw, isr")
    g.cfg(0x300 | CFG_B8 | 7)                                   # UA UB B8, S = 7
    # ---------------- stamps -> runs (in place, at RB)
    g.const_isr(TS)
    g("mput mac.rd, isr", "mget osr, mac.rdq")
    g.inc_isr()
    g("dif: mput mac.rd, isr", "mget x, mac.rdq", "mov x, ~x", "mov x, x + osr", "mov x, ~x",
      "mput mac.wr, x", "mget osr, mac.rdq")
    g.inc_isr()
    g("jmp y--, dif")
    # ---------------- SL: RUN over the runs with the pattern 1, 0, 1, 0 (B8)
    g("mov x, crc", "mput mac.pw, x", "mov osr, ~null", "out y, 6", "set x, 1",
      "sf: mput mac.wr, x", "jmp y--, sf")
    g.runs()
    g("mov osr, isr", "out x, 1", "mov x, x + isr", "mput mac.pa, x",   # PA = RB + L (even)
      "mov x, crc", "mput mac.pb, x", "set x, 1", "mput mac.bias, x")
    g.inc("y")
    g("mov osr, isr", "out x, 1", "jmp !x, sl0", "jmp y--, sl0", "sl0: mput mac.run, y")   # N - L terms
    g.lg8w()
    g("mov y, x")
    g.put(S_F30, "y")                                           # lg8w(SL), for now
    # ---------------- pass 1: H4 (64 quarter-octave bins at FEAT) and SH
    g("mov x, crc", "mput mac.pw, x", "mov osr, ~null", "out y, 6", "mov x, null",
      "c64: mput mac.wr, x", "jmp y--, c64")
    g.runs()
    g("set x, 1", "mput mac.bias, x",
      "p1: mput mac.rd, isr", "mov osr, isr", "out x, 1", "mput mac.mula, x",
      "mget x, mac.rdq", "mput mac.macc, x", "mput mac.log, x", "mget x, mac.lgq",
      "mov osr, x", "out null, 1", "mov x, osr", "mov x, x + crc", "mput mac.inc, x")
    g.inc_isr()
    g("jmp y--, p1")
    g.lg8w()                                                    # x = lg8w(SH)
    # f30 = sat8(128 + 2 (lg8w(SH) - lg8w(SL)))
    g("mov isr, x")
    g.get("y", S_F30)
    g("mov x, isr", "mov x, ~x", "mov x, x + y", "mov x, ~x",   # d
      "mov osr, ~null", "out y, 6", "mov x, x + y")             # d + 63
    g.inc("x")
    g("mov x, x + x", "skip !xneg", "mov x, null", "mov y, x", "mov osr, x", "out null, 8",
      "mov x, osr", "jmp !x, f30ok", "mov osr, ~null", "out y, 8", "f30ok:")
    g.put(S_F30, "y")
    # ---------------- E: the first octave with >= th runs, th = max(2, N >> 4)
    g.runs()
    g.inc("y")
    g("mov osr, y", "out null, 4", "mov y, osr", "set x, 1", "skip x<y", "set y, 2")
    g.fa(S_KB)
    g("mput mac.pw, x", "mov osr, x", "set x, 1", "mov isr, x", "in x, 8",
      "mput mac.wr, isr", "mput mac.wr, isr")                  # ONES = 0x0101, 0x0101
    g("mov x, crc", "mput mac.pa, x", "mov isr, x",
      "es: mov x, osr", "mput mac.pb, x", "set x, 1", "mput mac.bias, x", "set x, 4",
      "mput mac.run, x", "mget x, mac.acc0", "skip x<y", "jmp ef",
      "set x, 4", "mov x, x + isr", "mov isr, x", "jmp es",
      # REF: the quarter of octave E where the count reaches ceil(C[E] / 4)
      "ef: set y, 3", "mov x, x + y", "mov osr, x", "out null, 2", "mov y, osr", "mov osr, null",
      "rl: mput mac.rd, isr", "mget x, mac.rdq", "mov x, x + osr", "mov osr, x", "skip x<y",
      "jmp rf")
    g.inc_isr()
    g("jmp rl",
      # isr = FEAT + REF. Cu = H4[REF - 1 .. REF + 2] (one RUN 4)
      "rf: mov x, isr", "jmp x--, rf1", "rf1: mput mac.pa, x")
    g.fa(S_KB)
    g("mput mac.pb, x", "set x, 1", "mput mac.bias, x", "set x, 4", "mput mac.run, x",
      "mov x, ~isr", "mov x, x + crc", "mov y, x",              # y = -REF - 1
      "set x, 2", "mov x, x + y", "mov osr, x",                 # osr = 1 - REF
      "set x, 31", "mov y, y + x", "mov y, y + x", "set x, 5", "mov y, y + x")   # 66 - REF
    g.put(S_C0, "y")
    # clear FEAT .. FEAT + 82 (counters); Cu (acc0) to FEAT + 3
    g("mov x, crc", "mput mac.pw, x", "set x, 2", "mov isr, x", "set x, 18", "in x, 5",
      "mov y, isr", "mov x, null", "c83: mput mac.wr, x", "jmp y--, c83", "mget y, mac.acc0")
    g.put(3, "y")
    g("mov y, osr")
    g.put(2, "y")                                               # 1 - REF at FEAT + 2
    g.done()
    return g.finish()


def phase_b():
    g = Gen()
    g.abandoned_exit()
    # ---------------- pass 4: Su over runs with REF - 1 <= lg4 <= REF + 2 (CRC = 1 - REF)
    g.get("osr", 2)
    g.runs()
    g("mov crc, osr", "set x, 1", "mput mac.mula, x", "mput mac.bias, x",
      "p4: mput mac.rd, isr", "mget x, mac.rdq", "mput mac.log, x", "mget x, mac.lgq",
      "mov osr, x", "out null, 1", "mov x, osr", "mov x, x + crc", "mov osr, x", "out null, 2",
      "mov x, osr", "jmp x--, p4n", "mget x, mac.rdq", "mput mac.macc, x", "p4n:")
    g.inc_isr()
    g("jmp y--, p4")
    g.const_isr(FEAT)
    g("mov crc, isr")
    # ---------------- U = Su // Cu
    g("mov x, crc", "mput mac.pw, x", "mget y, mac.acc0", "mov y, ~y", "mput mac.wr, y",
      "mget y, mac.acc1", "mov y, ~y", "mput mac.wr, y")
    g.get("y", 3)
    g("mput mac.mula, y")
    g.div()
    g("set x, 3", "mov x, x + crc", "mput mac.pw, x", "mput mac.wr, isr")   # U at FEAT + 3
    # ---------------- Q = min(65535, 2^20 // U)
    g("mput mac.mula, isr", "mov x, isr", "jmp x--, q1", "q1: mov osr, x", "out null, 4",
      "mov x, osr", "jmp !x, qmax",
      "mov x, crc", "mput mac.pw, x", "mov y, ~null", "mput mac.wr, y", "set y, 16", "mov y, ~y",
      "mput mac.wr, y")
    g.div()
    g("jmp qd", "qmax: mov isr, ~null",
      "qd: set x, 2", "mov x, x + crc", "mput mac.pw, x", "mput mac.wr, isr")  # Q at FEAT + 2
    # ---------------- k = msb(N), m = top 5 bits of N, R = (16384 + m) // (2 m)
    g.runs()
    g.inc("y")
    g("mput mac.log, y", "mget x, mac.lgq", "mov osr, x", "out null, 3", "mov x, osr",
      "mov osr, y", "mov y, x")
    g.const_isr(0x381)
    g("mov x, isr", "mov x, x + y", "mov y, x")                 # CLAMP|UA|UB + k + 1
    g.put(S_KB, "y")
    g.cut()                                                     # ---- b1 | b2 (k stored)
    g.inc("y")                                                  # y = N (the cut's check left N - 1)
    g("mov x, y",
      "ml: mov osr, x", "out null, 5", "mov y, osr", "jmp !y, md", "mov osr, x", "out null, 1",
      "mov x, osr", "jmp ml",
      "md: mov y, x", "mov y, y + y", "mput mac.mula, y",
      "set y, 2", "mov y, ::y", "mov y, y + x", "mov y, ~y",
      "mov x, crc", "mput mac.pw, x", "mput mac.wr, y", "mov y, ~null", "mput mac.wr, y")
    g.div()
    g.fa(S_KB)
    g.inc("x")
    g("mput mac.pw, x", "mput mac.wr, isr")                     # R
    # ---------------- pass 5: runs as multiples of U
    g.cfg(CFG_CLAMP | CFG_UA | CFG_UB | 20)
    g.get("y", 3)
    g("mov osr, y", "out null, 12", "mov x, osr", "jmp !x, uc", "set y, 8", "mov y, ::y",
      "uc: set x, 1", "mov x, x + crc", "mput mac.pw, x", "mput mac.wr, y")   # Ucmp at FEAT + 1
    g.runs()
    g("mov x, isr", "mov x, x + y")
    g.inc("x")
    g("mov y, x", "mov x, crc", "mput mac.pw, x", "mput mac.wr, y")          # END at FEAT
    g.get("y", 2)
    g("mput mac.mula, y",
      "p5: mput mac.rd, isr", "mget x, mac.rdq", "mput mac.mul, x",
      "mov osr, x", "out null, 4", "mov x, osr",
      "set y, 1", "mov y, y + crc", "mput mac.rd, y", "mget y, mac.rdq",
      "skip x<y", "jmp p5big",
      "mget x, mac.acc1", "mov osr, x", "out null, 3", "out y, 1", "mget x, mac.res",
      "jmp !y, p5a")
    g.inc("x")
    g("p5a: jmp !x, p5m", "jmp x--, p5b",
      "p5b: mov osr, x", "out x, 3", "mov y, osr", "jmp !y, p5m", "set x, 23", "jmp p5m",
      "p5big: set x, 23",
      "p5m: mov osr, isr", "out y, 1", "jmp y--, p5v1", "set y, 8", "mov x, x + y",
      "p5v1: mov osr, x", "out x, 4", "mov x, x + crc", "set y, 16", "mov y, y + y",
      "mov y, y + y", "mov x, x + y", "mput mac.inc, x", "mput mac.inc, x",
      "mov x, osr", "jmp x--, p5n",
      "mget x, mac.acc1", "mov osr, x", "out x, 4", "mov osr, x", "out null, 3", "mov y, osr",
      "jmp !y, p5r", "mov x, ~x", "set y, 17", "mov x, x + y",
      "p5r: set y, 3", "skip x<y", "jmp p5h")
    g.fa(80, "y")
    g("mput mac.inc, y", "p5h: set y, 6", "skip x>=y", "jmp p5s")
    g.fa(80, "y")
    g.inc("y")
    g("mput mac.inc, y", "mput mac.inc, y", "mput mac.inc, y", "mput mac.inc, y", "p5s: jmp !x, p5n")
    g.fa(80, "y")
    g.inc("y")
    g.inc("y")
    g("jmp x--, p5t", "p5t: mput mac.inc, y", "jmp x--, p5t",
      "p5n:")
    g.inc_isr()
    g("mov x, crc", "mput mac.rd, x", "mget y, mac.rdq", "mov x, isr", "jmp x!=y, p5")
    # ---------------- clear the scratch words FEAT .. FEAT + 3; hand over
    g.get("y", 3)
    g.put(108, "y")                                             # U, for the host (decoder rate)
    g("mov x, crc", "mput mac.pw, x", "set y, 3", "mov x, null",
      "c4: mput mac.wr, x", "jmp y--, c4")
    g.done()
    return g.finish()


def assemble_paged(g, name, trap=None):
    """Assemble g's lines, turning each jump whose target lies in another
    64-word page into ljmp (page + jmp). A SKIP must not precede an ljmp
    (it would cancel only the page prefix)."""
    items = []                     # (label or None, body)
    for l in (l.strip() for l in g.lines):
        if not l:
            continue
        m = re.match(r"^(\w+):\s*(.*)$", l)
        lab, body = (m.group(1), m.group(2)) if m else (None, l)
        if lab:
            items.append((lab, ""))
        if body:
            items.append((None, body))
    def layout(far):
        addr, labels, at = 0, {}, []
        for k, (lab, body) in enumerate(items):
            if lab:
                labels[lab] = addr
            at.append(addr)
            if body:
                addr += 2 if k in far else 1
        return labels, at

    def jump_target(body):
        return body[4:].split("[")[0].split(",")[-1].strip()

    for _ in range(200):
        far = set()
        while True:
            labels, at = layout(far)
            new = {k for k, (lab, body) in enumerate(items) if body.startswith("jmp ")
                   and labels[jump_target(body)] >> 6 != at[k] >> 6} | far
            if new == far:
                break
            far = new
        bad = [k for k in sorted(far) if k > 0 and items[k - 1][1].startswith("skip")]
        if not bad:
            break
        k = bad[0]
        if jump_target(items[k][1]).startswith("_fa"):   # the near hop itself crosses a page
            items.insert(k - 1, (None, "nop"))
            continue
        a, b = f"_fa{len(items)}", f"_fb{len(items)}"
        items[k:k + 1] = [(None, f"jmp {a}"), (None, f"jmp {b}"), (a, ""), items[k], (b, "")]
    else:
        raise RuntimeError("layout did not converge")
    text = [f".program {name}"] + ([f".trap {trap}"] if trap else [])
    prev = ""
    for k, (lab, body) in enumerate(items):
        if lab:
            text.append(f"{lab}:")
        if body:
            if k in far:
                assert not prev.startswith("skip"), body
                body = "l" + body
            text.append("    " + body)
            prev = body
    return "\n".join(text) + "\n"


def phase_c():
    g = Gen()
    g.abandoned_exit()
    # sentinels (0) below the runs, for the j - 2 / j - 3 neighbours
    g("mov x, isr", "jmp x--, z1", "z1: jmp x--, z2", "z2: mput mac.pw, x", "mov x, null",
      "mput mac.wr, x", "mput mac.wr, x")
    g.put(30, "y")                                              # loop counter: N - 1
    g("mov y, null")
    g.put(31, "y")                                              # sigma (no previous run): 0
    # acc = c0 + 64 (read with mget acc0)
    g.get("y", S_C0)
    g("set x, 1", "mput mac.mula, x", "mput mac.mul, y")
    g.runs_isr()
    # ---------------- pass 3 (counts are pre-scaled by 2^s: one shift normalises all)
    g("p3: mput mac.rd, isr", "mget x, mac.rdq", "mput mac.log, x",
      "mget x, mac.lgq", "mov osr, x", "out null, 1", "mget x, mac.acc0", "mov x, x + osr",
      "mov osr, x", "out y, 6", "mov x, osr", "jmp !x, p3g", "jmp x--, h1",
      "h1: jmp !x, h2", "set y, 31",
      "h2: set x, 22", "skip x>=y", "mov y, x", "mov osr, y", "out null, 1", "mov y, osr",
      "mov osr, isr", "out x, 1", "jmp x--, h3", "set x, 12", "mov x, x + y", "jmp h4",
      "h3: mov x, y",
      "h4: mov x, x + crc", "mput mac.inc, x", "mput mac.inc, x",                # HIST x2
      "mov osr, y", "out null, 1", "mov y, osr", "set x, 3", "skip x>=y", "mov y, x",   # cb
      "set x, 31", "mov x, x + crc", "mput mac.rd, x", "mput mac.pw, x", "mget x, mac.rdq",
      "mov osr, y")
    g.inc("y")
    g("mput mac.wr, y", "mov y, osr", "jmp !x, same", "jmp x--, pp",
      "pp: mov x, x + x", "mov x, x + x", "mov x, x + y", "jmp !x, ss",
      "pa: mov osr, isr", "out y, 1", "jmp !y, pv0", "set y, 16", "mov x, x + y",
      "pv0: mov x, x + crc", "set y, 16", "mov y, y + y", "mov x, x + y",
      "mput mac.inc, x", "mput mac.inc, x", "mput mac.inc, x", "mput mac.inc, x",     # PAIR x4
      "jmp same",
      "ss: set y, 29", "mov y, y + crc", "mput mac.inc, y", "jmp pa",
      "p3g: set y, 15", "set x, 24", "mov x, x + crc", "gl: mput mac.inc, x", "jmp y--, gl",  # G x16
      "set x, 31", "mov x, x + crc", "mput mac.pw, x", "mov x, null", "mput mac.wr, x",
      # SAME: |LOG r_j - LOG r_(j-2)| <= 1
      "same: mget y, mac.lgq", "mov x, isr", "jmp x--, s1", "s1: jmp x--, s2", "s2: mput mac.rd, x",
      "mget x, mac.rdq", "mput mac.log, x", "mget x, mac.lgq", "jmp x--, s3",
      "s3: mov y, ~y", "mov x, x + y", "mov x, ~x", "set y, 3", "skip x<y", "jmp p3n",
      "mov osr, isr", "out x, 1", "mov x, ~x", "set y, 29", "mov x, x + y", "mov x, x + crc",
      "mput mac.inc, x", "mput mac.inc, x",                                        # SAME x2
      "p3n:")
    g.loop_tail("p3")
    g.cut()                                                     # ---- c1 | c2 + c3
    # ---------------- PER: P_j = lg8w(r_(j-1) + r_j), j >= 1, stored at j - 1; compare with P_(j-2)
    g.cfg(CFG_UA | CFG_UB | 7)
    g.runs()
    g("jmp y--, pr0", "pr0: mov x, y")
    g.put(30, "y")
    g.inc_isr()
    g("set x, 1", "mput mac.mula, x",
      "pl: mov x, isr", "jmp x--, pl1", "pl1: mput mac.rd, x", "mget x, mac.rdq", "mput mac.mul, x",
      "mput mac.rd, isr", "mget x, mac.rdq", "mput mac.macc, x")
    g.lg8w()
    g("mov y, isr", "jmp y--, pl2", "pl2: mput mac.pw, y", "mput mac.wr, x", "jmp y--, pl3",
      "pl3: jmp y--, pl4", "pl4: mput mac.rd, y", "mget y, mac.rdq",
      "jmp y--, pl5", "pl5: mov x, ~x", "mov x, x + y", "mov x, ~x",             # P_j - P_(j-2) + 1
      "set y, 3", "skip x<y", "jmp pln",
      "mov osr, isr", "out x, 1", "set y, 25", "mov x, x + y", "mov x, x + crc",
      "mput mac.inc, x", "mput mac.inc, x",                                         # PER x2
      "pln:")
    g.loop_tail("pl")
    # ---------------- normalise: f = sat8((c R) >> (k + 1)) in place (f82: >> (k + 4))
    g.get("y", S_KB)
    g("mput mac.cfg, y", "mov x, crc", "mput mac.pa, x", "mput mac.pw, x")
    g.fa(S_KB)
    g.inc("x")
    g("mov osr, x", "set x, 1", "mov isr, x", "set y, 27", "mov x, y", "mov x, x + y",
      "mov x, x + y",
      "nl: mov y, osr", "mput mac.pb, y", "mput mac.bias, isr", "mput mac.run, isr",
      "mget y, mac.res", "mput mac.wr, y", "jmp x--, nl")
    g.get("y", S_KB)
    g("set x, 3", "mov y, y + x", "mput mac.cfg, y", "mov y, osr", "mput mac.pb, y",
      "mput mac.bias, isr", "mput mac.run, isr", "mget y, mac.res", "mput mac.wr, y")
    # f30, f31 = N >> 2
    g.get("y", S_F30)
    g("set x, 30", "mov x, x + crc", "mput mac.pw, x", "mput mac.wr, y")
    g.runs()
    g.inc("y")
    g("mov osr, y", "out null, 2", "mov y, osr", "mput mac.wr, y")
    g.done()
    return g.finish()


def phase_d():
    g = Gen()
    g.runs()
    g("mov x, ~y", "jmp !x, aband",
      # the threshold for this window (t for 128 runs, else t_short) to FEAT + 108
      "mov x, y", "mov osr, ~null", "out y, 7", "jmp x!=y, short")
    g.get("x", -8)
    g("mov osr, x", "out y, 8", "jmp thr0", "short:")
    g.get("x", -8)
    g("mov osr, x", "out null, 8", "mov y, osr", "thr0:")
    g.put(108, "y")
    # ---------------- inference: 16 hidden (A8 weights, CLAMP, S1), 7 int32 logits
    g.get("y", -10)
    g.const_isr(CFG_A8 | CFG_UB | CFG_CLAMP)
    g("mov x, isr", "mov x, x + y", "mput mac.cfg, x", "mov x, null", "mput mac.pa, x")
    g.fa(80)
    g("set y, 3", "mov x, x + y", "mput mac.pw, x")
    g.const_isr(83)
    g("set y, 15",
      "hl: mov x, crc", "mput mac.pb, x", "mput mac.bias, x", "mput mac.run, isr",
      "mget x, mac.res", "mput mac.wr, x", "jmp y--, hl")
    g("set x, 16", "mov isr, x", "mov x, crc", "mput mac.pw, x")
    g.fa(80)
    g("set y, 3", "mov x, x + y", "mov osr, x", "set y, 6",
      "ol: mov x, osr", "mput mac.pb, x", "mput mac.bias, isr", "mput mac.run, isr",
      "mget x, mac.acc0", "mput mac.wr, x", "mget x, mac.acc1", "mput mac.wr, x", "jmp y--, ol")
    # ---------------- argmax (two passes: best; then best excluding it), int32 compare
    g("mov y, null")
    g.put(31, "y")                                              # skip: none
    g("mov y, crc")
    g.put(30, "y")                                              # best = class 0
    g("am0: set y, 1", "mov y, ::y", "mov osr, y", "mov isr, crc",
      "am: set x, 31", "mov x, x + crc", "mput mac.rd, x", "mget y, mac.rdq", "mov x, isr",
      "jmp x!=y, am1", "jmp amn",
      "am1: set x, 30", "mov x, x + crc", "mput mac.rd, x", "mget x, mac.rdq", "mput mac.pa, x",
      "mput mac.bias, x", "mget x, mac.acc1", "mov x, x + osr", "mput mac.pa, isr",
      "mput mac.bias, isr", "mget y, mac.acc1", "mov y, y + osr", "skip x<y", "jmp am2",
      "jmp amy", "am2: jmp x!=y, amn", "mget y, mac.acc0", "set x, 30", "mov x, x + crc",
      "mput mac.rd, x", "mget x, mac.rdq", "mput mac.pa, x", "mput mac.bias, x",
      "mget x, mac.acc0", "skip x<y", "jmp amn",
      "amy: set x, 30", "mov x, x + crc", "mput mac.pw, x", "mput mac.wr, isr",
      "amn: set x, 2", "mov x, x + isr", "mov isr, x", "set y, 14", "mov y, y + crc",
      "jmp x!=y, am")
    # after pass 1 (skip = 0): skip = best, best = the other of classes 0 / 1; pass 2
    g("set x, 31", "mov x, x + crc", "mput mac.rd, x", "mget y, mac.rdq", "jmp !y, am3", "jmp am4",
      "am3: set x, 30", "mov x, x + crc", "mput mac.rd, x", "mget y, mac.rdq", "set x, 31",
      "mov x, x + crc", "mput mac.pw, x", "mput mac.wr, y", "mov x, crc", "jmp x!=y, am5",
      "set x, 2", "mov x, x + crc", "am5: mov y, x", "set x, 30", "mov x, x + crc",
      "mput mac.pw, x", "mput mac.wr, y", "jmp am0")
    # margin = sat8((z1 - z2) >> S_out): acc = l1 - l2 + 4 * 0x4000 * (h1 - h2)
    g("am4:")
    g.get("y", -9)
    g.const_isr(CFG_UB | CFG_CLAMP)
    g("mov x, isr", "mov x, x + y", "mput mac.cfg, x",
      "set x, 30", "mov x, x + crc", "mput mac.rd, x", "mget x, mac.rdq", "mput mac.pa, x",
      "mput mac.bias, x", "mget y, mac.acc1", "mget osr, mac.acc0",              # z2
      "set x, 31", "mov x, x + crc", "mput mac.rd, x", "mget x, mac.rdq", "mput mac.pa, x",
      "mput mac.bias, x", "mget x, mac.acc1", "mov y, ~y", "mov x, x + y")       # z1
    g.inc("x")
    g("mov isr, x", "mget y, mac.acc0", "set x, 1", "mput mac.mula, x", "mput mac.mul, y",
      "mov x, ~null", "mput mac.mula, x", "mov y, osr", "mput mac.macc, y",
      "set x, 2", "mov x, ::x", "mput mac.mula, x", "mput mac.macc, isr", "mput mac.macc, isr",
      "mput mac.macc, isr", "mput mac.macc, isr", "mget x, mac.res",
      "set y, 14", "mov y, y + crc", "mput mac.pw, y", "mput mac.wr, x",          # margin at F + 14
      "set x, 31", "mov x, x + crc", "mput mac.rd, x", "mget x, mac.rdq",
      "mov y, crc", "mov y, ~y", "mov x, x + y")
    g.inc("x")
    g("mov osr, x", "out null, 1", "mov isr, osr")              # isr = class
    g.get("y", -6)
    g("mov x, isr", "jmp x!=y, an1", "jmp nosure")
    g("an1:")
    g.get("y", 108)
    g(      "set x, 14", "mov x, x + crc", "mput mac.rd, x", "mget x, mac.rdq",
      "skip x>=y", "jmp nosure", "mov y, isr", "jmp ans",
      "aband: set y, 8", "jmp ans",                             # abandoned: 8 (round 9's vote)
      "nosure: set y, 7",
      "ans: mov osr, y")
    g.get("isr", S_W)
    g.fa(96)
    g("set y, 3", "mov x, x + y", "mov x, x + isr", "mput mac.pw, x", "mov y, osr",
      "mput mac.wr, y", "mov x, isr")
    g.inc("x")
    g("mov y, x")
    g.put(S_W, "y")
    g.cut(abandoned=False)                                      # ---- d1 | vote
    # ---------------- vote (after K windows): histogram of the K answers (FEAT .. FEAT + 8: classes,
    # 7 not sure, 8 abandoned), then round 9's rule V9 (ROUND9.md; round 7's L1 + one case): the wire
    # answers with a class when every window that answers names it (abstaining or abandoned windows
    # do not count against) and either at least 2 do, or exactly 1 does and no window is "not sure"
    # (the others were abandoned); onchip.vote
    g.fa(S_W)
    g("mput mac.rd, x", "mput mac.pw, x", "mget y, mac.rdq")
    g.get("x", -7)
    g("jmp x!=y, done", "mov x, null", "mput mac.wr, x",          # K windows: S_W = 0 for the next wire
      "mov isr, y", "mov y, crc", "mput mac.pw, y", "set y, 8", "vz: mput mac.wr, x", "jmp y--, vz")
    g.fa(96)
    g("set y, 3", "mov x, x + y", "mov osr, x", "mov y, isr",   # y = K
      "jmp y--, vh", "vh: mov x, osr", "mov x, x + y", "mput mac.rd, x", "mget x, mac.rdq",
      "mov x, x + crc", "mput mac.inc, x", "jmp y--, vh",
      # the MAC sums the bins 0-6 as they are read (A = 1; BIAS 1 clears the accumulator)
      "set x, 1", "mput mac.mula, x", "mput mac.bias, x",
      "set x, 6", "mov isr, x", "mov y, null", "set x, 7", "mov osr, x",
      "vb: mov x, isr", "mov x, x + crc", "mput mac.rd, x", "mget x, mac.rdq", "mput mac.macc, x", "skip x<y",
      "jmp vbu", "jmp vbn", "vbu: mov y, x", "mov osr, isr",
      "vbn: mov x, isr", "jmp x--, vbc", "jmp vbd", "vbc: mov isr, x", "jmp vb",
      "vbd: mov isr, y",
      # every answering window agrees: the best class's count is all the answers
      "mget x, mac.acc0", "jmp x!=y, vns",
      # and at least 1 answers (y = the best count)
      "jmp !y, vns",
      # and at least 2 answer
      "jmp y--, v1", "v1: jmp y--, vok",
      # or exactly 1 answers and no window is "not sure" (bin 7 empty)
      "set x, 7", "mov x, x + crc", "mput mac.rd, x", "mget x, mac.rdq", "jmp !x, vok",
      "vns: set x, 7", "mov osr, x", "vok:")
    g.get("y", -7)
    g("mov x, isr", "mov isr, y", "in x, 4", "mov x, osr", "in x, 4", "push",
      "set flag, 7")
    g.done()
    return g.finish()


SEGMENTS = ["a", "b1", "b2", "c1", "c23", "d1", "vote"]


def segments():
    """{name: lines} of the seven segments, labels prefixed with the name."""
    segs = phase_a() + phase_b() + phase_c() + phase_d()
    assert len(segs) == len(SEGMENTS)
    return {n: prefix(lines, n) for n, lines in zip(SEGMENTS, segs)}


def prefix(lines, p):
    """Rename every label the lines define to p_label (and the jumps to them)."""
    defined = {m.group(1) for m in (re.match(r"^\s*(\w+):", l) for l in lines) if m}

    def ren(l):
        m = re.match(r"^(\s*)(\w+):(.*)$", l)
        if m and m.group(2) in defined:
            l = f"{m.group(1)}{p}_{m.group(2)}:{m.group(3)}"
        body = l.split(":", 1)[1] if m else l
        head = l[:len(l) - len(body)]
        t = body.strip()
        if t.startswith("jmp "):
            tgt = t[4:].split("[")[0].split(",")[-1].strip()
            if tgt in defined:
                body = re.sub(rf"\b{tgt}\b(?=\s*(\[|$))", f"{p}_{tgt}", body)
        return head + body
    return [ren(l) for l in lines]


class _Lines:
    def __init__(self, lines):
        self.lines = lines


# ----- host mode: each segment a program of its own on engine 0 -----

def source(name):
    lines = segments()[name] + ["set flag, 6", "halt: jmp halt"]
    return assemble_paged(_Lines(lines), f"rec_{name}", trap="a_trap" if name == "a" else None)


def program(name):
    return assemble(source(name))


# ----- chip mode: three programs, the MAC handed on by GIVE -----
# Hand-over: the owner runs `set x, n` / `mput mac.give, x` / `set flag, k`;
# the receiver waits `wait 1 flag, k`. Flags: 0 E0 -> E1, 1 E1 -> E2,
# 2 E2 -> E1, 3 E1 -> E0 (next window).
CHIP = {0: ["a", "b1"], 1: ["b2", "c1", "vote"], 2: ["c23", "d1"]}


def chip_lines(engine, ids=(0, 1, 2)):
    """Engine `engine`'s program; ids maps logical engines 0-2 to the chip's."""
    s = segments()
    e0, e1, e2 = ids

    def give(n, k):
        return [f"set x, {n}", "mput mac.give, x", f"set flag, {k}"]
    if engine == 0:
        return (s["a"] + s["b1"] + give(e1, 0)
                + ["wait 1 flag, 3", "set x, 0", "jmp a_start"])
    # Each segment starts with X = Y = 0, as in host mode (the host loads
    # them); a hand-over leaves the receiving engine's number in X (and, on
    # engine 2 from the second window, the last window's Y), so clear them.
    # With engine 2 emulated on engine 0 that number is 0 and the program is
    # reloaded, which hid this until the stage-4 merge ran three engines.
    if engine == 1:
        return (["top: wait 1 flag, 0"] + s["b2"] + s["c1"] + give(e2, 1)
                + ["wait 1 flag, 2", "set x, 0"] + s["vote"] + give(e0, 3) + ["jmp top"])
    return (["top: wait 1 flag, 1", "set x, 0", "set y, 0"] + s["c23"] + s["d1"] + give(e1, 2)
            + ["jmp top"])


def chip_source(engine, ids=(0, 1, 2)):
    return assemble_paged(_Lines(chip_lines(engine, ids)), f"rec_e{engine}",
                          trap="a_trap" if engine == 0 else None)


def chip_program(engine, ids=(0, 1, 2)):
    return assemble(chip_source(engine, ids))


# ----- host side: loading and sequencing the phases -----

class Host:
    """Drives the recogniser through a register bus: write(addr, data),
    read(addr) and run(clocks) (each bus operation takes one clock).
    Engine 0 owns the MAC and runs the phases; engine 1 is left alone (the
    decoder runs there). pin: engine 0's capture input pin (0-15)."""

    def __init__(self, write, read, run, pin=8, clkdiv=0, pre=None):
        self.write, self.read, self.run, self.pre = write, read, run, pre
        self.pin, self.clkdiv = pin, clkdiv
        self.progs = {n: program(n) for n in SEGMENTS}
        self.cycles = {}
        self.poll = 64        # clocks between the host's polls of FLAGS

    def load_model(self, ram):
        self.write(0x68, 0)
        for w in ram[:FEAT]:
            self.write(0x69, w)
        self.write(0x68, FEAT + S_W)
        self.write(0x69, 0)
        self.write(0x7A, 4)                       # MAC_CTRL: EN, owner engine 0

    def phase(self, name, x=0, y=0, timeout=2_000_000):
        """Load phase `name` into engine 0, start it, wait for flag 0. Returns
        the clocks it ran."""
        p = self.progs[name]
        en1 = self.read(0x60) & 2
        self.write(0x60, en1)                     # engine 0 off (engine 1 as it was)
        self.write(0x70, 1)                       # IMEM_SEL: engine 0 only
        for page in range(0, len(p.code), 64):
            self.write(0x71, page >> 6)
            for a, w in enumerate(p.code[page:page + 64]):
                self.write(a, w)
        self.write(0x71, 0)
        self.write(0x70, 3)
        b = 0x40
        for off, v in ((0, self.clkdiv), (1, p.prog_reg(0)), (6, p.trap_reg()), (2, self.pin << 12),
                       (3, self.pin << 12), (4, 0x0002), (5, TRAP_TIMEOUT), (8, FEAT), (9, x), (10, y)):
            self.write(b + off, v)
        self.write(0x6D, 0x40)                    # clear flag 6
        self.write(0x60, en1 | 1 | 1 << 4)        # restart + enable engine 0
        n = 0
        while not self.read(0x61) & 0x40:
            self.run(self.poll)
            n += self.poll
            if n > timeout:
                raise TimeoutError(f"phase {name}")
        self.cycles[name] = self.cycles.get(name, 0) + n
        return n

    def window_from_stamps(self, L, stamps):
        """One window from preloaded stamps (the test entry of phase a)."""
        self.write(0x68, TS)
        for t in stamps:
            self.write(0x69, t)
        n = len(stamps) - 1
        for name in SEGMENTS:
            self.phase(name, x=L + 1 if name == "a" else 0, y=(127 - n) & 0xFFFF)

    def read_ram(self, a):
        """A packet RAM word over the bus (RAM_ADDR, the pre-read, RAM_DATA)."""
        self.write(0x68, a)
        self.pre(0x69)
        return self.read(0x69)

    def window(self):
        """One window captured from the pin. self.unit: its unit U (about one
        bit of an NRZ signal, in ticks), when the host can read the RAM."""
        for name in SEGMENTS:
            self.phase(name)
            if name == "b2" and self.pre:
                self.unit = self.read_ram(FEAT + 108)

    def result(self):
        """The result word in engine 0's RX FIFO, or None (flag 7)."""
        if not self.read(0x61) & 0x80:
            return None
        self.write(0x6D, 0x80)
        return self.read(0x4F)


def model_host(core, pins=lambda: 0):
    """A Host on the reference model (sw/pemu/model.py Core)."""
    def write(a, d):
        core.clock(ui_in=pins() >> 8, uio_in=pins() & 255, we=True, addr=a, wdata=d)

    def read(a):
        return core.read(a)

    def run(n):
        for _ in range(n):
            core.clock(ui_in=pins() >> 8, uio_in=pins() & 255)
    return Host(write, read, run)


class ChipHost(Host):
    """Chip mode: the three programs, the MAC handed on by GIVE (flags 0-3).
    With three engines (after stage 4) each program sits in its own engine.
    With two (`engines` = 2), "engine 2" is emulated on engine 0: its program
    is loaded there when engine 1 hands over (engine 0 is idle then, waiting
    for flag 3), and engine 0's program again for the next window. This
    exercises every GIVE, flag and segment boundary but not the concurrency."""

    def __init__(self, *a, engines=2, **k):
        super().__init__(*a, **k)
        self.engines = engines
        self.ids = (0, 1, 2) if engines == 3 else (0, 1, 0)
        self.chip = {e: chip_program(e, self.ids) for e in range(3)}

    def _load(self, engine, prog, x=0, y=0):
        assert engine < 2 or self.engines == 3
        self.write(0x70, 1 << engine)
        for page in range(0, len(prog.code), 64):
            self.write(0x71, page >> 6)
            for a, w in enumerate(prog.code[page:page + 64]):
                self.write(a, w)
        self.write(0x71, 0)
        self.write(0x70, 3)
        if engine == 2:
            self.write(0x78, 1)                   # BANK.ENG: 0x40 block = engine 2 (stage 4)
        b = 0x40 if engine != 1 else 0x50
        for off, v in ((0, self.clkdiv), (1, prog.prog_reg(0)), (6, prog.trap_reg()), (2, self.pin << 12),
                       (3, self.pin << 12), (4, 0x0002), (5, TRAP_TIMEOUT), (8, FEAT), (9, x), (10, y)):
            self.write(b + off, v)
        if engine == 2:
            self.write(0x78, 0)

    def window_from_stamps(self, L, stamps, timeout=3_000_000):
        self.write(0x68, TS)
        for t in stamps:
            self.write(0x69, t)
        n = len(stamps) - 1
        self.write(0x60, 0)
        self.write(0x6D, 0x0F)                    # hand-over flags clear
        self.write(0x7A, 4)                       # MAC_CTRL: EN, owner engine 0
        self._load(0, self.chip[0], x=L + 1, y=(127 - n) & 0xFFFF)
        self._load(1, self.chip[1])
        if self.engines == 3:
            self._load(2, self.chip[2])
            self.write(0x79, 1 | 1 << 4)          # CTRL2: enable + restart engine 2 (stage 4)
        self.write(0x60, 3 | 3 << 4)              # restart + enable engines 0 and 1
        clocks, swapped, away = 0, False, False
        while not self.read(0x61) & 8:            # flag 3: engine 1 gave the MAC back to engine 0
            if self.engines == 3:
                # engine 0 waits for flag 3 itself and clears it at once, so
                # the host may never see it: the window is also done when the
                # MAC, handed away from engine 0, is back (the vote's GIVE
                # waits for its last RAM write)
                if self.read(0x7A) & 3:
                    away = True
                elif away:
                    break
            if self.engines == 2 and not swapped and self.read(0x61) & 2:
                self.write(0x60, 2)               # engine 0 off: load "engine 2" there
                self._load(0, self.chip[2])
                self.write(0x60, 3 | 1 << 4)
                swapped = True
            self.run(self.poll)
            clocks += self.poll
            if clocks > timeout:
                raise TimeoutError("chip window")
        self.cycles["chip"] = self.cycles.get("chip", 0) + clocks
        return clocks

    def result(self):
        if not self.read(0x61) & 0x80:
            return None
        self.write(0x6D, 0x80)
        return self.read(0x5F)                    # the vote runs on engine 1
