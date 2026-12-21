"""SEESAW transmitter. FIFO 0 takes a length and little-endian byte pairs."""

import os

from pemu import EngineConfig, assemble_file


HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    check = assemble_file(os.path.join(HERE, "check.pasm"))
    tx = assemble_file(os.path.join(HERE, "tx.pasm"))
    # In loopback, logical pins 8..15 form an eight-bit bus, including
    # pin 15 which has no physical output. Pin 15 also tests ISR bit 7.
    await bench.setup(0, check, 0, EngineConfig(
        in_base=8, out_base=8, out_count=8, jmp_pin=15,
        in_right=True, out_right=True,
    ))
    # Default IN_BASE puts the bus in the high byte for left-shifting OUT.
    await bench.setup(1, tx, 0, EngineConfig(
        clkdiv=4, set_base=0, set_count=2, pull_thresh=8,
    ))
    await bench.start(0b11, loopback=True)
    await bench.run(20)  # Let the transmitter set both output directions.


async def send(bench, msg):
    payload = bytes(msg)
    words = [len(payload)]
    words.extend(int.from_bytes(payload[i:i+2], "little")
                 for i in range(0, len(payload), 2))
    await bench.send(0, words)
    await bench.drain(1, 1)  # Firmware acknowledges after the end gap.
