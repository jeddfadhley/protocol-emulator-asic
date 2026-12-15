"""HDMI-CEC initiator hand-in (Round 5). Firmware: cec_tx.pasm on engine 0.

The host only passes the message's fields: one word (len(data) << 8 | src << 4
| dst) and one word per data byte. Bit timing, EOM, ACK and the signal free
time are all made by the firmware.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_CTRL, A_PC0, R_FIFO, R_STATUS, engine_base
from pemu.host import ctrl

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
BASE = engine_base(ENGINE)
POLL = 2000                     # clocks between FIFO-level polls (2 ticks)

_prog = None


def _program():
    global _prog
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "cec_tx.pasm"))
    return _prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(clkdiv=999, set_base=0, set_count=1, out_base=0, in_base=0,
                       pull_thresh=16, push_thresh=16)
    # PIN_OUT and PIN_OE stay at their reset value 0: pin 0 released, and a
    # set pindirs,1 drives it low (open drain).
    await bench.apply(load_writes(ENGINE, prog) + config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _tx_level(bench):
    return ((await bench.read(BASE + R_STATUS, pop=False)) >> 5) & 7


async def _push(bench, word):
    while await _tx_level(bench) >= 4:
        await bench.run(POLL)
    await bench.write(BASE + R_FIFO, word)


async def send(bench, msg):
    data = list(msg["data"])
    await _push(bench, (len(data) << 8) | (msg["src"] & 15) << 4 | (msg["dst"] & 15))
    for b in data:
        await _push(bench, b & 0xFF)


async def finish(bench):
    prog = _program()
    idle = {prog.labels["eof"], prog.labels["wloop"]}
    # the last frame is out once every word is pulled and the engine is back
    # in its signal-free-time wait
    while True:
        if await _tx_level(bench) == 0 and (await bench.read(A_PC0, pop=False)) & 0x1FF in idle:
            break
        await bench.run(POLL)
    await bench.run(150_000)    # one more nominal bit period (2.4 ms + margin)
