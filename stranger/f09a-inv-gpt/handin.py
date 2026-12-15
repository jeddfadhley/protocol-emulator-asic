"""Send raw, length-prefixed bit strings to the NINEPAIR transmitter."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "ninepair.pasm"))
    if program.labels["pairs"] != 64:
        raise ValueError("pair jump table must start at page 1, offset 0")
    config = EngineConfig(clkdiv=0, set_base=0, set_count=1, autopull=True)
    await bench.setup(0, program, 0, config)
    await bench.start(1)
    await bench.run(4)  # restart, drive DATA low, enable output, wait for length


async def send(bench, msg):
    bits = msg["bits"]
    words = [len(bits)]
    for start in range(0, len(bits), 16):
        chunk = bits[start:start + 16]
        words.append(int(chunk, 2) << (16 - len(chunk)))

    await bench.ram_write(0, words)
    await bench.dma(0, 0, len(words))
    await bench.drain(0, 1)  # Firmware acknowledges after the idle gap.
