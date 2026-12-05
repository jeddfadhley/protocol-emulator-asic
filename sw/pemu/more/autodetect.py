"""What is this wire? End-to-end: an unknown signal arrives on ui_in[1]
(two-wire buses: ui_in[1] and ui_in[2]); the chip records it with
record.pasm, the host names the protocol and its parameters
(sw/pemu/autodetect.py), loads the matching decoder program, and the chip
decodes the live traffic that follows. Firmware + host only.

Each generator below makes one random trial: random protocol parameters
(bit time, framing, polarity, unit, tick, SPI mode...) and random data,
from the existing device models where there is one (UartSource, NecRemote,
DmxController, SbusTransmitter, SentSensor, IrdaTransmitter, SpiController,
WiegandReader) and from the protocol's timing spec otherwise (DShot,
WS2812, PWM, 1-Wire, Manchester, I2C, SPI modes 1-3, PRBS, LIN, PS/2).
Phase 1 is recorded and classified; phase 2 (new data) is decoded live.
`check()` compares the detection with the truth.

`impair(trial, rng)` adds per-edge jitter (each edge moved by up to +-4%
of the protocol's shortest pulse, at least +-1 clock, so an interval moves
by up to 8%) and one glitch per phase (the line inverted for 6-8 clocks,
placed at least 8 clocks from any edge: record.pasm cannot see a pulse
shorter than 6 ticks; a shorter one is either missed or, worse, inverts
every level after it). The glitch is only added when the protocol's
shortest pulse is 24 clocks or more: at the simulations' speeds some
signals have 8-clock pulses, and a "glitch" as long as a real pulse cannot
be told from one.

NEGATIVES are signals the classifier does not claim to support (CAN, USB
low speed, raw NRZ data, a bouncing button, random edges) or supports only
generically (RC-5 and DALI are reported as "Manchester", a square wave as
"PWM"); the right answer is given with each. Sony SIRC and 9-bit UART
started here as negatives and are recognised since the real-capture round
(their expected answers changed with it).

What was simulated: the device models drive the chip model's input pin
clock by clock; the chip records (record.pasm, DMA) and decodes with the
real programs. The simulations run faster than real time: a UART bit of
10-300 clocks is 0.17-5 Mbaud at 50 MHz. All timing is relative, so the
classifier never assumes a clock frequency (it only uses one to print
physical units). Every recording is made at CLKDIV 0 unless a test says
otherwise; the host does not choose CLKDIV (see autodetect.py).
"""

import math
import random
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .. import autodetect as ad
from ..autodetect import SIG_IN, SIG_IN2
from ..periph import UartSource
from ..periph_ext import DmxController, NecRemote, SpiController
from .dshot import dshot_frame
from .irda import IrdaTransmitter
from .lin import checksum as lin_checksum, pid as lin_pid
from .sbus import SbusTransmitter, pack_frame, unpack_frame
from .sent import SentSensor
from .wiegand import WiegandReader, h10301


# ----- wiring -----

class Slot:
    """A ui pin whose device can be swapped between phases. Closed, it
    holds the line still (the device is not stepped); `edges` counts the
    edges it has driven since the device was loaded."""

    def __init__(self):
        self.dev, self.idle, self.level, self.open, self.edges = None, 1, 1, False, 0

    def load(self, dev, idle):
        self.dev, self.idle, self.level, self.open, self.edges = dev, idle, idle, False, 0

    def step(self, wires):
        if self.open and self.dev is not None:
            v = self.dev.step(wires)
            if v != self.level:
                self.edges += 1
                self.level = v
        return self.level


class Wave:
    """A ui device from (level, clocks) segments (fractional clocks: a
    transmitter whose clock is off). Idle before and after."""

    def __init__(self, segs, idle, lead=20, tail=200):
        self.idle, self.level, self.t, self.k, self.done = idle, idle, 0, 0, False
        t, plan = float(lead), []
        for lvl, d in segs:
            plan.append((round(t), lvl))
            t += d
        plan.append((round(t), idle))
        self.plan, self.end = plan, round(t) + tail

    def step(self, wires):
        while self.k < len(self.plan) and self.plan[self.k][0] <= self.t:
            self.level = self.plan[self.k][1]
            self.k += 1
        self.t += 1
        self.done = self.t >= self.end
        return self.level


class Delay:
    """Holds a device's line idle for `n` clocks first (the wire was idle
    before the traffic started)."""

    def __init__(self, dev, idle, n):
        self.dev, self.idle, self.n = dev, idle, n

    def step(self, wires):
        if self.n > 0:
            self.n -= 1
            return self.idle
        return self.dev.step(wires)


class Tail:
    """`done` only once the device has been done for `n` more clocks (the
    wire stays idle after the last frame, as a real one does)."""

    def __init__(self, dev, done_fn, n):
        self.dev, self.done_fn, self.n, self.since = dev, done_fn, n, 0

    def step(self, wires):
        v = self.dev.step(wires)
        if self.done_fn():
            self.since += 1
        return v

    @property
    def done(self):
        return self.since >= self.n


class Impair:
    """Jitter and a glitch on a device's output. Every edge is delayed by
    LAG + -j..+j clocks (edges stay 7 or more clocks apart, as on a real
    line with a slew-limited driver); a glitch inverts the line for `width`
    clocks at the first moment after `glitch_at` with no edge within 8
    clocks of it (it is known in advance: the output lags the device)."""

    LAG = 40

    def __init__(self, dev, idle, rng, jitter=0, glitch_at=None, width=7):
        self.dev, self.rng, self.j = dev, rng, jitter
        self.lag = self.LAG + 2 * jitter
        self.src = self.out = idle
        self.due, self.last_due, self.last_out = [], -10**9, -10**9
        self.t, self.g, self.w, self.gend = 0, glitch_at, width, None

    def step(self, wires):
        v = self.dev.step(wires)
        if v != self.src:
            self.src = v
            d = max(self.t + self.lag + self.rng.randint(-self.j, self.j), self.last_due + 7)
            self.due.append((d, v))
            self.last_due = d
        while self.due and self.due[0][0] <= self.t:
            self.out = self.due.pop(0)[1]
            self.last_out = self.t
        if self.g is not None and self.gend is None and self.t >= self.g \
                and self.t - self.last_out >= 8 \
                and all(not self.t - 8 <= d <= self.t + self.w + 8 for d, _ in self.due):
            self.gend = self.t + self.w
        g = self.gend is not None and self.t < self.gend
        self.t += 1
        return self.out ^ g

    def idle(self):
        return not self.due and (self.gend is None or self.t >= self.gend)


@dataclass
class Phase:
    devs: list               # [(device, idle level)] for slots 0, 1, 2
    done: object             # () -> bool
    truth: list              # what a decoder should get


@dataclass
class Trial:
    protocol: str
    params: list             # [(key, expected, rel. tolerance or None = exact)]
    phases: list             # [Phase 1 (recorded), Phase 2 (decoded live)]
    two_wire: bool = False
    info: dict = field(default_factory=dict)
    name_only: bool = False  # check the name only (negatives)
    impaired: bool = False


def impair(trial, rng, jitter=0.04, glitch=True):
    """The same trial with jitter and one glitch per phase (see Impair)."""
    unit = trial.info.get("unit", 20)
    j = max(1, round(jitter * unit))
    # A 6-8 clock glitch is only a glitch next to pulses at least 3 times
    # longer; the simulations run some signals so fast that their shortest
    # pulse is ~8 clocks (at real speeds, 8 clocks at 50 MHz is 160 ns).
    glitch = glitch and unit >= 24
    trial.info["glitch"] = glitch
    for ph in trial.phases:
        wrapped = []
        gk = rng.randrange(2 if trial.two_wire else 1)
        for k, (dev, idle) in enumerate(ph.devs):
            if dev is None or (trial.two_wire and k >= 2):
                wrapped.append((dev, idle))
                continue
            at = rng.uniform(0.15, 0.6) * trial.info.get("span", 4000) if glitch and k == gk else None
            wrapped.append((Impair(dev, idle, rng, j, at, rng.randint(6, 8)), idle))
        imps = [d for d, _ in wrapped if isinstance(d, Impair)]
        inner = ph.done
        ph.devs = wrapped
        ph.done = (lambda inner=inner, imps=imps: inner() and all(i.idle() for i in imps))
    trial.impaired = True
    trial.info["jitter_clocks"] = j
    return trial


# ----- generators -----

def _bytes(rng, n):
    return [rng.randrange(256) for _ in range(n)]


def _logu(rng, lo, hi):
    return math.exp(rng.uniform(math.log(lo), math.log(hi)))


def gen_uart(rng):
    framing = rng.choice(["8N1", "8N1", "8N2", "8E1", "8O1", "7E1", "7O1"])
    nb, par, stop = int(framing[0]), framing[1], int(framing[2])
    inv = rng.random() < 0.25
    gapmode = rng.choice([0, 0, 1, 3, "random"])
    model = framing == "8N1" and not inv and gapmode != "random" and rng.random() < 0.3
    # the model trials use 8 x (CLKDIV + 1) clocks per bit, as a standard
    # baud rate at 50 MHz nearly is (uart_rx can then be loaded); the others
    # use any (odd) rate
    T = 8 * rng.randint(2, 30) if model else _logu(rng, 10, 300)
    gaps_seen = []

    def phase(n):
        data = [rng.randrange(1 << nb) for _ in range(n)]
        gaps = [rng.choice([0, 0, rng.randint(1, 20)]) if gapmode == "random" else gapmode
                for _ in data]
        gaps_seen.extend(gaps[:-1])
        if model:                          # the existing 8N1 model
            src = UartSource(int(T), data, gap=gapmode)
            dev = Tail(Delay(src, 1, int(15 * T)),
                       lambda: not src.queue and not src.bits and not src.count, int(22 * T))
            return Phase([(dev, 1)], lambda: dev.done, data)
        segs = []
        for v, g in zip(data, gaps):
            bits = [0] + [(v >> i) & 1 for i in range(nb)]
            if par != "N":
                bits.append(ad._parity_even(v) ^ (par == "O"))
            bits += [1] * (stop + g)
            segs += [(b ^ inv, T) for b in bits]
        w = Wave(segs, 1 ^ inv, lead=15 * T)
        return Phase([(w, 1 ^ inv)], lambda: w.done, data)

    phases = [phase(30), phase(16)]
    expect_stop = 2 if stop + min(gaps_seen) >= 2 else 1
    return Trial("UART", [("bit_clocks", T, 0.015), ("inverted", inv, None),
                          ("parity", par, None), ("data_bits", nb, None),
                          ("stop_bits", expect_stop, None)],
                 phases, info=dict(framing=framing, model=model, unit=T, span=40 * 11 * T))


def gen_dmx(rng):
    d = rng.randint(1, 9)
    bit = 8 * (d + 1)
    M = rng.randint(6, 10)
    kw = dict(break_bits=rng.randint(22, 30), mab_bits=rng.randint(2, 4), gap_bits=rng.randint(0, 1))

    def phase(nf):
        frames = [[0] + _bytes(rng, M) for _ in range(nf)]
        dmx = DmxController(frames, bit, **kw)
        dmx.go = True
        return Phase([(dmx, 1)], lambda: dmx.done, [f[1:] for f in frames])

    return Trial("DMX512", [("bit_clocks", bit, 0.02), ("channels", M, None),
                            ("start_code", 0, None)], [phase(3), phase(2)],
                 info=dict(unit=bit, span=bit * 11 * 25))


def gen_sbus(rng):
    d = rng.randint(0, 4)
    cpb = 10 * (d + 1)

    def phase(nf):
        frames = [pack_frame([rng.randrange(2048) for _ in range(16)], rng.randrange(16))
                  for _ in range(nf)]
        tx = SbusTransmitter(frames, cpb, period_bits=340, lead_bits=20)
        tx.go = True
        return Phase([(tx, 0)], lambda: tx.done, frames if nf == 1 else
                     [unpack_frame(f) for f in frames])

    return Trial("S.BUS", [("bit_clocks", cpb, 0.02), ("inverted", True, None),
                           ("parity", "E", None)], [phase(1), phase(2)],
                 info=dict(unit=cpb, span=cpb * 250))


def gen_nec(rng):
    unit = 8 * rng.randint(3, 20)
    scale = 1 + rng.uniform(-0.03, 0.03)

    def frame():
        return ("frame", rng.randrange(256), rng.randrange(256))

    def phase(events):
        rem = NecRemote(unit, events, gap=30, scale=scale, lead=4)
        return Phase([(rem, 1)], lambda: rem.done, [tuple(e) for e in events])

    return Trial("NEC IR", [("unit_clocks", unit * scale, 0.02)],
                 [phase([frame(), ("repeat",)]), phase([frame(), ("repeat",), frame()])],
                 info=dict(unit=unit, span=unit * 120))


def gen_sent(rng):
    tick = rng.uniform(8, 40)
    pause = rng.choice([None, 290])

    def phase(nf):
        frames = [(rng.randrange(16), [rng.randrange(16) for _ in range(6)]) for _ in range(nf)]
        s = SentSensor(frames, tick, pause=pause)
        s.go = True
        return Phase([(s, 1)], lambda: s.done, [(st, tuple(dt), True) for st, dt in frames])

    return Trial("SENT", [("tick_clocks", tick, 0.01)], [phase(6), phase(4)],
                 info=dict(unit=tick, span=tick * 220 * 4))


def gen_irda(rng):
    T = _logu(rng, 34, 200)
    gap = rng.randint(1, 3)

    def phase(n):
        data = _bytes(rng, n)
        tx = IrdaTransmitter(data, T, gap_bits=gap)
        tx.go = True
        return Phase([(tx, 1)], lambda: tx.done, data)

    return Trial("IrDA SIR", [("bit_clocks", T, 0.02)], [phase(16), phase(10)],
                 info=dict(unit=3 * T / 16, span=T * 11 * 10))


def gen_dshot(rng):
    T = _logu(rng, 32, 300)

    def phase(nf):
        fr = [(rng.randrange(2048), rng.randrange(2)) for _ in range(nf)]
        segs = []
        for thr, tel in fr:
            w = dshot_frame(thr, tel)
            for k in range(15, -1, -1):
                h = 0.75 * T if (w >> k) & 1 else 0.375 * T
                segs += [(1, h), (0, T - h)]
            segs.append((0, rng.uniform(3, 6) * T))
        wv = Wave(segs, 0)
        return Phase([(wv, 0)], lambda: wv.done, fr)

    return Trial("DShot", [("bit_clocks", T, 0.02)], [phase(5), phase(6)],
                 info=dict(unit=0.25 * T, span=T * 80))


def gen_ws2812(rng):
    T = _logu(rng, 30, 250)
    t0h, t1h = rng.uniform(0.28, 0.36), rng.uniform(0.58, 0.68)

    def phase(nf, leds):
        frames = [_bytes(rng, 3 * leds) for _ in range(nf)]
        segs = [(0, 10 * T)]
        for f in frames:
            for v in f:
                for k in range(7, -1, -1):
                    h = (t1h if (v >> k) & 1 else t0h) * T
                    segs += [(1, h), (0, T - h)]
            segs.append((0, rng.uniform(8, 15) * T))
        wv = Wave(segs, 0)
        return Phase([(wv, 0)], lambda: wv.done, frames if leds == 1 else sum(frames, []))

    return Trial("WS2812", [("bit_clocks", T, 0.02), ("leds", [1], None)],
                 [phase(3, 1), phase(2, 2)], info=dict(unit=0.3 * T, span=T * 60))


def gen_pwm(rng):
    P = round(_logu(rng, 40, 1500))

    def phase(n):
        highs = [rng.randint(8, P - 8) for _ in range(n)]
        segs = []
        for h in highs:
            segs += [(1, h), (0, P - h)]
        wv = Wave(segs, 0)
        return Phase([(wv, 0)], lambda: wv.done, highs)

    return Trial("PWM", [("period_clocks", P, 0.005)], [phase(70), phase(50)],
                 info=dict(unit=min(40, P / 8), span=P * 40))


def gen_onewire(rng):
    us = rng.uniform(2, 5)
    slot = rng.uniform(65, 90)
    short = rng.uniform(4, 12)
    long_ = rng.uniform(55, slot - 6)
    reset = rng.uniform(480, 640)

    def phase(nt, nb):
        trans = [_bytes(rng, rng.randint(*nb)) for _ in range(nt)]
        segs = [(1, 50 * us)]
        for tr in trans:
            pd = rng.uniform(20, 45)
            pl = rng.uniform(80, 200)
            segs += [(0, reset * us), (1, pd * us), (0, pl * us), (1, (480 - pd - pl) * us)]
            for v in tr:
                for k in range(8):
                    lo = short if (v >> k) & 1 else long_
                    segs += [(0, lo * us), (1, (slot - lo) * us)]
            segs.append((1, 100 * us))
        wv = Wave(segs, 1)
        return Phase([(wv, 1)], lambda: wv.done, trans)

    return Trial("1-Wire", [("slot_clocks", slot * us, 0.02), ("presence", True, None)],
                 [phase(3, (2, 2)), phase(2, (2, 3))], info=dict(unit=short * us, span=us * 2500))


def _manch(bits, T, ieee=True):
    """Half-bit segments: IEEE 802.3 (a 1 is low then high) or G.E. Thomas."""
    out = []
    for b in bits:
        out += [(1 - b, T / 2), (b, T / 2)] if ieee else [(b, T / 2), (1 - b, T / 2)]
    return out


def gen_manchester(rng):
    T = _logu(rng, 14, 120)

    def phase(nf, nb):
        frames = [_bytes(rng, rng.randint(*nb)) for _ in range(nf)]
        segs = []
        for f in frames:
            bits = [(v >> i) & 1 for v in [0x55, 0x55, 0xD5] + f for i in range(8)]
            segs += _manch(bits, T)
            segs.append((0, 8 * T))
        wv = Wave(segs, 0)
        return Phase([(wv, 0)], lambda: wv.done, frames)

    return Trial("Manchester (Ethernet-style framing)",
                 [("bit_clocks", T, 0.03), ("convention", "IEEE 802.3", None)],
                 [phase(2, (5, 5)), phase(2, (4, 8))], info=dict(unit=T / 2, span=T * 70))


def gen_i2c(rng):
    h = _logu(rng, 14, 80)
    swap = rng.random() < 0.5
    variant = rng.choice(["plain", "plain", "nack", "restart"])

    def phase():
        scl, sda = [], []

        def seg(c, d, dur):
            scl.append((c, dur))
            sda.append((d, dur))

        def byte(v, ack):
            for b in [(v >> (7 - i)) & 1 for i in range(8)] + [ack]:
                seg(0, b, h / 2)
                seg(1, b, h)
                seg(0, b, h / 2)

        addr = rng.randrange(128)
        seg(1, 0, h)                     # START: SDA falls while SCL is high
        seg(0, 0, h / 2)
        truth = []
        if variant == "restart":         # address (write), repeated START, read a byte
            data = _bytes(rng, 1)        # (3 bytes: fits the 63-edge window)
            byte(addr << 1, 0)
            seg(0, 1, h / 2)             # repeated START
            seg(1, 1, h / 2)
            seg(1, 0, h)
            seg(0, 0, h / 2)
            byte(addr << 1 | 1, 0)
            byte(data[0], 1)             # the controller NACKs the last read byte
            truth = [(addr, "write", [], [True]),
                     (addr, "read", data, [True, False])]
        else:
            rw, data = rng.randrange(2), _bytes(rng, 2)
            acks = [0, 0, 1 if variant == "nack" else 0]
            for v, a in zip([addr << 1 | rw] + data, acks):
                byte(v, a)
            truth = [(addr, "read" if rw else "write", data, [a == 0 for a in acks])]
        seg(0, 0, h / 2)                 # STOP: SDA rises while SCL is high
        seg(1, 0, h / 2)
        seg(1, 1, h)
        a, b = Wave(scl, 1), Wave(sda, 1)
        devs = [(b, 1), (a, 1)] if swap else [(a, 1), (b, 1)]
        return Phase(devs, lambda: a.done and b.done, truth)

    return Trial("I2C", [("scl", "b" if swap else "a", None)], [phase(), phase()], two_wire=True,
                 info=dict(variant=variant, unit=h / 2, span=h * 30))


def gen_spi(rng):
    half = round(_logu(rng, 8, 60))
    swap = rng.random() < 0.5
    mode = rng.randrange(4)
    cpol, cpha = mode >> 1, mode & 1
    model = mode == 0 and rng.random() < 0.5

    def phase():
        data = _bytes(rng, 3)
        if model:                        # the existing mode-0 controller model
            ctl = SpiController(0, [data], half=half, gap=20)
            ctl.go = True
            cs, sck, mosi = ctl.ports()
            devs = [(mosi, 0), (sck, 0)] if swap else [(sck, 0), (mosi, 0)]
            return Phase(devs + [(cs, 1)], lambda: ctl.done, [data])
        # clock: idle 3 halves, then (active, idle) per bit. CPHA 0: each bit
        # is set up half a clock before its leading edge and changes on the
        # trailing edge; CPHA 1: it changes on the leading edge.
        ck, d = [(cpol, 3 * half)], [(0, (2 if cpha == 0 else 3) * half)]
        for v in data:
            for i in range(7, -1, -1):
                b = (v >> i) & 1
                ck += [(1 - cpol, half), (cpol, half)]
                d.append((b, 2 * half))
        ck.append((cpol, 6 * half))
        d.append((0, 6 * half))
        a, b = Wave(ck, cpol), Wave(d, 0)
        devs = [(b, 0), (a, cpol)] if swap else [(a, cpol), (b, 0)]
        return Phase(devs, lambda: a.done and b.done, [data])

    return Trial("SPI", [("sck", "b" if swap else "a", None), ("mode", mode, None)],
                 [phase(), phase()], two_wire=True,
                 info=dict(mode=mode, model=model, unit=half, span=half * 40))


def _prbs_bits(order, taps, inv, n, rng):
    a, b = taps
    s = [rng.randrange(2) for _ in range(b)]
    if not any(s):
        s[0] = 1
    while len(s) < n:
        s.append(s[-a] ^ s[-b])
    return [v ^ inv for v in s]


class PrbsSource:
    """A free-running PRBS on a ui pin (after `lead` idle clocks); `done`
    after n bits, but it keeps going like a real generator."""

    def __init__(self, bits_fn, T, lead, idle, n):
        self.next_bits, self.T, self.idle, self.n = bits_fn, T, idle, n
        self.t, self.lead, self.k, self.buf, self.level = 0, lead, 0, [], idle

    @property
    def done(self):
        return self.k >= self.n

    def step(self, wires):
        if self.t >= self.lead:
            k = int((self.t - self.lead) / self.T)
            while len(self.buf) <= k:
                self.buf += self.next_bits()
            self.level, self.k = self.buf[k], k
        self.t += 1
        return self.level


def gen_prbs(rng):
    order = rng.choice([7, 7, 9, 15])
    taps = {7: (6, 7), 9: (5, 9), 15: (14, 15)}[order]
    inv = order == 15 and rng.random() < 0.5
    bert = order in (7, 15) and rng.random() < 0.5
    T = 11 * rng.randint(1, 6) if bert else _logu(rng, 10, 120)
    idle = rng.randrange(2)

    def phase(n):
        seq = _prbs_bits(order, taps, inv, (1 << order) - 1 + order, rng)
        period = seq[:(1 << order) - 1]
        src = PrbsSource(lambda: list(period), T, 15 * T, idle, n)
        return Phase([(src, idle)], lambda: src.done, [0])

    return Trial(f"PRBS-{order}", [("bit_clocks", T, 0.02), ("order", order, None)],
                 [phase(300), phase(600)], info=dict(unit=T, span=T * 200, bert=bert))


def gen_lin(rng):
    T = _logu(rng, 20, 200)

    def phase(nf):
        segs, truth = [], []
        for _ in range(nf):
            fid = rng.randrange(60)
            p = lin_pid(fid)
            data = _bytes(rng, rng.randint(1, 4))
            body = [0x55, p] + data + [lin_checksum(p, data)]
            segs += [(0, rng.randint(13, 18) * T), (1, rng.randint(1, 3) * T)]
            for v in body:
                bits = [0] + [(v >> i) & 1 for i in range(8)] + [1] * (1 + rng.choice([0, 0, 1, 2]))
                segs += [(b, T) for b in bits]
            segs.append((1, rng.randint(10, 30) * T))
            truth.append((fid, data + [lin_checksum(p, data)]))
        wv = Wave(segs, 1, lead=15 * T)
        return Phase([(wv, 1)], lambda: wv.done, truth)

    return Trial("LIN", [("bit_clocks", T, 0.015)], [phase(3), phase(2)],
                 info=dict(unit=T, span=T * 300))


def gen_ps2(rng):
    T = _logu(rng, 30, 160)               # clock period
    swap = rng.random() < 0.5

    def phase(n):
        data = _bytes(rng, n)
        ck, d = [(1, 3 * T)], [(1, 3 * T)]
        for v in data:
            bits = [0] + [(v >> i) & 1 for i in range(8)] + [1 - ad._parity_even(v), 1]
            for b in bits:                # data changes while CLK is high; read on the fall
                d.append((b, T))
                ck += [(1, T / 4), (0, T / 2), (1, T / 4)]
            ck.append((1, rng.uniform(4, 12) * T))
            d.append((1, ck[-1][1]))
        a, b = Wave(ck, 1), Wave(d, 1)
        devs = [(b, 1), (a, 1)] if swap else [(a, 1), (b, 1)]
        return Phase(devs, lambda: a.done and b.done, data)

    return Trial("PS/2", [("clock", "b" if swap else "a", None)], [phase(2), phase(2)],
                 two_wire=True, info=dict(unit=T / 4, span=T * 25))


def gen_wiegand(rng):
    pulse = rng.randint(20, 100)
    space = rng.randint(max(200, 3 * pulse), 1000)
    swap = rng.random() < 0.5

    def phase(nf):
        frames = [h10301(rng.randrange(256), rng.randrange(65536)) for _ in range(nf)]
        rd = WiegandReader(frames, 1, lambda f, b: (pulse, space - pulse), quiet_us=12 * space)
        rd.go = True
        d0, d1 = rd.ports()
        devs = [(d1, 1), (d0, 1)] if swap else [(d0, 1), (d1, 1)]
        return Phase(devs, lambda: rd.done, frames)

    return Trial("Wiegand", [("d0", "b" if swap else "a", None)], [phase(2), phase(1)],
                 two_wire=True, info=dict(unit=pulse, span=space * 30))


def gen_noise(rng):
    """Random edges (7-400 clocks apart, as replay.py's "protocol nobody
    has seen")."""
    hi = rng.choice([60, 400])

    def phase():
        segs, lvl = [], 1
        for _ in range(140):
            lvl ^= 1
            segs.append((lvl, rng.randint(7, hi)))
        wv = Wave(segs, 1)
        return Phase([(wv, 1)], lambda: wv.done, [])

    return Trial("unknown", [], [phase(), phase()], name_only=True)


GENERATORS = {"uart": gen_uart, "dmx": gen_dmx, "sbus": gen_sbus, "nec": gen_nec,
              "sent": gen_sent, "irda": gen_irda, "dshot": gen_dshot, "ws2812": gen_ws2812,
              "pwm": gen_pwm, "onewire": gen_onewire, "manchester": gen_manchester,
              "i2c": gen_i2c, "spi": gen_spi, "prbs": gen_prbs, "lin": gen_lin,
              "ps2": gen_ps2, "wiegand": gen_wiegand, "noise": gen_noise}


# ----- negatives: unsupported (or only generically supported) signals -----

def _neg(expect, segs_fn, idle_fn=lambda rng: 1, two=False):
    def gen(rng):
        def phase():
            if two:
                (sa, ia), (sb, ib) = segs_fn(rng)
                a, b = Wave(sa, ia), Wave(sb, ib)
                return Phase([(a, ia), (b, ib)], lambda: a.done and b.done, [])
            idle = idle_fn(rng)
            wv = Wave(segs_fn(rng), idle)
            return Phase([(wv, idle)], lambda: wv.done, [])
        return Trial(expect, [], [phase(), phase()], two_wire=two, name_only=True)
    return gen


def _nrz(rng):
    T = _logu(rng, 10, 80)
    return [(rng.randrange(2), T) for _ in range(160)]


def _can(rng):
    T, segs = _logu(rng, 20, 80), [(1, 20 * 30)]
    for _ in range(2):
        bits = [0] + [rng.randrange(2) for _ in range(11)] + [0, 0, 0, 1, 0, 0, 0]
        bits += [rng.randrange(2) for _ in range(64 + 15)]
        out, run, last = [], 0, None
        for b in bits:                    # bit stuffing after 5 equal bits
            out.append(b)
            run = run + 1 if b == last else 1
            last = b
            if run == 5:
                out.append(1 - b)
                last, run = 1 - b, 1
        out += [1, 0, 1] + [1] * 7 + [1] * rng.randint(3, 30)
        segs += [(b, T) for b in out]
    return segs


def _usb_ls(rng):
    T, segs = _logu(rng, 20, 60), []
    for _ in range(2):
        bits = [0] * 7 + [1] + [rng.randrange(2) for _ in range(88)]
        out, ones = [], 0
        for b in bits:                    # NRZI with bit stuffing
            out.append(b)
            ones = ones + 1 if b else 0
            if ones == 6:
                out.append(0)
                ones = 0
        lvl = 1
        for b in out:
            if b == 0:
                lvl ^= 1
            segs.append((lvl, T))
        segs += [(0, 2 * T), (1, 10 * T)]
    return segs


def _sirc(rng):
    u, segs = _logu(rng, 16, 64), []
    for _ in range(4):
        segs += [(0, 4 * u), (1, u)]
        for _ in range(12):
            segs += [(0, (2 if rng.randrange(2) else 1) * u), (1, u)]
        segs.append((1, 30 * u))
    return segs


def _rc5(rng):
    T, segs = _logu(rng, 24, 120), []
    for _ in range(3):
        bits = [1, 1, rng.randrange(2)] + [rng.randrange(2) for _ in range(11)]
        segs += [(1 - lvl, d) for lvl, d in _manch(bits, T)] + [(1, 50 * T)]
    return segs


def _dali(rng):
    T, segs = _logu(rng, 24, 120), []
    for _ in range(3):
        bits = [1] + [rng.randrange(2) for _ in range(16)]
        segs += [(1 - lvl, d) for lvl, d in _manch(bits, T)] + [(1, 24 * T)]
    return segs


def _uart9(rng):
    T, segs = _logu(rng, 20, 120), [(1, 15 * 60)]
    for _ in range(14):
        v = rng.randrange(512)
        segs += [(b, T) for b in [0] + [(v >> i) & 1 for i in range(9)] + [1]]
    return segs


def _bounce(rng):
    segs = []
    for _ in range(12):
        for _ in range(rng.randint(3, 8)):
            segs += [(0, rng.randint(7, 60)), (1, rng.randint(7, 60))]
        segs += [(0, rng.randint(3000, 9000))]
        for _ in range(rng.randint(3, 8)):
            segs += [(1, rng.randint(7, 60)), (0, rng.randint(7, 60))]
        segs += [(1, rng.randint(3000, 9000))]
    return segs


def _grid_noise(rng):
    q = rng.choice([8, 16, 25])
    return [(k & 1, q * rng.randint(1, 12)) for k in range(140)]


def _square(rng):
    h = rng.randint(10, 200)
    return [(k & 1 ^ 1, h) for k in range(140)]


def _uart_plus_idle(rng):
    T = _logu(rng, 20, 100)
    segs = [(1, 15 * T)]
    for v in _bytes(rng, 14):
        segs += [(b, T) for b in [0] + [(v >> i) & 1 for i in range(8)] + [1]]
    return (segs, 1), ([(1, 10)], 1)


NEGATIVES = {
    "nrz": _neg("unknown", _nrz, lambda r: r.randrange(2)),
    "can": _neg("unknown", _can),
    "usb_ls": _neg("unknown", _usb_ls),
    "sirc": _neg("Sony SIRC", _sirc),          # (supported since the real-capture round)
    "uart9": _neg("UART", _uart9),             # (9 data bits: likewise)
    "bounce": _neg("unknown", _bounce),
    "grid_noise": _neg("unknown", _grid_noise, lambda r: r.randrange(2)),
    "noise": gen_noise,
    "rc5": _neg("Manchester", _rc5),
    "dali": _neg("Manchester", _dali),
    "square": _neg("PWM", _square, lambda r: 0),
    "uart+idle": _neg("unknown", _uart_plus_idle, two=True),
}


# ----- running a trial -----

def _slots(b):
    slots = getattr(b, "_autodetect_slots", None)
    if slots is None:
        slots = [b.ui(Slot(), p - 8) for p in (SIG_IN, SIG_IN2, SIG_IN2 + 1)]
        b._autodetect_slots = slots
    return slots


def _load(slots, phase):
    for s, (dev, idle) in zip(slots, phase.devs + [(None, 1)] * 3):
        s.load(dev, idle)


async def run_trial(b, trial, clkdiv=0, limit=5_000_000):
    """Phase 1 recorded and classified, phase 2 decoded live by the
    auto-loaded program. Returns the Detection (det.live = phase 2)."""
    slots = _slots(b)
    pins = (SIG_IN, SIG_IN2) if trial.two_wire else (SIG_IN,)
    most = 63 if trial.two_wire else 127
    p1, p2 = trial.phases
    _load(slots, p1)

    async def wait1():
        for s in slots:
            s.open = True
        await b.run_until(lambda: p1.done() or max(s.edges for s in slots[:2]) >= most, limit)
        for s in slots:
            s.open = False                    # hold the line where it is

    recs = await ad.capture(b, wait1, clkdiv, pins)
    det = ad.classify2(*recs) if trial.two_wire else ad.classify(recs[0])
    if det.protocol == "unknown":
        return det
    _load(slots, p2)

    async def wait2():
        for s in slots:
            s.open = True
        await b.run_until(p2.done, limit)

    await ad.live_decode(b, det, wait2, pins, clkdiv)
    return det


def ideal_recordings(trial, phase=0, limit=5_000_000, slow=False):
    """What record.pasm would capture (clkdiv 0), from the device models
    alone, without simulating the chip: fast, for many-trial statistics.
    test_autodetect checks this matches the chip's own recordings."""
    ph = trial.phases[phase]
    devs = ph.devs
    nrec = 2 if trial.two_wire else 1
    most = 63 if trial.two_wire else 127
    lv = [idle for _, idle in devs]
    times = [[] for _ in devs]
    t = 0
    fast = not slow and all(type(d) is Wave for d, _ in devs) and len(devs) == nrec
    if fast:
        # Waves: the same edges, straight from their plans (checked against
        # stepping by test_wave_fast_path)
        for k, (w, idle) in enumerate(devs):
            lvl = idle
            for when, v in w.plan:
                if v != lvl:
                    times[k].append(max(when, 0))
                    lvl = v
        end = max(w.end for w, _ in devs)
        cut = min([x[most - 1] + 1 for x in times if len(x) >= most] + [end])
        times = [[x for x in tt if x < cut] for tt in times]
        t = cut
    while not fast and not ph.done() and max(len(x) for x in times[:nrec]) < most and t < limit:
        for k, (dev, _) in enumerate(devs):
            v = dev.step(0)
            if v != lv[k]:
                times[k].append(t)
                lv[k] = v
        t += 1
    recs = []
    for k in range(nrec):
        tt = times[k]
        iv = [tt[0] + 10] + [b - a for a, b in zip(tt, tt[1:])] if tt else []
        recs.append(ad.Recording(devs[k][1], iv, 0, end=t + 18, name=f"ui_in[{1 + k}]"))
    return recs


def _prefix_ok(got, want):
    """`got` (decoded from a recording window) is the start of `want`;
    its last item may itself be cut short."""
    if not got or len(got) > len(want):
        return False
    for g, w in zip(got[:-1], want):
        if g != w:
            return False
    g, w = got[-1], want[len(got) - 1]
    if g == w:
        return True
    if isinstance(g, list) and isinstance(w, list) and g == w[:len(g)]:
        return True
    if isinstance(g, tuple) and isinstance(w, tuple) and len(g) == len(w):
        return all(a == b or (isinstance(a, list) and isinstance(b, list) and a == b[:len(a)])
                   for a, b in zip(g, w))
    return False


def _flat(x):
    out = []
    for v in x if isinstance(x, (list, tuple)) else [x]:
        if isinstance(v, (list, tuple)):
            out += _flat(v)
        else:
            out.append(v)
    return out


def _matched(got, want):
    a, b = _flat(got), _flat(want)
    return sum(m.size for m in SequenceMatcher(None, a, b, autojunk=False)
               .get_matching_blocks()), len(a), len(b)


def precision(got, want):
    """Of what was decoded, the fraction that is right and in order."""
    m, a, _ = _matched(got, want)
    return m / a if a else 0.0


def recall(got, want):
    """Of what was sent, the fraction recovered, in order."""
    m, _, b = _matched(got, want)
    return m / b if b else 1.0


def _close(got, want, tol):
    """Pulse widths matched in order within `tol` (a glitch may add or
    remove one, so the next truth value is tried too)."""
    j = n = 0
    for g in got:
        for skip in (0, 1):
            if j + skip < len(want) and abs(g - want[j + skip]) <= tol:
                j += skip + 1
                n += 1
                break
    return n


def check(trial, det, live=True):
    """Problems with a detection: empty = right protocol, parameters within
    tolerance, data exact. Impaired trials (a glitch may cost a byte or a
    frame): 90% of what was decoded from the recording must be right and
    in order, and the live decode must recover 80% of what was sent with
    90% precision; a PRBS's reported bit errors are not checked."""
    if det.protocol != trial.protocol:
        return [f"named {det.protocol!r}, not {trial.protocol!r} (runner-up {det.alternatives[:2]})"]
    if trial.name_only:
        return []
    out = []
    for key, want, tol in trial.params:
        got = det.params.get(key)
        if tol is None:
            if got != want:
                out.append(f"{key} = {got!r}, want {want!r}")
        elif got is None or abs(got / want - 1) > tol:
            out.append(f"{key} = {got!r}, want {want:.4g} +-{tol:.1%}")
    p1 = trial.phases[0].truth
    data = det.data
    prbs = trial.protocol.startswith("PRBS")
    if trial.impaired and trial.protocol == "PWM":
        tol = 2 * trial.info["jitter_clocks"] + 1    # jitter moves both edges of a pulse
        close = _close(data, p1, tol)
        if close < 0.9 * len(data):
            out.append(f"recording: only {close} of {len(data)} pulse widths within {tol} clocks")
    elif trial.impaired:
        if not prbs and precision(data, p1) < 0.9:
            out.append(f"recording decoded as {data!r}: under 90% of it is in {p1!r}")
    elif trial.protocol == "S.BUS":
        if not (len(data) == 1 and len(data[0]) >= 8 and data[0] == p1[0][:len(data[0])]):
            out.append(f"recording decoded as {data!r}, want the start of {p1!r}")
    elif not _prefix_ok(data, p1):
        out.append(f"recording decoded as {data!r}, want the start of {p1!r}")
    if live:
        want = trial.phases[1].truth
        if trial.impaired and trial.protocol == "PWM":
            tol = 2 * trial.info["jitter_clocks"] + 1
            if _close(det.live or [], want, tol) < 0.8 * len(want):
                out.append(f"live: under 80% of the pulse widths within {tol} clocks")
        elif trial.impaired:
            if not prbs and (recall(det.live or [], want) < 0.8
                             or precision(det.live or [], want) < 0.9):
                out.append(f"live decode ({det.decoder}) = {det.live!r}, want 80% of {want!r}")
        elif det.live != want:
            out.append(f"live decode ({det.decoder}) = {det.live!r}, want {want!r}")
    return out


# ----- scenarios (model and RTL) -----

def _scenario(name, seed):
    async def run(b):
        trial = GENERATORS[name](random.Random(seed))
        det = await run_trial(b, trial)
        problems = check(trial, det)
        assert not problems, problems
    run.__name__ = f"autodetect_{name}"
    run.__doc__ = (f"An unknown {name} signal (random parameters, seed {seed}) is "
                   "recorded, classified, and decoded live by the auto-loaded program.")
    return run


SEEDS = {"uart": 3, "dmx": 1, "sbus": 2, "nec": 1, "sent": 1, "irda": 1, "dshot": 1,
         "ws2812": 1, "pwm": 1, "onewire": 1, "manchester": 1, "i2c": 1, "spi": 2,
         "prbs": 2, "lin": 1, "ps2": 1, "wiegand": 1}

SCENARIOS = [_scenario(n, s) for n, s in SEEDS.items()]
