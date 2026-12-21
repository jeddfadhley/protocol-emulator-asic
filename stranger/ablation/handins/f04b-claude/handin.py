"""TURNSTILE (f04b) sender: host side. Gives the firmware len, addr and the
data bytes, one value per word; everything on the wires is firmware."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_OUT, PIN_OE, PC0 = 0x63, 0x64, 0x76


async def setup(bench):
    await bench.write(PIN_OUT, 0b0011)      # A = B = 1; pins 2, 3 = ~A, ~B
    await bench.write(PIN_OE, 0b1111)
    await bench.setup(0, assemble_file(os.path.join(HERE, "tx.pasm")), 0,
                      EngineConfig(out_base=0, out_count=4, in_base=0, in_right=True,
                                   out_right=True, pull_thresh=8))
    await bench.setup(1, assemble_file(os.path.join(HERE, "tick.pasm")), 0, EngineConfig())
    await bench.start(0b11)
    await bench.run(10)


async def send(bench, msg):
    data = list(msg["data"])
    await bench.send(0, [len(data), msg["addr"]] + data)


async def finish(bench):
    """Until the TX FIFO is empty and the engine is stalled at word 0."""
    while True:
        s = await bench.status(0)
        if (s >> 5) & 7 == 0 and (s >> 11) & 1 and await bench.read(PC0, pop=False) == 0:
            return
        await bench.run(200)
