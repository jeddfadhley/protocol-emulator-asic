"""numbers_and_state hand-in: 6-bit synchronous parallel bus transmitter.

Engine 0 runs bus6.pasm. The host only passes the message's fields:
the word count n, then the words as bytes (two per 16-bit FIFO word, the
signed int as its 8-bit two's complement byte). All signalling (data lines,
the CLK edge and the end-of-record 0 word) comes from the firmware.
"""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
A_PC0 = 0x76
STATUS = 0x40 + 0xD


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "bus6.pasm"))
    cfg = EngineConfig(out_base=9, out_count=6, side_base=8,
                       out_right=True, autopull=True, pull_thresh=16)
    await bench.setup(ENGINE, prog, 0, cfg)
    await bench.start(1 << ENGINE)


def _words(msg):
    b = [v & 0xFF for v in msg]
    if len(b) % 2:
        b.append(0)
    return [len(msg)] + [b[i] | b[i + 1] << 8 for i in range(0, len(b), 2)]


async def send(bench, msg):
    await bench.send(ENGINE, _words(msg))


async def finish(bench):
    # Reads are free: wait until the TX FIFO is empty and the engine is back
    # at its 'pull' (PC 0) and stalled there, i.e. the last 0 word is out.
    for _ in range(100_000):
        st = await bench.read(STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and pc == 0 and (st >> 11) & 1:
            return
        await bench.run(4)
    raise TimeoutError("transmitter did not go idle")
