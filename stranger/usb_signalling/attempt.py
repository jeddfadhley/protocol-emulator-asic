"""USB low-speed signalling from PEMU firmware (usb_ls_tx.pasm).

The firmware sends whole USB low-speed DATA0/DATA1 packets: SYNC, PID, the
data bytes, CRC16 (computed on chip by the CRC unit), with NRZI coding, bit
stuffing and an SE0-SE0-J end of packet. The host only puts the PID, the
data length and the data bytes in the packet RAM and starts DMA.

The usb_signalling decoder's "bit" annotations carry the unstuffed bits of
each packet (SYNC included, EOP and stuff bits not), one text '0' or '1'
per bit; that is what scenario() returns."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

DP, DM = 8, 9                  # uo_out[0] = D+, uo_out[1] = D-
BIT = 33                       # clocks per bit at 50 MHz (1.515 Mbit/s, +1.0%)
DECODER = "usb_signalling"
CHANNELS = {"dp": DP, "dm": DM}
OPTIONS = {"signalling": "low-speed"}
SAMPLERATE = 50e6
ANNOTATION = "bit"

PID_DATA0, PID_DATA1 = 0xC3, 0x4B


def crc16_usb(data):
    """USB CRC16 as sent: the complemented remainder, bit 0 first."""
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


def lsb_bits(value, n):
    return [str((value >> i) & 1) for i in range(n)]


async def scenario(b, rng):
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "usb_ls_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=DP, out_count=2, set_base=DP, set_count=2,
                       out_right=True, autopull=True, pull_thresh=16,
                       crc_out=True, crc_poly=0x8005, crc_init=0xFFFF)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << DM)       # idle J (low speed: D- high)

    words, want, nbits = [], [], 0
    for i in range(8):
        n = rng.randrange(9)                # low speed: 0-8 data bytes
        pid = PID_DATA0 if i % 2 == 0 else PID_DATA1
        data = [rng.randrange(256) for _ in range(n)]
        words += [pid, 8 * n]
        words += [data[k] | (data[k + 1] << 8 if k + 1 < n else 0) for k in range(0, n, 2)]
        bits = ["0"] * 7 + ["1"] + lsb_bits(pid, 8)
        for v in data:
            bits += lsb_bits(v, 8)
        bits += lsb_bits(crc16_usb(data), 16)
        want += bits
        nbits += len(bits) * 7 // 6 + 2 + 3 + 2 + 2   # stuffing, EOP, gaps
    await b.ram_write(0, words)
    await b.start(1)
    await b.dma(0, 0, len(words))
    await b.run(nbits * BIT + 2000)
    return want
