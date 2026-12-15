"""Receive Wiegand frames into packet RAM with engine 0."""

import os

from pemu import EngineConfig, assemble_file


HERE = os.path.dirname(os.path.abspath(__file__))
WORDS_PER_FRAME = 3


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "receiver.pasm"))
    # Ten clocks per tick at 5 MHz. WAIT traps on evaluation TIMEOUT + 1.
    config = EngineConfig(in_base=8, jmp_pin=9, clkdiv=9, timeout=14_999,
                          autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, config)
    await bench.dma(0, 0, 128, rx=True)
    await bench.start(1)


async def receive(bench, info):
    # The trailing idle interval includes the firmware's final timeout and pad.
    await bench.run(info["clocks"])
    count, _ = await bench.dma_state(0)
    words = await bench.ram_read(0, count)
    messages = []
    for i in range(0, count, WORDS_PER_FRAME):
        high, middle, low = words[i:i + WORDS_PER_FRAME]
        data = (high << 24) | (middle << 8) | (low >> 8)
        length = low & 0xff
        messages.append(f"{data:040b}"[:length])
    return messages
