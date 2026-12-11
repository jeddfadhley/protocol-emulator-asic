"""UART 8N1 transmitter at 115200 bit/s on pin 8 (uo_out[0]), engine 0.

The firmware (uart_tx.pasm) makes every bit; the host only pushes each
message byte, unchanged, as one TX FIFO word (n words for an n-byte message,
limit n + 4) and polls STATUS (reads are free) when the 4-word FIFO is full.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PIN_SET, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
TX_PIN = 8
CLKDIV = 61          # 62 clocks per tick, 7 ticks per bit = 434 clocks

_prog = assemble_file(os.path.join(HERE, "uart_tx.pasm"))


async def setup(bench):
    cfg = EngineConfig(clkdiv=CLKDIV, out_base=TX_PIN, out_count=1,
                       set_base=TX_PIN, set_count=1, out_right=True, x=7)
    await bench.write(A_PIN_SET, 1 << TX_PIN)          # line to mark (idle)
    await bench.apply(load_writes(ENGINE, _prog, 0))
    await bench.apply(config_writes(ENGINE, _prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(1000)                               # > 2 bits of idle mark


async def send(bench, msg):
    # one write per byte; STATUS polls (reads) when the FIFO is full
    await bench.send(ENGINE, [b & 0xFF for b in msg])


async def _status(bench):
    return await bench.read(engine_base(ENGINE) + R_STATUS, pop=False)


async def finish(bench):
    # Return when the FIFO is empty and the engine is stalled on its pull
    # (word 0) again: the last character, stop element included, is out.
    for _ in range(1_000_000):
        s = await _status(bench)
        if (s >> 5) & 7 == 0 and s & 0x801F == 0 and s & (1 << 11):
            break
    await bench.run(500)
