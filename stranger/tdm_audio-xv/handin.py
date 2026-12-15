"""TDM8 slave. Engine 1 starts engine 0 once, then RX DMA stores the burst."""

import os

from pemu import EngineConfig, assemble_file
from pemu.host import ext_writes
from pemu.model import A_DMA0_COUNT

HERE = os.path.dirname(os.path.abspath(__file__))
SLOTS = 8
FRAMES = 12
DATA = 10
SYNC = 9
RX_BIT = 12


async def delayed_input(bench, engine, pin):
    # NRZ resyncs to zero on either edge. Its first step (0x4000)
    # crosses SAMPLE (0x2000), so RX_BIT follows every change one tick
    # later. Between changes, both holding and resampling give the same bit.
    await bench.apply(ext_writes(engine, {0: pin, 1: 0x4000, 2: 0x20}))
    await bench.apply(ext_writes(engine, {0: pin | 0x10}))  # enable


async def setup(bench):
    data = assemble_file(os.path.join(HERE, "data.pasm"))
    sync = assemble_file(os.path.join(HERE, "sync.pasm"))
    await bench.setup(0, data, 0, EngineConfig(in_base=RX_BIT, autopush=True))
    await bench.setup(1, sync, 0, EngineConfig(jmp_pin=RX_BIT))
    await delayed_input(bench, 0, DATA)
    await delayed_input(bench, 1, SYNC)
    await bench.dma_wide(0, 0, FRAMES * SLOTS * 2, rx=True)
    await bench.start(0b11)


async def receive(bench, info):
    # Leave the packet RAM port to DMA until the last push has drained.
    await bench.run(info["clocks"] + 16)
    if await bench.read(A_DMA0_COUNT):
        raise RuntimeError("Incomplete TDM capture")
    words = await bench.ram_read(0, info["messages"] * SLOTS * 2)
    slots = [(hi << 16) | lo for hi, lo in zip(words[::2], words[1::2])]
    return [slots[i:i + SLOTS] for i in range(0, len(slots), SLOTS)]
