"""RC-5 (extended) transmitter hand-in for Chronium.

The firmware (rc5_tx.pasm) does all the protocol work: the idle gap, S1,
S2 (= NOT command bit 6), the frame order and the Manchester timing. The host
only pushes the message's three fields as given: command, toggle, address
(3 words per message; the limit is ceil(13/8) + 4 = 6).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes, ctrl
from pemu.model import A_CTRL, A_PIN_SET

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
PIN = 8                 # uo_out[0]
CLKDIV = 1388           # tick = 1389 clocks = 27.78 us at 50 MHz
A_PC0 = 0x76
POLL = 2000             # clocks between host polls (reads are free)

_prog = None
_idle_pcs = set()


def _load():
    global _prog, _idle_pcs
    _prog = assemble_file(os.path.join(HERE, "rc5_tx.pasm"))
    # the gap loop: wrap target (word 1) up to the 'pull block' (word 5)
    _idle_pcs = {1, 2, 3, 4}
    return _prog


async def _tx_level(bench):
    return (await bench.status(ENGINE) >> 5) & 7


async def setup(bench):
    prog = _load()
    cfg = EngineConfig(clkdiv=CLKDIV, out_base=PIN, out_count=1,
                       set_base=PIN, set_count=1)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_PIN_SET, 1 << PIN)          # idle level: high
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def send(bench, msg):
    # wait until the firmware has taken the previous message (FIFO empty)
    while await _tx_level(bench) != 0:
        await bench.run(POLL)
    await bench.push(ENGINE, int(msg["command"]) & 0x7F)
    await bench.push(ENGINE, int(msg["toggle"]) & 1)
    await bench.push(ENGINE, int(msg["address"]) & 0x1F)


async def finish(bench):
    # done when every word has been taken and the engine is back in the gap loop
    while True:
        if await _tx_level(bench) == 0:
            pc = await bench.read(A_PC0, pop=False)
            if pc in _idle_pcs:
                return
        await bench.run(POLL)
