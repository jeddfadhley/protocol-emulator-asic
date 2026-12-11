"""SWIM host (write on-the-fly), Chronium round 5 hand-in.

Engine 0 runs swim.pasm (CLKDIV 0) on pin 0, open drain. The firmware makes
the entry sequence, waits for the target's synchronization frame, and then
sends one WOTF command per message: every bit, the start bits, the parity
bits and the waits for the target's acknowledge are firmware.

Host words per message (one per frame, the fields as given):
    N = len(D), addr[23:16], addr[15:8], addr[7:0], D[0], ..., D[N-1]
i.e. 4 + N words; the limit is ceil((24 + 8 N) / 8) + 4 = N + 7.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_FLAGS, A_PC0, A_PIN_OE, A_PIN_OUT, R_FIFO, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
BASE = engine_base(ENGINE)
_prog = None


def _program():
    global _prog
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "swim.pasm"))
    return _prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(
        clkdiv=0,
        out_base=0, out_count=1,        # mov pindirs, ~x  -> pin 0
        set_base=0, set_count=1,        # set pindirs      -> pin 0
        in_base=0,                      # wait pin 0       -> the SWIM line
        pull_thresh=16,                 # jmp !osre: until the OSR is empty
        crc_out=True, crc_poly=0x8000,  # CRC[15] = XOR of the OUT x,1 bits
    )
    await bench.write(A_PIN_OUT, 0)     # open drain: data 0, OE moves
    await bench.write(A_PIN_OE, 0)      # line released (pulled up)
    await bench.write(A_FLAGS, 0)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _tx_level(bench):
    return ((await bench.read(BASE + R_STATUS, pop=False)) >> 5) & 7


async def send(bench, msg):
    addr, data = int(msg["addr"]), [int(d) for d in msg["data"]]
    words = [len(data), (addr >> 16) & 0xFF, (addr >> 8) & 0xFF, addr & 0xFF] + data
    for w in words:
        while await _tx_level(bench) >= 4:   # reads are free; never overfill
            await bench.run(200)
        await bench.write(BASE + R_FIFO, w)


async def finish(bench):
    idle = _program().labels["idle"]
    while True:
        st = await bench.read(BASE + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and pc == idle and (st >> 11) & 1:
            return
        await bench.run(200)
