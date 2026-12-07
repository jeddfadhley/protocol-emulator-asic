"""rc_encode attempt: an xx1527 (EV1527-style) remote-control transmitter.

Firmware rc_tx.pasm on engine 0 makes every pulse; the host only writes the
frames' bytes into the packet RAM and points DMA channel 0 at them (so the
engine never runs dry in the middle of a frame), then sets it running.
Each frame is 24 bits sent A0 first: a random 20-bit address and 4 random
key bits K0..K3. The decoder's 'code-word-addr' annotation shows the
address; the key bits appear in 'code-word-data' (checked by selfcheck.py,
not by the judge, which judges one class)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 12                       # uo_out[4], always driven, low after reset
DIV = 0                        # 1 clock per tick; U = 8 ticks = 160 ns
FRAMES = 12
DECODER = "rc_encode"
CHANNELS = {"data": PIN}
OPTIONS = {"linecoding": "xx1527"}
SAMPLERATE = 50e6
ANNOTATION = "code-word-addr"


def frame_words(code):
    return [(code >> s) & 0xFF for s in (0, 8, 16)]


def addr_text(addr):
    return "Address 0x%X %X %X" % (addr & 0xFF, (addr >> 8) & 0xFF, addr >> 16)


def key_text(keys):
    return " " + ", ".join(f"K{i} = {(keys >> i) & 1}" for i in range(4))


async def run(b, rng):
    frames = [(rng.randrange(1 << 20), rng.randrange(16)) for _ in range(FRAMES)]
    words = []
    for addr, keys in frames:
        words += frame_words(addr | keys << 20)
    prog = assemble_file(os.path.join(HERE, "rc_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, out_right=True,
                       autopull=True, pull_thresh=8)
    await b.setup(0, prog, 0, cfg)
    await b.ram_write(0, words)
    await b.dma(0, 0, len(words))
    await b.start(1)
    await b.run(FRAMES * (24 * 32 + 256) + 2000)
    return frames


async def scenario(b, rng):
    return [addr_text(a) for a, _ in await run(b, rng)]
