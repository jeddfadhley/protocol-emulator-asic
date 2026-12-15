"""TESSERA-1 sender (task f16a) for Chronium.

The firmware (tessera_tx.pasm, engine 0) does all of the protocol: the
prefix-code segmentation, the (H, G) widths, SYNC and END, the padding bit,
the CRC-12 (on the engine's CRC unit) and the inter-frame gap.

The host only moves the message's values: per message it writes the bytes
C<<4|L, D0, D1, ... (L = len(data)) packed MSB first into 16-bit words in the
packet RAM and starts DMA channel 0, which feeds them to engine 0's TX FIFO.
Words per message: 1 (RAM_ADDR) + ceil((L+1)/2) (RAM_DATA) + 1 (DMA0)
<= L + 5 = the allowed ceil((4+8L)/8) + 4.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0, A_FLAGS, A_PIN_OE, A_PIN_OUT, A_RAM_ADDR, A_RAM_DATA

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
RAM_BASE = 0


def _prog():
    return assemble_file(os.path.join(HERE, "tessera_tx.pasm"))


async def _wait(bench, cond, what, limit=200_000):
    for _ in range(limit):
        if await cond():
            return
    raise TimeoutError(what)


async def _dma_done(bench):
    _, count = await bench.dma_state(ENGINE)
    return count == 0


async def setup(bench):
    prog = _prog()
    cfg = EngineConfig(clkdiv=1, set_base=0, set_count=1, out_base=0, out_count=1,
                       autopull=True, pull_thresh=16, crc_out=True,
                       crc_poly=0x9A70, crc_init=0x5A50)
    await bench.write(A_PIN_OUT, 0)
    await bench.write(A_PIN_OE, 0)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_PIN_OE, 1)            # LINE (pin 0) driven low: idle
    await bench.write(A_CTRL, ctrl(enable=1 << ENGINE, restart=1 << ENGINE))
    # until the firmware is idle (flag 0) and waiting for a frame
    async def idle():
        return bool(await bench.read(A_FLAGS, pop=False) & 1)
    await _wait(bench, idle, "firmware did not reach idle")


async def send(bench, msg):
    c = int(msg["chan"]) & 15
    data = [int(d) & 255 for d in msg["data"]]
    by = [c << 4 | len(data)] + data
    if len(by) % 2:
        by.append(0)                          # unused: the firmware stops at R-12 bits
    words = [by[i] << 8 | by[i + 1] for i in range(0, len(by), 2)]
    # the previous frame's words must all have left the RAM (reads only)
    await _wait(bench, lambda: _dma_done(bench), "DMA channel 0 never finished")
    await bench.write(A_RAM_ADDR, RAM_BASE)
    for w in words:
        await bench.write(A_RAM_DATA, w)
    await bench.dma(ENGINE, RAM_BASE, len(words))


async def finish(bench):
    # wait (reads only) until every word was taken and the last frame is out
    async def done():
        if not await _dma_done(bench):
            return False
        if (await bench.status(ENGINE) >> 5) & 7:
            return False
        return bool(await bench.read(A_FLAGS, pop=False) & 1)
    await _wait(bench, done, "last frame never finished")
