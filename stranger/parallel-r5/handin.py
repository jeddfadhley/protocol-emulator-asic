"""IEEE 1284 compatibility-mode transmitter (host -> printer) on Chronium engine 0.

The firmware (parallel_tx.pasm) does the whole handshake and timing: wait for
Busy low, drive D0-D7, setup, nStrobe pulse, hold. The host only pushes the
message bytes, one byte per TX FIFO word (n words for n bytes), polling the
FIFO level with free reads so no push is ever dropped.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_PC0, A_PIN_OE, A_PIN_SET, R_STATUS, engine_base
from pemu.host import ctrl

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
STROBE = 1 << 8

_prog = None


def _program():
    global _prog
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "parallel_tx.pasm"))
    return _prog


async def setup(bench):
    prog = _program()
    # nStrobe high first (the reset strap may leave it low; going high is not a strobe).
    await bench.write(A_PIN_SET, STROBE)
    # Data lines: value 0 written before the drivers are enabled, then all eight driven.
    await bench.write(A_PIN_OE, 0x00FF)
    cfg = EngineConfig(clkdiv=0, out_base=0, out_count=8, set_base=8, set_count=1,
                       in_base=8, out_right=True)
    await bench.apply(load_writes(ENGINE, prog) + config_writes(ENGINE, prog, 0, cfg))
    await bench.write(0x60, ctrl(enable=1, restart=1))


async def send(bench, msg):
    # One FIFO word per byte; bench.send polls STATUS (a read) for space.
    await bench.send(ENGINE, [b & 0xFF for b in msg])


async def finish(bench):
    # Done when the FIFO is empty and the engine is stalled on `pull` (PC 0):
    # by then the last strobe and its hold time have been completed.
    for _ in range(1_000_000):
        st = await bench.read(engine_base(ENGINE) + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and (st >> 11) & 1 and pc == 0:
            return
        await bench.run(20)
    raise TimeoutError("transmitter did not drain")
