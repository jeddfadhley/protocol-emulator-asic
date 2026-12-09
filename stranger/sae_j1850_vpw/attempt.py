"""SAE J1850 VPW (1x, 10.4 kbit/s) transmitter on PEMU.

The firmware (j1850_vpw_tx.pasm) makes the SOF, every variable-pulse-width
bit, the checksum (J1850 CRC-8, computed by the engine's CRC unit) and the
EOF/IFS gap. The host only pushes, for each frame, the byte count - 1 and the
header and data bytes. The expected texts are sigrok's "byte" annotations: every
byte of every frame in lowercase hex, the checksum included. The checksum
is computed here only to say what the decoder should show."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 8                        # uo_out[0], always driven, resets low (bus passive)
DIV = 49                       # 50 clocks per tick: 1 tick = 1 us
DECODER = "sae_j1850_vpw"
CHANNELS = {"data": PIN}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "byte"
FRAMES = 6


def crc8_j1850(data):
    crc = 0xFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1D) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc ^ 0xFF


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "j1850_vpw_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, out_base=PIN,
                       pull_thresh=8, crc_out=True, crc_poly=0x1D00)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)
    want = []
    for _ in range(FRAMES):
        # header (priority, target, source, mode) + 0..7 data bytes: at most
        # 11 bytes + checksum = 12, J1850's frame limit
        frame = [rng.randrange(256) for _ in range(4 + rng.randrange(8))]
        await b.send(0, [len(frame) - 1] + [v << 8 for v in frame])
        want += [f"{v:02x}" for v in frame + [crc8_j1850(frame)]]
    # the last frame: up to 12 bytes x 8 bits x 135 us + SOF + EOF, at 50 clocks/us
    await b.run(50 * (12 * 8 * 135 + 200 + 600))
    return want
