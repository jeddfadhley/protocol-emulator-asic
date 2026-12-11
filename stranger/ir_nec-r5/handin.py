"""NEC IR transmitter hand-in: engine 0 runs nec_tx.pasm, LED on pin 8 (uo_out[0]).

The host only passes the message fields: address, command, repeats, one TX
FIFO word each. The firmware inverts the bytes, sends the bits LSB first,
makes the 38 kHz carrier, the repeat codes and the 108 ms frame cycle.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_FLAG_CLR, A_PIN_CLR, R_FIFO, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0
LED = 8
FIFO = engine_base(ENG) + R_FIFO
STATUS = engine_base(ENG) + R_STATUS

_state = {"sent": 0, "done": 0}


async def setup(bench):
    _state.update(sent=0, done=0)
    prog = assemble_file(os.path.join(HERE, "nec_tx.pasm"))
    cfg = EngineConfig(clkdiv=187, set_base=LED, set_count=1, out_base=LED,
                       out_right=True, pull_thresh=16)
    await bench.write(A_PIN_CLR, 1 << LED)          # LED off
    await bench.write(A_FLAG_CLR, 0xFF)
    for a, v in load_writes(ENG, prog) + config_writes(ENG, prog, 0, cfg):
        await bench.write(a, v)
    await bench.write(A_CTRL, ctrl(enable=1 << ENG, restart=1 << ENG))


async def _poll(bench):
    """Read STATUS; pop any RX words (0 = one message fully sent). Reads only."""
    st = await bench.read(STATUS, pop=False)
    for _ in range((st >> 8) & 7):
        if (await bench.read(FIFO)) == 0:
            _state["done"] += 1
    return (st >> 5) & 7                              # TX FIFO level


async def send(bench, msg):
    for w in (int(msg["address"]) & 0xFF, int(msg["command"]) & 0xFF, int(msg["repeats"]) & 3):
        while (await _poll(bench)) >= 4:
            pass
        await bench.write(FIFO, w)
    _state["sent"] += 1


async def finish(bench):
    while _state["done"] < _state["sent"]:
        await _poll(bench)
