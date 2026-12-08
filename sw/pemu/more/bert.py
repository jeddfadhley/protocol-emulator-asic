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
          OIF-CEI test patterns and of FPGA transceiver PRBS generators and
          checkers. (O.150 is cited below for PRBS-15 only.)
  PRBS-15 x^15 + x^14 + 1, s[n] = s[n-14] ^ s[n-15], output inverted, as
          ITU-T O.150 gives the 2^15-1 pattern. inverted=False gives the
          non-inverted variant some equipment uses.
Bit order: the first bit on the wire is s[0]; the sequences are compared
up to their phase (any non-zero seed is one phase of the same sequence).

Host side (`run_bert`, `Poller`): the reports go into the packet RAM by a
one-shot DMA of 127 words that the host re-arms when it is full, so no
report is ever overwritten; if the RAM and the RX FIFO fill, the chip sets
RX_OVERFLOW and the host reports where the record stops (`lost_after`).
The host polls (TIME, DMA, new words, TIME, ISR, STATUS) at least once per
65,536 RX ticks (1.3 ms at CLKDIV 0; or it can resolve TIME wraps with its
own clock), which unwraps TIME, so runs have no length limit. Correct
whatever a poll costs: the checker keeps running during the SPI reads. `decode_full` finds errors in the
sync window too, and re-anchors (an `event`) after a bit slip.

Limits, all measured on the model:
- 11 ticks per bit: at most 4.545 Mbit/s at 50 MHz (CLKDIV 0).
- No clock recovery: the bit phase is set once, at the first edge. Both
  ends must be frequency-locked (same chip, or a shared clock) or close:
  the first slip comes after about 0.5 bit / offset (20 ppm: clean for
  20,000+ bits; 100 ppm: ~5,500 bits; 200 ppm: ~2,700), then one per
  1 / offset bits. Each slip is reported as an event, and the checker
  re-locks by itself.
- Edge jitter: +-0.18 bit (+-4 clocks at 22 clocks per bit, +-2 at 11)
  passes every seed and delay tried; failures appear between +-0.23 and
  +-0.32 bit depending on the run, because the first edge's jitter also
  sets the sampling point. Claim about +-0.2 bit.
- Lowest demonstrated BER: 0 errors in 49,996 clean bits of a 50,000-bit
  run (BER < 6e-5 at 95%). On silicon only run time limits it: 3e9 bits
  (BER < 1e-9 at 95%) take 11 minutes at 4.545 Mbit/s.
- An all-zero line satisfies the recurrence, so a dead line is caught by
  the history check (`stuck_after`), not by the syndromes.
- Bit 0 (the bit after the aligning edge) cannot be checked.

Pins: TX = uo_out[0] (pin 8). RX = pin 8 itself in loopback, otherwise
ui_in[1] (pin 9), where an external wire (`Wire`) brings the TX back.
"""

import os
import random
import re

from ..asm import assemble
from ..host import EngineConfig, ctrl
from ..model import A_CTRL, R_ISR, R_STATUS, R_TIME, engine_base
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


class Decoded:
    """errors: bit positions; events: bits where the received pattern jumped
    to another phase (a bit slip, a restart, a stuck line) and the decoder
    re-anchored: errors within a few bits of an event are uncertain."""

    def __init__(self, errors, events):
        self.errors, self.events = errors, events


def _forward(s, e, start, end, a, b):
    for n in range(start, end):
        e[n] = s[n] ^ e[n - a] ^ e[n - b]


def _best_window(s, e, p, end, a, b, count_window):
    """The window e[p-b:p] that makes e[p:end] sparsest (all 2^b tried, by
    linearity: base response XOR a combination of unit responses).
    Returns (weight, window bits, segment as a list)."""
    def segment(win, syn):
        t = [0] * (end - p + b)
        t[:b] = win
        for n in range(b, len(t)):
            t[n] = (syn[p - b + n] if syn else 0) ^ t[n - a] ^ t[n - b]
        return t

    def as_int(t):
        v = 0
        for k, bit in enumerate(t if count_window else t[b:]):
            v |= bit << k
        return v
    base = as_int(segment([0] * b, s))
    units = [as_int(segment([int(k == i) for k in range(b)], None)) for i in range(b)]
    best_w, best_c, v, c = bin(base).count("1"), 0, base, 0
    for g in range(1, 1 << b):                     # Gray code: one XOR per step
        i = (g & -g).bit_length() - 1
        v ^= units[i]
        c ^= 1 << i
        w = bin(v).count("1")
        if w < best_w:
            best_w, best_c = w, c
    win = [(best_c >> i) & 1 for i in range(b)]
    return best_w, win, segment(win, s)


def decode_full(syndromes, order, nbits, seg=64):
    """Error positions from the checker's syndromes s[n] = E[n] ^ E[n-a] ^
    E[n-b] (n >= order; the first `order` syndromes see an empty history).

    E[n] = s[n] ^ E[n-a] ^ E[n-b] needs the first `order` error bits, which
    the syndromes do not give: all 2^order choices fit them, and differ by a
    whole PRBS (about half the bits). So the sparsest choice is the answer,
    and errors inside the sync window are found too. The same search
    re-anchors the decoder when a stretch decodes dense (a bit slip, a stuck
    line): it then picks the switch point that explains the most, and
    records it as an event instead of reporting a run of phantom errors."""
    (a, b), _ = PRBS[order]
    s = [0] * nbits
    for n in syndromes:
        if order <= n < nbits:
            s[n] = 1
    e = [0] * nbits
    if nbits <= b:
        return Decoded([], [])
    head = min(nbits, max(4 * seg, 16 * b))
    _, _, t = _best_window(s, e, b, head, a, b, True)
    e[:head] = t
    events = []
    p = head
    while p < nbits:
        end = min(nbits, p + seg)
        _forward(s, e, p, end, a, b)
        w = sum(e[p:end])
        if w > (end - p) // 4:
            w2, win, t = _best_window(s, e, p, end, a, b, False)
            if w2 * 2 < w:
                # the new solution, extended backwards over the last segment
                lo = max(b, p - seg)
                e2 = {p - b + k: t[k] for k in range(len(t))}
                for n in range(p + b - 1, lo + b - 1, -1):
                    e2[n - b] = s[n] ^ e2[n] ^ e2[n - a]
                best = None
                for q in range(lo, p + 1):
                    cost = sum(e[lo:q]) + sum(e2[k] for k in range(q, p))
                    if best is None or cost < best[0]:
                        best = (cost, q)
                q = best[1]
                for k in range(q, end):
                    e[k] = e2[k]
                events.append(q)
        p = end
    return Decoded([n for n in range(nbits) if e[n]], events)


def decode(syndromes, order, nbits):
    """Just the error positions (see decode_full)."""
    return decode_full(syndromes, order, nbits).errors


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

    def __init__(self, src, period, delay=0, flips=(), jitter=0, rng=None, dead_at=None,
                 dead_level=0):
        self.src, self.period, self.delay, self.jitter = src, period, delay, jitter
        self.dead_at, self.dead_level = dead_at, dead_level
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
        k = (self.t - self.first) // self.period if self.first is not None else -1
        if k in self.flips:
            v ^= 1
        if self.dead_at is not None and k >= self.dead_at:
            v = self.dead_level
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

    def restart(self, bits=None, period=None):
        self.bits = list(bits) if bits is not None else self.bits
        self.period = period or self.period
        self.go, self.t = False, 0

    @property
    def done(self):
        return self.go and self.t >= len(self.bits) * self.period

    def step(self, wires):
        if self.go:
            k = int(self.t // self.period)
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

DMA_WORDS = 127


class BertResult:
    """What the host knows after a run. Unpacks as (nbits, errors, syndromes).

    nbits: bits checked (only those whose reports are known complete).
    errors / events: from decode_full, over bits < nbits; errors from 8
        bits before to 24 after an event are moved to `uncertain`.
    lost_after: None, or the bit after which reports were lost (the RAM and
        the RX FIFO were full: RX_OVERFLOW): nothing after it is reported.
    stuck_after: None, or the bit after which the line was seen stuck (16
        equal bits in the history, which no PRBS-7/15 has): the link is down.
    """

    def __init__(self, nbits, decoded, syndromes, lost_after, stuck_after):
        self.nbits, self.syndromes = nbits, syndromes
        self.events = decoded.events
        near = lambda n: any(-8 <= n - e < 24 for e in self.events)  # noqa: E731
        self.errors = [n for n in decoded.errors if not near(n)]
        self.uncertain = [n for n in decoded.errors if near(n)]
        self.lost_after, self.stuck_after = lost_after, stuck_after

    def __iter__(self):
        return iter((self.nbits, self.errors, self.syndromes))

    def ber(self):
        return len(self.errors) / self.nbits if self.nbits else None


class Poller:
    """Follows the RX DMA and TIME, correct whatever a poll costs (on real
    hardware every SPI read takes hundreds of clocks while the checker keeps
    running).

    The DMA is one-shot, 127 words, never a ring, so a word in the RAM is
    never overwritten before the host has read it: when the RAM is full the
    reports wait in the 4-word RX FIFO, and if that fills too the checker
    drops a report and sets the sticky RX_OVERFLOW, which the hardware
    itself flags; nothing is lost silently. Each poll:

        T1 = TIME; DMA address and count; the new words; T2 = TIME; STATUS

    Every word read was written before T2, so each is unwrapped against T2.
    Reports of bits up to T1 are in the RAM by the address read, unless the
    DMA was full (they may wait in the FIFO; then only bits up to the last
    report read count as complete). A full DMA is re-armed at RAM word 0
    (safe: the channel is idle). RX_OVERFLOW: the result stops at the last
    complete bit (`lost_after`). Poll at least once per 65,536 RX ticks
    (TIME wraps) and, to lose nothing, before 131 reports pile up."""

    def __init__(self, b, order):
        self.b, self.order = b, order
        self.eb = engine_base(1)
        self.addr = 0
        self.abs_now, self.now = None, 0
        self.start, self.last_t, self.syn = None, None, []
        self.complete = 0           # bits whose reports are surely read
        self.lost_after = self.stuck_after = None

    def bits_before(self, tick):
        """Bits sampled and reported (report at start + 9 + 11 n) by `tick`."""
        if self.start is None or tick < self.start + REPORT:
            return 0
        return (tick - self.start - REPORT) // TICKS + 1

    def _abs(self, now):
        self.abs_now = now if self.abs_now is None else \
            self.abs_now + ((now - self.now) & 0xFFFF)
        self.now = now
        return self.abs_now

    async def _time(self):
        return self._abs(await self.b.read(self.eb + R_TIME, pop=False))

    async def poll(self):
        b = self.b
        prev_complete = self.complete
        t1 = await self._time()
        a1, count = await b.dma_state(1)
        n = a1 - self.addr
        words = await b.ram_read(self.addr, n) if n > 0 else []
        t2 = await self._time()
        isr = await b.read(self.eb + R_ISR, pop=False)
        status = await b.status(1)
        if self.lost_after is not None:
            return
        if status >> 13 & 1:                               # RX_OVERFLOW
            self.lost_after = prev_complete
            return
        for w in words:
            t = t2 - ((self.now - w) & 0xFFFF)
            assert self.last_t is None or t > self.last_t, "reports out of order"
            self.last_t = t
            if self.start is None:
                self.start = t
                continue
            d = t - self.start - REPORT
            assert d % TICKS == 0, f"report off the bit grid: {d}"
            self.syn.append(d // TICKS)
        self.addr = a1
        if count:
            self.complete = max(prev_complete, self.bits_before(t1 - 8))
        else:                                              # full: some may wait in the FIFO
            last = self.syn[-1] + 1 if self.syn else 0
            self.complete = max(prev_complete, last)
            await b.dma(1, 0, DMA_WORDS, rx=True)
            self.addr = 0
        if (self.stuck_after is None and self.start is not None and isr in (0, 0xFFFF)
                and self.complete >= 16):
            self.stuck_after = prev_complete

    def result(self):
        nbits = self.complete if self.lost_after is None else self.lost_after
        syn = [n for n in self.syn if n < nbits]
        return BertResult(nbits, decode_full(syn, self.order, nbits), syn,
                          self.lost_after, self.stuck_after)


async def run_bert(b, clocks, order=7, inverted=None, clkdiv=0, loopback=True, wire=None,
                   seed=1, tx=True, rx_after=0, source=None, poll_bits=2000, poller=Poller):
    """Run the tester for `clocks`, polling on a fixed `poll_bits` schedule
    in bench clocks. A poll that spans another slot resumes at the next
    available slot. Then stop the checker and read the remaining reports. Any
    length: the poller unwraps TIME. `poller` makes the Poller (a subclass
    can unwrap TIME with the host's own clock, as pemu.instruments does over
    the Basys 3's slow USB link)."""
    in_pin = TX_PIN if loopback else RX_PIN
    poll_clocks = poll_bits * bit_clocks(clkdiv)
    if poll_clocks <= 0:
        raise ValueError("poll_bits must be positive")
    assert poll_clocks // (clkdiv + 1) < 40_000, "poll at least once per TIME period"
    for dev in (wire, source):
        if dev is not None and getattr(dev, "bench", None) is not b:
            dev.bench = b                             # attach once: runs can repeat
            b.ui(dev, RX_PIN - 8)
    if tx:
        await b.setup(0, tx_program(order, inverted), 0, tx_cfg(order, seed, clkdiv))
    await b.setup(1, rx_program(order, inverted), 0, rx_cfg(in_pin, clkdiv))
    await b.write(engine_base(1) + R_STATUS, 0x7000)  # clear the sticky flags
    await b.dma(1, 0, DMA_WORDS, rx=True)            # one-shot: never overwrites
    poller = poller(b, order)
    if rx_after:                                      # transmitter first, checker later
        await b.write(A_CTRL, ctrl(enable=1, loopback=loopback, restart=1))
        await b.run(rx_after)
        await b.write(A_CTRL, ctrl(enable=3, loopback=loopback, restart=2))
    else:
        await b.start(3 if tx else 2, loopback=loopback)
    if source is not None:
        source.go = True
    deadline = b.cycles + clocks
    next_poll = b.cycles + poll_clocks
    while next_poll < deadline:
        await b.run(next_poll - b.cycles)
        await poller.poll()
        # Reading an error report takes additional RAM/SPI clocks. Keep the
        # next poll on the same bit grid as the first, including after a
        # slow read spanning one or more scheduled polls.
        elapsed = b.cycles - next_poll
        next_poll += (1 + elapsed // poll_clocks) * poll_clocks
    await b.run(max(0, deadline - b.cycles))
    await b.write(A_CTRL, ctrl(enable=0))             # stop: TIME and the ring freeze
    for _ in range(2):                                # twice: a re-armed DMA drains the FIFO
        await b.run(8)
        await poller.poll()
    return poller.result()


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
    r = await run_bert(b, bit_clocks(1) * 2100, clkdiv=1, loopback=False, wire=wire)
    nbits, errs, syn = r
    assert r.events == [] and r.uncertain == [], r.events
    assert nbits >= 2050, nbits
    assert errs == flips, (errs, flips)


async def bert_external(b):
    """Through a pin and a long wire: 2-clock input synchronizer, 37 clocks
    (1.7 bits) of cable delay and +-3 clocks of jitter on every edge, CLKDIV 1
    (22 clocks per bit). The checker samples mid-bit and sees no errors."""
    wire = Wire(TX_PIN, bit_clocks(1), delay=37, jitter=3, rng=random.Random(5))
    r = await run_bert(b, bit_clocks(1) * 2500, clkdiv=1, loopback=False, wire=wire)
    nbits, errs, _ = r
    assert r.events == [] and r.uncertain == [], r.events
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


async def bert_sync_window(b):
    """Errors inside the 7-bit sync window (bits 2 and 5) and one later:
    the decoder solves for the window and reports exactly those three.
    (Bit 0 is the bit after the edge the receiver aligns to, so a flip
    there moves the alignment instead.)"""
    flips = [2, 5, 300]
    wire = Wire(TX_PIN, bit_clocks(1), delay=3, flips=flips)
    r = await run_bert(b, bit_clocks(1) * 600, clkdiv=1, loopback=False, wire=wire)
    assert r.errors == flips and r.events == [], (r.errors, r.events)


async def bert_ram_full(b):
    """More reports between two polls than the RAM (127 words) and the RX
    FIFO (4) hold: 600 bits all inverted, one report per bit. The chip
    flags RX_OVERFLOW and the result stops at the last bit whose reports
    are known complete, instead of inventing or hiding errors. The errors
    before it are exact."""
    flips = [300, 400] + list(range(1000, 1600))
    wire = Wire(TX_PIN, bit_clocks(0), delay=3, flips=flips)
    r = await run_bert(b, bit_clocks(0) * 2000, loopback=False, wire=wire, poll_bits=200)
    # Poll slots are 200 bits apart. A slow SPI poll can span whole slots.
    assert r.lost_after is not None and 450 <= r.lost_after <= 1000, r.lost_after
    assert r.nbits == r.lost_after and r.errors == [300, 400], (r.nbits, r.errors)


async def bert_line_stuck(b):
    """The cable dies (stuck low) after bit 500. An all-zero line satisfies
    the PRBS recurrence, so a self-synchronising checker alone would call
    it clean; the host also checks the receiver's 16-bit history (no PRBS-7
    or PRBS-15 has 16 equal bits) and reports the link down."""
    wire = Wire(TX_PIN, bit_clocks(0), delay=3, dead_at=500)
    r = await run_bert(b, bit_clocks(0) * 2000, loopback=False, wire=wire, poll_bits=250)
    assert r.stuck_after is not None and 150 <= r.stuck_after <= 800, r.stuck_after
    assert [n for n in r.errors if n < 500] == [], r.errors[:5]


async def bert_long_run(b):
    """50,000 bits at CLKDIV 0 (TIME wraps 8 times; the host polls every
    2000 bits and unwraps it) with four flipped bits spread over the run:
    exactly those four come back. 0 errors in the other 49,996 bits bounds
    the BER below 6e-5 (95%); the length is limited only by simulation time."""
    flips = [123, 20_000, 41_234, 49_000]
    wire = Wire(TX_PIN, bit_clocks(0), delay=3, flips=flips)
    r = await run_bert(b, bit_clocks(0) * 50_000, loopback=False, wire=wire)
    assert r.nbits >= 49_900, r.nbits
    assert r.errors == flips and r.events == [] and r.lost_after is None, r.errors


async def bert_jitter(b):
    """Edge jitter of +-4 clocks at CLKDIV 1 (22 clocks per bit: +-0.18 bit)
    on every edge, over 9 runs (3 jitter seeds x 3 cable delays, each run
    re-aligning on a fresh first edge): no errors and no events. In wider
    sweeps (12 runs per point) +-0.27 bit still passed at 22 clocks per bit
    but half the runs failed at +-0.32; at 11 clocks per bit half failed at
    +-0.27 (+-3 clocks). Claim: about +-0.2 bit."""
    wire = Wire(TX_PIN, bit_clocks(1), jitter=4)
    for seed in range(3):
        for delay in (3, 40, 45):
            wire.rng, wire.delay = random.Random(seed), delay
            r = await run_bert(b, bit_clocks(1) * 1000, clkdiv=1, loopback=False, wire=wire)
            assert r.nbits >= 990 and r.errors == r.events == r.uncertain == [], \
                (seed, delay, r.errors[:5], r.events)


async def bert_frequency_offset(b):
    """No clock recovery: the bit phase is set at the first edge. A source
    20 ppm slow stays clean over 20,000 bits (4.4 ticks of drift). At
    200 ppm the sampling point reaches the bit edge after ~2700 bits and
    then slips one bit every 5000: each slip is reported as a resync
    event (the checker re-locks by itself), not as a run of errors."""
    period = bit_clocks(0)
    src = BitSource(ref_prbs(7, 21_000, seed=0x33), period * (1 + 20e-6))
    r = await run_bert(b, period * 20_000, loopback=False, tx=False, source=src)
    assert r.nbits >= 19_900 and r.errors == [] and r.events == [], (r.errors[:5], r.events)

    src.restart(ref_prbs(7, 12_100, seed=0x33), period * (1 + 200e-6))
    r = await run_bert(b, period * 12_000, loopback=False, tx=False, source=src)
    assert len(r.events) == 2, r.events
    # the first slip when the drift (11 ticks x 200 ppm per bit) uses up the
    # 5-6 tick margin; then one every 1 / 200 ppm = 5000 bits
    assert 2000 < r.events[0] < 3500 and abs(r.events[1] - r.events[0] - 5000) < 50, r.events
    assert r.errors == [], r.errors


SCENARIOS = [bert_prbs7_reference, bert_prbs15_reference, bert_loopback, bert_errors,
             bert_external, bert_late_start, bert_foreign_source,
             bert_wrong_sequence, bert_sync_window, bert_ram_full, bert_line_stuck,
             bert_long_run, bert_jitter, bert_frequency_offset]
