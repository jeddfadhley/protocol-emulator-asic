"""Engine-to-engine data through the packet RAM, with no host after setup
(the "pad word" pipe). Runs on any bench (Python model or RTL), like
sw/pemu/scenarios.py. Not in SCENARIOS: sw/tests/test_bridge.py runs it on
the model and test/test_bridge_rtl.py on the RTL.

Engine A (engine 0) reads frames from a parallel source and its RX DMA
(channel 0) writes them into a ring in the packet RAM. Engine B (engine 1)
reads the ring through its TX DMA (channel 1) and sends every data word out
on a clocked serial line. Both channels run forever (COUNT 0x7FF).

A TX channel reads ahead whenever its FIFO holds fewer than 4 words, and
nothing tells it whether the word has been written yet. So:
- the host writes 4 pad words at BASE, points B's channel at BASE and A's
  at BASE + 4, and starts both engines;
- after each frame A pushes 4 pad words, then sets flag 1;
- B waits on flag 1 and discards 4 words (the previous frame's pads, already
  in its FIFO). Each discard makes its DMA read one word ahead, and those
  words are now written. B then sends the frame and its FIFO is left
  holding the 4 new pads.

Frame on the source: a length word n (0-255), then n data words (0-255).
In the RAM: n, d0 .. d(n-1), 4 pads (0xFFFF).
"""

import random

from .asm import assemble
from .host import EngineConfig

FLAG = 1
STB_PIN = 8        # ui_in[0]: the source's strobe
OUT_PIN = 8        # uo_out[0]: B's serial data
CLK_PIN = 9        # uo_out[1]: B's serial clock (rising edge = sample)
PAD = 0xFFFF
JUNK = 0xA000      # RAM is filled with JUNK | address before the run

# Engine A: source -> RX FIFO (-> RAM by RX DMA channel 0)
A_SRC = f"""
.program bridge_a
.wrap_target
frame:
    wait 0 pin {STB_PIN}
    wait 1 pin {STB_PIN}       ; the length word
    in pins, 8
    mov x, isr
    push
    jmp !x, pads
    jmp x--, word              ; (always jumps)
word:
    wait 0 pin {STB_PIN}
    wait 1 pin {STB_PIN}
    in pins, 8
    push
    jmp x--, word
pads:
    mov isr, ~null
    push
    mov isr, ~null
    push
    mov isr, ~null
    push
    mov isr, ~null
    push
    set flag, {FLAG}
.wrap
"""

# Engine B: (RAM -> TX FIFO by TX DMA channel 1) -> serial line
B_SRC = f"""
.program bridge_b
.side_set 1
.wrap_target
frame:
    wait 1 flag {FLAG}  side 0
    pull                side 0  ; discard the 4 pads: the DMA reads ahead
    pull                side 0  ; into this frame, which is now written
    pull                side 0
    pull                side 0
    pull                side 0  ; the length word
    out y, 16           side 0
    jmp !y, frame       side 0
    jmp y--, word       side 0  ; (always jumps)
word:
    pull                side 0
    set x, 15           side 0
bit:
    out pins, 1         side 0
    jmp x--, bit        side 1
    jmp y--, word       side 0
.wrap
"""

# Latency, in clocks, from the source's strobe rise for a frame's last data
# word to B's first clock rise for that frame, when B is idle:
#   5 + A_TICKS * (CLKDIV_A + 1) + B_TICKS * (CLKDIV_B + 1) + qa + qb
# qa in [0, CLKDIV_A] and qb in [0, CLKDIV_B] are where the strobe and the
# flag fall between the engines' ticks. The 5 clocks: 1 for the source's
# level to reach ui_in, 2 for the input synchronizer, 1 for B to see the
# flag A set, 1 for B's side-set to reach the pin.
B_TURN = 44    # B ticks from the first clock rise of a frame's last word to
               # the first of the next frame, when the next doorbell is waiting
A_TICKS = 12   # A's `wait 1 pin` tick to its `set flag` tick
B_TICKS = 12   # B's `wait 1 flag` tick to its first `jmp x--, bit` (clock high)


def latency_window(clkdiv_a, clkdiv_b):
    lo = 5 + A_TICKS * (clkdiv_a + 1) + B_TICKS * (clkdiv_b + 1)
    return lo, lo + clkdiv_a + clkdiv_b


# Two flags: A sets flag 1 after even frames and flag 2 after odd ones (OSR
# bit 15 holds the parity), and B waits on them in the same order (ISR holds
# its parity). A can then finish two frames while B is busy without the two
# doorbells merging. The DMX bridge (sw/programs/dmx_bridge_rx.pasm,
# ws2812_bridge.pasm) works this way.
A2_SRC = A_SRC.replace(f"""    set flag, {FLAG}
.wrap""", """    mov x, osr
    mov osr, ~osr
    skip !xneg
    jmp odd
    set flag, 1
    jmp frame
odd:
    set flag, 2
.wrap""")

B2_SRC = B_SRC.replace(f"""frame:
    wait 1 flag {FLAG}  side 0
""", """frame:
    mov x, isr          side 0
    mov isr, ~isr       side 0
    jmp !x, even        side 0
    wait 1 flag 2       side 0
    jmp go              side 0
even:
    wait 1 flag 1       side 0
    nop                 side 0
go:
""")


def programs(flags=1):
    if flags == 2:
        return assemble(A2_SRC), assemble(B2_SRC)
    return assemble(A_SRC), assemble(B_SRC)


class FrameSource:
    """The parallel source: data on uio[7:0] (pulled low for 0 bits), strobe
    on ui_in[0]. Each word: data and strobe rise together, the strobe stays
    high `hi` clocks, then low `lo` clocks (the data stays until the next
    word). A frame is preceded by `gap` clocks of strobe low."""

    def __init__(self, frames, hi, lo, gaps):
        self.events = []      # (start clock, data, hi, lo)
        t = 0
        self.last_stb = []    # per frame: the clock the last word's strobe rose
        for f, gap in zip(frames, gaps):
            t += gap
            for w in [len(f)] + f:
                h, low = hi(), lo()
                self.events.append((t, w, h, low))
                t += h + low
            self.last_stb.append(self.events[-1][0])
        self.end = t
        self.t = 0
        self.k = 0
        self.data = 0xFF
        self.stb = 0

    def step(self, wires):            # gpio part: called first each clock
        ev = self.events
        while self.k < len(ev) and self.t >= ev[self.k][0] + ev[self.k][2] + ev[self.k][3]:
            self.k += 1
        if self.k < len(ev) and self.t >= ev[self.k][0]:
            t0, d, h, _ = ev[self.k]
            self.data, self.stb = d, int(self.t < t0 + h)
        else:
            self.stb = 0
        self.t += 1
        return ~self.data & 0xFF

    @property
    def done(self):
        return self.t >= self.end


class StrobePin:
    def __init__(self, src):
        self.src = src

    def step(self, wires):
        return self.src.stb


class SerialSink:
    """B's output: 16-bit words, MSB first, data sampled on clock rise.
    `times` holds the clock of each word's first rising edge."""

    def __init__(self):
        self.t = 0
        self.prev = 0
        self.bits = 0
        self.n = 0
        self.words = []
        self.times = []
        self.t0 = None

    def step(self, wires):
        clk = (wires >> CLK_PIN) & 1
        if clk and not self.prev:
            if self.n == 0:
                self.t0 = self.t
            self.bits = (self.bits << 1) | ((wires >> OUT_PIN) & 1)
            self.n += 1
            if self.n == 16:
                self.words.append(self.bits)
                self.times.append(self.t0)
                self.bits = self.n = 0
        self.prev = clk
        self.t += 1
        return 0


def make_frames(rng, n, max_len, min_len=1):
    return [[rng.randrange(256) for _ in range(rng.randint(min_len, max_len))]
            for _ in range(n)]


async def bridge(b, frames, gaps, clkdiv_a=1, clkdiv_b=0, base=0, hi=None, lo=None,
                 junk_words=1024, host_ram_traffic=False, rng=None, limit=None, flags=1):
    """Run the pipe. Returns (source, sink). The caller checks the results
    with check()."""
    from .model import A_RAM_DATA
    rng = rng or random.Random(1)
    ta, tb = clkdiv_a + 1, clkdiv_b + 1
    hi = hi or (lambda: rng.randint(2 * ta, 4 * ta))
    lo = lo or (lambda: rng.randint(max(16 * ta, 36 * tb), max(24 * ta, 48 * tb)))
    pa, pb = programs(flags)
    await b.setup(0, pa, 0, EngineConfig(clkdiv=clkdiv_a, in_base=0, push_thresh=16))
    await b.setup(1, pb, 0, EngineConfig(clkdiv=clkdiv_b, out_base=OUT_PIN, out_count=1,
                                         side_base=CLK_PIN, pull_thresh=16))
    # junk in the RAM, so a stale read shows; then B's 4 pads at BASE
    if junk_words:
        start = (base + 4) % 1024
        await b.ram_write(start, [JUNK | ((start + i) % 1024)
                                  for i in range(min(junk_words, 1020))])
    await b.ram_write(base, [PAD] * 4)
    await b.dma_wide(1, base, 0x7FF)                    # B: TX from BASE
    await b.dma_wide(0, (base + 4) % 1024, 0x7FF, rx=True)  # A: RX to BASE + 4
    await b.run(20)                                     # B's FIFO fills with the pads
    src = FrameSource(frames, hi, lo, gaps)
    limit = limit or src.end + 2000 + 600 * tb * max(len(f) + 2 for f in frames)
    await b.start(3)
    # the source and the sink start after the CTRL write is done (over SPI
    # on the RTL it takes hundreds of clocks)
    b.gpio(src)
    b.ui(StrobePin(src), STB_PIN - 8)
    b.ui_drive &= ~(1 << (STB_PIN - 8))   # the strobe idles low (ui() starts it high)
    sink = b.monitor(SerialSink())
    total = sum(len(f) for f in frames)
    if host_ram_traffic:
        # the host reads the RAM port nonstop (an unrelated reader): every
        # read takes the RAM for one clock, ahead of both DMA channels
        for _ in range(limit // 3):
            if len(sink.words) >= total:
                break
            await b.read(A_RAM_DATA)
        else:
            raise TimeoutError("bridge: not done")
    else:
        await b.run_until(lambda: len(sink.words) >= total, limit)
    await b.run(64 * tb + 50)     # anything extra (a stale word) would show here
    return src, sink


def check(src, sink, frames):
    """B sent exactly A's data in order, nothing else. Returns per-frame
    latency (clocks from the strobe of the last data word to B's first
    clock rise for that frame), for frames with at least one word."""
    want = [w for f in frames for w in f]
    assert sink.words == want, _diff(sink.words, want)
    lat, i = [], 0
    for f, t_last in zip(frames, src.last_stb):
        if f:
            lat.append(sink.times[i] - t_last)
        else:
            lat.append(None)
        i += len(f)
    return lat


def _diff(got, want):
    for i, (g, w) in enumerate(zip(got, want)):
        if g != w:
            return f"word {i}: got {g:#06x}, want {w:#06x} (got {len(got)}, want {len(want)})"
    return f"length: got {len(got)}, want {len(want)}"


def make_gaps(rng, frames, clkdiv_b, back_to_back=0.4, max_gap=3000):
    """Idle clocks before each frame: 0 (back to back) with probability
    `back_to_back`, else random. A frame shorter than the one before gets
    extra gap, so that B has finished frame k before A finishes frame k + 2
    (the doorbell is one bit; see docs/bridge-feasibility.md)."""
    tb = clkdiv_b + 1
    gaps = [200]
    for prev, f in zip(frames, frames[1:]):
        g = 0 if rng.random() < back_to_back else rng.randint(0, max_gap)
        gaps.append(g + max(0, len(prev) - len(f) - 1) * 40 * tb)
    return gaps
