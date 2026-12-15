"""Chronium STAIRCASE-RUNS receiver."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_MAC_CTRL

HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT = 32  # Packet RAM below this is the decoder's scratch space.


async def setup(bench):
    receiver = EngineConfig(in_base=8, jmp_pin=8, timeout=1500,
                            crc_in=True, crc_poly=0x0700)
    guard = EngineConfig(in_base=8, jmp_pin=8, timeout=64)
    for engine, (name, cfg) in enumerate(
            [('receive', receiver), ('high', guard), ('low', guard)]):
        program = assemble_file(os.path.join(HERE, name + '.pasm'))
        await bench.setup(engine, program, 0, cfg)
    await bench.ram_write(8, [600, 2701])  # half-open range for S
    await bench.write(A_MAC_CTRL, 4)      # MAC enabled, owner 0
    await bench.dma_wide(0, OUTPUT, 1024 - OUTPUT, rx=True)
    await bench.start(7)


async def receive(bench, info):
    # Leave time for the last end-pulse validation or an incomplete run
    # to time out. No host traffic is needed while the signal is live.
    await bench.run(info['clocks'] + 4000)
    if await bench.flags() & 1:
        print('STAIRCASE-RUNS capture error')
        return []
    end = (await bench.read(A_DMA0_ADDR)) & 1023
    words = iter(await bench.ram_read(OUTPUT, end - OUTPUT))
    messages = []
    for length in words:
        messages.append([next(words) for _ in range(length)])
    return messages
