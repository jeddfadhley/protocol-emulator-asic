"""AUD branch-trace transmitter (Renesas AUD, branch trace mode) on Chronium.

Engine 0 (audck.pasm) drives AUDCK (pin 8) at 12.5 MHz forever.
Engine 1 (audtx.pasm) drives AUDSYNC (pin 9) and AUDATA0-3 (pins 10-13): it
keeps the previous address, chooses the output size (4/8/16/32 bits) and
outputs the command and the nibbles. The host only passes each address as two
16-bit words, A[31:16] then A[15:0].
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PC1, A_PIN_OUT, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
CK, SYNC, D0 = 8, 9, 10
_state = {}


async def setup(bench):
    ck = assemble_file(os.path.join(HERE, "audck.pasm"))
    tx = assemble_file(os.path.join(HERE, "audtx.pasm"))
    _state["idle_pcs"] = {tx.labels[k] + i for k in ("first", "loop") for i in (0, 1)}
    # idle levels before the engines start: AUDCK low, AUDSYNC high, AUDATA 0011
    await bench.write(A_PIN_OUT, (1 << SYNC) | (0b0011 << D0))
    await bench.apply(load_writes(0, ck) + config_writes(
        0, ck, 0, EngineConfig(clkdiv=0, side_base=CK)))
    await bench.apply(load_writes(1, tx) + config_writes(
        1, tx, 0, EngineConfig(clkdiv=1, side_base=SYNC, set_base=D0, set_count=4,
                               out_base=D0, out_count=4, out_right=True)))
    # one write enables and restarts both engines on the same clock (phase lock)
    await bench.write(A_CTRL, ctrl(enable=3, restart=3))


async def send(bench, msg):
    a = int(msg) & 0xFFFFFFFF
    await bench.send(1, [a >> 16, a & 0xFFFF])   # 2 host writes; polls are reads


async def finish(bench):
    base = engine_base(1)
    while True:
        st = await bench.read(base + R_STATUS, pop=False)
        pc = await bench.read(A_PC1, pop=False)
        if ((st >> 5) & 7) == 0 and pc in _state["idle_pcs"]:
            return
        await bench.run(8)
