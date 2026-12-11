"""LFAST transmitter hand-in (TXP on pin 8 = uo_out[0]).

The host only packs the message fields into 16-bit words: a control word
len<<8 | ch<<5 | cts<<4, then the data bytes two per word (first byte high).
It writes them to the packet RAM and starts DMA channel 0, which feeds
engine 0's TX FIFO. The firmware (lfast_tx.pasm) computes the size code,
channel type and bit count, and sends sync, header, payload and sleep bit.

Writes per message: RAM_ADDR + 1 + ceil(len/2) data words + DMA0 =
ceil(len/2) + 3 <= len + 5 (the limit). Reads (polling) are free.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0, A_PIN_CLR, dma_word

HERE = os.path.dirname(os.path.abspath(__file__))
TXP = 8          # engine pin 8 = uo_out[0]
ENGINE = 0
BUF = 0          # packet RAM word address of the frame buffer
PC0 = 0x76


def _program():
    return assemble_file(os.path.join(HERE, "lfast_tx.pasm"))


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(clkdiv=0, out_base=TXP, out_count=1, set_base=TXP, set_count=1,
                       autopull=True, pull_thresh=16)
    await bench.write(A_PIN_CLR, 1 << TXP)        # TXP idles at 0
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_DMA0, 0)                   # channel 0 idle
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _dma_idle(bench):
    """Wait (reads only) until DMA channel 0 has moved every word of the
    previous frame out of the packet RAM, so the buffer can be rewritten."""
    for _ in range(1_000_000):
        v = await bench.read(A_DMA0, pop=False)
        if (v >> 7) & 0xFF == 0:
            return
        await bench.run(20)
    raise TimeoutError("DMA channel 0 never finished")


async def send(bench, msg):
    data = [int(b) & 0xFF for b in msg["data"]]
    n = len(data)
    words = [(n << 8) | (int(msg["ch"]) & 7) << 5 | (int(msg["cts"]) & 1) << 4]
    for i in range(0, n, 2):
        hi = data[i]
        lo = data[i + 1] if i + 1 < n else 0
        words.append(hi << 8 | lo)
    await _dma_idle(bench)
    await bench.ram_write(BUF, words)              # 1 + len(words) writes
    await bench.write(A_DMA0, dma_word(BUF, len(words), False))


async def finish(bench):
    """Return when the last frame is on the wire: the DMA is done, the TX FIFO
    is empty and the engine is back at its first instruction (pull), waiting."""
    await _dma_idle(bench)
    for _ in range(1_000_000):
        st = await bench.read(0x40 + 0xD, pop=False)      # engine 0 STATUS
        pc = await bench.read(PC0, pop=False)
        if pc == 0 and (st >> 5) & 7 == 0 and (st >> 11) & 1:
            return
        await bench.run(20)
    raise TimeoutError("engine never finished")
