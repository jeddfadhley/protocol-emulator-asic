"""Collect packed FlexRay frames from engine 0's RX DMA."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_COUNT, A_RAM_ADDR, A_RAM_DATA

HERE = os.path.dirname(os.path.abspath(__file__))
# A finite count gives a monotone producer position across a RAM wrap.
# At most 14 * (2 + 127) words can arrive.
DMA_COUNT = 0x7FE


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "rx.pasm"))
    config = EngineConfig(in_base=8, autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, config)
    await bench.write(A_RAM_ADDR, 0)
    await bench.dma_wide(0, 0, DMA_COUNT, rx=True)
    await bench.start(1)


def _unpack(header, size_cycle, pairs):
    data = []
    for pair in pairs:
        data.extend((pair >> 8, pair & 255))
    return dict(ppi=(header >> 14) & 1, nfi=(header >> 13) & 1,
                sync=(header >> 12) & 1, startup=(header >> 11) & 1,
                id=header & 0x7FF, cycle=size_cycle & 63, data=data)


async def receive(bench, info):
    end = bench.cycles + info["clocks"]
    frames = []
    pending = []
    consumed = 0
    burst = getattr(bench, "read_burst", None)
    while len(frames) < info["messages"]:
        # Both addresses advance modulo 1024. Read only committed words,
        # keeping the SPI port busy whenever there's a backlog.
        finished = bench.cycles >= end
        produced = DMA_COUNT - await bench.read(A_DMA0_COUNT)
        available = produced - consumed
        if not available:
            if finished:
                break
            await bench.run(512)
            continue
        if burst:
            pending.extend(await burst(A_RAM_DATA, available))
        else:
            for _ in range(available):
                pending.append(await bench.read(A_RAM_DATA))
        consumed = produced

        while len(pending) >= 2:
            size = 2 + (pending[1] >> 6)
            if len(pending) < size:
                break
            frames.append(_unpack(pending[0], pending[1], pending[2:size]))
            del pending[:size]
    return frames
