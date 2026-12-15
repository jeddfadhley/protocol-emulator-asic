"""ORDINAL-4 sender. Each DMA record is a length followed by raw byte pairs."""

import os
import struct

from pemu import EngineConfig, assemble_file
from pemu.model import A_MAC_CTRL, A_PIN_OE, A_PIN_SET


async def setup(bench):
    here = os.path.dirname(os.path.abspath(__file__))
    program = assemble_file(os.path.join(here, "ordinal.pasm"))
    # MOV PC uses offsets within a page. The tables must be page-aligned.
    if (program.labels["high_table"], program.labels["low_table"]) != (64, 128):
        raise ValueError("Misaligned ORDINAL-4 jump table")
    await bench.setup(0, program, 0, EngineConfig(clkdiv=1, set_count=4))
    await bench.write(A_MAC_CTRL, 4)  # Enable the MAC for engine 0.
    await bench.write(A_PIN_SET, 0xF)
    await bench.write(A_PIN_OE, 0xF)
    await bench.start(1)


async def send(bench, msg):
    data = msg["data"]
    payload = bytes([msg["tag"], *data])
    if len(payload) % 2:
        payload += b"\0"  # Fill the unused half of the last RAM word.
    record = [len(data)]
    record.extend(word for (word,) in struct.iter_unpack(">H", payload))
    await bench.ram_write(0, record)
    await bench.dma(0, 0, len(record))
    # Only reuse RAM after DMA has read the entire record. FIFO order
    # preserves the boundary even when the next record arrives early.
    while (await bench.dma_state(0))[1]:
        pass
