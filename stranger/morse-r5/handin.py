"""Morse keyer hand-in (Round 5). Firmware: morse.pasm on engine 0.

The host only passes character codes: one TX FIFO word per character
(ord(c), so e-acute is 0xE9), then one word 0 that marks the end of the
message (the firmware turns it into the word space before the next message).
The character-to-signal table and all timing are in the firmware.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
FIFO = 0x40 + 0xF          # engine 0 TX FIFO port
STATUS = 0x40 + 0xD        # engine 0 STATUS
PC0 = 0x76
A_CTRL = 0x60
A_PIN_CLR = 0x67
KEY_PIN = 8                # uo_out[0]

_prog = None


def _program():
    global _prog
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "morse.pasm"))
    return _prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(clkdiv=19, set_base=KEY_PIN, set_count=1, out_right=True)
    await bench.write(A_PIN_CLR, 1 << KEY_PIN)          # key line low
    for a, v in load_writes(ENGINE, prog, 0) + config_writes(ENGINE, prog, 0, cfg):
        await bench.write(a, v)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _push(bench, word):
    # wait for room in the TX FIFO (reads are free), then push one word
    while (await bench.read(STATUS, pop=False)) >> 5 & 7 >= 4:
        await bench.run(200)
    await bench.write(FIFO, word)


async def send(bench, msg):
    for ch in msg:
        await _push(bench, ord(ch))
    await _push(bench, 0)                              # end of message


async def finish(bench):
    # done when the FIFO is empty and the engine is stalled on its `pull`
    nxt = _program().labels["next"]
    while True:
        st = await bench.read(STATUS, pop=False)
        pc = await bench.read(PC0, pop=False)
        if (st >> 5 & 7) == 0 and (st >> 11 & 1) and pc == nxt:
            return
        await bench.run(500)
