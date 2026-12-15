"""NEC IR transmitter hand-in (engine 0, pin 8 = uo_out[0], active low).

The host only passes the message fields: word 1 = address (16 bits), word 2 =
command | repeats << 8. The firmware (nec_tx.pasm) builds the check byte,
all timing, the repeat codes and the 108 ms frame cycle.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes, ctrl
from pemu.model import A_CTRL, A_PIN_SET, A_PC0, R_FIFO, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = 8
CLKDIV = 1124            # one tick = 1125 clocks = 22.5 us at 50 MHz; T = 25 ticks

_prog = None


def _program():
    global _prog
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "nec_tx.pasm"))
    return _prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(clkdiv=CLKDIV, side_base=PIN, set_base=PIN, set_count=0,
                       out_base=PIN, out_count=1, out_right=True,
                       pull_thresh=16, push_thresh=16)
    await bench.apply(load_writes(0, prog) + config_writes(0, prog, 0, cfg))
    await bench.write(A_PIN_SET, 1 << PIN)          # idle high before the engine runs
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def send(bench, msg):
    a = int(msg["address"]) & 0xFFFF
    c = int(msg["command"]) & 0xFF
    r = int(msg["repeats"]) & 3
    for w in (a, c | r << 8):                       # 2 host words
        # wait for TX FIFO room (reads are free); a message can wait several
        # 108 ms cycles, longer than bench.send's poll limit
        while ((await bench.read(engine_base(0) + R_STATUS, pop=False)) >> 5) & 7 >= 4:
            await bench.run(5000)
        await bench.write(engine_base(0) + R_FIFO, w)


async def finish(bench):
    idle = _program().labels["idle"]      # the blocking pull that waits for a message
    while True:
        st = await bench.read(engine_base(0) + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and pc == idle:
            return
        await bench.run(2000)
