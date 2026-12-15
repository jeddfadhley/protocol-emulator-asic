"""Task f10b, ORDINAL-4 sender: host side.

The firmware (f10b.pasm, engine 0) makes all the signalling: the SOF, the
permutation groups of every nibble, the timing, the check byte and the EOF,
and the silence between messages. The host gives each message's values
only: the count of data bytes, the tag and the data bytes, one byte per
word, written to the packet RAM and moved to engine 0's TX FIFO by DMA
channel 0 (so the firmware never waits for the host inside a message).

Host writes per message: RAM_ADDR + (2 + len(data)) RAM_DATA + DMA0
= len(data) + 4, within the limit ceil(payload bits / 8) + 4 = len(data) + 5.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.host import ctrl
from pemu.model import (A_CTRL, A_DMA0, A_MAC_CTRL, A_PIN_OE, A_PIN_OUT, R_STATUS,
                        engine_base)

HERE = os.path.dirname(os.path.abspath(__file__))
WIRES = 0xF                      # Q0..Q3 on pins 0..3, all idle 1
A_PC0 = 0x76
_buf = [0]                       # alternate between two RAM buffers


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "f10b.pasm"))
    cfg = EngineConfig(clkdiv=1, set_base=0, set_count=4, out_base=0, out_count=4)
    await bench.apply(load_writes(0, prog) + config_writes(0, prog, 0, cfg))
    await bench.write(A_MAC_CTRL, 0x4)          # MAC: owner engine 0, enabled
    await bench.write(A_PIN_OUT, WIRES)         # idle levels first, OE off
    await bench.write(A_PIN_OE, WIRES)          # then drive pins 0..3
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(20)                         # engine is now stalled at its pull


async def _dma_idle(bench):
    for _ in range(1_000_000):
        if (await bench.read(A_DMA0, pop=False)) >> 7 & 255 == 0:
            return
    raise TimeoutError("DMA 0 never finished")


async def send(bench, msg):
    data = list(msg.get("data", []))
    words = [len(data), int(msg["tag"]) & 255] + [int(d) & 255 for d in data]
    await _dma_idle(bench)                      # reads only: the previous message is in the FIFO
    addr = _buf[0]
    _buf[0] ^= 64
    await bench.ram_write(addr, words)          # 1 + len(words) writes
    await bench.write(A_DMA0, (addr & 127) | len(words) << 7)   # 1 write: start DMA 0


async def finish(bench):
    """Wait (reads only) until the firmware has sent everything and sits at
    its idle pull again, after the silence that follows the last message."""
    await _dma_idle(bench)
    idle_pc = assemble_file(os.path.join(HERE, "f10b.pasm")).labels["idle"]
    for _ in range(1_000_000):
        st = await bench.read(engine_base(0) + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and pc == idle_pc and st >> 11 & 1:
            return
        await bench.run(200)
    raise TimeoutError("firmware never returned to idle")
