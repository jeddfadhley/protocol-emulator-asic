"""PWM fan-control transmitter hand-in (Chronium, engine 0, pin 8 = uo_out[0]).

The firmware (pwm.pasm) makes every edge. The host only queues one word per
message: (duty << 8) | cycles, the message's two fields packed in two bytes.
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PC0, A_PIN_CLR, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
PIN = 8

_prog = None


async def _status(bench):
    return await bench.read(engine_base(ENGINE) + R_STATUS, pop=False)


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "pwm.pasm"))
    cfg = EngineConfig(clkdiv=0, set_base=PIN, set_count=1, out_base=PIN, out_count=1)
    await bench.write(A_PIN_CLR, 1 << PIN)          # line low before anything
    await bench.setup(ENGINE, _prog, 0, cfg)
    await bench.start(1 << ENGINE)
    await bench.run(50)                             # init runs; line stays low


async def send(bench, msg):
    d, n = int(msg["duty"]), int(msg["cycles"])
    assert 1 <= d <= 99 and 1 <= n <= 100
    # wait (reads only) for room in the 4-word TX FIFO
    while (await _status(bench)) >> 5 & 7 >= 4:
        await bench.run(16)
    await bench.push(ENGINE, (d << 8) | n)          # one host word


async def finish(bench):
    # The last message is on the wire once the engine has taken every word and
    # stalls at the pull after the final rising edge (line held high).
    pull_pc = _prog.labels["newmsg"]
    while True:
        st = await _status(bench)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5 & 7) == 0 and (st >> 11 & 1) and pc == pull_pc:
            return
        await bench.run(64)
