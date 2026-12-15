"""Pulse-counter driver hand-in: engine 0 drives CP (pin 8) and /MR (pin 9)."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_CLR, A_PIN_SET, R_FIFO, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0
CP, MR = 1 << 8, 1 << 9


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "counter.pasm"))
    # Idle levels before the engine runs: /MR high (released), CP low.
    # CP is cleared first so no rising edge can occur, then /MR is released.
    await bench.write(A_PIN_CLR, CP)
    await bench.write(A_PIN_SET, MR)
    cfg = EngineConfig(clkdiv=0, side_base=8)
    await bench.setup(ENG, prog, 0, cfg)
    await bench.start(1 << ENG)


async def _status(bench):
    return await bench.read(engine_base(ENG) + R_STATUS, pop=False)


async def send(bench, msg):
    n = int(msg)
    if not 1 <= n <= 65535:
        raise ValueError(f"N out of range: {n}")
    # Reads are free: wait for room in the 4-word TX FIFO, then push N (1 write).
    while (await _status(bench) >> 5) & 7 >= 4:
        await bench.run(16)
    await bench.write(engine_base(ENG) + R_FIFO, n)


async def finish(bench):
    # The last message is on the wire when the FIFO is empty and the engine is
    # back at the pull (PC 0), stalled there.
    while True:
        s = await _status(bench)
        if (s >> 5) & 7 == 0 and s & 0x1F == 0 and not (s >> 15) & 1 and (s >> 11) & 1:
            return
        await bench.run(16)
