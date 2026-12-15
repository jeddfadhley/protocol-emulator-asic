"""Round 5 hand-in: quadrature (2-bit Gray code) encoder output on Chronium.

Engine 0 runs graycode.pasm. The host gives it one word per message: the
message itself as a 16-bit two's-complement number (the message's sign and
count, as given). All signalling (which line moves, when, and the
20 us state width) is done by the firmware.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import ctrl

HERE = os.path.dirname(os.path.abspath(__file__))

ENG = 0
BASE = 0x40          # engine 0 register block
R_STATUS = 0xD
R_FIFO = 0xF
A_CTRL = 0x60
A_PIN_CLR = 0x67
A_PC0 = 0x76
CLKDIV = 49          # one tick = 50 clocks = 1 us at 50 MHz

_prog = None
_idle_pcs = set()


def _load():
    global _prog, _idle_pcs
    _prog = assemble_file(os.path.join(HERE, "graycode.pasm"))
    # the four "pull block" instructions are at the start of each 14-word block
    _idle_pcs = {0, 14, 28, 42}


async def setup(bench):
    _load()
    cfg = EngineConfig(clkdiv=CLKDIV, set_base=8, set_count=2,
                       out_base=8, out_count=2, x=0, y=0)
    for a, v in load_writes(ENG, _prog, 0) + config_writes(ENG, _prog, 0, cfg):
        await bench.write(a, v)
    await bench.write(A_PIN_CLR, 0x0300)      # A = B = low (already so after reset)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _status(bench):
    return await bench.read(BASE + R_STATUS, pop=False)


async def send(bench, msg):
    n = int(msg)
    # wait (reads only) until the TX FIFO has room, then one write
    while ((await _status(bench)) >> 5) & 7 >= 4:
        await bench.run(200)
    await bench.write(BASE + R_FIFO, n & 0xFFFF)


async def finish(bench):
    # return once every message has been pulled and the engine is back at
    # rest, stalled on its pull (the final state is then on the lines)
    while True:
        st = await _status(bench)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and (st >> 11) & 1 and pc in _idle_pcs:
            return
        await bench.run(500)
