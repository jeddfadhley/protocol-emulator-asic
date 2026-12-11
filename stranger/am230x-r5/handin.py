"""AM2302 (DHT22) sensor on Chronium: host side of the hand-in.

The firmware (am230x.pasm, engine 0) does all the protocol work. The host
only loads it and, per message, pushes two words into engine 0's TX FIFO:
rh, and t as a 16-bit two's complement word (the field as given).
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.host import config_writes, ctrl, load_writes
from pemu.model import A_CTRL, R_FIFO, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
LAST_REPLY_END = 6_400_000   # start 11 at 6.0 M clocks, released at 6.05 M, reply < 5.3 ms


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "am230x.pasm"))
    cfg = EngineConfig(clkdiv=49, set_base=0, set_count=1, in_base=0)
    for a, v in load_writes(ENGINE, prog, 0) + config_writes(ENGINE, prog, 0, cfg):
        await bench.write(a, v)
    # PIN_OUT and PIN_OE reset to 0: SDA released; the firmware only moves PINDIRS.
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _tx_level(bench):
    return ((await bench.read(engine_base(ENGINE) + R_STATUS, pop=False)) >> 5) & 7


async def send(bench, msg):
    # wait until the TX FIFO has room for both words (reads are free)
    while await _tx_level(bench) > 2:
        await bench.run(1000)
    await bench.write(engine_base(ENGINE) + R_FIFO, int(msg["rh"]) & 0xFFFF)
    await bench.write(engine_base(ENGINE) + R_FIFO, int(msg["t"]) & 0xFFFF)


async def finish(bench):
    if bench.cycles < LAST_REPLY_END:
        await bench.run(LAST_REPLY_END - bench.cycles)
    # then until the firmware is idle again: FIFO empty and the engine stalled
    # on its pull (normally already true); capped well below MAX_CLOCKS
    while bench.cycles < LAST_REPLY_END + 500_000:
        st = await bench.read(engine_base(ENGINE) + R_STATUS, pop=False)
        if ((st >> 5) & 7) == 0 and (st & 0x1F) == 0 and st & (1 << 11):
            return
        await bench.run(1000)
