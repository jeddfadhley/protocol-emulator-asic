"""STAIRWALK transmitter on engine 0."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_MAC_CTRL


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "stairwalk.pasm"))
    config = EngineConfig(clkdiv=1, set_count=2, out_count=2)
    await bench.setup(0, program, 0, config)
    await bench.write(A_MAC_CTRL, 0b100)  # Enable the MAC for engine 0.
    await bench.start(1)
    await bench.run(8)  # Allow restart, idle pin setup and entry to PULL.


async def send(bench, msg):
    await bench.ram_write(1, msg)
    await bench.push(0, len(msg))
    await bench.drain(0, 1)  # Firmware releases the buffer after CLOSE and gap.
