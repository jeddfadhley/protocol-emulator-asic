"""Feed the SQUISH engine a byte count and pairs of payload bytes."""

import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
PROGRAM = assemble_file(os.path.join(HERE, "squish.pasm"))


async def setup(bench):
    cfg = EngineConfig(set_count=1, out_count=1, autopull=True)
    await bench.setup(0, PROGRAM, 0, cfg)
    await bench.start(1, loopback=True)
    await bench.run(4)  # restart, enable DATA, and settle at the first pull


async def send(bench, msg):
    payload = bytes(msg) + b"\x00"  # pad the unused half of an odd final word
    words = [len(msg)]
    for i in range(0, len(msg), 2):
        words.append(int.from_bytes(payload[i:i + 2], "big"))
    await bench.send(0, words)


async def finish(bench):
    # Only the first pull can stall between messages. All PCs fit in five bits.
    while True:
        status = await bench.status(0)
        pc = status & 31
        tx_level = (status >> 5) & 7
        stalled = status & (1 << 11)
        if stalled and not tx_level and pc == PROGRAM.labels["idle"]:
            return
        await bench.run(256)
