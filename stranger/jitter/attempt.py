"""Jitter stimulus for sigrok's "jitter" decoder.

The firmware jitter_tx.pasm raises CLK, waits a delay given by the host
(from rng), then raises SIG; both then fall. The decoder reports the time
from each CLK rising edge to the next SIG rising edge."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

CLK = 12                       # uo_out[4]
SIG = 13                       # uo_out[5]
DIV = 0                        # 1 clock per tick: 20 ns resolution
DECODER = "jitter"
CHANNELS = {"clk": CLK, "sig": SIG}
OPTIONS = {"clk_polarity": "rising", "sig_polarity": "rising"}
SAMPLERATE = 50e6
ANNOTATION = "jitter"


def fmt(delta):
    """The decoder's own formatting of a delay in seconds (pd.py putx)."""
    if delta == 0 or delta >= 1:
        return '%.1fs' % (delta)
    elif delta <= 1e-12:
        return '%.1ffs' % (delta * 1e15)
    elif delta <= 1e-9:
        return '%.1fps' % (delta * 1e12)
    elif delta <= 1e-6:
        return '%.1fns' % (delta * 1e9)
    elif delta <= 1e-3:
        return '%.1fμs' % (delta * 1e6)
    return '%.1fms' % (delta * 1e3)


async def scenario(b, rng):
    # Delay words: mostly short (ns / us range), some long (up to the
    # 16-bit maximum, 65537 ticks = 1.31 ms), plus the edge cases.
    words = [0, 48, 65535]
    for _ in range(20):
        r = rng.random()
        if r < 0.5:
            words.append(rng.randrange(0, 100))
        elif r < 0.85:
            words.append(rng.randrange(100, 5000))
        else:
            words.append(rng.randrange(5000, 65536))
    rng.shuffle(words)
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "jitter_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=SIG, set_count=1, side_base=CLK)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    await b.send(0, words, polls=1_000_000)
    # Wait until the engine has pulled every word (TX FIFO level 0), then
    # let the last pulse (at most 65537 ticks + 8) finish.
    while ((await b.status(0)) >> 5) & 7:
        await b.run(100)
    await b.run(70_000 * (DIV + 1))
    ticks = [w + 2 for w in words]
    return [fmt(t * (DIV + 1) / SAMPLERATE) for t in ticks]
