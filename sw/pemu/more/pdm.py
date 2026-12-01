"""PDM microphone: the 1-bit digital microphones in phones and laptops
(ST MP34DT0x, Infineon IM69D130, Knowles SPH06xx and similar).

The chip supplies a clock (1-3.25 MHz) and the microphone answers each
clock period with one bit. The sound is in the density of ones: a loud
positive pressure gives mostly ones, silence gives exactly half ones.
Inside the microphone a sigma-delta modulator turns the analog signal
into that bit stream. To get audio back, the host low-pass filters and
down-samples the bits (a "decimation filter").

Two microphones can share one data line: one drives it while the clock
is low and is latched on the rising edge, the other drives it while the
clock is high and is latched on the falling edge. The firmware
(sw/programs/pdm_mic.pasm) latches on the RISING edge, so the modelled
microphone is the one that drives its bit after the falling edge (ST's
guidance for its MP34DT0x mics is to sample on the rising edge). Its
clock is 2.5 MHz at 50 MHz (CLKDIV = 0, 20 clocks a period), real speed.
Every 16 bits become one word, and an RX DMA puts 128 words (2048 bits,
0.82 ms) in the packet RAM with no host involvement.

The microphone model reacts only to the chip's clock: on each falling
edge it runs one step of a second-order sigma-delta modulator on the
analog input at that moment (the input is a function of real time, so a
wrong clock rate shows up as a wrong frequency), drives the bit after
tDV = 80 ns, and stops driving 60 ns after the rising edge (then the line
carries noise, standing in for the other microphone or a floating line).
A chip that latched on the wrong edge, or too late, would read noise.

Host side: a third-order CIC (sinc^3) filter decimating by 32 gives
78.1 kHz audio samples, and a least-squares sine fit recovers frequency
and amplitude.

Simplification: real microphones need a wake-up time after the clock
starts (about 10 ms for MP34DT01); the model has none, so the capture is
valid from the first bit. On hardware, drop the first ~10 ms of capture.
"""

import math

from ..host import EngineConfig
from . import program

CLOCK_NS = 20
CLK_PIN = 8                 # uo_out[0]: PDM clock
DATA_PIN = 9                # ui_in[1]: PDM data
TICKS_PER_PERIOD = 20       # from pdm_mic.pasm
PDM_HZ = 1e9 / (CLOCK_NS * TICKS_PER_PERIOD)    # 2.5 MHz at CLKDIV = 0
WORDS = 128
DECIMATE = 32


class PdmMicrophone:
    """A mono PDM microphone on CLK (a wire it watches) and DATA (the ui
    pin it drives). `signal(t_seconds)` is the analog input, full scale
    +-1. `bits` records every bit the modulator produced, in order."""

    def __init__(self, clk_pin, signal, clock_ns=CLOCK_NS, t_dv_ns=80, t_hold_ns=60):
        self.clk_pin, self.signal, self.clock_ns = clk_pin, signal, clock_ns
        self.t_dv = round(t_dv_ns / clock_ns)
        self.t_hold = round(t_hold_ns / clock_ns)
        self.t = 0
        self.clk = 0
        self.i1 = self.i2 = 0.0
        self.y = 1
        self.bits = []
        self.drive_at = self.release_at = None
        self.driving = False
        self.noise = 0xACE1
        self.level = 0

    def _modulate(self):
        x = self.signal(self.t * self.clock_ns * 1e-9)
        fb = 1.0 if self.y else -1.0
        self.i1 += x - fb
        self.i2 += self.i1 - fb
        self.y = int(self.i2 >= 0)
        self.bits.append(self.y)

    def _noise_bit(self):
        lsb = self.noise & 1
        self.noise = (self.noise >> 1) ^ (0xB400 if lsb else 0)
        return lsb

    def step(self, wires):
        c = (wires >> self.clk_pin) & 1
        if self.clk and not c:                  # falling edge: next bit
            self._modulate()
            self.drive_at = self.t + self.t_dv
            self.driving = False
        elif c and not self.clk:                # rising edge: hold, then let go
            self.release_at = self.t + self.t_hold
        if self.drive_at is not None and self.t >= self.drive_at:
            self.driving, self.drive_at = True, None
        if self.release_at is not None and self.t >= self.release_at:
            self.driving, self.release_at = False, None
        self.level = self.y if self.driving else self._noise_bit()
        self.clk = c
        self.t += 1
        return self.level


# ----- host side: decimation and analysis -----

def words_to_bits(words):
    return [(w >> (15 - i)) & 1 for w in words for i in range(16)]


def cic3(bits, r=DECIMATE):
    """Third-order CIC decimator: +-1 input, output scaled to +-1 full scale.
    The first 3 outputs (the filter filling up) are dropped."""
    i1 = i2 = i3 = 0
    c1 = c2 = c3 = 0
    out = []
    for n, b in enumerate(bits):
        i1 += 1 if b else -1
        i2 += i1
        i3 += i2
        if n % r == r - 1:
            d1 = i3 - c1
            c1 = i3
            d2 = d1 - c2
            c2 = d1
            d3 = d2 - c3
            c3 = d2
            out.append(d3 / r ** 3)
    return out[3:]


def _solve3(m, v):
    """Solve a 3x3 linear system (Cramer's rule)."""
    def det(a):
        return (a[0][0] * (a[1][1] * a[2][2] - a[1][2] * a[2][1])
                - a[0][1] * (a[1][0] * a[2][2] - a[1][2] * a[2][0])
                + a[0][2] * (a[1][0] * a[2][1] - a[1][1] * a[2][0]))
    d = det(m)
    out = []
    for k in range(3):
        a = [row[:] for row in m]
        for i in range(3):
            a[i][k] = v[i]
        out.append(det(a) / d)
    return out


def sine_fit(samples, rate, f):
    """Least-squares a sin + b cos + c at frequency f: (amplitude, offset, rms residual)."""
    rows = [(math.sin(2 * math.pi * f * n / rate), math.cos(2 * math.pi * f * n / rate), 1.0)
            for n in range(len(samples))]
    m = [[sum(r[i] * r[j] for r in rows) for j in range(3)] for i in range(3)]
    v = [sum(r[i] * s for r, s in zip(rows, samples)) for i in range(3)]
    a, b, c = _solve3(m, v)
    res = sum((s - (a * r[0] + b * r[1] + c)) ** 2 for r, s in zip(rows, samples))
    return math.hypot(a, b), c, math.sqrt(res / len(samples))


def find_tone(samples, rate, lo=200.0, hi=20_000.0):
    """The frequency whose sine fits best (coarse grid, then refined)."""
    def err(f):
        return sine_fit(samples, rate, f)[2]
    f = min((lo + 50 * k for k in range(int((hi - lo) / 50) + 1)), key=err)
    for step in (10, 2, 0.5):
        f = min((f + step * k for k in range(-5, 6)), key=err)
    return f


def cic3_gain(f, rate_in, r=DECIMATE):
    """The sinc^3 filter's gain at frequency f (its droop)."""
    x = math.pi * f / rate_in
    return (math.sin(r * x) / (r * math.sin(x))) ** 3


# ----- scenarios -----

async def _capture(b, signal):
    mic = b.ui(PdmMicrophone(CLK_PIN, signal), DATA_PIN - 8)
    from ..periph import PulseRecorder
    rec = b.monitor(PulseRecorder(CLK_PIN))
    cfg = EngineConfig(clkdiv=0, side_base=CLK_PIN, in_base=DATA_PIN, autopush=True,
                       push_thresh=16)
    await b.setup(0, program("pdm_mic"), 0, cfg)
    await b.dma(0, 0, WORDS, rx=True)
    await b.start(1)
    # capture runs with no host: just wait for the DMA to have filled the RAM
    await b.run((WORDS * 16 + 2) * TICKS_PER_PERIOD)
    while (await b.dma_state(0))[1]:
        await b.run(1000)
    bits = words_to_bits(await b.ram_read(0, WORDS))
    # the chip captured exactly the bits the microphone produced, from the first
    assert bits == mic.bits[:len(bits)], next(
        i for i, (x, y) in enumerate(zip(bits, mic.bits)) if x != y)
    # the clock: 50% duty, 20 clocks a period (2.5 MHz), while capturing
    runs = rec.runs[1:WORDS * 32]
    assert {n for _, n in runs} == {TICKS_PER_PERIOD // 2}, {n for _, n in runs}
    return bits


async def pdm_sine(b):
    """A 4.883 kHz tone at half full scale (-6 dBFS): the bits match the
    microphone's exactly, and after decimation the host recovers the
    frequency within 1% and the amplitude within 5%."""
    f0, amp = 4 * PDM_HZ / (WORDS * 16), 0.5            # 4 cycles in the capture
    bits = await _capture(b, lambda t: amp * math.sin(2 * math.pi * f0 * t + 0.3))
    rate = PDM_HZ / DECIMATE
    pcm = cic3(bits)
    f = find_tone(pcm, rate)
    a, offset, resid = sine_fit(pcm, rate, f)
    a /= cic3_gain(f, PDM_HZ)
    assert abs(f - f0) / f0 < 0.01, (f, f0)
    assert abs(a - amp) / amp < 0.05, (a, amp)
    assert abs(offset) < 0.02 and resid < 0.05, (offset, resid)


async def pdm_silence(b):
    """Silence: half the bits are ones and the decimated signal is ~0
    (every sample within 2% of full scale)."""
    bits = await _capture(b, lambda t: 0.0)
    assert abs(sum(bits) / len(bits) - 0.5) < 0.005, sum(bits)
    pcm = cic3(bits)
    assert max(abs(s) for s in pcm) < 0.02, max(abs(s) for s in pcm)


SCENARIOS = [pdm_sine, pdm_silence]
