"""Test fixture only (not a round hand-in): the receive round's organiser
example (stranger/example_uart_rx-rx, its uart_rx.pasm unchanged) moved to
ui_in[1] (JC1) and changed to the real-signal API, where `info` does not
give the number of messages: it drains the FIFO until the signal's clocks
have passed."""
import os

from pemu.asm import assemble_file
from pemu.host import EngineConfig

HERE = os.path.dirname(os.path.abspath(__file__))
PASM = os.path.join(HERE, "..", "..", "example_uart_rx-rx", "uart_rx.pasm")
RX_PIN = 9                     # ui_in[1] as an engine input
DIV = 52


async def setup(bench):
    prog = assemble_file(PASM)
    cfg = EngineConfig(clkdiv=DIV, in_base=RX_PIN, jmp_pin=RX_PIN, in_right=True)
    await bench.setup(0, prog, 0, cfg)
    await bench.start(1)


async def receive(bench, info):
    out, t = [], 0
    while t < info["clocks"] + 20_000:
        level = ((await bench.status(0)) >> 8) & 7
        for _ in range(level):
            out.append((await bench.pop(0)) & 0xFF)
        await bench.run(4000)
        t += 4000
    return out
