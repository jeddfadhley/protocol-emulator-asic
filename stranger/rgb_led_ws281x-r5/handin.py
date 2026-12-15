"""WS2812B (800 kHz) LED string transmitter on Chronium, engine 0, DIN = pin 8.

The host only moves the message's fields: per message it writes the pixel
count - 1 and then each pixel's r, g, b (one byte per word, in message order)
into the packet RAM and starts DMA channel 0 for that many words. The
firmware (ws2812b.pasm) reorders to G, R, B, makes every bit's timing and
the RESET gap.

Host writes per message: RAM_ADDR + (1 + 3 n) data words + DMA0_COUNT
= 3 n + 3, limit ceil(24 n / 8) + 4 = 3 n + 4.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import (A_DMA0_ADDR, A_DMA0_COUNT, A_PC0, A_PIN_CLR, A_RAM_ADDR, A_RAM_DATA,
                        R_STATUS, engine_base)

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = 8
RAM_SIZE = 1024
_state = {"ptr": 0}


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "ws2812b.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=PIN, out_count=1, set_base=PIN, set_count=1)
    await bench.write(A_PIN_CLR, 1 << PIN)            # DIN idles low
    await bench.apply(load_writes(0, prog, 0))
    await bench.apply(config_writes(0, prog, 0, cfg))
    await bench.write(A_DMA0_COUNT, 0)                # channel 0 idle, TX, from word 0
    await bench.write(A_DMA0_ADDR, 0)
    await bench.write(A_RAM_ADDR, 0)
    _state["ptr"] = 0
    await bench.start(1)


async def _dma_idle(bench):
    while (await bench.read(A_DMA0_COUNT, pop=False)) & 0x7FF:
        await bench.run(32)


async def send(bench, msg):
    words = [len(msg) - 1]
    for r, g, b in msg:
        words += [r & 0xFF, g & 0xFF, b & 0xFF]
    await _dma_idle(bench)                            # the previous frame has left the RAM
    ptr = _state["ptr"]
    await bench.write(A_RAM_ADDR, ptr)
    for w in words:
        await bench.write(A_RAM_DATA, w)
    await bench.write(A_DMA0_COUNT, len(words))       # DMA ADDR is already at ptr
    _state["ptr"] = (ptr + len(words)) % RAM_SIZE


async def finish(bench):
    await _dma_idle(bench)
    st = engine_base(0) + R_STATUS
    while True:
        s = await bench.read(st, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (s >> 5) & 7 == 0 and s >> 11 & 1 and pc == 0:   # all pulled, RESET done, waiting
            return
        await bench.run(64)
