"""XY2-100 transmitter (channel X) on Chronium engine 0.

The host only pushes the 16-bit position word into engine 0's TX FIFO (one
write per message); the firmware (xy2.pasm) makes the clock, the control
bits, SYNC and the even-parity bit.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PIN_CLR, R_FIFO, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0
BASE = engine_base(ENG)
A_PC0 = 0x76


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "xy2.pasm"))
    cfg = EngineConfig(
        clkdiv=0,                    # 1 tick = 1 clock = 20 ns at 50 MHz
        out_base=10, out_count=1,    # DATA on pin 10 (uo_out[2])
        set_base=10, set_count=1,
        side_base=8,                 # CLOCK pin 8, SYNC pin 9 (side-set 2 bits)
        crc_out=True, crc_poly=0x8000, crc_init=0,   # 1-bit parity accumulator
        pull_thresh=16,
    )
    await bench.apply(load_writes(ENG, prog, 0) + config_writes(ENG, prog, 0, cfg))
    # the reset strap may leave uo_out high: start CLOCK/SYNC/DATA low so
    # the firmware's first instruction makes a real rising edge of CLOCK
    await bench.write(A_PIN_CLR, 0x0700)
    await bench.run(20)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    # first instruction raises CLOCK (and SYNC) and waits high for a message
    await bench.run(40)


async def _tx_level(bench):
    return ((await bench.read(BASE + R_STATUS, pop=False)) >> 5) & 7


async def send(bench, msg):
    # reads are free: wait for room in the 4-word TX FIFO, then push 1 word
    while await _tx_level(bench) >= 4:
        await bench.run(20)
    await bench.write(BASE + R_FIFO, int(msg) & 0xFFFF)


async def finish(bench):
    # done when the FIFO is empty and the engine is back at the pull (PC 0),
    # then let the pull's side-set (the frame-ending rising edge) land
    while True:
        if await _tx_level(bench) == 0 and (await bench.read(A_PC0, pop=False)) == 0:
            break
        await bench.run(10)
    await bench.run(40)
