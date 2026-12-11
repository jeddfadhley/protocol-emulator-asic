"""Philips RC-6 mode 0 transmitter on Chronium engine 0 (envelope on pin 8).

The firmware (rc6_tx.pasm) does all of the protocol: leader, start and mode
bits, the double-length trailer, bi-phase coding, every timing, and the gap
that keeps frames at least 240 t apart. The host only passes the fields:
two TX FIFO words per message, the toggle bit and (address << 8 | command).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PC0, A_PIN_CLR, R_STATUS

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
PIN = 8                     # uo_out[0]
CLKDIV = 1388               # 1389 clocks per tick, 16 ticks = 1 t (22224 clocks)
FIFO = 0x40 + 0xF           # engine 0 TX FIFO port
STATUS = 0x40 + R_STATUS

_prog = None


def _program():
    global _prog
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "rc6_tx.pasm"))
    return _prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(clkdiv=CLKDIV, out_base=PIN, out_count=1, set_base=PIN,
                       set_count=1, out_right=False, autopull=False, pull_thresh=16)
    await bench.write(A_PIN_CLR, 1 << PIN)          # idle low (space)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _tx_level(bench):
    return (await bench.read(STATUS, pop=False) >> 5) & 7


async def send(bench, msg):
    words = [int(msg["toggle"]) & 1,
             (int(msg["address"]) & 0xFF) << 8 | (int(msg["command"]) & 0xFF)]
    # wait (reads only) until both words fit in the 4-word TX FIFO
    while await _tx_level(bench) > 2:
        await bench.run(20000)
    for w in words:
        await bench.write(FIFO, w)


# PCs of the post-frame gap: from 'set y, 30' to the end of the program.
GAP_FIRST, GAP_LAST = 22, 25


async def finish(bench):
    # every word taken by the firmware, and the engine past the last frame's end
    while True:
        if await _tx_level(bench) == 0:
            pc = await bench.read(A_PC0, pop=False)
            if GAP_FIRST <= pc <= GAP_LAST:
                return
        await bench.run(5000)
