"""Qi receiver-to-charger packets, sent by stranger/qi/qi_tx.pasm.

The firmware does all the signalling: differential bi-phase at 2 kbit/s,
preamble, start/parity/stop framing (odd parity computed on chip) and the
XOR checksum (computed on chip with the CRC unit). The host only feeds the
packet bytes (header + message), one FIFO word per byte, with bit 8 marking
the last byte. The expected texts are what sigrok's qi decoder shows in its
"packet-data" annotation for each packet."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

CLK = 50_000_000
PIN = 8                        # uo_out[0]
DIV = CLK // 20_000 - 1        # 10 ticks per bit at 2 kbit/s
DECODER = "qi"
CHANNELS = {"qi": PIN}
OPTIONS = {}
SAMPLERATE = float(CLK)
ANNOTATION = "packet-data"

END_CODES = ('Unknown', 'Charge Complete', 'Internal Fault', 'Over Temperature',
             'Over Voltage', 'Over Current', 'Battery Failure', 'Reconfigure',
             'No Response')
PROPRIETARY = (0x18, 0x19, 0x28, 0x29, 0x38, 0x48, 0x58, 0x68, 0x78, 0x85,
               0xa4, 0xc4, 0xe2)
# Header values the Qi spec (v1.1) assigns; anything else is shown "Unknown".
KNOWN = {0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x51, 0x71, 0x81} | set(PROPRIETARY)


def msg_len(h):
    """Message bytes after the header, from the header value (Qi spec)."""
    if h <= 0x1f:
        return 1 + h // 32
    if h <= 0x7f:
        return 2 + (h - 32) // 16
    if h <= 0xdf:
        return 8 + (h - 128) // 8
    return 20 + (h - 224) // 4


def text(p):
    h = p[0]
    if h == 0x01:
        return 'Signal Strength: %d' % p[1]
    if h == 0x02:
        return 'End Power Transfer: %s' % (END_CODES[p[1]] if p[1] < len(END_CODES) else 'Reserved')
    if h == 0x03:
        v = p[1] if p[1] < 128 else (p[1] & 0x7f) - 128
        return 'Control Error: %d' % v
    if h == 0x04:
        return 'Received Power: %d' % p[1]
    if h == 0x05:
        return 'Charge Status: %d' % p[1]
    if h == 0x51:
        pc, mp = (p[1] & 0xc0) >> 7, p[1] & 0x3f
        prop, count = (p[3] & 0x80) >> 7, p[3] & 0x07
        ws, wo = (p[4] & 0xf8) >> 3, p[4] & 0x07
        return ('Configuration: Power Class = %d, Maximum Power = %d, Prop = %d,'
                'Count = %d, Window Size = %d, Window Offset = %d'
                % (pc, mp, prop, count, ws, wo))
    if h == 0x71:
        return ('Identification: Version = %d.%d, Manufacturer = %02x%02x, Device = %02x%02x%02x%02x'
                % (p[1] >> 4, p[1] & 15, p[2], p[3], p[4] & 0x7f, p[5], p[6], p[7]))
    if h in PROPRIETARY:
        return 'Proprietary'
    return 'Unknown'


def make_packet(rng):
    kind = rng.choice(['ss', 'ept', 'ce', 'rp', 'cs', 'cfg', 'id', 'prop', 'unknown'])
    h = {'ss': 0x01, 'ept': 0x02, 'ce': 0x03, 'rp': 0x04, 'cs': 0x05,
         'cfg': 0x51, 'id': 0x71}.get(kind)
    if kind == 'prop':
        h = rng.choice(PROPRIETARY)
    elif kind == 'unknown':
        h = rng.choice([v for v in range(256) if v not in KNOWN])
    body = [rng.randrange(256) for _ in range(msg_len(h))]
    if kind == 'ept' and rng.random() < 0.7:
        body[0] = rng.randrange(len(END_CODES))
    return [h] + body


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "qi_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, out_right=True,
                       pull_thresh=8, crc_out=True, crc_poly=0x0100)
    await b.setup(0, prog, 0, cfg)          # the pin idles low (PIN_OUT reset)
    await b.run(2 * DIV)                    # some idle line before the first packet
    await b.start(1)
    packets = [make_packet(rng) for _ in range(rng.randint(5, 7))]
    for p in packets:
        words = [v for v in p[:-1]] + [p[-1] | 0x100]
        for w in words:                     # push each word when the FIFO has room
            while (await b.status(0)) >> 5 & 7 >= 4:
                await b.run(DIV + 1)
            await b.push(0, w)
    # Wait until the engine is back at its idle `pull` (PC 0, stalled) with
    # an empty FIFO: the last packet and its trailing gap are on the wire.
    while True:
        await b.run(10 * (DIV + 1))
        s = await b.status(0)
        if (s >> 5) & 7 == 0 and s & (1 << 11) and s & 0x801F == 0:
            break
    await b.run(10 * (DIV + 1))
    return [text(p) for p in packets]
