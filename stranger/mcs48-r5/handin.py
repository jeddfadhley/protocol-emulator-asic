"""MCS-48 external program fetch on Chronium (round 5 hand-in).

Engine 0 runs mcs48_fetch.pasm, which makes every pin edge. The host only
pushes each message's two fields: addr (one word) and data (one word).
"""
import os

from pemu import assemble_file, EngineConfig
from pemu.model import A_PIN_OUT, A_PIN_OE, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "mcs48_fetch.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=0, out_count=14, side_base=8,
                       out_right=True, in_right=False)
    # First write of all: the reset level of pins 8-14 follows the ui_in[7]
    # strap (low here), so /PSEN reads low until this write lands.
    await bench.write(A_PIN_OUT, 1 << 9)      # ALE low, /PSEN high, A8-A11 = 0
    await bench.write(A_PIN_OE, 0)            # BUS released
    await bench.setup(ENG, prog, 0, cfg)
    await bench.start(1 << ENG)


async def send(bench, msg):
    # bench.send polls STATUS (reads are free) for TX FIFO room; 2 writes.
    await bench.send(ENG, [int(msg["addr"]) & 0xFFF, int(msg["data"]) & 0xFF])


async def finish(bench):
    # Done when the TX FIFO is empty and the engine stalls on its first pull
    # (PC 0) again, i.e. the last cycle's tail has run.
    for _ in range(100_000):
        st = await bench.read(engine_base(ENG) + R_STATUS, pop=False)
        if ((st >> 5) & 7) == 0 and (st & 0x1F) == 0 and not (st >> 15) & 1 and (st >> 11) & 1:
            return
        await bench.run(16)
    raise TimeoutError("fetch engine did not go idle")
