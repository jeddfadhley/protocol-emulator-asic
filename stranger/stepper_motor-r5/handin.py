"""STEP/DIR stepper-motor transmitter (TASK.md): host side.

The firmware (stepdir.pasm, engine 0) makes every STEP pulse and sets DIR.
The host pushes one word per message: the move n as a 16-bit
two's-complement number (the message as given, no protocol work).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PC0, A_PIN_CLR, A_PIN_OE, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
STEP_PIN, DIR_PIN = 8, 9
FIFO = engine_base(ENGINE) + 0xF
STATUS = engine_base(ENGINE) + R_STATUS


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "stepdir.pasm"))
    cfg = EngineConfig(clkdiv=9, side_base=STEP_PIN, set_base=DIR_PIN, set_count=1,
                       out_base=DIR_PIN, out_count=1)
    await bench.write(A_PIN_CLR, (1 << STEP_PIN) | (1 << DIR_PIN))   # STEP and DIR low
    await bench.write(A_PIN_OE, (1 << STEP_PIN) | (1 << DIR_PIN))
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1 << ENGINE, restart=1 << ENGINE))


async def _tx_level(bench):
    return ((await bench.read(STATUS, pop=False)) >> 5) & 7


async def send(bench, msg):
    n = int(msg)
    while await _tx_level(bench) >= 4:           # reads are free; wait for room
        await bench.run(200)
    await bench.write(FIFO, n & 0xFFFF)          # one host word per message


async def finish(bench):
    # Done when the FIFO is empty and the engine is stalled at its pull (PC 0)
    # with STEP low, i.e. the last pulse and its low time are complete.
    while True:
        st = await bench.read(STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and pc == 0 and st & (1 << 11):
            return
        await bench.run(200)
