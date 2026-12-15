"""Qi (receiver -> transmitter communication packets) sent by PEMU firmware.

qi_tx.pasm makes all the signalling: preamble, start/parity/stop framing,
the 2 kbit/s biphase coding, and the XOR checksum (on chip, CRC unit).
The host only feeds packet bytes, each word tagged with whether another
byte follows. sigrok's qi decoder must show each packet's "packet-data"
text."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR            # noqa: E402

PIN = 8                        # uo_out[0]
H = 25                         # ticks per half bit (qi_tx.pasm .define H)
# The chip's clock. 50 MHz is the reference; QI_CLK lets a quick dry run
# use a slower clock (same firmware, CLKDIV scaled).
SAMPLERATE = float(os.environ.get("QI_CLK", 50e6))
DIV = int(SAMPLERATE) // (2000 * 2 * H) - 1        # 499 at 50 MHz
assert (DIV + 1) * 2 * H * 2000 == int(SAMPLERATE)
DECODER = "qi"
CHANNELS = {"qi": PIN}
OPTIONS = {}
ANNOTATION = "packet-data"
NPACKETS = int(os.environ.get("QI_N", 8))

END_CODES = ('Unknown', 'Charge Complete', 'Internal Fault', 'Over Temperature',
             'Over Voltage', 'Over Current', 'Battery Failure', 'Reconfigure',
             'No Response')
PROPRIETARY = (0x18, 0x19, 0x28, 0x29, 0x38, 0x48, 0x58, 0x68, 0x78, 0x85)
# Headers whose packets the decoder can show. Left out: 0x06 and 0x81 (the
# decoder raises on them), long proprietary/unknown sizes (only to keep the
# real-time trace short).
HEADERS = (0x01, 0x02, 0x03, 0x04, 0x05, 0x51, 0x71) + PROPRIETARY + (0x00, 0x07, 0x10, 0x20, 0x30)


def msg_len(h):
    if h <= 0x1f:
        return 1
    if h <= 0x7f:
        return 2 + (h - 32) // 16
    if h <= 0xdf:
        return 8 + (h - 128) // 8
    return 20 + (h - 224) // 4


def text(p):
    """What the Qi specification says the packet means, in the decoder's words."""
    h = p[0]
    if h == 0x01:
        return 'Signal Strength: %d' % p[1]
    if h == 0x02:
        return 'End Power Transfer: %s' % (END_CODES[p[1]] if p[1] < len(END_CODES) else 'Reserved')
    if h == 0x03:
        return 'Control Error: %d' % (p[1] if p[1] < 128 else (p[1] & 0x7f) - 128)
    if h == 0x04:
        return 'Received Power: %d' % p[1]
    if h == 0x05:
        return 'Charge Status: %d' % p[1]
    if h == 0x51:
        return ('Configuration: Power Class = %d, Maximum Power = %d, Prop = %d,'
                'Count = %d, Window Size = %d, Window Offset = %d' %
                ((p[1] & 0xc0) >> 7, p[1] & 0x3f, (p[3] & 0x80) >> 7, p[3] & 0x07,
                 (p[4] & 0xf8) >> 3, p[4] & 0x07))
    if h == 0x71:
        return 'Identification: Version = %d.%d, Manufacturer = %02x%02x, Device = %02x%02x%02x%02x' % (
            p[1] >> 4, p[1] & 15, p[2], p[3], p[4] & 0x7f, p[5], p[6], p[7])
    if h in PROPRIETARY:
        return 'Proprietary'
    return 'Unknown'


def make_packet(rng):
    h = rng.choice(HEADERS)
    if h == 0x02 and rng.random() < 0.7:
        body = [rng.randrange(len(END_CODES))]           # mostly defined reasons
    else:
        body = [rng.randrange(256) for _ in range(msg_len(h))]
    return [h] + body


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "qi_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, out_right=True,
                       pull_thresh=8, crc_out=True, crc_poly=0x0100, crc_init=0)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_CLR, 1 << PIN)      # the line idles low
    await b.start(1)
    bit = 2 * H * (DIV + 1)                  # clocks per bit
    await b.run(3 * bit)                     # idle before the first preamble
    packets = [make_packet(rng) for _ in range(NPACKETS)]
    words = []
    for p in packets:
        # [7:0] byte, [9:8] 1 = more bytes follow, 2 = last (checksum next).
        # The checksum itself is computed by the firmware, not sent.
        words += [v | (1 << 8) for v in p[:-1]] + [p[-1] | (2 << 8)]
    for w in words:                          # keep the 4-word TX FIFO topped up
        while (await b.status(0)) >> 5 & 7 >= 4:
            await b.run(bit // 4)
        await b.push(0, w)
    # Wait until the engine is back at its idle `pull` with nothing queued.
    while True:
        await b.run(bit)
        st = await b.status(0)
        if (st >> 5) & 7 == 0 and st & 0x1F == 0 and not (st >> 15) & 1 and (st >> 11) & 1:
            break
    await b.run(bit)
    return [text(p) for p in packets]
