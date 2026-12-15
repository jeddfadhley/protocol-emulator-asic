"""USB PD monitor on CC (ui_in[0])."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR


_HERE = os.path.dirname(os.path.abspath(__file__))
_SOP = ("SOP", "SOP'", "SOP''", "SOP'_Debug", "SOP''_Debug",
        "Hard_Reset", "Cable_Reset")


async def setup(bench):
    program = assemble_file(os.path.join(_HERE, "pd.pasm"))
    assert program.labels["pack"] == 64
    config = EngineConfig(in_base=8, jmp_pin=8, in_right=True, out_right=True)
    await bench.setup(0, program, 0, config)
    # At most 15 packets of 18 words each. Store the entire capture on chip.
    await bench.dma_wide(0, 0, 1024, rx=True)
    await bench.start(1)


async def receive(bench, info):
    await bench.run(info["clocks"] + 512)
    count = (await bench.read(A_DMA0_ADDR)) & 0x3FF
    words = await bench.ram_read(0, count)
    messages = []
    i = 0
    while i < len(words):
        tag = words[i]
        i += 1
        header = None
        data = []
        if tag < 5:
            header = words[i]
            i += 1
            for _ in range((header >> 12) & 7):
                data.append(words[i] | (words[i + 1] << 16))
                i += 2
            i += 2  # discard both CRC halves
        messages.append({"sop": _SOP[tag], "header": header, "data": data})
    return messages
