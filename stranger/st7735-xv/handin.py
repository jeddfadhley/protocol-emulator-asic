"""Listen to the ST7735 write bus with a data engine and two frame counters."""

import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import (A_BANK, A_DMA0_COUNT, A_RAM_ADDR, A_RAM_DATA,
                        FIFO_DEPTH, PRAM_WORDS, R_FIFO, R_ISR, R_X, R_Y, engine_base)


HERE = os.path.dirname(os.path.abspath(__file__))
# Finite DMA count so we can track the producer even across address zero.
# Leave the last four pairs of a maximum-size recording in the RX FIFO.
DMA_PAIRS = 12 * 257 // 2 - FIFO_DEPTH
PREFIX = DMA_PAIRS - PRAM_WORDS


async def setup(bench):
    data = assemble_file(os.path.join(HERE, "data.pasm"))
    frames = assemble_file(os.path.join(HERE, "frames.pasm"))
    await bench.setup(0, data, 0, EngineConfig(in_base=12, autopush=True))

    # Section 2.6. NRZ on SDA resynchronizes on either transition.
    # SAMPLE=1 (256) is crossed on the transition clock itself.
    await bench.apply([(A_BANK, 2), (0x40, 10), (0x41, 0x8000),
                       (0x42, 1), (0x40, 10 | 0x10), (A_BANK, 0)])

    await bench.apply(load_writes([1, 2], frames))
    for engine, skip in ((1, 0), (2, 5)):
        cfg = EngineConfig(jmp_pin=11, x=skip, y=7, crc_init=1)
        await bench.apply(config_writes(engine, frames, 0, cfg))

    await bench.write(A_RAM_ADDR, 0)
    await bench.dma_wide(0, 0, DMA_PAIRS, rx=True)
    await bench.start(7)


async def _read_ram(bench, n):
    burst = getattr(bench, "read_burst", None)
    if burst and n:
        return await burst(A_RAM_DATA, n)
    return [await bench.read(A_RAM_DATA) for _ in range(n)]


async def _capture(bench, clocks):
    """Collect the prefix which could be overwritten during reception."""
    end = bench.cycles + clocks + 16
    pairs = []
    polls = 0
    await bench.run(2000 + 512)
    produced = DMA_PAIRS - await bench.read(A_DMA0_COUNT)
    while bench.cycles < end and len(pairs) < PREFIX:
        pending = produced - len(pairs)
        if not pending:
            # Bound status traffic even with a long idle recording.
            if polls >= 128 + 4 * len(pairs):
                break
            await bench.run(512)
            polls += 1
        # Shorten bursts near capacity so a count after the read can
        # confirm that the whole range was still resident throughout.
        n = min(pending, PREFIX - len(pairs), max(4, (PRAM_WORDS - pending) // 4))
        batch = await _read_ram(bench, n)
        produced = DMA_PAIRS - await bench.read(A_DMA0_COUNT)
        if produced - len(pairs) > PRAM_WORDS:
            # Can't certify this batch. Re-read the surviving ring after
            # the transfer stops and omit any frame spanning the gap.
            await bench.write(A_RAM_ADDR, len(pairs))
            break
        pairs.extend(batch)

    await bench.run(max(0, end - bench.cycles))
    return pairs


async def _counts(bench, engine):
    base = engine_base(engine)
    counts = [await bench.read(base + R_FIFO) for _ in range(4)]
    counts.append(await bench.read(base + R_X))
    counts.append(await bench.read(base + R_Y))
    return counts


async def receive(bench, info):
    pairs = await _capture(bench, info["clocks"])
    counts = await _counts(bench, 1)
    await bench.write(A_BANK, 1)
    counts.extend(await _counts(bench, 2))
    await bench.write(A_BANK, 0)

    size = sum(counts) + len(counts)
    stored = min(size // 2, DMA_PAIRS)
    oldest = stored - PRAM_WORDS
    if oldest > len(pairs):
        pairs.extend([None] * (oldest - len(pairs)))
        await bench.write(A_RAM_ADDR, oldest)
    pairs.extend(await _read_ram(bench, stored - len(pairs)))
    for _ in range(size // 2 - stored):
        pairs.append(await bench.pop(0))

    payload = []
    for word in pairs:
        payload.extend((None, None) if word is None else (word >> 8, word & 255))
    if size & 1:
        payload.append(await bench.read(engine_base(0) + R_ISR) & 255)

    messages = []
    pos = 0
    for n in counts:
        frame = payload[pos:pos + 1 + n]
        if None not in frame:
            messages.append({"cmd": frame[0], "params": frame[1:]})
        pos += 1 + n
    return messages
