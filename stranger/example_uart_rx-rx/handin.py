"""Receive-round example hand-in (written by the organiser, with the shipped
uart_rx program): 8N1 at 115,200 baud on ui_in[0]. The firmware pushes one
word per byte; the host only pops them."""
import os

from pemu.asm import assemble_file
from pemu.host import EngineConfig

HERE = os.path.dirname(os.path.abspath(__file__))
RX_PIN = 8                     # ui_in[0] as an engine input
# 53 clocks per tick, 8 ticks per bit: 117,925 baud, 2.4 % above nominal on
# purpose. uart_rx is ready for the next start bit about 9.9 of ITS bit times
# after the last one; at the nominal divider (53) a sender 2 % fast with no
# idle between bytes starts the next byte before that, and the receiver
# falls further behind with every byte. A receiver a little faster than the
# fastest sender is always ready in time; at the slow end (-2 %) the last
# data bit is then sampled 36 % of a bit early, still inside the bit.
DIV = 52


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "uart_rx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, in_base=RX_PIN, jmp_pin=RX_PIN, in_right=True)
    await bench.setup(0, prog, 0, cfg)
    await bench.start(1)


async def receive(bench, info):
    out = []
    while len(out) < info["messages"]:
        level = ((await bench.status(0)) >> 8) & 7
        if not level:
            await bench.run(1000)          # a byte takes about 4,340 clocks
            continue
        for _ in range(level):
            out.append((await bench.pop(0)) & 0xFF)
    return out
