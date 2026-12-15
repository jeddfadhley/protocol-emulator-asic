"""Passive PDI receiver. Engine 0 supplies word-aligned message fields."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_FLAGS, A_RAM_ADDR, A_RAM_DATA, DMA_FOREVER

HERE = os.path.dirname(os.path.abspath(__file__))
OPS = ("LDS", "LD", "STS", "ST", "LDCS", "REPEAT", "STCS", "KEY")
RING_MASK = 1023


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "pdi.pasm"))
    assert program.labels["dispatch"] == 64
    # Initialize both halves of CRC as scratch space. Neither shifter feeds it.
    config = EngineConfig(in_base=9, jmp_pin=9, in_right=True, out_right=True,
                          crc32=True)
    await bench.setup(0, program, 0, config)
    await bench.write(A_FLAGS, 0)
    await bench.write(A_RAM_ADDR, 0)
    await bench.dma_wide(0, 0, DMA_FOREVER, rx=True)
    await bench.start(1)


def _message(words):
    def field(size):
        # Each field begins on a word boundary, with any unused high byte zero.
        value = 0
        for shift in range(0, 8 * size, 16):
            value |= next(words) << shift
        return value

    header = next(words)
    op = OPS[(header >> 5) & 7]
    size = (header >> 8) & 15
    msg = {"op": op}
    items = 1
    if op in ("LDS", "STS"):
        asize = header >> 12
        msg.update(asize=asize, dsize=size, addr=field(asize))
    elif op in ("LD", "ST"):
        msg.update(ptr=(header >> 2) & 3, dsize=size)
        items += field(4)  # firmware supplies number of additional items
    elif op in ("LDCS", "STCS"):
        msg["reg"] = header & 15
    elif op == "REPEAT":
        msg["dsize"] = size
    msg["data"] = [field(size) for _ in range(items)]
    return msg


async def receive(bench, info):
    end = bench.cycles + info["clocks"] + 64
    words = []
    while True:
        # A snapshot covers only the words already committed by RX DMA.
        # The host RAM port advances and wraps independently at the same size.
        await bench.run(min(100_000, max(0, end - bench.cycles)))
        finished = bench.cycles >= end
        head = await bench.read(A_DMA0_ADDR) & RING_MASK
        for _ in range((head - len(words)) & RING_MASK):
            words.append(await bench.read(A_RAM_DATA))
        if finished:
            break

    stream = iter(words)
    messages = [_message(stream) for _ in range(info["messages"])]
    if next(stream, None) is not None:
        raise ValueError("extra PDI words")
    return messages
