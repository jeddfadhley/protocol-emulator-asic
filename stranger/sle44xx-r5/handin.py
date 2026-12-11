"""SLE 4442 reader on Chronium: host side of the hand-in.

The firmware (sle44xx.pasm, engine 0) does all of the signalling: reset and
ATR once, then per command the start condition, 24 bits LSB first, the stop
condition and the outgoing-data or processing clocks. The host only pushes the
message's fields: word 0 = cmd | addr << 8, word 1 = data (2 writes/message).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import ctrl
from pemu.model import A_CTRL, A_PC0, A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
_prog = None
_idle_pc = None


def _program():
    global _prog, _idle_pc
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "sle44xx.pasm"))
        _idle_pc = _prog.wrap_bottom   # "idle" is the .wrap_target
    return _prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(
        clkdiv=49,                 # 1 tick = 50 clocks = 1 us at 50 MHz
        out_base=0, out_count=1,   # I/O direction (open drain)
        set_base=8, set_count=1,   # RST
        side_base=9,               # CLK
        in_base=0, jmp_pin=0,      # I/O input
        out_right=True, autopull=True, pull_thresh=16,
    )
    await bench.apply(load_writes(ENGINE, prog) + config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_PIN_OUT, 0)    # RST, CLK low; I/O data 0 (open drain)
    await bench.write(A_PIN_OE, 0)     # I/O released (pulled up)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def send(bench, msg):
    w0 = (msg["cmd"] & 0xFF) | (msg["addr"] & 0xFF) << 8
    w1 = msg["data"] & 0xFF
    # wait (with free reads) until the TX FIFO has room for both words, so no
    # push is ever dropped; a long main-memory read takes ~2.2 M clocks
    while ((await bench.status(ENGINE)) >> 5) & 7 > 2:
        await bench.run(500)
    await bench.push(ENGINE, w0)
    await bench.push(ENGINE, w1)


async def finish(bench):
    """Return once the engine is back at its idle pull with nothing queued:
    the last command (including its processing/outgoing clocks) is done."""
    while True:
        st = await bench.status(ENGINE)
        pc = await bench.read(A_PC0, pop=False)
        tx_level = (st >> 5) & 7
        stalled = (st >> 11) & 1
        if tx_level == 0 and stalled and pc == _idle_pc:
            return
        await bench.run(500)
