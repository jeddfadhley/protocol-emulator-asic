"""S/PDIF transmitter on PEMU, judged by sigrok's "spdif" decoder.

Firmware spdif_tx.pasm does the biphase-mark coding, the B/M/W preambles
(with its own 192-frame block counter) and the even-parity bit. The host
only packs each subframe's 27 payload bits (24 audio, V, U, C) LSB first
into 16-bit words and streams them through packet RAM + DMA.

The decoder recovers the clock from the first pulses it sees, so the first
subframe on the wire (digital silence) is only used for its lock and is
never decoded; every following subframe is an rng sample and must show as
"Audio 0x<24-bit sample>" in the "sample" annotation class."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig, ext_writes  # noqa: E402
from pemu.model import R_CRC                # noqa: E402

PIN = 8                        # uo_out[0], always driven, idles low
DIV = 0                        # 1 tick = 1 clock; 16 clocks per cell (half bit)
CELL = 16 * (DIV + 1)
SUBFRAME = 64 * CELL           # clocks per subframe
N_MSG = 31                     # random subframes; with the lead-in, 32 records = 54 words
DECODER = "spdif"
CHANNELS = {"data": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "sample"


def record(sample, v=0, u=0, c=0):
    """27 payload bits of one subframe, in wire order from bit 0."""
    return (sample & 0xFFFFFF) | v << 24 | u << 25 | c << 26


def pack(records):
    """Concatenate 27-bit records LSB first into 16-bit words."""
    acc, nbits, words = 0, 0, []
    for r in records:
        acc |= r << nbits
        nbits += 27
        while nbits >= 16:
            words.append(acc & 0xFFFF)
            acc >>= 16
            nbits -= 16
    if nbits:
        words.append(acc & 0xFFFF)   # zero padding: a partial subframe, then the engine stalls
    return words


async def scenario(b, rng):
    samples = [rng.randrange(1 << 24) for _ in range(N_MSG)]
    recs = [record(0)]                                   # lead-in: silence, for the decoder's lock
    recs += [record(s, 0, rng.randrange(2), rng.randrange(2)) for s in samples]
    words = pack(recs)

    prog = assemble_file(os.path.join(HERE, "spdif_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, out_right=True,
                       autopull=True, pull_thresh=16, crc_out=True,
                       crc_poly=0x8000, crc_init=0)
    await b.setup(0, prog, 0, cfg)
    await b.apply(ext_writes(0, {R_CRC: 0}))            # CRC_X: block counter, 0 = start with B
    await b.ram_write(0, words)
    await b.dma(0, 0, len(words))                       # DMA keeps the TX FIFO full
    await b.start(1)
    await b.run((len(recs) + 2) * SUBFRAME)
    return [f"Audio 0x{s:x}" for s in samples]
