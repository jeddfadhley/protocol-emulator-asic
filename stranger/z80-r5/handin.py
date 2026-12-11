"""Z80 bus generator hand-in (Chronium, engine 0). See NOTES.md."""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PIN_OE, A_PIN_OUT, R_FIFO, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
KINDS = {"M1": 1, "MR": 2, "MW": 3, "IR": 4, "IW": 5}
ENGINE = 0
STROBES_CLK = 0x3F          # pins 0-5: /M1 /MREQ /IORQ /RD /WR CLK
DATA = 0xFF << 7            # pins 7-14: D0-D7


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "z80bus.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=7, out_count=8, set_base=0, set_count=5,
                       side_base=5, out_right=True)
    await bench.apply(load_writes(ENGINE, prog, 0) + config_writes(ENGINE, prog, 0, cfg))
    # strobes and CLK high, data 0; set the levels before enabling the drivers
    await bench.write(A_PIN_OUT, STROBES_CLK)
    await bench.run(2)
    await bench.write(A_PIN_OE, STROBES_CLK | (1 << 7))
    await bench.run(2)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(20)


async def _tx_level(bench):
    return ((await bench.read(engine_base(ENGINE) + R_STATUS, pop=False)) >> 5) & 7


async def send(bench, msg):
    # one host word per machine cycle: the kind (1-5) and the data byte
    for kind, byte in msg:
        while await _tx_level(bench) >= 4:
            pass
        await bench.write(engine_base(ENGINE) + R_FIFO, KINDS[kind] | (int(byte) & 0xFF) << 3)


async def finish(bench):
    while await _tx_level(bench) > 0:
        pass
    await bench.run(100)     # the last cycle (at most 56 clocks) completes
