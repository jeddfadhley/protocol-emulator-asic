"""QUINTRUN receiver. RAM below 512 is private to the firmware."""
import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_MAC_CTRL, A_DMA1_ADDR


HERE = os.path.dirname(os.path.abspath(__file__))
OUTPUT = 512


async def setup(bench):
    runs = EngineConfig(in_base=8, jmp_pin=8, autopush=True, timeout=264,
                        crc_init=0x10000 - 60, crc_init_x=0x10000 - 219)
    blocks = EngineConfig(out_right=True)
    guard = EngineConfig(in_base=8, jmp_pin=8)
    for engine, (name, config) in enumerate((
        ("runs", runs), ("blocks", blocks), ("guard", guard)
    )):
        program = assemble_file(os.path.join(HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, config)

    # Fixed dot-product coefficients, residues, and GF(5) reciprocals.
    await bench.ram_write(128, [33, 65, 97, 129, 1, 32, 125, 25, 5, 1])
    await bench.ram_write(256, [i % 5 for i in range(45)])
    await bench.ram_write(320, [0, 1, 3, 2, 4])
    await bench.write(A_MAC_CTRL, 0x05)  # enable for engine 1
    await bench.dma(0, 0, 255, rx=True)  # continuous, wraps at 128
    await bench.dma_wide(1, OUTPUT, 1024 - OUTPUT, rx=True)
    await bench.start(0b111)


async def receive(bench, info):
    # Collect the firmware's frame-in-progress flag at the capture boundary.
    # Measure the cost of the same read in the idle lead. End the next read
    # at the end of playback, before the bench extends the last level.
    start = bench.cycles
    await bench.flags()
    cost = bench.cycles - start
    await bench.run(max(0, info["clocks"] - 2 * cost))
    pending = (await bench.flags()) & (1 << 2)

    # Let the synchronizer and any outstanding WAIT timeout finish, so
    # even an invalid transition in the last sample can latch an error.
    await bench.run(320)
    if (await bench.flags()) & 0x80 or pending:
        return [None]  # no specified error encoding, never a valid message

    end = (await bench.read(A_DMA1_ADDR)) & 1023
    words = iter(await bench.ram_read(OUTPUT, end - OUTPUT))
    messages = []
    for length in words:
        messages.append([next(words) for _ in range(length)])
    return messages
