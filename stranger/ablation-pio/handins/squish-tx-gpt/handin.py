"""SQUISH transmitter. FIFO input is a byte count followed by byte pairs."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "squish.pasm"))
    config = EngineConfig(in_base=0, out_base=0, out_count=1,
                          set_base=0, set_count=1, autopull=True)
    await bench.setup(0, program, 0, config)
    await bench.start(1, loopback=True)
    await bench.run(4)  # Allow restart, output enable and the initial pull.


async def send(bench, msg):
    # Pack two bytes per FIFO word. Firmware stops before any padding.
    data = bytes(msg) + b"\x00"
    words = [len(msg)]
    words.extend((data[i] << 8) | data[i + 1] for i in range(0, len(msg), 2))
    await bench.send(0, words)
    await bench.drain(0, 1)  # Firmware acknowledges after the closing flip.
