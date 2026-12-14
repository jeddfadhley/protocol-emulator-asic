"""Listen on SDCKA/B with engine 0 and collect its packed Maple words."""

import os
import struct

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_RAM_ADDR, A_RAM_DATA


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "maple_rx.pasm"))
    config = EngineConfig(in_base=8, out_right=True, autopush=True, push_thresh=16)
    await bench.setup(0, program, 0, config)
    await bench.write(A_RAM_ADDR, 0)
    await bench.dma_wide(0, 0, 0x7FF, rx=True)
    await bench.start(1)


async def receive(bench, info):
    # RAM_DATA advances the host pointer on each read. Snapshot the DMA
    # pointer before each batch, including one after the signal finishes.
    end = bench.cycles + info["clocks"] + 16
    consumed = 0
    payload = bytearray()
    while True:
        # At most one halfword per 384 clocks. Even at SPI speed this
        # leaves ample space for arrivals while reading the last batch.
        remaining = end - bench.cycles
        if remaining > 0:
            await bench.run(min(remaining, 32768))
        final = bench.cycles >= end
        produced = (await bench.read(A_DMA0_ADDR)) & 1023
        count = (produced - consumed) & 1023
        for _ in range(count):
            half = await bench.read(A_RAM_DATA)
            payload.extend(half.to_bytes(2, "big"))
        consumed = produced
        if final:
            break

    messages = []
    offset = 0
    while offset < len(payload):
        length, sender, recipient, command = payload[offset:offset + 4]
        offset += 4
        data = struct.unpack_from(f"<{length}I", payload, offset)
        offset += length * 4
        messages.append(dict(command=command, recipient=recipient,
                             sender=sender, data=list(data)))
    return messages
