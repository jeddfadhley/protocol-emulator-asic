"""Passive OScan1 monitor. Engine 0 streams complete scan fields into RAM."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA0_ADDR, A_RAM_ADDR, A_RAM_DATA


HERE = os.path.dirname(os.path.abspath(__file__))
POLL_CLOCKS = 65536
RAM_MASK = 1023


async def setup(bench):
    program = assemble_file(os.path.join(HERE, "cjtag.pasm"))
    # With right shifts, 12 activation bits occupy ISR[15:4].
    activation = 0xC | (0x8 << 4) | (0x4 << 8)
    config = EngineConfig(in_base=8, jmp_pin=8, in_right=True, out_right=True,
                          crc_init=activation << 4)
    await bench.setup(0, program, 0, config)
    await bench.write(A_RAM_ADDR, 0)
    await bench.dma_wide(0, 0, 0x7FF, rx=True)
    await bench.start(1)


def _unpack(words):
    # Length comes last, so walk backwards from the final complete scan.
    messages = []
    while words:
        trailer = words.pop()
        reg = "IR" if trailer & 0x8000 else "DR"
        bits = trailer & 0xFF
        tdi = words.pop() >> ((-bits) % 16)  # remove low padding
        for _ in range((bits - 1) // 16):
            tdi = (tdi << 16) | words.pop()
        messages.append({"reg": reg, "bits": bits, "tdi": tdi})
    messages.reverse()
    return messages


async def receive(bench, info):
    # Poll on a clock schedule so SPI reads consume part of each interval.
    # RAM_DATA advances the host pointer independently of RX DMA.
    poll = bench.cycles
    end = poll + info["clocks"]
    cursor = 0
    words = []
    while poll < end:
        poll = min(end, poll + POLL_CLOCKS)
        if bench.cycles < poll:
            await bench.run(poll - bench.cycles)
        head = (await bench.read(A_DMA0_ADDR)) & RAM_MASK
        for _ in range((head - cursor) & RAM_MASK):
            words.append(await bench.read(A_RAM_DATA))
        cursor = head
    return _unpack(words)
