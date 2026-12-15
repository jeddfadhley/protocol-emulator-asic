"""QUARUN receiver. Packet RAM contains payload bytes and frame terminators."""

import os

from pemu import EngineConfig, assemble_file
from pemu.model import A_DMA1_ADDR


_HERE = os.path.dirname(os.path.abspath(__file__))
_INVALID = 1 << 7
_END = 0xFFFF


async def setup(bench):
    configs = (
        ("runs", EngineConfig(in_base=8, jmp_pin=8, timeout=553,
                              x=(-41 & 0xFFFF), crc_init=(-48 & 0xFFFF))),
        ("frame", EngineConfig(jmp_pin=8, timeout=590, crc_in=True, crc_poly=0x2F00)),
        ("guard", EngineConfig(in_base=8, timeout=0)),
    )
    for engine, (name, config) in enumerate(configs):
        program = assemble_file(os.path.join(_HERE, name + ".pasm"))
        await bench.setup(engine, program, 0, config)
    await bench.dma_wide(1, 0, 1023, rx=True)
    await bench.flag_set(1 << 5)  # idle until the first rise
    await bench.start(0b111)


async def receive(bench, info):
    # Playback holds the last level. Allow the idle test or a timeout,
    # the input synchronizer and the last transfer to complete.
    await bench.run(info["clocks"] + 650)
    if await bench.flags() & _INVALID:
        return []

    count = (await bench.read(A_DMA1_ADDR, pop=False)) & 1023
    messages = []
    payload = []
    for word in await bench.ram_read(0, count):
        if word == _END:
            messages.append(payload)
            payload = []
        else:
            payload.append(word)
    return messages
