"""Target specifications for the superoptimiser.

A spec says what a correct program does, independently of any program:
which configuration fields the host may not choose (`fixed`), the test
environments used to start the search, a generator of random environments
(counterexample search), environments with SYMBOLIC data used for the
bounded all-inputs check, and `constraint(trace, env, g)`, a quantifier-free
z3 formula over the observed trace (`g` holds spec-level constants the
search may also choose, e.g. a timestamp offset).

Each spec formalises the shipped program's header comment. The serial-TX
and ws2812 specs encode the shipped program's EXACT waveform (bit times,
pulse widths) with at most 3 ticks of start latency, not the protocol's
tolerance window (uart_tx: as formal/prog/uart_tx_spec.v); so "minimal"
means minimal for that exact waveform. The edge / interval specs bound
the edge spacing (>= 3 / >= 6 ticks) and the push latency, and assume the
RX FIFO is drained.
"""

import random

import z3

from engine import Env

P = 8   # observed output pin (uo_out[0]); every base field is free, so the pin number is immaterial
Q = 8   # observed input pin (ui_in[0])


def _bitof(word, b):
    if z3.is_expr(word):
        return z3.Extract(b, b, word) == 1
    return z3.BoolVal(bool(word >> b & 1))


def _eq(line_t, level):
    """line_t (Bool) equals level (python bool or z3 Bool)."""
    if isinstance(level, bool):
        return line_t if level else z3.Not(line_t)
    return line_t == level


class Spec:
    name = "?"
    fixed = {}
    globals_ = {}       # name -> width: spec constants chosen with the program
    hand = None         # shipped program name (sw/programs/<hand>.pasm)

    def __init__(self):
        self.g = {n: z3.BitVec(f"g_{n}", w) for n, w in self.globals_.items()}

    drives = True       # False: the program may not write any pin at all

    def common(self, tr):
        # the PC stays inside the program, and no pin but the signal pin P
        # is ever written (a program may not disturb pins it does not own)
        cs = list(tr.valid) + [z3.Not(s) for s in tr.stray]
        if not self.drives:
            cs += [z3.Not(w) for w in tr.pwrite]
        return z3.And(*cs)


# ---------------------------------------------------------------- serial TX

class SerialTx(Spec):
    """A byte-per-word serial transmitter: frames of `slots` bit slots of BIT
    ticks, the byte in the low 8 bits of each TX word (upper 8 bits are
    garbage and must be ignored), frames in order. Frame i starts at s_i with
        a_i <= s_i <= a_i + L                  (word visible at tick a_i), or
        s_{i-1} + FRAME <= s_i <= ... + L      (back to back)
    i.e. a frame starts within L ticks of being both available and allowed.
    Between frames the line is at its idle level for exactly as long as
    that requires; inside a frame it follows `level(byte, offset)` exactly."""
    L = 3
    BIT = 8
    FRAME = 80
    idle = True

    def level(self, word, o):
        raise NotImplementedError

    def constraint(self, tr, env, g):
        line, T, fr = tr.line, env.T, env.tx

        def rec(i, prev_end):
            if prev_end >= T:
                return z3.BoolVal(True)
            if i == len(fr):
                return z3.And(*[_eq(line[t], self.idle) for t in range(prev_end, T)])
            a, word = fr[i]
            lo = max(a, prev_end)
            opts = []
            for s in range(lo, lo + self.L + 1):
                cs = [_eq(line[t], self.idle) for t in range(prev_end, min(s, T))]
                if s >= T:
                    opts.append(z3.And(*cs))
                    break
                for t in range(s, min(s + self.FRAME, T)):
                    cs.append(_eq(line[t], self.level(word, t - s)))
                cs.append(rec(i + 1, s + self.FRAME))
                opts.append(z3.And(*cs))
            return z3.Or(*opts)
        return z3.And(self.common(tr), rec(0, 0))

    def env(self, T, tx):
        return Env(T, tx=tx, line0=int(self.idle))

    def initial_envs(self):
        return [self.env(self.FRAME + 12, [(2, 0x9A35)]),
                self.env(2 * self.FRAME + 12, [(0, 0x51CA), (5, 0xE703)])]

    def random_env(self, rng):
        n = rng.randint(1, 3)
        tx, a = [], rng.randrange(0, 6)
        for _ in range(n):
            tx.append((a, rng.randrange(65536)))
            a += rng.choice([1, 2, rng.randrange(self.FRAME + 20)])
        T = max(a, 0) + self.FRAME * n + rng.randrange(20)
        T = min(T, 3 * self.FRAME + 30)
        return self.env(T, [(x, w) for x, w in tx if x < T])

    def symbolic_envs(self):
        """All 2^16 x 2^16 pairs of words, pushed: both at once (back to back),
        the second mid-frame, and the second just after the first frame ends."""
        F = self.FRAME
        out = []
        for gap in (0, 1, F // 2, F - 1, F, F + 3, F + 10):
            w0, w1 = z3.BitVec(f"w0_{gap}", 16), z3.BitVec(f"w1_{gap}", 16)
            out.append(self.env(2 * F + gap + 16, [(1, w0), (1 + gap, w1)]))
        for a in range(0, 4):
            out.append(self.env(F + a + 12, [(a, z3.BitVec(f"w_{a}", 16))]))
        return out


class UartTx(SerialTx):
    """8N1 UART, LSB first, 8 ticks per bit, idle high (sw/programs/uart_tx.pasm;
    formal/prog/uart_tx_spec.v): start bit low, 8 data bits, stop bit high
    for at least 8 ticks; a frame starts within 3 ticks of its word."""
    name = "uart_tx"
    hand = "uart_tx"
    BIT, FRAME, idle = 8, 80, True

    def level(self, word, o):
        slot = o // 8
        if slot == 0:
            return False
        if slot <= 8:
            return _bitof(word, slot - 1)
        return True


class IrdaTx(SerialTx):
    """IrDA SIR (sw/programs/irda_tx.pasm): UART framing at 16 ticks per bit,
    each 0 bit (and the start bit) a 3-tick flash at the start of its slot,
    a 1 bit and the stop bit dark; the line idles dark; the first flash
    within L ticks (the shipped program takes 3)."""
    name = "irda_tx"
    hand = "irda_tx"
    BIT, FRAME, idle = 16, 160, False

    def __init__(self, L=3):
        super().__init__()
        self.L = L
        if L != 3:
            self.name = f"irda_tx_L{L}"

    def level(self, word, o):
        slot, off = o // 16, o % 16
        if off >= 3 or slot > 8:
            return False
        if slot == 0:
            return True
        return z3.Not(_bitof(word, slot - 1))


# ---------------------------------------------------------------- WS2812

class Ws2812(Spec):
    """WS2812 (sw/programs/ws2812.pasm): one GRB byte per TX word in bits
    [15:8] (bits [7:0] garbage), MSB first, 10 ticks per bit: a 1 is high
    6 / low 4, a 0 is high 3 / low 7 (the waveform from 2026-12-09 until the
    spec audit, docs/spec-audit.md, which made a 1 high 6 / low 5 to meet
    the WS2812B V5 T1L minimum: this spec and --hand describe that earlier
    waveform; the 4-word minimality result in RESULTS.txt is for the
    7/3, 2/8 one before it). Bits of available words follow each
    other with no gap; when the FIFO is empty the line is low (that latches
    the LEDs). A word's first bit goes high within L = 3 ticks of the word
    being visible, or exactly 10 ticks after the previous bit if it was
    already there."""
    name = "ws2812"
    hand = "ws2812"
    L = 3
    fixed = {}

    def constraint(self, tr, env, g):
        line, T, fr = tr.line, env.T, env.tx

        def rec(i, prev_end):
            if prev_end >= T:
                return z3.BoolVal(True)
            if i == len(fr):
                return z3.And(*[z3.Not(line[t]) for t in range(prev_end, T)])
            a, word = fr[i]
            lo = max(a, prev_end)
            opts = []
            for s in range(lo, max(a + self.L, prev_end) + 1):
                cs = [z3.Not(line[t]) for t in range(prev_end, min(s, T))]
                if s >= T:
                    opts.append(z3.And(*cs))
                    break
                for t in range(s, min(s + 80, T)):
                    j, o = (t - s) // 10, (t - s) % 10
                    b = _bitof(word, 15 - j)
                    cs.append(line[t] == z3.Or(z3.BoolVal(o < 3), z3.And(b, z3.BoolVal(o < 6))))
                cs.append(rec(i + 1, s + 80))
                opts.append(z3.And(*cs))
            return z3.Or(*opts)
        return z3.And(self.common(tr), rec(0, 0))

    def env(self, T, tx):
        return Env(T, tx=tx, line0=0)

    def initial_envs(self):
        return [self.env(100, [(0, 0xA5C3)]), self.env(190, [(0, 0x3C11), (1, 0xC6FE)])]

    def random_env(self, rng):
        n = rng.randint(1, 3)
        tx, a = [], rng.randrange(0, 4)
        for _ in range(n):
            tx.append((a, rng.randrange(65536)))
            a += rng.choice([1, 2, rng.randrange(100)])
        T = min(a + 80 * n + rng.randrange(20), 280)
        return self.env(T, [(x, w) for x, w in tx if x < T])

    def symbolic_envs(self):
        out = []
        for gap in (0, 1, 40, 76, 77, 78, 79, 80, 85):
            out.append(self.env(170 + gap, [(0, z3.BitVec(f"a{gap}", 16)),
                                            (gap, z3.BitVec(f"b{gap}", 16))]))
        for a in range(4):
            out.append(self.env(a + 92, [(a, z3.BitVec(f"c{a}", 16))]))
        return out


# ---------------------------------------------------------------- input timing

def _sym_wave(name, T, quiet_end, spacing, pred=None):
    """A symbolic input waveform of T ticks with every pair of edges at least
    `spacing` ticks apart, no edge at tick 0 and none in the last
    `quiet_end` ticks. Returns (q list of Bools, constraints)."""
    q = [z3.Bool(f"{name}_{t}") for t in range(T)]
    cons = []
    ch = [z3.BoolVal(False)] + [q[t] != q[t - 1] for t in range(1, T)]
    for t in range(1, T):
        for d in range(1, spacing):
            if t + d < T:
                cons.append(z3.Not(z3.And(ch[t], ch[t + d])))
        if t >= T - quiet_end:
            cons.append(z3.Not(ch[t]))
    return q, cons


class EdgeStamp(Spec):
    """Edge timestamps (sw/programs/edge_stamp.pasm): for every edge of the
    input, push TIME + c (c a constant the search picks; the shipped program
    has c = 1), in order, one word per edge, each within LAT = 2 ticks of
    its edge (so before the next edge; the shipped program takes 1).
    Edges are at least 3 ticks apart (as for the shipped program).
    first_rising=True: as shipped, counting starts at the first rising edge
    (an initial falling edge is not stamped), so words alternate rising,
    falling. first_rising=False: every edge is stamped."""
    hand = "edge_stamp"
    globals_ = {"c": 16}
    drives = False
    SPACING = 3
    LAT = 2     # each edge's word is pushed within LAT ticks (shipped: 1)

    def __init__(self, first_rising=True):
        self.first_rising = first_rising
        self.name = "edge_stamp" if first_rising else "edge_stamp_any"
        super().__init__()

    def counted(self, q, t):
        if t == 0:
            return z3.BoolVal(False)
        e = _xor(q[t], q[t - 1])
        if self.first_rising:
            seen0 = z3.Or(*[_not(q[u]) for u in range(t)])
            e = z3.And(e, seen0)
        return e

    def constraint(self, tr, env, g):
        q, T = env.q, env.T
        cs = [self.common(tr)]
        hist = []
        ecnt = z3.BitVecVal(0, 8)   # edges up to and including tick t
        pcnt = z3.BitVecVal(0, 8)   # pushes before tick t
        last = z3.BitVecVal(0, 16)
        for t in range(T):
            e = self.counted(q, t)
            ecnt = z3.If(e, ecnt + 1, ecnt)
            last = z3.If(e, _t0(env) + t, last)
            pv, val = tr.push[t]
            cs.append(z3.Implies(pv, z3.And(pcnt + 1 == ecnt, val == last + g["c"])))
            pcnt = z3.If(pv, pcnt + 1, pcnt)
            hist.append(ecnt)
        # every edge at least LAT ticks before the end has been stamped
        # (prefix-closed form of "one word per edge, within LAT ticks")
        if T - 1 - self.LAT >= 0:
            cs.append(z3.UGE(pcnt, hist[T - 1 - self.LAT]))
        return z3.And(*cs)

    def env(self, q):
        return Env(len(q), q=q)

    @staticmethod
    def wave(segs):
        q = []
        for lvl, n in segs:
            q += [lvl] * n
        return q

    def initial_envs(self):
        return [self.env(self.wave([(0, 4), (1, 5), (0, 3), (1, 7), (0, 8)])),
                self.env(self.wave([(1, 3), (0, 4), (1, 6), (0, 3), (1, 8)]))]

    def random_env(self, rng):
        segs = [(rng.randrange(2), rng.randint(1, 6))]
        while sum(n for _, n in segs) < 40:
            segs.append((1 - segs[-1][0], rng.randint(self.SPACING, 9)))
        segs.append((1 - segs[-1][0], 6))
        return self.env(self.wave(segs))

    def symbolic_envs(self):
        q, cons = _sym_wave("q", 48, 5, self.SPACING)
        e = self.env(q)
        e.assume = cons
        e.time0 = z3.BitVec("time0", 16)
        return [e]


def _t0(env):
    return env.time0 if z3.is_expr(env.time0) else z3.BitVecVal(env.time0, 16)


def _xor(a, b):
    return a != b


def _not(a):
    return z3.Not(a) if z3.is_expr(a) else z3.BoolVal(not a)


class SentRx(Spec):
    """Falling-edge interval timer (sw/programs/sent_rx.pasm): for every
    falling edge j of the input push one word, before the next falling edge;
    word j (j >= 1) is the exact time from falling edge j-1 to falling edge
    j, in ticks; word 0 may be anything. Falling edges are at least SPACING
    ticks apart (the shipped program needs 6); each word is pushed within
    SPACING - 1 ticks of its edge (the shipped program takes 4)."""
    name = "sent_rx"
    hand = "sent_rx"
    drives = False

    def __init__(self, spacing=6):
        super().__init__()
        self.SPACING = spacing
        self.LAT = spacing - 1     # each word pushed within LAT ticks of its edge (shipped: 4)
        if spacing != 6:
            self.name = f"sent_rx_s{spacing}"

    def constraint(self, tr, env, g):
        q, T = env.q, env.T
        cs = [self.common(tr)]
        hist = []
        fcnt = z3.BitVecVal(0, 8)
        pcnt = z3.BitVecVal(0, 8)
        last = z3.BitVecVal(0, 16)
        prev = z3.BitVecVal(0, 16)
        for t in range(T):
            f = z3.BoolVal(False) if t == 0 else z3.And(_not(_not(q[t - 1])), _not(q[t]))
            prev = z3.If(f, last, prev)
            last = z3.If(f, _t0(env) + t, last)
            fcnt = z3.If(f, fcnt + 1, fcnt)
            pv, val = tr.push[t]
            cs.append(z3.Implies(pv, z3.And(pcnt + 1 == fcnt,
                                            z3.Implies(fcnt >= 2, val == last - prev))))
            pcnt = z3.If(pv, pcnt + 1, pcnt)
            hist.append(fcnt)
        if T - 1 - self.LAT >= 0:
            cs.append(z3.UGE(pcnt, hist[T - 1 - self.LAT]))
        return z3.And(*cs)

    def env(self, q):
        return Env(len(q), q=q)

    def initial_envs(self):
        w = EdgeStamp.wave
        s = self.SPACING
        return [self.env(w([(1, 2), (0, 3), (1, s + 2), (0, 4), (1, s + 5), (0, s), (1, 3),
                            (0, 2), (1, s + 1)])),
                self.env(w([(0, 3), (1, 2), (0, s + 1), (1, 9), (0, 2), (1, s - 2), (0, 9)]))]

    def random_env(self, rng):
        q = [rng.randrange(2)] * rng.randint(1, 4)
        while len(q) < 50:
            low = rng.randint(1, 6)
            high = rng.randint(max(1, self.SPACING - low), 9)
            q += [0] * low + [1] * high
        q += [1] * 2 + [0] * 3 + [1] * 8
        return self.env(q)

    def symbolic_envs(self):
        T = 54
        q = [z3.Bool(f"s_{t}") for t in range(T)]
        cons = []
        fall = [z3.BoolVal(False)] + [z3.And(q[t - 1], z3.Not(q[t])) for t in range(1, T)]
        for t in range(1, T):
            for d in range(1, self.SPACING):
                if t + d < T:
                    cons.append(z3.Not(z3.And(fall[t], fall[t + d])))
            if t >= T - self.SPACING:
                cons.append(z3.Not(fall[t]))
        out = []
        for t0 in (0, 0xFFE9, 0x7FF0):     # TIME starting low, wrapping, crossing bit 15
            e = self.env(q)
            e.assume = cons
            e.time0 = t0
            out.append(e)
        return out


SPECS = {
    "uart_tx": UartTx,
    "irda_tx": IrdaTx,
    "irda_tx_L16": lambda: IrdaTx(L=16),
    "ws2812": Ws2812,
    "edge_stamp": lambda: EdgeStamp(True),
    "edge_stamp_any": lambda: EdgeStamp(False),
    "sent_rx": SentRx,
}
