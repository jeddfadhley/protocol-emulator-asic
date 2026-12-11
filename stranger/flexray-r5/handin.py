"""FlexRay (channel A, 10 Mbit/s) frame transmitter on Chronium.

Engine 0 (flexray_tx.pasm) sends the whole frame on pin 8 (uo_out[0]):
TSS, FSS, BSS, header, payload, frame CRC-24 (on-chip CRC unit), FES and
the DTS of a dynamic frame, then the idle delimiter. Engine 1
(flexray_hcrc.pasm) reads the line back (loopback), computes the 11-bit
header CRC with its own CRC unit and drives those 11 bits on the line.

The host only moves the message's fields: per message it writes the fields
and data bytes into the packet RAM and starts DMA channel 0, which feeds
engine 0's TX FIFO. Words: RAM_ADDR + 2 field words + len(data)/2 data words
+ 2 DMA writes = len(data)/2 + 5, within ceil(payload bits / 8) + 4 =
len(data) + 7.
"""
import os

from pemu import EngineConfig, assemble_file
from pemu.host import config_writes, load_writes, start_writes
from pemu.model import (A_DMA0_ADDR, A_DMA0_COUNT, A_PC0, A_PIN_SET, A_RAM_ADDR, A_RAM_DATA,
                        R_STATUS, engine_base)

HERE = os.path.dirname(os.path.abspath(__file__))
TX_PIN = 8          # uo_out[0]
BUF = 0             # packet RAM address of the message buffer

_tx = None


def _prog(name):
    return assemble_file(os.path.join(HERE, name))


async def setup(bench):
    global _tx
    _tx = _prog("flexray_tx.pasm")
    hc = _prog("flexray_hcrc.pasm")
    # line HIGH (idle) before anything runs
    await bench.write(A_PIN_SET, 1 << TX_PIN)
    cfg0 = EngineConfig(clkdiv=0, out_base=TX_PIN, out_count=1, set_base=TX_PIN, set_count=1,
                        in_base=TX_PIN, crc_in=True, crc_out=True, crc32=True,
                        crc_poly=0x5D6D, crc_poly_x=0xCB00, crc_init=0xFEDC, crc_init_x=0xBA00)
    cfg1 = EngineConfig(clkdiv=0, out_base=TX_PIN, out_count=1, set_base=TX_PIN, set_count=1,
                        in_base=TX_PIN, crc_in=True, crc_poly=0x385 << 5, crc_init=0x01A << 5)
    await bench.apply(load_writes(0, _tx, 0))
    await bench.apply(config_writes(0, _tx, 0, cfg0))
    await bench.apply(load_writes(1, hc, 0))
    await bench.apply(config_writes(1, hc, 0, cfg1))
    # loopback: engine 1 and engine 0 read pin 8 back (nothing external is read)
    await bench.apply(start_writes(0b11, loopback=True))


async def _dma_busy(bench):
    return (await bench.read(A_DMA0_COUNT, pop=False)) & 0x7FF


async def send(bench, msg):
    data = list(msg["data"])
    n = len(data) // 2
    w0 = (msg["ppi"] & 1) << 14 | (msg["nfi"] & 1) << 13 | (msg["sync"] & 1) << 12 \
        | (msg["startup"] & 1) << 11 | (msg["id"] & 0x7FF)
    w1 = n << 9 | (msg["cycle"] & 63) << 3 | (msg["dynamic"] & 1) << 2
    words = [w0, w1] + [data[2 * i] << 8 | data[2 * i + 1] for i in range(n)]
    # the previous message must be entirely in the TX FIFO before its buffer is reused
    while await _dma_busy(bench):
        await bench.run(50)
    await bench.ram_write(BUF, words)
    await bench.write(A_DMA0_ADDR, BUF)
    await bench.write(A_DMA0_COUNT, len(words))


async def finish(bench):
    """Return when the last frame and its idle delimiter are on the wire:
    DMA done, TX FIFO empty, engine 0 stalled at its `pull` for a new frame."""
    pull_pc = _tx.labels["wait_frame"]     # the `pull block` before the TSS
    while True:
        if not await _dma_busy(bench):
            st = await bench.read(engine_base(0) + R_STATUS, pop=False)
            pc = await bench.read(A_PC0, pop=False)
            if (st >> 5) & 7 == 0 and st >> 11 & 1 and pc == pull_pc:
                return
        await bench.run(50)
