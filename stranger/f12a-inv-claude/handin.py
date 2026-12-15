"""Task f12a: send ABACUS frames from Chronium engine 0.

The firmware (abacus_tx.pasm) makes every run, the count digit, the base-4
digits, the check value and the framing. The host only gives the message:
per message it writes the word N (the number of channels) and the N values
into the packet RAM and starts DMA channel 0, which keeps engine 0's TX FIFO
fed at wire speed. Host words per message: RAM_ADDR + (N + 1) data + DMA0
= N + 3, within the limit 2N + 4.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))

A_CTRL = 0x60
A_PIN_OUT = 0x63
A_PIN_OE = 0x64
A_DMA0 = 0x6A


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "abacus_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=0, out_count=1, set_base=0, set_count=1)
    await bench.apply(load_writes(0, prog, 0) + config_writes(0, prog, 0, cfg))
    await bench.write(A_PIN_OUT, 0)          # LINE idles low
    await bench.write(A_PIN_OE, 1)           # drive uio[0]
    await bench.write(A_DMA0, 0)             # DMA channel 0 idle
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(4)


async def _dma_idle(bench):
    # reads are free; wait until channel 0 has moved the previous message
    # into the FIFO, so its RAM words can be reused
    while True:
        v = await bench.read(A_DMA0, pop=False)
        if (v >> 7) & 255 == 0:
            return
        await bench.run(50)


async def send(bench, msg):
    vals = [int(v) & 0xFFFF for v in msg]
    await _dma_idle(bench)
    await bench.ram_write(0, [len(vals)] + vals)          # 1 + N + 1 words
    await bench.write(A_DMA0, (0 & 127) | (len(vals) + 1) << 7)   # 1 word


async def finish(bench):
    await _dma_idle(bench)
