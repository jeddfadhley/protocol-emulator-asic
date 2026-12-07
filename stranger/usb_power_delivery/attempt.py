"""USB Power Delivery (BMC on CC) transmitter on PEMU.

Engine 1 (pd_sym.pasm) frames the packet and does the 4b5b line code: SOP
(Sync-1, Sync-1, Sync-1, Sync-2), one symbol per nibble of header, data
objects and CRC, then EOP. Engine 0 (pd_bmc.pasm) sends the 64-bit preamble
and Biphase-Mark-codes every bit onto CC1 (pin 8). They talk through
loopback pins 9..13 and event flags 0..2.

Host help: the host computes the CRC-32 of each message (zlib.crc32 of the
header and data objects, as the PD spec and the decoder define it) and
feeds it as the last two words; PEMU's CRC unit is only 16 bits wide.
The host also prefixes each message with its length in 16-bit words.

The annotation checked is "header" (one "H:xxxx" per message). Any wrong
bit anywhere in a packet would also show up as a "Bad CRC" warning (the
decoder recomputes the CRC-32), which fails the judge.
"""
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402


CC = 8                         # uo_out[0]
SYM = 9                        # pins 9..13: symbol from engine 1 to engine 0
DECODER = "usb_power_delivery"
CHANNELS = {"cc1": CC}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "header"

N_MESSAGES = 8
CTRL_TYPES = list(range(1, 14)) + list(range(16, 22))   # decoder's known control types
DATA_TYPES = [1, 2, 3, 4, 5, 6, 7, 15]


def make_message(rng):
    """A random PD message: (header, [data objects])."""
    n = rng.randrange(8)                       # number of data objects
    rev = rng.randrange(3)                     # spec revision 1.0 / 2.0 / 3.0
    if n == 0:
        t = rng.choice([c for c in CTRL_TYPES if rev == 2 or c < 16])
    else:
        t = rng.choice(DATA_TYPES)
    header = (n << 12) | (rng.randrange(8) << 9) | (rng.randrange(2) << 8) \
        | (rev << 6) | (rng.randrange(2) << 5) | t
    data = [rng.getrandbits(32) for _ in range(n)]
    return header, data


def host_words(header, data):
    """What the host feeds engine 1 for one message."""
    crc = zlib.crc32(struct.pack("<H" + "I" * len(data), header, *data))   # host help
    words = [header]
    for d in data + [crc]:
        words += [d & 0xFFFF, d >> 16]
    return [len(words) - 1] + words


async def scenario(b, rng):
    bmc = assemble_file(os.path.join(HERE, "pd_bmc.pasm"))
    sym = assemble_file(os.path.join(HERE, "pd_sym.pasm"))
    await b.setup(0, bmc, 0, EngineConfig(clkdiv=3, out_base=CC, out_count=1, in_base=CC,
                                          out_right=True, pull_thresh=6))
    await b.setup(1, sym, 0, EngineConfig(clkdiv=3, set_base=SYM, set_count=5,
                                          out_right=True, pull_thresh=16))
    await b.start(3, loopback=True)
    await b.run(2000)                          # idle line before the first packet

    msgs = [make_message(rng) for _ in range(N_MESSAGES)]
    for header, data in msgs:
        await b.send(1, host_words(header, data))
    # Wait until engine 1 has taken everything and stalls on the next pull,
    # then let engine 0 finish the last packet and the decoder see 1 ms idle.
    for _ in range(5000):
        s = await b.status(1)
        if (s >> 5) & 7 == 0 and s >> 11 & 1 and (s & 31) == 0 and await b.flags() == 0:
            break
        await b.run(1000)
    else:
        raise TimeoutError("engine 1 never finished")
    await b.run(60_000)
    return [f"H:{h:04x}" for h, _ in msgs]
