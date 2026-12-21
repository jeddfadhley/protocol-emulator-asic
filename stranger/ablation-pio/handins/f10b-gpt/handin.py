"""Host transport for the ORDINAL-4 transmitter."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
CHECK, FRAME, SCAN = range(3)
SCANNER_READY = 1 << 3
FIFO_PRIMED = 1 << 4


async def setup(bench):
    # Q0..3 idle high. Enable 4..7 too so loopback reads the scratch bus.
    await bench.write(A_PIN_OUT, 0x0F)
    await bench.write(A_PIN_OE, 0xFF)
    configs = (
        (CHECK, "check", EngineConfig(out_base=8, out_count=8, in_base=4,
                                      out_right=True)),
        (FRAME, "frame", EngineConfig(out_base=4, out_count=2, set_base=4,
                                      set_count=1, autopull=True)),
        (SCAN, "scan", EngineConfig(out_base=0, out_count=4, set_base=5,
                                    set_count=2, jmp_pin=4, in_base=5,
                                    in_right=True, out_right=True)),
    )
    for engine, name, cfg in configs:
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, cfg)
    await bench.start(7, loopback=True)


def pairs(values):
    """Two unchanged bytes per FIFO word, padding the final low byte if needed."""
    return [(a << 8) | b for a, b in zip(values[::2], values[1::2] + [0])]


async def wait_for_pull(bench, engine):
    # STALLED, TX level 0, PC 0. All PCs are in the low five bits.
    while (await bench.status(engine)) & 0x8FF != 0x800:
        await bench.run(128)


async def send(bench, msg):
    payload = [msg["tag"]] + msg["data"]
    length = len(msg["data"])
    # Byte counts for the reverse pass and the frame (including the
    # firmware-generated check). Neither pass receives check data from us.
    counts = (length << 8) | (len(payload) + 1)
    await bench.push(CHECK, length)
    await bench.send(FRAME, [counts] + pairs(payload[::-1]))
    await wait_for_pull(bench, CHECK)

    words = pairs(payload)
    await bench.send(FRAME, words[:4])
    await bench.flag_set(FIFO_PRIMED)
    await bench.send(FRAME, words[4:])

    # FRAME can reach its pull while SCAN still drives the EOF group.
    await wait_for_pull(bench, FRAME)
    while not (await bench.flags()) & SCANNER_READY:
        await bench.run(32)
