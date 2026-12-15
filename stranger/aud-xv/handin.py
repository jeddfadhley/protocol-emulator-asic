"""Listen for AUD branch trace on engine 0 and collect complete DMA records."""

import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_RAM_ADDR, A_RAM_DATA


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "trace.pasm"))
    # OUT PC uses absolute word offsets within the program's first page.
    for label, pc in (("idle", 3), ("cmd4", 8), ("cmd8", 9), ("cmd16", 10), ("cmd32", 11)):
        assert program.labels[label] == pc
    cfg = EngineConfig(in_base=8, jmp_pin=0, in_right=True, out_right=True, y=4)
    for addr, value in load_writes(0, program) + config_writes(0, program, 0, cfg):
        await bench.write(addr, value)
    await bench.write(A_DMA0_ADDR, 1 << 15)  # RX into packet RAM starting at 0
    await bench.write(A_DMA0_COUNT, 3 * 16)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def receive(bench, info):
    # Leave the RAM port entirely to DMA through the last edge and FIFO drain.
    await bench.run(info["clocks"] + 16)
    await bench.write(A_RAM_ADDR, 0)
    messages = []
    for _ in range(info["messages"]):
        bits = await bench.read(A_RAM_DATA)
        low = await bench.read(A_RAM_DATA)
        high = await bench.read(A_RAM_DATA)
        messages.append({"dest": (high << 16) | low, "bits": bits})
    return messages
