"""Sony SIRC transmitter hand-in: engine 0 drives pin 8 (uo_out[0]).

The host only passes the message fields, one per word: bits, command,
address and (20-bit frames) extended. The firmware (sirc_tx.pasm) chooses
the field widths, sends LSB first and makes all the timing.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PC0, A_PIN_OUT, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0
PIN = 8
CLKDIV = 2999          # tick = 3000 clocks = 60 us; T = 600 us = 10 ticks
POLL = 3000            # clocks between status polls (reads are free)


async def setup(bench):
    # Line high (idle) first: ends the reset-low run within a few clocks.
    await bench.write(A_PIN_OUT, 1 << PIN)
    prog = assemble_file(os.path.join(HERE, "sirc_tx.pasm"))
    cfg = EngineConfig(clkdiv=CLKDIV, set_base=PIN, set_count=1, out_base=PIN,
                       out_right=True)
    await bench.apply(load_writes(ENG, prog) + config_writes(ENG, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1 << ENG, restart=1 << ENG))


async def _status(bench):
    return await bench.read(engine_base(ENG) + R_STATUS, pop=False)


async def send(bench, msg):
    words = [int(msg["bits"]), int(msg["command"]), int(msg["address"])]
    if int(msg["bits"]) == 20:
        words.append(int(msg["extended"]))
    # Wait until the TX FIFO is empty: the previous frame has taken all its
    # words, so all of this message's words fit (FIFO depth 4).
    while (await _status(bench)) >> 5 & 7:
        await bench.run(POLL)
    for w in words:
        await bench.write(engine_base(ENG) + 0xF, w)


async def finish(bench):
    # Done when the engine is back at its first instruction (pull), stalled,
    # with nothing left in the FIFO: the last frame and its gap are over.
    while True:
        st = await _status(bench)
        pc = await bench.read(A_PC0, pop=False)
        if pc == 0 and st >> 11 & 1 and not (st >> 5 & 7):
            return
        await bench.run(POLL)
