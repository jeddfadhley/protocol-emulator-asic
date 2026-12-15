"""TRITOGGLE (f07a) sender hand-in.

Engine 0 runs tx_main.pasm: it reads the message bits, computes the CRC-8
with the engine's CRC unit, groups the bits in threes, maps each group to
two trits, adds the end mark, the homing event and the silence between
frames, and times every event (75 samples apart). Engines 1 and 2 run
tx_wire_p.pasm / tx_wire_q.pasm and toggle wire P (uio[0]) / Q (uio[1]) on
engine 0's flags, so both edges of a B event land on the same clock.

The host gives only the message: one word with the byte count, then the
bytes, two per FIFO word (first byte in the high half).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import start_writes
from pemu.model import A_FLAGS, A_PIN_OE, A_PIN_OUT, R_FIFO, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))


def _prog(name):
    return assemble_file(os.path.join(HERE, name))


async def setup(bench):
    main, wp, wq = _prog("tx_main.pasm"), _prog("tx_wire_p.pasm"), _prog("tx_wire_q.pasm")
    await bench.write(A_PIN_OUT, 0)
    await bench.write(A_PIN_OE, 0x0003)          # P and Q driven, idle 0
    await bench.write(A_FLAGS, 0)
    c0 = EngineConfig(clkdiv=0, out_count=1, set_count=0, autopull=True, pull_thresh=16,
                      crc_out=True, crc_poly=0x3100, crc_init=0)
    cp = EngineConfig(clkdiv=0, set_base=0, set_count=1, out_base=0, out_count=1)
    cq = EngineConfig(clkdiv=0, set_base=1, set_count=1, out_base=1, out_count=1)
    await bench.apply(load_writes(0, main) + config_writes(0, main, 0, c0))
    await bench.apply(load_writes(1, wp) + config_writes(1, wp, 0, cp))
    await bench.apply(load_writes(2, wq) + config_writes(2, wq, 0, cq))
    await bench.apply(start_writes(0b111))
    await bench.run(16)


async def send(bench, msg):
    data = [int(b) & 0xFF for b in msg]
    words = [len(data)]
    for i in range(0, len(data), 2):
        hi = data[i]
        lo = data[i + 1] if i + 1 < len(data) else 0
        words.append(hi << 8 | lo)
    base = engine_base(0)
    level = 4                                     # unknown: read it first
    for w in words:
        while level >= 4:                         # reads are free; wait for room
            level = ((await bench.read(base + R_STATUS, pop=False)) >> 5) & 7
        await bench.write(base + R_FIFO, w)
        level += 1
