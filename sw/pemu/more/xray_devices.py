"""Simulated devices for the timing X-ray: chips with secret insides.

Each model is a small state machine with its own free-running oscillator,
written the way the real chips are believed to work: a UART receiver that
counts 16 (or 8, or 4) ticks of its own clock per bit and votes, an LED that
samples its data line a fixed number of oscillator ticks after each rising
edge. Their parameters are "hidden": the X-ray (xray.py, xray_fit.py) never
reads them, it only sees the pins. The blind-recovery tests then compare
what the X-ray says against these hidden values.

These models deliberately do not share code with the inference model in
xray_fit.py: here a receiver is simulated tick by tick, there it is a
closed-form formula for where the samples fall.

Clocking. Time is counted in PEMU clocks (20 ns at 50 MHz). A device's own
oscillator ticks at real-valued times; a tick that falls between clocks c-1
and c is processed at clock c and sees the line as it is at clock c. The
same rule is used whether the device is stepped by the bench once per clock
(`step`, for runs with the real firmware on the model) or driven directly
from an edge list (`drive`, much faster: it jumps from tick to tick). The two
give identical results, which the tests check.

Pins: the device listens to uo_out[0] (wire 8, PEMU's stimulus) and drives
ui_in[1] (pin 9, PEMU's response input), as in more/replay.py.
"""

import math
import random

STIM_WIRE = 8      # uo_out[0]


class Device:
    """Base: an oscillator with period `period` clocks (float) and phase
    `phase` (0..1 of a period). Subclasses implement _tick(level) and set
    self.out."""

    period = 1.0

    def __init__(self, phase=0.0):
        self.t = 0                      # the current clock
        self.next_tick = phase * self.period
        self.out = 1
        self.seen = []                  # (clock, level) of every input change
        self._last_in = None

    # The bench calls this once per clock (a ui_in device).
    def step(self, wires):
        level = (wires >> STIM_WIRE) & 1
        if level != self._last_in:
            self.seen.append((self.t, level))
            self._last_in = level
        while self.next_tick <= self.t:
            self._tick(level)
            self.next_tick += self.period
        self.t += 1
        return self.out

    def _tick(self, level):
        raise NotImplementedError


def drive(dev, level0, edges, t_end):
    """Drive `dev` directly: the line starts at `level0` at clock dev.t and
    toggles at each absolute clock in `edges`. Runs the device to clock
    t_end. Returns the device's output changes [(clock, level)].
    Equivalent to stepping it once per clock (see the module notes)."""
    out = []
    level, k = level0, 0
    edges = list(edges)
    last_out = dev.out
    while True:
        c = max(dev.t, math.ceil(dev.next_tick))
        if c >= t_end:
            break
        while k < len(edges) and edges[k] <= c:
            level ^= 1
            k += 1
        if level != dev._last_in:
            dev.seen.append((c, level))
            dev._last_in = level
        dev.t = c
        while dev.next_tick <= c:
            dev._tick(level)
            dev.next_tick += dev.period
        if dev.out != last_out:
            out.append((c, dev.out))
            last_out = dev.out
        dev.t = c + 1
    dev.t = t_end
    return out


class Wire(Device):
    """A plain wire from pin 8 to pin 9 (calibrates the path delay)."""

    period = 1.0

    def _tick(self, level):
        self.out = level


# ======================================================================
# UART receivers that echo what they receive
# ======================================================================

class UartEcho(Device):
    """An 8N1 UART whose firmware echoes every received byte.

    Hidden parameters:
      bit     nominal bit time in PEMU clocks (50e6 / baud)
      n       oversampling: ticks of the receiver clock per bit (16, 8, 4)
      taps    which ticks of each bit are sampled, e.g. (7, 8, 9): with 3
              taps the bit is the majority vote, with 1 tap it is that sample
      err     the receiver clock's frequency error (0.01 = 1 % fast)
      verify  re-check the start bit at its sample point; a short low
              pulse that is gone by then is ignored (a false start)
    The receiver counts its own clock ticks from the first tick on which it
    sees the line low. Bit k's taps are ticks k*n + tap. After the stop
    bit's taps it is ready again at once. Bytes with a framing error are
    still echoed (as most firmware does). The echo uses the same clock.
    """

    def __init__(self, bit, n=16, taps=(7, 8, 9), err=0.0, verify=True, phase=0.0, filt=0,
                 jitter=0.0, seed=0):
        self.bit, self.n, self.taps, self.err, self.verify = bit, n, tuple(taps), err, verify
        self._period = bit / n / (1 + err)
        self.filt, self.jitter = filt, jitter
        self._rng = random.Random(seed)
        self._raw, self._same, self._filtered = 1, 0, 1
        super().__init__(phase)
        self.state, self.count, self.votes, self.byte = "idle", 0, [], 0
        self.rx_log = []        # (byte, framing_error)
        self.tx_queue, self.tx_bits, self.tx_count = [], [], 0
        self.tx_log = []

    @property
    def period(self):
        """The time to the next tick. With `jitter`, each tick comes early or
        late by a random amount (Gaussian, `jitter` ticks r.m.s.), as from a
        noisy RC oscillator."""
        if self.jitter:
            return self._period * max(0.2, 1 + self._rng.gauss(0, self.jitter))
        return self._period

    def _filter(self, level):
        """An input glitch filter: the line counts as changed only after
        `filt` ticks in a row at the new level."""
        if not self.filt:
            return level
        self._same = self._same + 1 if level == self._raw else 1
        self._raw = level
        if self._same >= self.filt:
            self._filtered = level
        return self._filtered

    def _decide(self):
        return int(sum(self.votes) * 2 > len(self.votes))

    def _tick(self, level):
        level = self._filter(level)
        # ---- receiver ----
        if self.state == "idle":
            if level == 0:
                self.state, self.count, self.votes = "rx", 0, []
        if self.state == "rx":
            k, sub = divmod(self.count, self.n)
            if sub in self.taps:
                self.votes.append(level)
                if sub == self.taps[-1]:
                    b = self._decide()
                    self.votes = []
                    if k == 0:
                        if self.verify and b == 1:
                            self.state = "idle"          # false start
                    elif k <= 8:
                        self.byte = (self.byte >> 1) | (b << 7)
                    else:
                        self.rx_log.append((self.byte, b == 0))
                        self.tx_queue.append(self.byte)
                        self.state = "idle"
            self.count += 1
        # ---- transmitter (the echo) ----
        if self.tx_count == 0:
            if not self.tx_bits and self.tx_queue:
                v = self.tx_queue.pop(0)
                self.tx_log.append(v)
                self.tx_bits = [0] + [(v >> i) & 1 for i in range(8)] + [1]
            if self.tx_bits:
                self.out = self.tx_bits.pop(0)
                self.tx_count = self.n
            else:
                self.out = 1
        if self.tx_count:
            self.tx_count -= 1


# Receiver families. Invented stand-ins with plausible insides, named by
# what they do, not after any part: they are not measurements of real chips.
# Three samples around mid-bit with a majority vote is what several
# microcontroller UARTs document (16 or 8 ticks a bit); a single mid-bit
# sample is the simplest design (many FPGA cores, the classic 16550).
UART_CLASSES = {
    "16x-3vote": dict(n=16, taps=(7, 8, 9), verify=True),
    "8x-3vote": dict(n=8, taps=(3, 4, 5), verify=True),
    "16x-1sample": dict(n=16, taps=(8,), verify=False),
    # 8 ticks, one sample at tick 4: the same timing as PEMU's uart_rx, but
    # this device echoes bytes with a framing error, which uart_rx drops
    "8x-1sample": dict(n=8, taps=(4,), verify=False),
    "4x-1sample": dict(n=4, taps=(2,), verify=False),
}

# Out-of-family receivers: deliberately outside the model family the X-ray
# fits (more votes, odd tap spacing, other oversampling ratios, an input
# glitch filter, sampling jitter). The X-ray should say "unknown" for them
# rather than force a family name on them. (n, taps, verify, filt, jitter)
UART_OUT_OF_FAMILY = {
    "16x-5vote": dict(n=16, taps=(6, 7, 8, 9, 10), verify=True),
    "16x-taps-4-8-12": dict(n=16, taps=(4, 8, 12), verify=True),
    "16x-7vote": dict(n=16, taps=(5, 6, 7, 8, 9, 10, 11), verify=True),
    "32x-1sample": dict(n=32, taps=(16,), verify=False),
    "12x-1sample": dict(n=12, taps=(6,), verify=False),
    "16x-3vote+filter": dict(n=16, taps=(7, 8, 9), verify=True, filt=3),
    "16x-1sample+jitter": dict(n=16, taps=(8,), verify=False, jitter=0.25),
    "8x-1sample+jitter": dict(n=8, taps=(4,), verify=False, jitter=0.3),
}


def random_uart(rng, bit, cls=None, err_max=0.02):
    """A UART with hidden parameters drawn at random: a named class (or any
    receiver at all when cls == "any"), clock error up to +-err_max, phase."""
    if cls == "any":
        n = rng.choice([4, 8, 16])
        vote = n > 4 and rng.random() < 0.5
        m = rng.randint(max(1, n // 4), min(n - 2, 3 * n // 4)) if vote else rng.randint(1, n - 2)
        taps = (m - 1, m, m + 1) if vote else (m,)
        spec = dict(n=n, taps=taps, verify=rng.random() < 0.5)
    elif cls in UART_OUT_OF_FAMILY:
        spec = dict(UART_OUT_OF_FAMILY[cls])
        if "jitter" in spec:
            spec["seed"] = rng.randrange(1 << 30)
    else:
        spec = UART_CLASSES[cls or rng.choice(sorted(UART_CLASSES))]
    return UartEcho(bit, err=rng.uniform(-err_max, err_max), phase=rng.random(), **spec)


# ======================================================================
# WS2812-style LEDs
# ======================================================================

class Ws2812(Device):
    """A WS2812-style addressable LED: data in on pin 8, data out on pin 9.

    Hidden parameters:
      tau     the internal oscillator period, in PEMU clocks
      ns      the bit is sampled ns oscillator ticks after the rising edge is
              seen (so the 0/1 threshold is about ns * tau)
      out0/1  the regenerated high time of a forwarded 0 / 1, in ticks
      lat     the forwarded pulse starts lat ticks after the edge is seen
      rst     a low lasting rst ticks resets the LED (latch): the next
              24 bits are its own colour again
      free    True: the oscillator runs freely, so where a rising edge falls
              between two ticks is random. False: the edge starts a timer
              (an edge-triggered delay), so the threshold is sharp; then
              the counts above are rounded to whole PEMU clocks.
    The first 24 bits after a reset are the LED's own colour; it forwards
    every later bit, regenerated with its own timing. A rising edge that
    comes before the current bit has been sampled is ignored.
    """

    def __init__(self, tau, ns, out0, out1, lat, rst, free=True, phase=0.0):
        self.tau, self.ns, self.out0, self.out1 = tau, ns, out0, out1
        self.lat, self.rst, self.free = lat, rst, free
        if free:
            self.period, scale = tau, 1
        else:
            self.period, scale = 1.0, tau       # count PEMU clocks instead
        self._ns, self._o0, self._o1, self._lat, self._rst = (
            max(1, round(v * scale)) for v in (ns, out0, out1, lat, rst))
        super().__init__(phase if free else 0.0)
        self.out = 0
        self.k = 0                   # oscillator ticks so far
        self.prev, self.low_for, self.nbits = 0, 0, 0
        self.sample_at = None        # tick at which the current bit is sampled
        self.edge_tick = 0
        self.events = []             # scheduled output changes [(tick, level)]
        self.colour, self.latched = [], []

    def _tick(self, level):
        k = self.k
        self.k += 1
        while self.events and self.events[0][0] == k:
            self.out = self.events.pop(0)[1]
        rising = level and not self.prev
        self.prev = level
        self.low_for = 0 if level else self.low_for + 1
        if self.low_for == self._rst:               # reset / latch
            if self.colour:
                self.latched = self.colour
            self.colour, self.nbits = [], 0
        if self.sample_at == k:
            self.sample_at = None
            if self.nbits < 24:
                self.colour.append(level)
            else:
                up = self.edge_tick + self._lat
                width = self._o1 if level else self._o0
                self.events += [(up, 1), (up + width, 0)]
            self.nbits += 1
        if rising and self.sample_at is None:
            self.edge_tick = k
            self.sample_at = k + self._ns


# Variants, "designed to resemble" three kinds of part (times in ns; the
# numbers are plausible, not measured from real parts).
WS2812_CLASSES = {
    # name: (tau range ns, ns ticks, out0, out1, lat, reset range us, free)
    "WS2812B": ((95, 115), 6, 4, 8, 7, (250, 300), True),
    "SK6812": ((150, 170), 3, 2, 5, 4, (70, 90), True),
    "clone": ((45, 55), 13, 7, 15, 14, (20, 40), False),
}
NS = 20.0          # ns per PEMU clock at 50 MHz


def random_ws2812(rng, cls=None):
    """A WS2812-style LED with hidden parameters drawn at random."""
    cls = cls or rng.choice(sorted(WS2812_CLASSES))
    (tlo, thi), ns, o0, o1, lat, (rlo, rhi), free = WS2812_CLASSES[cls]
    tau = rng.uniform(tlo, thi) / NS
    rst = max(1, round(rng.uniform(rlo, rhi) * 1000 / NS / tau))
    dev = Ws2812(tau, ns, o0, o1, lat, rst, free=free, phase=rng.random())
    dev.cls = cls
    return dev


def hidden(dev):
    """The hidden parameters, in the units the X-ray reports (for tests)."""
    if isinstance(dev, UartEcho):
        m = dev.taps[len(dev.taps) // 2]
        return dict(n=dev.n, votes=len(dev.taps), tap=m, verify=dev.verify, err=dev.err,
                    sample_point=(m + 0.5) / dev.n)
    if isinstance(dev, Ws2812):
        unit = dev.tau * NS if dev.free else NS      # ns per counted tick
        return dict(free=dev.free, tau_ns=dev.tau * NS if dev.free else None, ns=dev.ns,
                    threshold_ns=dev._ns * unit, out0_ns=dev._o0 * unit,
                    out1_ns=dev._o1 * unit, reset_us=dev._rst * unit / 1000)
    return {}


__all__ = ["Device", "Wire", "UartEcho", "Ws2812", "drive", "UART_CLASSES", "UART_OUT_OF_FAMILY",
           "WS2812_CLASSES",
           "random_uart", "random_ws2812", "hidden"]
