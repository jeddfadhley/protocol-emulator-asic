"""SEESAW sender (task f14b) for Chronium.

Engine 0 runs seesaw_tx.pasm at CLKDIV 0 and makes every pulse, gap, the
A/B alternation, the 2-bit symbols, the check byte and the end gap. The
host only hands over the message: the word n (number of bytes) and the n
byte values, through the packet RAM and DMA channel 0 (so the engine never
waits for the host in the middle of a message).

Host words per message: RAM_ADDR + (1 + n) RAM_DATA + DMA0 = n + 3
(the limit is n + 4).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_PIN_OE, A_PIN_CLR, A_CTRL, R_STATUS
from pemu.host import ctrl

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
RAM_BASE = 0          # packet RAM words 0..16 (short-form DMA window 0-127)
A_PC0 = 0x76

_prog = None


def _program():
    global _prog
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "seesaw_tx.pasm"))
    return _prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(
        clkdiv=0,
        set_base=0, set_count=2,          # set pins: bit 0 = A (uio[0]), bit 1 = B (uio[1])
        out_base=0, out_count=2,
        in_right=True,                    # ISR byte moves (see the .pasm)
        pull_thresh=16,                   # OSR "empty" = all 16 bits shifted
        crc_out=True, crc_poly=0x0100,    # rotate-and-xor check on CRC[15:8]
        crc_init=0,
    )
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_PIN_CLR, 0x0003)   # both wires low (idle 0) ...
    await bench.write(A_PIN_OE, 0x0003)    # ... then drive them
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(8)


async def _dma_idle(bench):
    while True:
        _, count = await bench.dma_state(0)
        if count == 0:
            return


async def send(bench, msg):
    data = [int(b) & 0xFF for b in msg]
    # The previous message's words must all have left the RAM before we
    # reuse it and re-arm the channel (reads only: they cost no host words).
    await _dma_idle(bench)
    await bench.ram_write(RAM_BASE, [len(data)] + data)
    await bench.dma(0, RAM_BASE, len(data) + 1)


async def finish(bench):
    # Wait (reads only) until the last message is fully on the wires: DMA
    # done, TX FIFO empty, and the engine back at its first instruction
    # (pull, stalled) after the end-gap idle.
    await _dma_idle(bench)
    while True:
        st = await bench.status(ENGINE)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and pc == 0 and (st >> 11) & 1:
            return
        await bench.run(200)
