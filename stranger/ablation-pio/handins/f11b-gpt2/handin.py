"""SKEW-PAIR transmitter. The FIFO holds one left-aligned value per word."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OUT, A_PIN_OE


def program(name):
    return assemble_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), name))


async def setup(bench):
    await bench.setup(0, program("frame.pasm"), 0, EngineConfig(
        clkdiv=3, set_count=2, out_base=7, side_base=2, pull_thresh=8))
    await bench.setup(1, program("pair.pasm"), 0, EngineConfig(
        clkdiv=3, set_count=2, out_count=2, in_base=7, jmp_pin=2))
    await bench.setup(2, program("check.pasm"), 0, EngineConfig(
        out_base=8, out_count=8, in_base=8, jmp_pin=2))

    # Idle A and B. Enable the two loopback signals on uio as well.
    await bench.write(A_PIN_OUT, 3)
    await bench.write(A_PIN_OE, 0x87)
    await bench.start(0b111, loopback=True)


async def send(bench, msg):
    data = msg["data"]
    await bench.send(0, [len(data) << 12] + [byte << 8 for byte in data])


async def finish(bench):
    # Engine 0 wraps to the blocking length pull at PC 0 after the gap.
    while True:
        status = await bench.status(0)
        if status & 0x08FF == 0x0800:  # stalled, empty TX, PC 0 (32 words)
            return
        await bench.run(512)
