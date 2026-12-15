"""DALI forward-frame transmitter hand-in (Chronium, engine 0, pin 8).

The firmware (dali_tx.pasm) makes all signalling: start bit, bi-phase
half-bits, stop condition and settling time. The host pushes one word per
message: (address << 8) | data, the two fields as given.
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.host import config_writes, load_writes, start_writes
from pemu.model import A_PC0, A_PIN_SET

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
PIN = 8                     # uo_out[0]
CLKDIV = 2603               # tick = 2604 clocks; half-bit = 8 ticks = 416.64 us

_prog = None
_pull_pc = None


def _program():
    global _prog, _pull_pc
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "dali_tx.pasm"))
        _pull_pc = 3        # index of "pull block" in dali_tx.pasm
    return _prog


async def setup(bench):
    prog = _program()
    await bench.write(A_PIN_SET, 1 << PIN)          # line idle high
    cfg = EngineConfig(clkdiv=CLKDIV, out_base=PIN, out_count=1,
                       set_base=PIN, set_count=1, x=0)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.apply(start_writes(1 << ENGINE))


async def _tx_level(bench):
    return ((await bench.status(ENGINE)) >> 5) & 7


async def send(bench, msg):
    word = ((int(msg["address"]) & 0xFF) << 8) | (int(msg["data"]) & 0xFF)
    while await _tx_level(bench) >= 4:              # reads are free
        await bench.run(2000)
    await bench.push(ENGINE, word)                  # one host write


async def finish(bench):
    # Done when the FIFO is empty and the engine waits at "pull" again:
    # the last frame and its 16.7 ms of idle high are then on the wire.
    while True:
        if await _tx_level(bench) == 0:
            pc = await bench.read(A_PC0, pop=False)
            if pc == _pull_pc:
                return
        await bench.run(2000)
