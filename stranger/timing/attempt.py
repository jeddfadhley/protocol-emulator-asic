"""sigrok "timing" decoder: PEMU generates edges at random intervals.

Firmware edges_tx.pasm toggles one pin once per TX word; the word is the
number of clocks (CLKDIV = 0, 1 tick = 1 clock) since the previous edge.
The host writes the intervals to the packet RAM and DMA channel 0 feeds the
engine, so the edge timing never depends on the host. The decoder (default
options: edge any, format full) prints one 'time' annotation per edge after
the first, giving the time since the previous edge."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 8                        # uo_out[0], always driven
CLK = 50_000_000
DECODER = "timing"
CHANNELS = {"data": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "time"
N = 200                        # intervals per run
MIN_I = 5                      # the loop's own cost per edge


def normalize_time(t):
    """The decoder's 'full' format (decoder/timing/pd.py), for the expected texts."""
    if abs(t) >= 1.0:
        return '%.3f s  (%.3f Hz)' % (t, (1/t))
    elif abs(t) >= 0.001:
        if 1/t/1000 < 1:
            return '%.3f ms (%.3f Hz)' % (t * 1000.0, (1/t))
        else:
            return '%.3f ms (%.3f kHz)' % (t * 1000.0, (1/t)/1000)
    elif abs(t) >= 0.000001:
        if 1/t/1000/1000 < 1:
            return '%.3f μs (%.3f kHz)' % (t * 1000.0 * 1000.0, (1/t)/1000)
        else:
            return '%.3f μs (%.3f MHz)' % (t * 1000.0 * 1000.0, (1/t)/1000/1000)
    elif abs(t) >= 0.000000001:
        return '%.3f ns (%.3f MHz)' % (t * 1000.0 * 1000.0 * 1000.0, (1/t)/1000/1000)
    return '%f' % t


def rand_interval(rng):
    # log-spread over the whole 16-bit range: 100 ns ... 1.3 ms
    bits = rng.randrange(3, 17)
    return max(MIN_I, rng.randrange(1 << (bits - 1), 1 << bits))


async def scenario(b, rng):
    intervals = [rand_interval(rng) for _ in range(N)]
    lead = 50                                    # time before the first edge
    words = [lead] + intervals
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "edges_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, set_base=PIN, set_count=1, y=(-MIN_I) & 0xFFFF)
    await b.setup(0, prog, 0, cfg)
    await b.ram_write(0, words)
    await b.dma_wide(0, 0, len(words))   # v5 wide window: the legacy DMA0 wraps at 128
    await b.start(1)
    await b.run(sum(words) + 200)
    return [normalize_time(i / SAMPLERATE) for i in intervals]
