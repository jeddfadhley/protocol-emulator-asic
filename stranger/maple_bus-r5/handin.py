"""Maple bus frame transmitter on Chronium (round 5 hand-in).

Firmware: maple_tx.pasm on engine 0 makes every edge (start pattern, bits,
checksum, end pattern). The host only copies the message's fields into the
packet RAM and starts DMA channel 0, which feeds the engine's TX FIFO:

    N = len(words), (N << 8 | src), (dst << 8 | cmd), then each data word
    as two 16-bit halves, high half first.

Host writes per message: RAM_ADDR + (3 + 2N) RAM words + DMA0_ADDR + DMA0_COUNT
= 2N + 6, within the limit 4(N + 1) + 4.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))

A_CTRL = 0x60
A_PIN_OUT = 0x63
A_PIN_OE = 0x64
A_RAM_ADDR = 0x68
A_RAM_DATA = 0x69
A_DMA0_ADDR = 0x72
A_DMA0_COUNT = 0x73
A_PC0 = 0x76
E0_STATUS = 0x40 + 0xD

RAM_BASE = 0


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "maple_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, set_base=0, set_count=2, out_base=0, out_count=2,
                       in_right=True, crc_out=True, crc_poly=0x0100, crc_init=0)
    for a, v in load_writes(0, prog, 0) + config_writes(0, prog, 0, cfg):
        await bench.write(a, v)
    # idle high: data first with the drivers off, then enable both lines
    await bench.write(A_PIN_OUT, 0x0003)
    await bench.run(2)
    await bench.write(A_PIN_OE, 0x0003)
    await bench.run(2)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(4)


async def _dma_idle(bench):
    while (await bench.read(A_DMA0_COUNT, pop=False)) & 0x7FF:
        await bench.run(200)


async def send(bench, msg):
    words = [int(w) & 0xFFFFFFFF for w in msg["words"]]
    n = len(words)
    data = [n, (n & 0xFF) << 8 | (msg["src"] & 0xFF), (msg["dst"] & 0xFF) << 8 | (msg["cmd"] & 0xFF)]
    for w in words:
        data += [w >> 16, w & 0xFFFF]
    await _dma_idle(bench)          # the previous message is all in the FIFO
    await bench.write(A_RAM_ADDR, RAM_BASE)
    burst = getattr(bench, "write_burst", None)
    if burst:
        await burst(A_RAM_DATA, data)
    else:
        for d in data:
            await bench.write(A_RAM_DATA, d)
    await bench.write(A_DMA0_ADDR, RAM_BASE)       # TX direction
    await bench.write(A_DMA0_COUNT, len(data))


async def finish(bench):
    await _dma_idle(bench)
    while True:
        st = await bench.read(E0_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        # idle: stalled on the first pull with nothing left to send
        if pc == 0 and (st >> 11) & 1 and ((st >> 5) & 7) == 0:
            if not (await bench.read(A_DMA0_COUNT, pop=False)) & 0x7FF:
                return
        await bench.run(200)
