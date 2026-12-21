"""SQUISH sender: host side. The host passes on the byte count and the bytes;
all signalling is done by squish_tx.pasm on engine 0."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_OUT, PIN_OE = 0x63, 0x64


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "squish_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=0, out_count=1, in_base=0,
                       autopull=True, pull_thresh=16)
    await bench.write(PIN_OUT, 0)
    await bench.write(PIN_OE, 1)
    await bench.setup(0, prog, 0, cfg)
    await bench.start(1 << 0, loopback=True)   # `mov pins, ~pins` toggles DATA
    await bench.run(10)


async def send(bench, msg):
    data = [int(b) for b in msg]
    pad = data + [0] * (len(data) % 2)
    words = [pad[i] << 8 | pad[i + 1] for i in range(0, len(pad), 2)]
    await bench.send(0, [len(data)] + words)


async def finish(bench):
    """Wait until the FIFO is empty and the engine is stalled at word 0."""
    while True:
        s = await bench.status(0)
        pc = (s & 31) | (s >> 15) << 5
        if (s >> 5) & 7 == 0 and (s >> 11) & 1 and pc == 0:
            return
        await bench.run(50)
