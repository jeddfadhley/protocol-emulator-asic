"""TRIWALK sender hand-in (task f09b).

Engine 0 runs triwalk.pasm at CLKDIV 0 (one tick = one 20 ns sample) and
makes every edge, run length, the class walk, the framing (node, count,
data, CRC, END MARK, gap) and the CRC itself. The host only pushes the
message's values (node, len(data), each data byte, one word each) into the
packet RAM and starts DMA channel 0, which feeds engine 0's TX FIFO.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_DMA0, A_PIN_OE, A_PIN_OUT, dma_word

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "triwalk.pasm"))
    cfg = EngineConfig(
        clkdiv=0,
        out_base=0, out_count=1,      # mov pins writes LINE (pin 0) only
        set_base=0, set_count=0,
        in_base=0,                    # mov pins, ~pins reads LINE back (loopback)
        in_right=True,                # in null, n shifts the ISR right
        pull_thresh=16,               # jmp !osre: OSR not yet fully shifted
        crc_out=True,                 # every out x, 1 feeds the CRC unit
        crc_poly=0x31 << 8,           # CRC-8 poly 0x31, left-justified
        crc_init=0x5A << 8,           # (the firmware presets it per frame too)
    )
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    # LINE idles high: value first with the driver off, then enable it
    await bench.write(A_PIN_OUT, 0x01)
    await bench.write(A_PIN_OE, 0x01)
    # loopback: engine reads of pin 0 see the level the chip drives
    await bench.write(A_CTRL, ctrl(enable=1 << ENGINE, loopback=True, restart=1 << ENGINE))
    await bench.run(4)
    _buf[0] = 0


_buf = [0]


async def send(bench, msg):
    """The message's values go into the packet RAM, and DMA channel 0 feeds
    them to engine 0's TX FIFO at wire speed, so a slow host link cannot
    starve a frame. Writes: RAM_ADDR + (2 + len(data)) RAM_DATA + DMA0
    = len(data) + 4 (limit len(data) + 5). Waiting uses reads only."""
    data = [int(d) & 0xFF for d in msg.get("data", [])]
    words = [int(msg["node"]) & 0x7F, len(data)] + data
    buf = _buf[0]
    _buf[0] = 32 - buf                    # alternate two 32-word buffers
    await bench.ram_write(buf, words)     # the other buffer may still be streaming
    while (await bench.dma_state(0))[1]:  # previous message fully handed to DMA
        pass
    await bench.write(A_DMA0, dma_word(buf, len(words), False))
