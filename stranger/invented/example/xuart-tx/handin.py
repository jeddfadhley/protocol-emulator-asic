"""Organiser's example transmit hand-in (harness test only): the shipped
uart_tx program on pin 0 (uio[0])."""
import os

from pemu.asm import assemble_file
from pemu.host import EngineConfig

HERE = os.path.dirname(os.path.abspath(__file__))


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "uart_tx.pasm"))
    cfg = EngineConfig(clkdiv=53, out_base=0, set_base=0, set_count=1, out_right=True, x=7)
    await bench.setup(0, prog, 0, cfg)
    await bench.write(0x66, 1)          # PIN_SET: idle high
    await bench.write(0x64, 1)          # PIN_OE: drive uio[0]
    await bench.start(1)


async def send(bench, msg):
    await bench.send(0, [msg])


async def finish(bench):
    await bench.run(432 * 10 * 6)
