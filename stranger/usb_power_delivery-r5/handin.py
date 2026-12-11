"""USB Power Delivery BMC transmitter (SOP, 300 kbit/s) on Chronium.

Engine 0 (encoder.pasm): preamble, SOP, 4b5b of header and data objects,
CRC-32 (on the chip's CRC unit), EOP. Engine 1 (bmc.pasm): BMC on CC
(pin 8 = uo_out[0]) at 166 clocks per bit, trailing edge, idle-low drive and
the inter-frame gap. The two engines hand over one bit at a time through
event flags 0-3.

The host only pushes the message's fields: the header word, then each data
object as two 16-bit words (low half first). 1 + 2 * len(data) words per
message; the budget is 2 + 4 * len(data) + 4.
"""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
A_FLAGS, A_PC0 = 0x61, 0x76
CC_PIN = 8


async def setup(bench):
    enc = assemble_file(os.path.join(HERE, "encoder.pasm"))
    bmc = assemble_file(os.path.join(HERE, "bmc.pasm"))
    setup.start_pc = enc.labels["start"]
    cfg0 = EngineConfig(clkdiv=0, out_right=True, in_right=True, pull_thresh=16,
                        crc_out=True, crc32=True, crc_fcs=True,
                        crc_poly=0x04C1, crc_poly_x=0x1DB7,
                        crc_init=0xFFFF, crc_init_x=0xFFFF)
    cfg1 = EngineConfig(clkdiv=0, out_base=CC_PIN, out_count=1,
                        set_base=CC_PIN, set_count=1)
    await bench.setup(0, enc, 0, cfg0)
    await bench.setup(1, bmc, 0, cfg1)
    await bench.write(0x67, 1 << CC_PIN)      # PIN_CLR: CC idles low
    await bench.write(A_FLAGS, 0)
    await bench.start(0b11)


async def send(bench, msg):
    words = [msg["header"] & 0xFFFF]
    for d in msg["data"]:
        words += [d & 0xFFFF, (d >> 16) & 0xFFFF]
    await bench.send(0, words)                # waits (reads only) for FIFO room


async def finish(bench):
    # done when engine 0 is back at its header pull with nothing queued:
    # the last frame, its idle-low drive and the inter-frame gap are over
    while True:
        st = await bench.status(0)
        pc = await bench.read(A_PC0, pop=False)
        if pc == setup.start_pc and ((st >> 5) & 7) == 0:
            return
        await bench.run(500)
