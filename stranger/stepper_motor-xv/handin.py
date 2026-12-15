"""Collect signed STEP/DIR move counts from engine 0."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "stepper_motor.pasm"))
    # STEP = ui_in[0], DIR = ui_in[1]. Trap on stalled evaluation 5000.
    config = EngineConfig(in_base=8, jmp_pin=9, clkdiv=0, timeout=4999,
                          autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, config)
    await bench.dma(0, 0, 16, rx=True)  # Room for all 14 moves.
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"])  # Includes the final idle and timeout.
    end, _ = await bench.dma_state(0)
    words = await bench.ram_read(0, end)
    # Sign-extend each complete two's-complement move to a Python int.
    return [word - 0x10000 if word & 0x8000 else word for word in words]
