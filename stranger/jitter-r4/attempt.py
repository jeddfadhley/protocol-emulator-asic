"""Jitter: PEMU firmware raises CLK, waits a host-chosen number of clocks,
then raises SIG. sigrok's jitter decoder reports the CLK->SIG delay.

Each message is a random delay D (16 bits) from rng; the firmware makes the
SIG rising edge exactly D + 2 clocks (one clock = one sample at 50 MHz) after
the CLK rising edge. The expected text is the decoder's formatting of that
delay, computed here from the protocol's definition (delay in seconds)."""
import os
import sys

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

CLK = 8                        # uo_out[0]
SIG = 9                        # uo_out[1]
DECODER = "jitter"
CHANNELS = {"clk": CLK, "sig": SIG}
OPTIONS = {"clk_polarity": "rising", "sig_polarity": "rising"}
SAMPLERATE = 50e6
ANNOTATION = "jitter"
OVERHEAD = 2                   # ticks from CLK rise to SIG rise beyond D


def fmt(delta):
    """The jitter decoder's text for a delay in seconds."""
    if delta == 0 or delta >= 1:
        return '%.1fs' % delta
    if delta <= 1e-12:
        return '%.1ffs' % (delta * 1e15)
    if delta <= 1e-9:
        return '%.1fps' % (delta * 1e12)
    if delta <= 1e-6:
        return '%.1fns' % (delta * 1e9)
    if delta <= 1e-3:
        return '%.1fμs' % (delta * 1e6)
    return '%.1fms' % (delta * 1e3)


async def scenario(b, rng):
    # Mix short, medium and long delays so ns, μs and ms texts all appear.
    words = []
    for _ in range(16):
        top = rng.choice([64, 1024, 65536])
        words.append(rng.randrange(top))
    prog = assemble_file(os.path.join(HERE, "jitter_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, set_base=CLK, set_count=2)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    await b.send(0, words)
    # Up to 4 words wait in the FIFO and one in the engine: let them all finish.
    await b.run(sum(d + 16 for d in words[-6:]) + 200)
    return [fmt((d + OVERHEAD) / SAMPLERATE) for d in words]
