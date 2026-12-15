"""Chronium TWO-OF-FOUR receiver. Packet RAM holds payloads with trailing lengths."""

import os

from pemu import EngineConfig, assemble_file
from pemu.bench import ModelBench
from pemu.model import A_DMA1_ADDR


_HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    programs = (
        ("runs.pasm", EngineConfig(in_base=8, jmp_pin=8, timeout=139)),
        ("frame.pasm", EngineConfig(crc_in=True, crc_poly=0x1021)),
        ("guard.pasm", EngineConfig(jmp_pin=8, timeout=19)),
    )
    for engine, (name, cfg) in enumerate(programs):
        await bench.setup(engine, assemble_file(os.path.join(_HERE, name)), 0, cfg)
    await bench.dma_wide(1, 0, 1023, rx=True)
    await bench.start(0b111)


async def receive(bench, info):
    # Schedule one status snapshot at the capture boundary. ModelBench
    # reads take three clocks (pre, read, commit), with any extra idle
    # clocks *before* pre. SPI snapshots after the command byte, so its
    # transaction duration cannot be used as a pre-read delay.
    deadline = bench.cycles + info["clocks"] + 1
    if isinstance(bench, ModelBench):
        before = bench.cycles
        await bench.flags()
        deadline -= bench.cycles - before - 3
    await bench.run(max(0, deadline - bench.cycles))
    boundary = await bench.flags()
    # Allow a final transition to propagate and trip a sticky error too.
    await bench.run(200)
    flags = await bench.flags()
    if flags & (1 << 5):
        return ["Run too short or LINE initially low"]
    if flags & (1 << 4):
        return ["Invalid run width, gap or incomplete frame"]
    if flags & (1 << 6):
        return ["Invalid frame pattern, length or CRC"]
    if boundary & (1 << 3):
        return ["Frame cut off before the gap completed"]

    end = (await bench.read(A_DMA1_ADDR)) & 1023
    words = await bench.ram_read(0, end)
    messages = []
    while end:
        size = words[end - 1]
        start = end - 1 - size
        messages.append(words[start:end - 1])
        end = start
    messages.reverse()
    return messages
