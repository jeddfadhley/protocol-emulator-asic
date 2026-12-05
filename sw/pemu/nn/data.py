"""Simulated recordings for the classifier: the autodetect generators
(sw/pemu/more/autodetect.py: 17 protocols with random parameters, plus the
NEGATIVES), stretched onto realistic rates and impaired, then recorded as
record.pasm would (pulses under 6 ticks lost, 16-bit wrap, at most N runs).

One *base* trial (a generator call) gives the native edge times of one or
two wires; `augment()` turns it into a recording:

  rate        the shortest pulse lands log-uniformly on 7..30,000 ticks
              (WS2812 at 50 MHz is ~18 ticks, 115,200 baud 434, 1-Wire's
              short slot 50-750, NEC IR's unit 28,000)
  start       the recording starts at a random edge of the traffic (the
              traffic repeats: phases 1, 2, 1, 2, ... with idle between)
  length      N runs, log-uniform 24..1,022 (or capped at 127, v4)
  polarity    inverted with p = 0.5 (receivers and line drivers invert)
  sampling    p = 0.5: edges snapped to a sampler's grid of 2.5-60 samples
              per shortest pulse (a logic analyser's capture, resampled)
  jitter      p = 0.7: every edge moved by up to +-0..8% of the shortest
              pulse (uniform)
  glitches    p = 0.3: 1-3 pulses of 6..max(6, unit/4) ticks inserted
  wrap        intervals over 65,535 ticks wrap, as record.pasm's do

AUG3 (round 3, aug=3): AUG2 plus ringing (a 6-12 tick double toggle after
5-50% of edges, on 20% of recordings), a burst of 4-30 random edges (15%),
sampler grids down to 0.7 samples per shortest pulse (undersampling).

AUG2 (round 2, aug=2): recordings from 16 runs (not 24), a long quiet
spell (20-5,000 units) after 30% of the traffic repeats, glitches on 40%
(1-5 of them), sampler grids on 60% down to 1.5 samples per shortest pulse.

Families (FAMILY): line codes, which is what timing statistics can see.
"""

import math
import random

from ..more import autodetect as m
from . import features as F

# PERIODIC = clocks and PWM: a fixed-duty PWM *is* a clock to timing
# statistics (merged after looking at the DEV captures, see the report)
FAMILIES = ["NRZ", "MANCH", "PULSE", "PWMBIT", "ONEWIRE", "PERIODIC", "UNKNOWN"]

# (generator, wire) -> (family, fine label). wire 0/1 of a two-wire trial:
# the clock (or D0) wire is whichever the generator put first unless
# swapped; WIRE below picks it by name from the trial.
SOURCES = {
    # name: (generator fn, family, fine label, which wire: "a"/"clock"/"data")
    "uart": (m.gen_uart, "NRZ", "uart", "a"),
    "dmx": (m.gen_dmx, "NRZ", "dmx", "a"),
    "sbus": (m.gen_sbus, "NRZ", "sbus", "a"),
    "lin": (m.gen_lin, "NRZ", "lin", "a"),
    "prbs": (m.gen_prbs, "NRZ", "prbs", "a"),
    "nec": (m.gen_nec, "PULSE", "nec", "a"),
    "sent": (m.gen_sent, "PULSE", "sent", "a"),
    "irda": (m.gen_irda, "PULSE", "irda", "a"),
    "dshot": (m.gen_dshot, "PWMBIT", "dshot", "a"),
    "ws2812": (m.gen_ws2812, "PWMBIT", "ws2812", "a"),
    "pwm": (m.gen_pwm, "PERIODIC", "pwm", "a"),
    "onewire": (m.gen_onewire, "ONEWIRE", "onewire", "a"),
    "manchester": (m.gen_manchester, "MANCH", "manchester", "a"),
    "i2c_scl": (m.gen_i2c, "PERIODIC", "i2c", "clock"),
    "spi_sck": (m.gen_spi, "PERIODIC", "spi", "clock"),
    "ps2_clk": (m.gen_ps2, "PERIODIC", "ps2", "clock"),
    "i2c_sda": (m.gen_i2c, "NRZ", "i2c", "data"),
    "spi_mosi": (m.gen_spi, "NRZ", "spi", "data"),
    "ps2_data": (m.gen_ps2, "NRZ", "ps2", "data"),
    "wiegand": (m.gen_wiegand, "PULSE", "wiegand", "clock"),
    # negatives (signals autodetect does not decode) and their line code
    "nrz": (m.NEGATIVES["nrz"], "NRZ", "nrz", "a"),
    "can": (m.NEGATIVES["can"], "NRZ", "can", "a"),
    "usb_ls": (m.NEGATIVES["usb_ls"], "NRZ", "usb_ls", "a"),
    "uart9": (m.NEGATIVES["uart9"], "NRZ", "uart9", "a"),
    "sirc": (m.NEGATIVES["sirc"], "PULSE", "sirc", "a"),
    "rc5": (m.NEGATIVES["rc5"], "MANCH", "rc5", "a"),
    "dali": (m.NEGATIVES["dali"], "MANCH", "dali", "a"),
    "square": (m.NEGATIVES["square"], "PERIODIC", "square", "a"),
    "clock_burst": (None, "PERIODIC", "unknown", "a"),   # _clock_burst below
    "pwm_fixed": (None, "PERIODIC", "pwm", "a"),        # _pwm_fixed below
    # round 3 negatives (UNKNOWN), see NEG3
    "rand_switch": (None, "UNKNOWN", "unknown", "a"),
    "glitchy_idle": (None, "UNKNOWN", "unknown", "a"),
    "mains": (None, "UNKNOWN", "unknown", "a"),
    "chirp": (None, "UNKNOWN", "unknown", "a"),
    "noise_burst": (None, "UNKNOWN", "unknown", "a"),
    "noise": (m.gen_noise, "UNKNOWN", "noise", "a"),
    "bounce": (m.NEGATIVES["bounce"], "UNKNOWN", "bounce", "a"),
    "grid_noise": (m.NEGATIVES["grid_noise"], "UNKNOWN", "grid_noise", "a"),
}

# Held out of training entirely (evaluation only): one per family where
# the family has more than one source.
HELD_OUT = ["sbus", "usb_ls", "sirc", "rc5", "dshot", "i2c_scl", "grid_noise"]
# a bus's data wire is only ever classified as part of a pair (see
# model.classify_pair: the clock wire decides), so it is not a training class
DATA_WIRES = ["i2c_sda", "spi_mosi", "ps2_data"]
SINGLE = [s for s in SOURCES if s not in DATA_WIRES]
TRAIN_SOURCES = [s for s in SINGLE if s not in HELD_OUT]

# the 17 autodetect protocols (fine labels) + unknown, for the fine report
FINE = ["uart", "dmx", "sbus", "nec", "sent", "irda", "dshot", "ws2812", "pwm", "onewire",
        "manchester", "i2c", "spi", "prbs", "lin", "ps2", "wiegand", "unknown"]
FINE_SOURCES = ["uart", "dmx", "sbus", "lin", "prbs", "nec", "sent", "irda", "dshot", "ws2812",
                "pwm", "onewire", "manchester", "i2c_scl", "spi_sck", "ps2_clk", "wiegand",
                "noise", "bounce", "grid_noise"]


def fine_label(src):
    f = SOURCES[src][2]
    return f if f in FINE else "unknown"


# ----- native edge times from a trial -----

def _dev_edges(phase, limit=3_000_000):
    """Edge times (clocks) and idle level of every wire of a phase."""
    devs = phase.devs
    if all(type(d) is m.Wave for d, _ in devs if d is not None):
        out = []
        for w, idle in devs:
            ts, lvl = [], idle
            for when, v in w.plan:
                if v != lvl:
                    ts.append(max(when, 0))
                    lvl = v
            out.append((idle, ts, w.end))
        return out
    lv = [idle for _, idle in devs]
    ts = [[] for _ in devs]
    t = 0
    while not phase.done() and t < limit:
        for k, (d, _) in enumerate(devs):
            if d is None:
                continue
            v = d.step(0)
            if v != lv[k]:
                ts[k].append(t)
                lv[k] = v
        t += 1
    return [(idle, ts[k], t + 200) for k, (_, idle) in enumerate(devs)]


def _wire_index(trial, which):
    if which == "a" or not trial.two_wire:
        return 0
    key = {"I2C": "scl", "SPI": "sck", "PS/2": "clock", "Wiegand": "d0"}[trial.protocol]
    swapped = dict((k, v) for k, v, _ in trial.params).get(key) == "b"
    clock = 1 if swapped else 0
    return clock if which == "clock" else 1 - clock


class BiasedRandom(random.Random):
    """A generator's rng whose *data* draws (randrange of 2, 128, 256, 512:
    bits, 7/8/9-bit words) follow one of several real-world patterns:
    uniform, mostly zeros, mostly ones, one constant value, ASCII text.
    Real traffic is rarely uniform (an LED strip at low brightness, an idle
    DMX universe, silence on S/PDIF)."""

    def __init__(self, seed, mode=None):
        super().__init__(seed)
        self.mode = mode if mode is not None else self.choice(
            ["uniform", "uniform", "zeros", "ones", "const", "ascii"])
        self.p1 = self.uniform(0.02, 0.3) if self.mode == "zeros" else self.uniform(0.7, 0.98)
        self.const = super().randrange(256)

    def randrange(self, start, stop=None, step=1):
        n = start if stop is None else None
        if n not in (2, 128, 256, 512) or self.mode == "uniform":
            return super().randrange(start, stop, step)
        if self.mode == "const":
            return self.const % n
        if self.mode == "ascii":
            return self.choice(b"etaoin shrdlu ETAOIN 0123456789\r\n") % n
        bits = n.bit_length() - 1
        return sum((self.random() < self.p1) << i for i in range(bits))


def _clock_burst(rng):
    """A clock as real buses drive it: duty 15-85%, the odd stretched
    cycle, bursts of 8/9/16/24 cycles (or continuous) with gaps."""
    T = m._logu(rng, 100, 1000)
    duty = rng.uniform(0.15, 0.85)
    burst = rng.choice([8, 9, 16, 24, 0])
    var = rng.uniform(0, 0.12)
    gap = rng.uniform(0.5, 20)
    idle = rng.randrange(2)

    def segs():
        out = []
        for _ in range(4 if burst else 1):
            for _ in range(burst or 150):
                a = T * duty * (1 + rng.uniform(-var, var))
                b = T * (1 - duty) * (1 + rng.uniform(-var, var))
                if rng.random() < 0.05:
                    b *= rng.uniform(1.5, 4)          # a stretched cycle
                out += [(1 - idle, a), (idle, b)]
            out.append((idle, gap * T))
        return out

    def phase():
        w = m.Wave(segs(), idle)
        return m.Phase([(w, idle)], lambda: w.done, [])
    return m.Trial("unknown", [], [phase(), phase()], info=dict(unit=T * min(duty, 1 - duty)))


def _pwm_fixed(rng):
    """PWM at a fixed (or slowly drifting) duty: LED dimming, a held servo."""
    P = m._logu(rng, 400, 5000)
    d = rng.uniform(0.02, 0.98)
    drift = rng.choice([0, 0, 0.002, 0.01])

    def phase():
        segs, x = [], d
        for _ in range(150):
            x = min(0.98, max(0.02, x + rng.uniform(-drift, drift)))
            segs += [(1, max(1.0, P * x)), (0, max(1.0, P * (1 - x)))]
        w = m.Wave(segs, 0)
        return m.Phase([(w, 0)], lambda: w.done, [])
    return m.Trial("PWM", [], [phase(), phase()], info=dict(unit=P * min(d, 1 - d)))


def _segs_trial(segs_fn, idle_fn=lambda rng: 1, unit=100.0):
    def gen(rng):
        def phase():
            idle = idle_fn(rng)
            w = m.Wave(segs_fn(rng), idle)
            return m.Phase([(w, idle)], lambda: w.done, [])
        return m.Trial("unknown", [], [phase(), phase()], name_only=True, info=dict(unit=unit))
    return gen


# NEG3 (round 3): signals that are no line code, as the UNKNOWN class.
def _rand_switch(rng):
    """Random switching: exponential gaps whose mean wanders by 30x."""
    out, lvl, mu = [], 1, 100.0
    for _ in range(300):
        if rng.random() < 0.05:
            mu = 100.0 * math.exp(rng.uniform(0, math.log(30)))
        lvl ^= 1
        out.append((lvl, max(8.0, rng.expovariate(1 / mu))))
    return out


def _glitchy_idle(rng):
    """A quiet line with sparse random spikes (crosstalk, ESD)."""
    out, idle = [], 1
    for _ in range(80):
        out.append((idle, 100 * math.exp(rng.uniform(math.log(5), math.log(500)))))
        out.append((1 - idle, rng.uniform(8, 300)))
    return out


def _mains(rng):
    """A slow wave through a comparator without hysteresis: a few random
    chatter edges at every crossing."""
    P = 100 * rng.uniform(50, 400)
    out = []
    for k in range(40):
        lvl = k & 1
        n = rng.choice([0, 1, 2, 3, 5])
        for _ in range(n):
            out += [(lvl, rng.uniform(8, P / 200)), (1 - lvl, rng.uniform(8, P / 200))]
        out.append((lvl, P / 2 * rng.uniform(0.8, 1.2)))
    return out


def _chirp(rng):
    """A square wave whose period sweeps over 2-8x (a VCO, a motor spinning up)."""
    T0, f = rng.uniform(100, 400), math.exp(rng.uniform(math.log(2), math.log(8)))
    n = 200
    return [(k & 1, T0 * f ** (k / n) / 2) for k in range(n)]


def _noise_burst(rng):
    """Bursts of random edges separated by idle."""
    out = []
    for _ in range(8):
        for k in range(rng.randint(6, 40)):
            out.append((k & 1, rng.uniform(8, 1000)))
        if len(out) % 2:
            out.append((0, rng.uniform(8, 1000)))
        out.append((1, rng.uniform(1e4, 1e5)))
    return out


_GEN = {"clock_burst": _clock_burst, "pwm_fixed": _pwm_fixed,
        "rand_switch": _segs_trial(_rand_switch), "glitchy_idle": _segs_trial(_glitchy_idle),
        "mains": _segs_trial(_mains, lambda r: r.randrange(2)), "chirp": _segs_trial(_chirp),
        "noise_burst": _segs_trial(_noise_burst)}
NEG3 = ["rand_switch", "glitchy_idle", "mains", "chirp", "noise_burst"]


# NEG5 (round 5, ROUND5.md): more signals that are no line code (UNKNOWN),
# shaped after the real negatives (control lines, parallel buses, switches),
# and two more PERIODIC sources. Durations in native units (>= 100 for any
# pulse: Wave rounds to whole units); the unit is taken from the edges.
def _gpio_toggle(rng):
    """A GPIO driven by software: single pulses or level changes at
    irregular times (exponential gaps whose mean wanders over 2 decades),
    pulse widths spread over 2 decades."""
    out, idle = [], 1
    mu = 100 * math.exp(rng.uniform(math.log(3), math.log(300)))
    for _ in range(60):
        if rng.random() < 0.15:
            mu = 100 * math.exp(rng.uniform(math.log(3), math.log(300)))
        out.append((idle, max(100.0, rng.expovariate(1 / mu))))
        if rng.random() < 0.6:                          # a pulse (and back)
            out.append((1 - idle, 100 * math.exp(rng.uniform(0, math.log(100)))))
        else:                                           # a level change
            idle = 1 - idle
    return out


def _parallel_bit(rng):
    """One line of a parallel data/address bus: a value per bus cycle (wait
    states: 1-3 cycles), random biased data or an address-counter bit
    (period 2^(k+1) cycles, with jumps), in bursts of 4-64 cycles."""
    T = rng.uniform(100, 300)
    mode = rng.choice(["data", "data", "addr"])
    p1, k = rng.uniform(0.1, 0.9), rng.randint(0, 5)
    a, out = rng.randrange(1 << 12), []
    for _ in range(rng.randint(6, 14)):
        for _ in range(rng.randint(4, 64)):
            if mode == "addr":
                a = a + 1 if rng.random() < 0.9 else rng.randrange(1 << 12)
                v = (a >> k) & 1
            else:
                v = int(rng.random() < p1)
            d = T * rng.choice([1, 1, 1, 1, 2, 3])
            if out and out[-1][0] == v:
                out[-1] = (v, out[-1][1] + d)
            else:
                out.append((v, d))
        v = out[-1][0]                                  # the bus idles at its last value
        out[-1] = (v, out[-1][1] + T * math.exp(rng.uniform(math.log(5), math.log(500))))
    return out


def _bounce_burst(rng):
    """Mechanical switch presses: each change of state is a burst of 2-30
    bounces (widths drifting), then a level held for 20-5,000 units."""
    out, lvl = [], 1
    for _ in range(rng.randint(6, 14)):
        w = rng.uniform(100, 500)
        for _ in range(rng.randint(2, 30)):
            out.append((1 - lvl, max(100.0, w * rng.uniform(0.3, 1.5))))
            out.append((lvl, max(100.0, w * rng.uniform(0.3, 2.0))))
            w *= rng.uniform(0.85, 1.1)
        lvl = 1 - lvl
        out.append((lvl, 100 * math.exp(rng.uniform(math.log(20), math.log(5000)))))
    return out


def _random_burst(rng):
    """Bursts of random edges, widths log-uniform over 0.5-2 decades (per
    burst), short gaps between bursts."""
    out = []
    for _ in range(rng.randint(4, 10)):
        hi = 100.0 * math.exp(rng.uniform(math.log(3), math.log(100)))
        for k in range(2 * rng.randint(4, 30)):
            out.append(((k & 1) ^ 1, math.exp(rng.uniform(math.log(100), math.log(hi)))))
        out.append((1, hi * rng.uniform(2, 30)))
    return out


def _keyscan(rng):
    """A keyboard-matrix column line: in each scan frame (R row slots of T)
    low during the slots of the keys held; the held set changes every few
    frames, with contact bounce at some presses."""
    R, T = rng.choice([4, 5, 6, 8, 12, 16]), rng.uniform(100, 400)
    held, out = set(), []
    pk = rng.uniform(0.05, 0.4)
    for f in range(rng.randint(20, 60)):
        if f == 0 or rng.random() < 0.4:
            held = {r for r in range(R) if rng.random() < pk}
        for r in range(R):
            if r in held and rng.random() < 0.15:      # contact bounce
                out += [(0, T * 0.4), (1, max(100.0, T * 0.3)), (0, T * 0.5)]
            else:
                out.append((0 if r in held else 1, T))
        out.append((1, max(100.0, T * rng.uniform(0, 3))))      # idle between frames
    return out


def _quadrature(rng):
    """One channel of a hand-turned rotary encoder: the speed wanders,
    direction reverses (a short or long run there), contact bounce at some
    edges, rests between turns."""
    out, lvl = [], 0
    for _ in range(rng.randint(3, 8)):
        v = 100 * math.exp(rng.uniform(0, math.log(30)))      # half period
        for _ in range(rng.randint(5, 40)):
            v *= math.exp(rng.uniform(-0.25, 0.25))
            d = max(100.0, v * rng.uniform(0.6, 1.4))
            if rng.random() < 0.1:                             # a reversal
                d *= rng.choice([0.5, 1.5, 2.0])
            if rng.random() < 0.1:                             # bounce
                out += [(1 - lvl, 100.0), (lvl, 100.0)]
            lvl = 1 - lvl
            out.append((lvl, max(100.0, d)))
        out.append((lvl, 100 * math.exp(rng.uniform(math.log(50), math.log(5000)))))
    return out


def _threshold_chatter(rng):
    """A slow noisy level through a comparator without hysteresis: long
    runs of random length and 0-20 chatter pulses at every crossing."""
    out, lvl = [], 0
    for _ in range(rng.randint(10, 40)):
        for _ in range(rng.randint(0, rng.choice([0, 1, 2, 4, 8, 20]))):
            out += [(1 - lvl, rng.uniform(100, 400)), (lvl, rng.uniform(100, 600))]
        lvl = 1 - lvl
        out.append((lvl, 100 * math.exp(rng.uniform(math.log(10), math.log(2000)))))
    return out


def _servo(rng):
    """RC servo: a 1-2 ms pulse every 14-25 ms (100 units per ms), the width
    sweeping (ramp or sine) or held with small jitter."""
    P = rng.uniform(14, 25) * 100
    mode = rng.choice(["ramp", "sine", "hold"])
    w0, ph, rate = rng.uniform(100, 200), rng.uniform(0, 6.3), rng.uniform(0.01, 0.2)
    segs = []
    for k in range(150):
        if mode == "ramp":
            w = 100 + 100 * ((w0 / 100 - 1 + rate * k / 5) % 1.0)
        elif mode == "sine":
            w = 150 + 50 * math.sin(ph + rate * k)
        else:
            w = w0 + rng.uniform(-2, 2)
        segs += [(1, w), (0, P - w)]
    return segs


def _pwm_sweep(rng):
    """PWM whose duty sweeps (2-98%, ramp or triangle) over the traffic."""
    P = m._logu(rng, 400, 5000)
    lo, hi = rng.uniform(0.02, 0.3), rng.uniform(0.7, 0.98)
    n, tri = rng.randint(40, 300), rng.random() < 0.5
    segs = []
    for k in range(300):
        x = (k % n) / n
        if tri:
            x = 1 - abs(2 * x - 1)
        d = lo + (hi - lo) * x
        segs += [(1, max(100.0, P * d)), (0, max(100.0, P * (1 - d)))]
    return segs


def _trial5(segs_fn, idle=1, unit=None):
    def gen(rng):
        def phase():
            w = m.Wave(segs_fn(rng), idle)
            return m.Phase([(w, idle)], lambda: w.done, [])
        return m.Trial("unknown", [], [phase(), phase()], name_only=True,
                       info={} if unit is None else dict(unit=unit))
    return gen


NEG5 = ["gpio_toggle", "parallel_bit", "bounce_burst", "random_burst", "keyscan", "quadrature",
        "threshold_chatter"]
NEG5_HELD = ["quadrature", "threshold_chatter"]          # held out of training (ROUND5.md)
NEG5_TRAIN = [s for s in NEG5 if s not in NEG5_HELD]
PER5 = ["servo", "pwm_sweep"]                            # PERIODIC: answering PERIODIC is right
_GEN.update({"gpio_toggle": _trial5(_gpio_toggle), "parallel_bit": _trial5(_parallel_bit),
             "bounce_burst": _trial5(_bounce_burst), "random_burst": _trial5(_random_burst),
             "keyscan": _trial5(_keyscan), "quadrature": _trial5(_quadrature, 0),
             "threshold_chatter": _trial5(_threshold_chatter, 0),
             "servo": _trial5(_servo, 0, 100.0), "pwm_sweep": _trial5(_pwm_sweep, 0)})
# appended after SINGLE / TRAIN_SOURCES were fixed: earlier sets, seeds and
# vectors (list(SOURCES).index, SINGLE, TRAIN_SOURCES) are unchanged
SOURCES.update({s: (None, "UNKNOWN", "unknown", "a") for s in NEG5})
SOURCES.update({"servo": (None, "PERIODIC", "pwm", "a"), "pwm_sweep": (None, "PERIODIC", "pwm", "a")})


def base(src, seed, mode=None):
    """Native timing of one trial: (idle level, [phase edge lists], unit,
    [phase end times]) for the wire the source names; also the other wire
    of a two-wire trial (for pair tests) as .other."""
    gen, fam, fine, which = SOURCES[src]
    rng = BiasedRandom(seed, mode)
    trial = (gen or _GEN[src])(rng)
    k = _wire_index(trial, which)
    phases = []
    other = []
    for ph in trial.phases:
        ed = _dev_edges(ph)
        idle, ts, end = ed[k]
        phases.append((ts, end))
        if trial.two_wire:
            other.append(ed[1 - k][:2] + (ed[1 - k][2],))
    unit = trial.info.get("unit")
    if unit is None:                      # negatives: from the edges
        d = sorted(b - a for ts, _ in phases for a, b in zip(ts, ts[1:]) if b > a)
        unit = d[len(d) // 10] if d else 20
    return dict(src=src, family=fam, fine=fine_label(src), idle=ed[k][0], phases=phases,
                unit=float(unit), other=other, two=trial.two_wire,
                other_idle=(trial.phases[0].devs[1 - k][1] if trial.two_wire else None))


def _stream(phases, need, rng, long_idle=0.0, unit=1.0):
    """Edge times of the traffic repeated (phase 1, 2, 1, 2, ...) until
    `need` edges, with a random idle (0-20 units of the phase's own
    length / 10) between repeats. Each phase starts and ends at idle."""
    out, t0, i = [], 0, 0
    if not any(ts for ts, _ in phases):
        return out
    while len(out) < need:
        ts, end = phases[i % len(phases)]
        if len(ts) % 2:                   # a phase must end at the idle level
            ts = ts[:-1]
        out += [t0 + x for x in ts]
        t0 += end + rng.uniform(0, 0.1) * end
        if long_idle and rng.random() < long_idle:      # a long quiet spell
            t0 += unit * math.exp(rng.uniform(math.log(20), math.log(5000)))
        i += 1
    return out


def augment(b, rng, nmax=1022, nmin=24, invert=None, ideal=False, aug=1, nfix=None):
    """One recording (record.pasm words) from a base trial. aug=2: round 2's
    capture augmentation (see AUG2). nfix: record exactly nfix runs (the
    on-chip 128-run window; the random draw for n is still made, so the
    rest of the stream is as without it); can come back shorter when
    glitches are dropped."""
    a2 = aug >= 2
    a3 = aug >= 3
    a4 = aug >= 4
    if a2:
        nmin = 16
    n = round(math.exp(rng.uniform(math.log(nmin), math.log(nmax))))
    if nfix:
        n = nfix
    unit = b["unit"]
    target = math.exp(rng.uniform(math.log(7), math.log(30000)))
    if a4 and b["src"] in DOC_US and rng.random() < 0.5:
        target = doc_ticks(b["src"], rng)
    s = target / unit
    start = rng.randrange(0, max(1, min(400, 3 * n)))
    ts = _stream(b["phases"], start + n + 64, rng, 0.3 if a2 else 0.0, unit)[start:]
    if len(ts) < 4:
        return None
    t = [x * s for x in ts]
    level0 = b["idle"] ^ (start & 1)
    if invert is None:
        invert = rng.random() < 0.5
    level0 ^= invert
    if not ideal:
        if rng.random() < 0.7:            # jitter
            J = rng.uniform(0, 0.08) * target
            t = [x + rng.uniform(-J, J) for x in t]
        if rng.random() < (0.4 if a2 else 0.3):            # glitches
            for _ in range(rng.randint(1, 5 if a2 else 3)):
                w = rng.uniform(6, max(6.5, target / 4))
                at = rng.uniform(t[0], t[-1])
                t += [at, at + w]
        t.sort()
        if a3 and rng.random() < 0.2:                       # ringing after edges
            p = rng.uniform(0.05, 0.5)
            extra = []
            for x in t:
                if rng.random() < p:
                    d = rng.uniform(6, 12)
                    extra += [x + d, x + d + rng.uniform(6, 12)]
            t = sorted(t + extra)
        if a3 and rng.random() < 0.15:                      # a burst of noise
            a = rng.uniform(t[0], t[-1])
            t = sorted(t + [a + rng.uniform(0, 30 * target) for _ in range(2 * rng.randint(2, 15))])
        if a4:
            t = _aug4(t, level0, target, rng)
        lo = 0.7 if a3 else (1.5 if a2 else 2.5)            # a3: undersampling too
        if rng.random() < (0.6 if a2 else 0.5):            # a sampler's grid
            q = target / math.exp(rng.uniform(math.log(lo), math.log(60)))
            if q >= 1.5:
                ph = rng.uniform(0, q)
                t = [math.floor((x + ph) / q) * q for x in t]
    ti = [int(round(x)) for x in t]
    from .sigrok_dumps import record
    return record(level0, ti, max_runs=n)


# AUG4 (round 4, aug=4; ROUND4.md): AUG3 plus
#   documented rates  p = 0.5 (sources in DOC_US): the shortest pulse drawn
#                     log-uniformly from the protocol's documented range
#                     (microseconds, +-10%), put on PEMU's 50 MHz clock and
#                     divided by the CLKDIV that "auto" would pick (the
#                     smallest 2^k - 1 that keeps 40 units under 65,536
#                     ticks); at least 7 ticks (faster is what record.pasm
#                     cannot see at all)
#   duty distortion   p = 0.4: one level's pulses longer by d, the other's
#                     shorter, |d| <= 25% of the shortest pulse (slow or
#                     asymmetric edges, optocouplers, IR receivers)
#   heavy jitter      p = 0.3: gaussian edge noise, sigma <= 10% of the
#                     shortest pulse, and 2% of edges moved by up to 30%
#   idle gaps         p = 0.3: 1-3 gaps of 20-5,000 units inside the traffic
#   clock drift       p = 0.3: the time base stretched by up to +-5% over the window
#   more glitches     p = 0.3: 1-8 extra pulses of 6..max(6.5, unit / 3) ticks
DOC_US = {
    "uart": (1.0, 3333), "uart9": (1.0, 3333), "dmx": (4, 4), "sbus": (10, 10), "lin": (50, 1000),
    "prbs": (0.1, 1000), "nrz": (0.1, 1000), "can": (1, 100), "usb_ls": (0.667, 0.667),
    "nec": (450, 700), "sirc": (500, 700), "sent": (3, 90), "irda": (1.4, 80), "wiegand": (20, 200),
    "dshot": (0.6, 2.5), "ws2812": (0.3, 0.45), "onewire": (1, 15), "manchester": (0.05, 500),
    "rc5": (800, 950), "dali": (400, 440), "pwm": (1, 5000), "pwm_fixed": (1, 5000),
    "square": (0.05, 10000), "clock_burst": (0.05, 1000), "i2c_scl": (0.4, 50), "spi_sck": (0.05, 50),
    "ps2_clk": (30, 50),
    "servo": (1000, 1000), "pwm_sweep": (1, 5000),          # round 5
}


def doc_ticks(src, rng):
    lo, hi = DOC_US[src]
    us = math.exp(rng.uniform(math.log(lo * 0.9), math.log(hi * 1.1)))
    clocks = us * 50.0
    div = next((d for d in [0, 1, 3, 7, 15, 31, 63, 127, 255, 511, 1023] if clocks / (d + 1) * 40 <= 65535), 1023)
    return max(7.0, clocks / (div + 1))


def _aug4(t, level0, target, rng):
    """AUG4's extra impairments on sorted edge times t (level0 = the level
    before t[0])."""
    if rng.random() < 0.4:                                  # duty distortion
        d = rng.uniform(-0.25, 0.25) * target
        up = level0 ^ 1                                     # the level after edge 0
        t = [x + (d if ((i & 1) == 0) == bool(up) else 0.0) for i, x in enumerate(t)]
        t.sort()
    if rng.random() < 0.3:                                  # heavy jitter
        sg = rng.uniform(0, 0.10) * target
        t = sorted(x + rng.gauss(0, sg) + (rng.uniform(-0.3, 0.3) * target if rng.random() < 0.02 else 0.0)
                   for x in t)
    if rng.random() < 0.3:                                  # idle gaps inside the traffic
        for _ in range(rng.randint(1, 3)):
            k = rng.randrange(1, len(t))
            g = target * math.exp(rng.uniform(math.log(20), math.log(5000)))
            t = t[:k] + [x + g for x in t[k:]]
    if rng.random() < 0.3:                                  # clock drift
        e = rng.uniform(-0.05, 0.05)
        t0, span = t[0], max(1.0, t[-1] - t[0])
        t = [x + e * (x - t0) * (x - t0) / (2 * span) for x in t]
    if rng.random() < 0.3:                                  # more glitches
        for _ in range(rng.randint(1, 8)):
            w = rng.uniform(6, max(6.5, target / 3))
            at = rng.uniform(t[0], t[-1])
            t += [at, at + w]
        t.sort()
    return t


def sample_set(sources, n_base, n_aug, seed0, nmax=1022, ideal=False, mode=None, aug=1):
    """[(features, family index, fine label, src)] : n_base base trials per
    source (seeds seed0 + 1000 * source index + i), n_aug recordings each."""
    out = []
    for si, src in enumerate(sources):
        idx = list(SOURCES).index(src)
        for i in range(n_base):
            seed = seed0 + 1000 * idx + i
            b = base(src, seed, mode)
            rng = random.Random(seed * 7 + 1)
            for _ in range(n_aug):
                w = augment(b, rng, nmax=nmax, ideal=ideal, aug=aug)
                if w is None or len(w) - 2 < F.MIN_RUNS:
                    continue
                out.append((F.extract(w, ext=True, unit=True), FAMILIES.index(b["family"]), b["fine"], src))
    return out
