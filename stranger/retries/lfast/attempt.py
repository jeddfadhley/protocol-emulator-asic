"""Project-written LFAST retry using the known rule 8 SPI result."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from stranger.lfast import attempt as original
from pemu.asm import assemble_file
from pemu.host import EngineConfig

DECODER = original.DECODER
CHANNELS = original.CHANNELS
OPTIONS = original.OPTIONS
SAMPLERATE = original.SAMPLERATE
ANNOTATION = original.ANNOTATION


async def scenario(b, rng):
    prog = assemble_file(Path(original.__file__).with_name("lfast_tx.pasm"))
    await b.setup(0, prog, 0, EngineConfig(
        clkdiv=original.DIV, out_base=original.PIN, set_base=original.PIN,
        set_count=1, autopull=True, pull_thresh=16,
    ))
    await b.start(1)
    await b.run(200)
    want = []
    for header, payload in original.make_frames(rng):
        words = original.frame_words(header, payload)
        await b.ram_write(0, words)
        await b.dma(0, 0, len(words))
        # The length word is bit count minus one. Allow another 300 clocks
        # for DMA startup, the sleep bit and the firmware's idle loop.
        await b.run(10 * (words[0] + 1) + 300)
        want.extend(f"{v:02X}" for v in payload)
    return want
