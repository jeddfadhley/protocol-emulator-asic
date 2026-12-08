"""Project-written FlexRay retry using the known rule 8 SPI result."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from stranger.flexray import attempt as original
from pemu.asm import assemble_file
from pemu.host import EngineConfig
from pemu.model import A_PIN_OE, A_PIN_SET

DECODER = original.DECODER
CHANNELS = original.CHANNELS
OPTIONS = original.OPTIONS
SAMPLERATE = original.SAMPLERATE
ANNOTATION = original.ANNOTATION

HEADER_RAM = 64  # The transmitter uses at most 43 words starting at 0.


async def scenario(b, rng):
    source = Path(original.__file__).parent
    tx = assemble_file(source / "flexray_tx.pasm")
    hcrc = assemble_file(source / "flexray_hcrc.pasm")
    await b.setup(0, tx, 0, EngineConfig(
        out_base=original.PIN, set_base=original.PIN, set_count=1, in_base=3,
        pull_thresh=8, crc_out=True, crc32=True,
        crc_poly=0x5D6D, crc_poly_x=0xCB00, y=0xE636,
    ))
    await b.setup(1, hcrc, 0, EngineConfig(
        out_base=1, crc_out=True, crc_poly=0x385 << 5,
        crc_init=0x01A << 5, y=0x01A << 5,
    ))
    await b.write(A_PIN_SET, 1 << original.PIN)
    await b.write(A_PIN_OE, 0xFF)
    await b.flag_set(1 << 1)
    await b.start(3, loopback=True)

    want = []
    for frame in original.make_frames(rng):
        tx_words, header_words = original.words(frame)
        await b.ram_write(0, tx_words)
        await b.ram_write(HEADER_RAM, header_words)
        await b.dma(1, HEADER_RAM, len(header_words))
        await b.dma(0, 0, len(tx_words))
        # Each byte takes 50 clocks with its byte start sequence. The
        # fixed budget also covers both CRCs, delimiters, idle and DMA startup.
        await b.run(700 + 50 * len(frame["payload"]))
        want.extend(f"Data byte {i}: 0x{v:02x}" for i, v in enumerate(frame["payload"]))
    return want
