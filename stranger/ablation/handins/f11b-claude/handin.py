"""SKEW-PAIR sender. The host gives N = len(data), then the plain values."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
PIN_OUT, PIN_OE, FLAG_CLR, MAC_CTRL = 0x63, 0x64, 0x6D, 0x7A


async def setup(bench):
    await bench.write(PIN_OUT, 0b11)            # both wires idle high ...
    await bench.write(PIN_OE, 0b11)             # ... before they are driven
    await bench.write(FLAG_CLR, 0xFF)
    await bench.write(MAC_CTRL, 0 | 4)          # engine 0 owns the multiply unit
    for engine, name in ((0, "framer"), (1, "wave"), (2, "grouper")):
        prog = assemble_file(os.path.join(HERE, name + ".pasm"))
        cfg = EngineConfig(out_base=0, out_count=2, set_base=0, set_count=2)
        await bench.setup(engine, prog, 0, cfg)
    await bench.start(0b111)


async def send(bench, msg):
    data = msg["data"]
    await bench.send(0, [len(data)] + list(data))


async def finish(bench):
    """Until engine 0 waits for a new message, then for the last cells."""
    while True:
        s = await bench.status(0)
        pc = (s & 31) | (s >> 15) << 5
        if (s >> 5) & 7 == 0 and (s >> 11) & 1 and pc == 0:
            break
        await bench.run(200)
    await bench.run(6000)
