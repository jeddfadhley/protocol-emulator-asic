"""OTQ-4 capture and replay. All signal processing runs on Chronium."""

import os

from pemu import EngineConfig, assemble_file
from pemu.bench import ModelBench
from pemu.host import ext_writes
from pemu.model import A_DMA1_ADDR, A_DMA1_COUNT, A_MAC_CTRL, A_RAM_ADDR, A_RAM_DATA

HERE = os.path.dirname(os.path.abspath(__file__))
BUFFER = 256
CAPACITY = 16 * (10 + 2)
ERROR = 1 << 7
DONE = 1 << 3
DELIMITER = 0xFFFF
END = 0xFFFE


async def setup(bench):
    edges = assemble_file(os.path.join(HERE, "edges.pasm"))
    receive = assemble_file(os.path.join(HERE, "receive.pasm"))
    await bench.setup(0, edges, 0, EngineConfig(in_base=8, out_right=True))
    # Hold RX_BIT and RX_CLK at reset zero, masking the SPI pins in MOV PC.
    await bench.apply(ext_writes(0, {0: 0x10}))
    await bench.setup(1, receive, 0, EngineConfig(in_base=8, timeout=31))

    # Constant ROM for firmware's two-nibble XOR and odd parity test.
    table = []
    for prev in range(16):
        for level in range(16):
            mask = prev ^ level
            table.append(8 | (mask & 7) if mask.bit_count() & 1 else 0)
    await bench.ram_write(0, table)
    await bench.write(A_MAC_CTRL, 4 | 1)
    await bench.dma_wide(1, BUFFER, CAPACITY, rx=True)
    await bench.start(3)


async def receive(bench, info):
    # Deliver an end-of-capture strobe. The parallel bus commits on its
    # last clock, including any padding before the write. On SPI only
    # count the 23 complete SCK periods guaranteed before bit 24.
    start = bench.cycles
    await bench.flag_clr(1 << 1)
    elapsed = bench.cycles - start
    lead = elapsed - 1 if isinstance(bench, ModelBench) else 23 * 8
    # The bench drives one clock ahead of sampling, pins pass two flops,
    # and the receiver checks the gap four ticks after its nominal end.
    await bench.run(info["clocks"] + 7 - elapsed - lead)
    await bench.flag_set(1 << 1)
    await bench.run(300)

    if await bench.flags() & ERROR:
        raise ValueError("OTQ-4 capture error")
    size = (await bench.read(A_DMA1_ADDR) & 1023) - BUFFER
    await bench.write(A_DMA1_COUNT, 0)
    await bench.dma_wide(1, BUFFER, size)
    await bench.flag_set(1 << 2)
    await bench.run(240 * size + 64)
    if await bench.flags() & (ERROR | DONE) != DONE:
        raise ValueError("OTQ-4 length or check error")

    # Firmware emits only complete 12-bit words and message delimiters.
    await bench.write(A_RAM_ADDR, 0)
    messages = []
    words = []
    for _ in range(size + 1):
        word = await bench.read(A_RAM_DATA)
        if word == END:
            return messages
        if word == DELIMITER:
            messages.append(words)
            words = []
        else:
            words.append(word)
    raise ValueError("Missing OTQ-4 output terminator")
