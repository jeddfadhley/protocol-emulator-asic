"""TLC5620 serial write on Chronium, engine 0 (see NOTES.md)."""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
CLK, DATA, LOAD, LDAC = 8, 9, 10, 11
A_PIN_OUT = 0x63


def _program():
    return assemble_file(os.path.join(HERE, "tlc5620.pasm"))


async def setup(bench):
    # idle levels first: CLK low, DATA low, LOAD high, LDAC low (pins 8-14 always driven)
    await bench.write(A_PIN_OUT, 1 << LOAD)
    prog = _program()
    cfg = EngineConfig(clkdiv=3, out_base=DATA, out_count=1, set_base=LOAD, set_count=2,
                       side_base=CLK, pull_thresh=16)
    await bench.setup(ENGINE, prog, 0, cfg)
    await bench.start(1 << ENGINE)


async def _status(bench):
    return await bench.status(ENGINE)


async def send(bench, msg):
    # reads are free: wait until the TX FIFO has room for the three field words
    while ((await _status(bench)) >> 5) & 7 > 1:
        await bench.run(16)
    await bench.push(ENGINE, int(msg["dac"]) & 3)
    await bench.push(ENGINE, int(msg["rng"]) & 1)
    await bench.push(ENGINE, int(msg["value"]) & 0xFF)


async def finish(bench):
    # done when the TX FIFO is empty and the engine is stalled on its first pull (PC 0)
    while True:
        st = await _status(bench)
        if (st >> 5) & 7 == 0 and st & 0x1F == 0 and not (st >> 15) & 1 and (st >> 11) & 1:
            return
        await bench.run(16)
