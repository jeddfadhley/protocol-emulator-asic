"""TURNSTILE receiver. Packet RAM holds payload bytes and commit words."""

import os

from pemu import EngineConfig, assemble_file
from pemu.bench import ModelBench
from pemu.model import A_DMA1_ADDR

HERE = os.path.dirname(os.path.abspath(__file__))
ACTIVE = 1 << 5
ERROR = 1 << 6
COMMIT = 0xFFFF


async def setup(bench):
    edges = assemble_file(os.path.join(HERE, "edges.pasm"))
    frames = assemble_file(os.path.join(HERE, "bytes.pasm"))
    guard = assemble_file(os.path.join(HERE, "guard.pasm"))

    await bench.setup(0, edges, 0, EngineConfig(
        in_base=8, jmp_pin=8, timeout=367, crc_init=0x10000 - 40, y=0x10000 - 48))
    await bench.setup(1, frames, 0, EngineConfig(
        pull_thresh=8, crc_out=True, crc_poly=0x0100))
    await bench.setup(2, guard, 0, EngineConfig(
        in_base=8, jmp_pin=8, timeout=33))
    await bench.dma_wide(1, 0, 1024, rx=True)
    await bench.start(0b111)


async def receive(bench, info):
    # Schedule the status snapshot at the end of playback, including the
    # lead, one clock to apply the drive and two for input synchronization.
    # ModelBench.read has a pre-read, snapshot and commit. Measure the
    # duration so any extra clocks *before* the transaction are included.
    # SPI snapshots on the falling edge after the command byte. Count
    # only the seven full periods between its rising edges (ISA 4).
    deadline = bench.cycles + info["clocks"] + 3
    if isinstance(bench, ModelBench):
        start = bench.cycles
        await bench.flags()
        lead = bench.cycles - start - 3
    else:
        lead = 56
    await bench.run(deadline - bench.cycles - lead)
    status = await bench.flags()

    # Let the last K comparison, commit and DMA finish before reading RAM.
    await bench.run(32)
    status |= await bench.flags()
    if status & ERROR:
        raise ValueError("Invalid TURNSTILE capture")
    if status & ACTIVE:
        raise ValueError("TURNSTILE frame still active at capture end")
    count = await bench.read(A_DMA1_ADDR) & 0x3FF
    messages = []
    message = []
    for word in await bench.ram_read(0, count):
        if word == COMMIT:
            messages.append(message)
            message = []
        else:
            message.append(word)
    return messages
