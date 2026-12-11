"""Caliper (24-bit Chinese scale) transmitter hand-in for Chronium.

The firmware (caliper.pasm, engine 0) makes every CLK/DATA edge and the
20 ms packet spacing. The host pushes the message's three fields as three
words (counts, negative, inch) and polls (reads are free) for FIFO room.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PC0, A_PIN_CLR, R_FIFO, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0
BASE = engine_base(ENG)
CLK_PIN, DATA_PIN = 8, 9

_prog = None
_gap_pc = None


async def _status(bench):
    return await bench.read(BASE + R_STATUS, pop=False)


async def setup(bench):
    global _prog, _gap_pc
    _prog = assemble_file(os.path.join(HERE, "caliper.pasm"))
    # index of the instruction after the bit loop: from there on the packet is out
    _gap_pc = _prog.labels["bitloop"] + 4
    cfg = EngineConfig(clkdiv=24, out_base=DATA_PIN, out_count=1, set_base=DATA_PIN, set_count=1,
                       side_base=CLK_PIN, out_right=True, pull_thresh=16)
    await bench.write(A_PIN_CLR, (1 << CLK_PIN) | (1 << DATA_PIN))   # both lines low
    await bench.apply(load_writes(ENG, _prog, 0))
    await bench.apply(config_writes(ENG, _prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(100)


async def send(bench, msg):
    # wait until the TX FIFO has room for the three words of this message
    while ((await _status(bench)) >> 5) & 7 > 1:
        await bench.run(200)
    await bench.write(BASE + R_FIFO, int(msg["counts"]) & 0xFFFF)
    await bench.write(BASE + R_FIFO, int(msg["negative"]) & 1)
    await bench.write(BASE + R_FIFO, int(msg["inch"]) & 1)


async def finish(bench):
    # the last message has been pulled once the FIFO is empty; then wait
    # until the program has left the bit loop (its last pulse is done)
    while ((await _status(bench)) >> 5) & 7:
        await bench.run(200)
    while await bench.read(A_PC0, pop=False) < _gap_pc:
        await bench.run(200)
    await bench.run(1000)
