"""SDQ host transmitter (TASK.md) on Chronium engine 0.

The firmware (sdq_tx.pasm) makes every edge: the Break, its recovery and
each bit slot. The host only pushes, per message, the byte count and then
the bytes as given, one per FIFO word (n + 1 words, limit n + 4).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PC0, A_PIN_OE, A_PIN_OUT, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
_prog = None


def _program():
    global _prog
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "sdq_tx.pasm"))
    return _prog


def _label_msg():
    # index of the header pull: the wrap target
    return _program().wrap_bottom


async def setup(bench):
    prog = _program()
    # open drain on uio 0: value 0, released (OE 0) -> pulled up, idle high
    await bench.write(A_PIN_OUT, 0)
    await bench.write(A_PIN_OE, 0)
    cfg = EngineConfig(clkdiv=0, out_base=0, out_count=1, set_base=0, set_count=1,
                       out_right=True, autopull=False, pull_thresh=8)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(10)


async def send(bench, msg):
    words = [len(msg)] + [int(b) & 0xFF for b in msg]
    await bench.send(ENGINE, words)      # polls STATUS (reads) for FIFO room


async def finish(bench):
    # done when the TX FIFO is empty and the engine is stalled on the header pull
    base = engine_base(ENGINE)
    msg_pc = _label_msg()
    for _ in range(2_000_000):
        st = await bench.read(base + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and (st >> 11) & 1 and pc == msg_pc:
            return
        await bench.run(50)
    raise TimeoutError("SDQ transmitter did not finish")
