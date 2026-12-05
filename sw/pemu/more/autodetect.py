"""What is this wire? End-to-end: an unknown signal arrives on ui_in[1]
(two-wire buses: ui_in[1] and ui_in[2]); the chip records it with
record.pasm, the host names the protocol and its parameters
(sw/pemu/autodetect.py), loads the matching decoder program, and the chip
decodes the live traffic that follows. Firmware + host only.

Each generator below makes one random trial: random protocol parameters
(bit time, framing, polarity, unit, tick...) and random data, from the
existing device models where there is one (UartSource, NecRemote,
DmxController, SbusTransmitter, SentSensor, IrdaTransmitter,
SpiController) and from the protocol's timing spec otherwise (DShot,
WS2812, PWM, 1-Wire, Manchester, I2C). Phase 1 is recorded and
classified; phase 2 (new data) is decoded live. `check()` compares the
detection with the truth.

The simulations run faster than real time, as the other scenarios do: a
UART bit of 24-96 clocks is 0.5-2 Mbaud at 50 MHz. All timing is relative,
so the classifier never assumes a clock frequency (it only uses one to
print physical units).
"""

import random
from dataclasses import dataclass, field

from .. import autodetect as ad
from ..autodetect import SIG_IN, SIG_IN2
from ..periph import UartSource
from ..periph_ext import DmxController, NecRemote, SpiController
from .dshot import dshot_frame
from .irda import IrdaTransmitter
from .sbus import SbusTransmitter, pack_frame
from .sent import SentSensor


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


# ----- generators -----

def _bytes(rng, n):
    return [rng.randrange(256) for _ in range(n)]


def gen_uart(rng):
    d = rng.randint(2, 11)
    framing = rng.choice(["8N1", "8N1", "8N2", "8E1", "8O1"])
    inv = rng.random() < 0.25
    gap = rng.choice([0, 0, 1, 3])
    model = framing == "8N1" and not inv and rng.random() < 0.5
    T = 8 * (d + 1) * (1 if model else 1 + rng.uniform(-0.02, 0.02))
    par, stop = framing[1], int(framing[2])

    def phase(n):
        data = _bytes(rng, n)
        if model:                          # the existing 8N1 model
            src = UartSource(int(T), data, gap=gap)
            return Phase([(src, 1)], lambda: not src.queue and not src.bits and not src.count,
                         data)
        segs = []
        for v in data:
            bits = [0] + [(v >> i) & 1 for i in range(8)]
            if par != "N":
                bits.append(ad._parity_even(v) ^ (par == "O"))
            bits += [1] * (stop + gap)
            segs += [(b ^ inv, T) for b in bits]
        w = Wave(segs, 1 ^ inv)
        return Phase([(w, 1 ^ inv)], lambda: w.done, data)

    expect_stop = 2 if stop + gap >= 2 else 1
    return Trial("UART", [("bit_clocks", T, 0.015), ("inverted", inv, None),
                          ("parity", par, None), ("stop_bits", expect_stop, None)],
                 [phase(30), phase(16)], info=dict(framing=framing, model=model))


def gen_dmx(rng):
    d = rng.randint(1, 4)
    bit = 8 * (d + 1)
    M = rng.randint(6, 10)
    kw = dict(break_bits=rng.randint(22, 30), mab_bits=rng.randint(2, 4), gap_bits=rng.randint(0, 1))

    def phase(nf):
        frames = [[0] + _bytes(rng, M) for _ in range(nf)]
        dmx = DmxController(frames, bit, **kw)
        dmx.go = True
        return Phase([(dmx, 1)], lambda: dmx.done, [f[1:] for f in frames])

    return Trial("DMX512", [("bit_clocks", bit, 0.02), ("channels", M, None),
                            ("start_code", 0, None)], [phase(3), phase(2)])


def gen_sbus(rng):
    d = rng.randint(0, 2)
    cpb = 10 * (d + 1)

    def phase(nf):
        frames = [pack_frame([rng.randrange(2048) for _ in range(16)], rng.randrange(16))
                  for _ in range(nf)]
        tx = SbusTransmitter(frames, cpb, period_bits=340, lead_bits=20)
        tx.go = True
        from .sbus import unpack_frame
        return Phase([(tx, 0)], lambda: tx.done, frames if nf == 1 else
                     [unpack_frame(f) for f in frames])

    return Trial("S.BUS", [("bit_clocks", cpb, 0.02), ("inverted", True, None),
                           ("parity", "E", None)], [phase(1), phase(2)])


def gen_nec(rng):
    unit = 8 * rng.randint(4, 8)
    scale = 1 + rng.uniform(-0.03, 0.03)

    def frame():
        return ("frame", rng.randrange(256), rng.randrange(256))

    def phase(events):
        rem = NecRemote(unit, events, gap=30, scale=scale, lead=4)
        return Phase([(rem, 1)], lambda: rem.done, [tuple(e) for e in events])

    return Trial("NEC IR", [("unit_clocks", unit * scale, 0.02)],
                 [phase([frame(), ("repeat",)]), phase([frame(), ("repeat",), frame()])])


def gen_sent(rng):
    tick = rng.uniform(12, 24)
    pause = rng.choice([None, 290])

    def phase(nf):
        frames = [(rng.randrange(16), [rng.randrange(16) for _ in range(6)]) for _ in range(nf)]
        s = SentSensor(frames, tick, pause=pause)
        s.go = True
        return Phase([(s, 1)], lambda: s.done, [(st, tuple(dt), True) for st, dt in frames])

    return Trial("SENT", [("tick_clocks", tick, 0.01)], [phase(6), phase(4)])


def gen_irda(rng):
    d = rng.randint(1, 3)
    T = 16 * (d + 1) * (1 + rng.uniform(-0.015, 0.015))
    gap = rng.randint(1, 3)

    def phase(n):
        data = _bytes(rng, n)
        tx = IrdaTransmitter(data, T, gap_bits=gap)
        tx.go = True
        return Phase([(tx, 1)], lambda: tx.done, data)

    return Trial("IrDA SIR", [("bit_clocks", T, 0.02)], [phase(16), phase(10)])


def gen_dshot(rng):
    T = rng.uniform(32, 100)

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

    return Trial("DShot", [("bit_clocks", T, 0.02)], [phase(5), phase(6)])


def gen_ws2812(rng):
    T = rng.uniform(30, 70)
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
                 [phase(3, 1), phase(2, 2)])


def gen_pwm(rng):
    P = rng.randint(40, 300)

    def phase(n):
        highs = [rng.randint(8, P - 8) for _ in range(n)]
        segs = []
        for h in highs:
            segs += [(1, h), (0, P - h)]
        wv = Wave(segs, 0)
        return Phase([(wv, 0)], lambda: wv.done, highs)

    return Trial("PWM", [("period_clocks", P, 0.005)], [phase(70), phase(50)])


def gen_onewire(rng):
    us = rng.uniform(2, 3)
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
                 [phase(3, (2, 2)), phase(2, (2, 3))])


def gen_manchester(rng):
    k = rng.randint(2, 4)
    T = 5 * (k + 1) * (1 + rng.uniform(-0.03, 0.03))

    def phase(nf, nb):
        frames = [_bytes(rng, rng.randint(*nb)) for _ in range(nf)]
        segs = []
        for f in frames:
            bits = [(v >> i) & 1 for v in [0x55, 0x55, 0xD5] + f for i in range(8)]
            for b in bits:
                segs += [(1 - b, T / 2), (b, T / 2)]
            segs.append((0, 8 * T))
        wv = Wave(segs, 0)
        return Phase([(wv, 0)], lambda: wv.done, frames)

    return Trial("Manchester (Ethernet-style framing)",
                 [("bit_clocks", T, 0.03), ("convention", "IEEE 802.3", None)],
                 [phase(2, (5, 5)), phase(2, (4, 8))])


def gen_i2c(rng):
    h = rng.uniform(14, 30)
    swap = rng.random() < 0.5

    def phase():
        addr, rw, data = rng.randrange(128), rng.randrange(2), _bytes(rng, 2)
        scl, sda = [], []

        def seg(c, d, dur):
            scl.append((c, dur))
            sda.append((d, dur))

        seg(1, 0, h)                     # START: SDA falls while SCL is high
        seg(0, 0, h / 2)
        for v in [addr << 1 | rw] + data:
            for b in [(v >> (7 - i)) & 1 for i in range(8)] + [0]:   # + ACK (target)
                seg(0, b, h / 2)
                seg(1, b, h)
                seg(0, b, h / 2)
        seg(0, 0, h / 2)                 # STOP: SDA rises while SCL is high
        seg(1, 0, h / 2)
        seg(1, 1, h)
        a, b = Wave(scl, 1), Wave(sda, 1)
        devs = [(b, 1), (a, 1)] if swap else [(a, 1), (b, 1)]
        return Phase(devs, lambda: a.done and b.done,
                     [(addr, "read" if rw else "write", data, [True] * 3)])

    return Trial("I2C", [("scl", "b" if swap else "a", None)], [phase(), phase()], two_wire=True)


def gen_spi(rng):
    half = rng.randint(8, 24)
    swap = rng.random() < 0.5

    def phase():
        data = _bytes(rng, 3)
        ctl = SpiController(0, [data], half=half, gap=20)
        ctl.go = True
        cs, sck, mosi = ctl.ports()
        devs = [(mosi, 0), (sck, 0)] if swap else [(sck, 0), (mosi, 0)]
        return Phase(devs + [(cs, 1)], lambda: ctl.done, [data])

    return Trial("SPI", [("sck", "b" if swap else "a", None), ("mode", 0, None)],
                 [phase(), phase()], two_wire=True)


def gen_noise(rng):
    """A negative control: random edges (6-400 clocks apart, as replay.py's
    "protocol nobody has seen"). The right answer is "unknown"."""
    lo, hi = 6, rng.choice([60, 400])

    def phase():
        segs, lvl = [], 1
        for _ in range(140):
            lvl ^= 1
            segs.append((lvl, rng.randint(lo + 1, hi)))
        wv = Wave(segs, 1)
        return Phase([(wv, 1)], lambda: wv.done, [])

    return Trial("unknown", [], [phase(), phase()])


GENERATORS = {"uart": gen_uart, "dmx": gen_dmx, "sbus": gen_sbus, "nec": gen_nec,
              "sent": gen_sent, "irda": gen_irda, "dshot": gen_dshot, "ws2812": gen_ws2812,
              "pwm": gen_pwm, "onewire": gen_onewire, "manchester": gen_manchester,
              "i2c": gen_i2c, "spi": gen_spi, "noise": gen_noise}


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


async def run_trial(b, trial, clkdiv=0, limit=3_000_000):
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


def ideal_recordings(trial, phase=0, limit=400_000):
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
    while not ph.done() and max(len(x) for x in times[:nrec]) < most and t < limit:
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
    return False


def check(trial, det, live=True):
    """Problems with a detection (empty = right protocol, parameters within
    tolerance, data exact)."""
    if det.protocol != trial.protocol:
        return [f"named {det.protocol!r}, not {trial.protocol!r} (runner-up {det.alternatives[:2]})"]
    if trial.protocol == "unknown":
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
    if trial.protocol == "S.BUS":
        ok = len(data) == 1 and len(data[0]) >= 8 and data[0] == p1[0][:len(data[0])]
    else:
        ok = _prefix_ok(data, p1)
    if not ok:
        out.append(f"recording decoded as {data!r}, want the start of {p1!r}")
    if live:
        want = trial.phases[1].truth
        if det.live != want:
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
         "ws2812": 1, "pwm": 1, "onewire": 1, "manchester": 1, "i2c": 1, "spi": 2}

SCENARIOS = [_scenario(n, s) for n, s in SEEDS.items()]
