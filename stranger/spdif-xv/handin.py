"""S/PDIF receive on engine 0, buffered by RX DMA."""

import os

from pemu import EngineConfig, assemble_file


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "spdif.pasm"))
    config = EngineConfig(clkdiv=0, in_base=8, jmp_pin=8, in_right=True,
                          autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, config)
    await bench.dma(0, 0, 128, rx=True)  # At most 16 frames x 4 words.
    await bench.start(1)


def _channel(low, high):
    # Slots 4..19 in low, 20..31 in high. Discard parity (high bit 11).
    return {
        "audio": low | ((high & 0xff) << 16),
        "v": (high >> 8) & 1,
        "u": (high >> 9) & 1,
        "c": (high >> 10) & 1,
    }


async def receive(bench, info):
    await bench.run(info["clocks"] + 32)
    nwords, _ = await bench.dma_state(0)  # Next address, starting at 0.
    words = await bench.ram_read(0, nwords)
    return [
        {"ch1": _channel(words[i], words[i + 1]),
         "ch2": _channel(words[i + 2], words[i + 3])}
        for i in range(0, nwords, 4)
    ]
