"""ISO/IEC 14443 Type A PCD transmitter (modified Miller) on Chronium.

All signalling (Miller coding, S/E, odd parity, bit timing, gaps) is in
miller_tx.pasm on engine 0. The host only pushes the message's fields:
standard frame: [n, b0, b1, ..., b(n-1)]  (n + 1 words; limit n + 4)
short frame:    [0, v]                    (2 words; limit 5)
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_FLAG_CLR, A_PC0, A_PIN_SET

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
FIFO = 0x40 + 0xF        # engine 0 TX FIFO port
STATUS = 0x40 + 0xD      # engine 0 STATUS

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "miller_tx.pasm"))
    cfg = EngineConfig(clkdiv=1, out_base=8, out_count=1, set_base=8, set_count=1,
                       out_right=True, pull_thresh=8, crc_out=True, crc_poly=0x8000,
                       crc_init=0)
    await bench.write(A_PIN_SET, 1 << 8)          # carrier on (pin 8 = uo_out[0])
    await bench.write(A_FLAG_CLR, 0xFF)
    for a, v in load_writes(ENGINE, _prog) + config_writes(ENGINE, _prog, 0, cfg):
        await bench.write(a, v)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _push(bench, words):
    level = 4
    for w in words:
        while level >= 4:                          # reads are free: poll for room
            level = ((await bench.read(STATUS, pop=False)) >> 5) & 7
        await bench.write(FIFO, w & 0xFFFF)
        level += 1


async def send(bench, msg):
    if "short" in msg:
        words = [0, int(msg["short"]) & 0x7F]
    else:
        data = [int(b) & 0xFF for b in msg["data"]]
        words = [len(data)] + data
    await _push(bench, words)


async def finish(bench):
    # done when the FIFO is empty and the engine is stalled on the next
    # header pull (the last frame's E has been sent); then let E's Y and
    # two more Y of carrier pass (3 bits = 1416 clocks) before returning
    pull_at = _prog.labels["idle"]
    while True:
        st = await bench.read(STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and st & (1 << 11) and pc == pull_at:
            break
        await bench.run(200)
    await bench.run(1500)
