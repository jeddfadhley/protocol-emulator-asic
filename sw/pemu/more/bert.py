"""Bit-error-rate tester (BERT): the chip checks a serial link the way a
lab BERT does.

Engine 0 (`prbs_tx`) sends a pseudo-random bit sequence; its CRC unit is
the generator (a Galois LFSR). Engine 1 (`bert_rx`) receives it, checks
every bit and pushes the TIME of every mismatch, by RX DMA into the packet
RAM. The host turns the timestamps into exact bit positions, so it gets the
error count and where each error was.

The checker is self-synchronising: it checks the PRBS recurrence
(r[n] ^ r[n-6] ^ r[n-7] = 0 for PRBS-7) on the received bits, using the CRC
unit as the XOR. It needs no seed and no handshake, locks after 7 bits from
any point in the stream, and so also checks a PRBS from someone else's
generator (an FPGA's transceiver, a pattern generator). One flipped bit
shows as three syndromes; `decode` turns them back into the exact flipped
bits. Bit timing: the receiver waits for the stream's first edge and then
samples every bit in its middle; both ends run 11 ticks per bit at the same
CLKDIV (4.545 Mbit/s at 50 MHz, CLKDIV 0).

Sequences (`ref_prbs`), checked here against the chip:
  PRBS-7  x^7 + x^6 + 1, s[n] = s[n-6] ^ s[n-7], not inverted: the PRBS7 of
          IEEE 802.3 / OIF-CEI test patterns and most pattern generators.
          (O.150 is cited below for PRBS-15; it is not the source for PRBS-7.)
  PRBS-15 x^15 + x^14 + 1, s[n] = s[n-14] ^ s[n-15], output inverted, as
          ITU-T O.150 gives the 2^15-1 pattern. inverted=False gives the
          non-inverted variant some equipment uses.
Bit order: the first bit on the wire is s[0]; the sequences are compared
up to their phase (any non-zero seed is one phase of the same sequence).

Limits: 11 ticks per bit, so at most 4.545 Mbit/s at 50 MHz (CLKDIV 0).
The bit phase is set once, from the first edge, so both ends need the same
clock (or crystals close enough not to slip half a bit over the run), and
the edge jitter, plus the error of that first edge, must stay under about
half a bit: at CLKDIV 1 (22 clocks per bit) +-4 clocks per edge passes at
every cable delay tried. TIME is 16 bits: read the results (and TIME)
at least every 65,536 RX ticks, and use the RAM as a ring (DMA COUNT 255)
for long runs; the scenarios here stay inside one TIME period. Self-sync
needs the first 7 (PRBS-7) or 15 (PRBS-15) received bits to be clean.

Pins: TX = uo_out[0] (pin 8). RX = pin 8 itself in loopback, otherwise
ui_in[1] (pin 9), where an external wire (`Wire`) brings the TX back.
"""

import os
import random
import re

from ..asm import assemble
from ..host import EngineConfig, ctrl
from ..model import A_CTRL, R_TIME, engine_base
from . import PROGRAMS

TX_PIN = 8           # uo_out[0]
RX_PIN = 9           # ui_in[1] (external wire)
TICKS = 11           # ticks per bit, both programs
SAMPLE = 5           # first sample at start mark + 5 ticks
REPORT = 9           # bit n is reported at start mark + 9 + 11 n

# order: (taps of the recurrence, TX CRCPOLY (Galois, reciprocal polynomial))
PRBS = {7: ((6, 7), 0x0600), 15: ((14, 15), 0x0006)}
RX_POLY = 0x8000


# ----- reference sequences (independent of the chip) -----

def ref_prbs(order, n, inverted=None, seed=None):
    """The standard PRBS as a Fibonacci shift register: s[n] = s[n-a] ^ s[n-b]
    (taps of x^b + x^a + 1), output inverted for O.150 PRBS-15 by default."""
    (a, b), _ = PRBS[order]
    if inverted is None:
        inverted = order == 15
    s = [1] * b if seed is None else [(seed >> i) & 1 for i in range(b)]
    while len(s) < n:
        s.append(s[-a] ^ s[-b])
    return [v ^ int(inverted) for v in s[:n]]


def is_phase_of(bits, ref_period):
    """True when `bits` appear somewhere in the periodic reference."""
    period = len(ref_period)
    ext = ref_period * (len(bits) // period + 2)
    want = "".join(map(str, bits))
    return want in "".join(map(str, ext))


def decode(syndromes, order, nbits):
    """Exact error positions from the checker's syndromes. s[n] = E[n] ^
    E[n-a] ^ E[n-b], so E[n] = s[n] ^ E[n-a] ^ E[n-b], with the first
    `order` bits (the sync window) taken as clean."""
    (a, b), _ = PRBS[order]
    s = set(syndromes)
    e = [0] * nbits
    for n in range(order, nbits):
        e[n] = int(n in s) ^ e[n - a] ^ e[n - b]
    return [n for n in range(nbits) if e[n]]


# ----- programs -----

def _text(name):
    with open(os.path.join(PROGRAMS, name + ".pasm")) as f:
        return f.read()


def tx_program(order=7, inverted=None):
    if inverted is None:
        inverted = order == 15
    text = _text("prbs_tx")
    if inverted:
        text = text.replace("mov osr, crc ", "mov osr, ~crc ")
    return assemble(text, "prbs_tx")


def rx_program(order=7, inverted=None):
    if inverted is None:
        inverted = order == 15
    text = re.sub(r"\.define SHIFT \d+", f".define SHIFT {16 - order}", _text("bert_rx"))
    if inverted:
        text = text.replace("mov x, crc ", "mov x, ~crc ")
    return assemble(text, "bert_rx")


def tx_cfg(order=7, seed=1, clkdiv=0):
    width = PRBS[order][0][1]
    return EngineConfig(clkdiv=clkdiv, out_base=TX_PIN, out_count=1, crc_in=True,
                        crc_poly=PRBS[order][1], crc_init=(seed << (16 - width)) & 0xFFFF)


def rx_cfg(in_pin, clkdiv=0):
    return EngineConfig(clkdiv=clkdiv, in_base=in_pin, crc_in=True, crc_poly=RX_POLY)


# ----- wires and sources -----

class Wire:
    """A cable from pin `src` back to a ui input: `delay` clocks (plus
    +-`jitter` per edge), and it flips the bits listed in `flips`, counted
    from the stream's first edge (the receiver's bit 0)."""

    def __init__(self, src, period, delay=0, flips=(), jitter=0, rng=None):
        self.src, self.period, self.delay, self.jitter = src, period, delay, jitter
        self.flips = set(flips)
        self.rng = rng or random.Random(1)
        self.t, self.prev, self.first = 0, None, None
        self.level_in, self.out, self.events = None, 0, []

    def step(self, wires):
        v = (wires >> self.src) & 1
        if self.prev is not None and v != self.prev and self.first is None:
            self.first = self.t
        if self.prev is None:
            self.out = v
        self.prev = v
        if self.first is not None and (self.t - self.first) // self.period in self.flips:
            v ^= 1
        if v != self.level_in:
            if self.level_in is not None:
                j = self.rng.randint(-self.jitter, self.jitter) if self.jitter else 0
                at = self.t + self.delay + j
                if self.events:
                    at = max(at, self.events[-1][0] + 1)
                self.events.append((at, v))
            self.level_in = v
        while self.events and self.events[0][0] <= self.t:
            self.out = self.events.pop(0)[1]
        self.t += 1
        return self.out


class BitSource:
    """A pattern generator that is not the chip: drives `bits`, one every
    `period` clocks, once `go` is set; idles at `idle`."""

    def __init__(self, bits, period, idle=0):
        self.bits, self.period, self.level = list(bits), period, idle
        self.go, self.t = False, 0

    @property
    def done(self):
        return self.go and self.t >= len(self.bits) * self.period

    def step(self, wires):
        if self.go:
            k = self.t // self.period
            if k < len(self.bits):
                self.level = self.bits[k]
            self.t += 1
        return self.level


class PinSampler:
    """Records one pin every clock (to check the transmitter's output)."""

    def __init__(self, pin):
        self.pin, self.levels = pin, []

    def step(self, wires):
        self.levels.append((wires >> self.pin) & 1)

    def edges(self):
        return [i for i in range(1, len(self.levels)) if self.levels[i] != self.levels[i - 1]]

    def bits(self, period):
        """Mid-bit samples from the first edge on."""
        e = self.edges()
        out, t = [], e[0] + period // 2
        while t < len(self.levels):
            out.append(self.levels[t])
            t += period
        return out


# ----- the host side -----

async def rx_results(b, order, words):
    """RX words (start mark, syndrome TIMEs) -> (bits checked, errors)."""
    now = await b.read(engine_base(1) + R_TIME, pop=False)
    start, stamps = words[0], words[1:]
    nbits = ((now - start - SAMPLE) & 0xFFFF) // TICKS + 1
    syn = []
    for t in stamps:
        d = (t - start - REPORT) & 0xFFFF
        assert d % TICKS == 0, f"report off the bit grid: {d}"
        syn.append(d // TICKS)
    return nbits, decode(syn, order, nbits), syn


async def run_bert(b, clocks, order=7, inverted=None, clkdiv=0, loopback=True, wire=None,
                   seed=1, tx=True, rx_after=0, source=None):
    """Run the tester for `clocks`; return (bits checked, error positions,
    raw syndromes). Keep runs under 65,536 RX ticks (TIME wraps)."""
    in_pin = TX_PIN if loopback else RX_PIN
    if wire is not None:
        b.ui(wire, RX_PIN - 8)
    if source is not None:
        b.ui(source, RX_PIN - 8)
    if tx:
        await b.setup(0, tx_program(order, inverted), 0, tx_cfg(order, seed, clkdiv))
    await b.setup(1, rx_program(order, inverted), 0, rx_cfg(in_pin, clkdiv))
    await b.dma(1, 0, 127, rx=True)                  # reports into RAM words 0-126
    if rx_after:                                      # transmitter first, checker later
        await b.write(A_CTRL, ctrl(enable=1, loopback=loopback, restart=1))
        await b.run(rx_after)
        await b.write(A_CTRL, ctrl(enable=3, loopback=loopback, restart=2))
    else:
        await b.start(3 if tx else 2, loopback=loopback)
    if source is not None:
        source.go = True
    await b.run(clocks)
    addr, _ = await b.dma_state(1)
    assert 0 < addr < 127, f"{addr} words: the RAM ring would be full"
    words = await b.ram_read(0, addr)
    result = await rx_results(b, order, words)
    await b.write(A_CTRL, ctrl(enable=0))
    return result


def bit_clocks(clkdiv):
    return TICKS * (clkdiv + 1)


# ----- scenarios -----

async def bert_prbs7_reference(b):
    """The transmitter's output, sampled on the pin, is the standard PRBS-7
    (s[n] = s[n-6] ^ s[n-7], period 127, every non-zero 7-bit window once),
    and every edge is on the 11-tick bit grid: data never moves an edge."""
    mon = b.monitor(PinSampler(TX_PIN))
    await b.setup(0, tx_program(7), 0, tx_cfg(7, seed=0x5A))
    await b.start(1)
    await b.run(bit_clocks(0) * 300)
    period = bit_clocks(0)
    e = mon.edges()
    assert all((t - e[0]) % period == 0 for t in e), "an edge off the bit grid"
    bits = mon.bits(period)[:280]
    ref = ref_prbs(7, 127)
    assert is_phase_of(bits, ref), bits[:20]
    assert {tuple(bits[i:i + 7]) for i in range(127)} == \
        {tuple(ref_prbs(7, 127 + 7)[i:i + 7]) for i in range(127)}
    assert len({tuple(bits[i:i + 7]) for i in range(127)}) == 127
    # the time-reversed sequence (x^7 + x + 1 read the other way) is NOT it
    rev = ref[::-1]
    assert not is_phase_of(bits, rev)


async def bert_prbs15_reference(b):
    """PRBS-15 as ITU-T O.150 specifies it (x^15 + x^14 + 1, inverted): the
    transmitter matches the reference, and the checker passes 2000 bits of
    it over loopback with no errors."""
    mon = b.monitor(PinSampler(TX_PIN))
    nbits, errs, syn = await run_bert(b, bit_clocks(0) * 2000, order=15, seed=0x1234)
    bits = mon.bits(bit_clocks(0))[:1500]
    ref = ref_prbs(15, 32767)
    assert is_phase_of(bits, ref)
    assert not is_phase_of(bits[:200], [1 - v for v in ref]), "should be inverted"
    assert nbits >= 1990, nbits
    assert errs == [] and all(n < 15 for n in syn), syn[:10]


async def bert_loopback(b):
    """On-chip loopback (CTRL.LOOPBACK), CLKDIV 0 (4.5 Mbit/s at 50 MHz):
    over 5000 bits the checker finds no errors."""
    nbits, errs, syn = await run_bert(b, bit_clocks(0) * 5000)
    assert nbits >= 4990, nbits
    assert errs == [], errs
    assert all(n < 7 for n in syn), syn       # only the 7-bit sync window


async def bert_errors(b):
    """An external wire that flips chosen bits (single, adjacent pair, two
    6 apart, a burst of 5): the host gets exactly those bit positions."""
    flips = [40, 41, 300, 306, 307, 600, 601, 602, 603, 604, 1100, 1999]
    wire = Wire(TX_PIN, bit_clocks(1), delay=3, flips=flips)
    nbits, errs, syn = await run_bert(b, bit_clocks(1) * 2100, clkdiv=1,
                                      loopback=False, wire=wire)
    assert nbits >= 2050, nbits
    assert errs == flips, (errs, flips)


async def bert_external(b):
    """Through a pin and a long wire: 2-clock input synchronizer, 37 clocks
    (1.7 bits) of cable delay and +-3 clocks of jitter on every edge, CLKDIV 1
    (22 clocks per bit). The checker samples mid-bit and sees no errors."""
    wire = Wire(TX_PIN, bit_clocks(1), delay=37, jitter=3, rng=random.Random(5))
    nbits, errs, _ = await run_bert(b, bit_clocks(1) * 2500, clkdiv=1, loopback=False,
                                    wire=wire)
    assert nbits >= 2490, nbits
    assert errs == [], errs


async def bert_late_start(b):
    """Self-synchronisation: the transmitter runs for 1000 bits before the
    checker is started, so the checker joins mid-sequence at an unknown
    phase. It locks after 7 bits and sees no errors."""
    nbits, errs, syn = await run_bert(b, bit_clocks(0) * 2000, rx_after=bit_clocks(0) * 1000 + 5)
    assert nbits >= 1990, nbits
    assert errs == [] and all(n < 7 for n in syn), syn


async def bert_foreign_source(b):
    """A PRBS-7 from a pattern generator that is not the chip (the Python
    reference, its own seed and timing, no transmitter engine): no errors."""
    period = bit_clocks(0)
    src = BitSource(ref_prbs(7, 2000, seed=0x33), period)   # spare bits: setup is slower on RTL
    nbits, errs, syn = await run_bert(b, period * 1500, loopback=False, tx=False, source=src)
    assert nbits >= 1490, nbits
    assert errs == [] and all(n < 7 for n in syn), syn[:5]


async def bert_wrong_sequence(b):
    """Negative control: the time-reversed PRBS-7 (x^7 + x + 1, a different
    sequence) fails the check on about half of the bits."""
    period = bit_clocks(0)
    src = BitSource(ref_prbs(7, 127)[::-1] * 2, period)
    nbits, errs, syn = await run_bert(b, period * 100, loopback=False, tx=False, source=src)
    bad = [n for n in syn if n >= 7]
    assert 20 < len(bad) < 80, (nbits, len(bad))


SCENARIOS = [bert_prbs7_reference, bert_prbs15_reference, bert_loopback, bert_errors,
             bert_external, bert_late_start, bert_foreign_source,
             bert_wrong_sequence]
