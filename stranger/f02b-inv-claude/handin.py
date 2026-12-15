"""RATIOSTROBE (f02b) sender hand-in.

The host only loads/configures the firmware and, per message, pushes the
word count n followed by the n words (n + 1 FIFO writes). H = n - 1, the
digit split, the CHECK, all slot/pulse timing and the inter-frame gap are
computed by the firmware (ratiostrobe.pasm).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
A_PC0 = 0x76
IDLE_PC = 0          # address of the idle `pull block`


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "ratiostrobe.pasm"))
    cfg = EngineConfig(
        clkdiv=1,                 # one tick = 2 clocks
        side_base=0,              # side-set: STB on pin 0
        set_base=1, set_count=1,  # set pins: DAT on pin 1
        pull_thresh=12,           # `jmp !osre`: 12 digit bits consumed per value
        crc_out=True,             # every `out _, 1` steps the CRC
        crc_poly=0x0010,          # 12-bit left-justified rotate with XOR-in
        crc_init=0,
        crc_init_x=0x5A30,        # CHECK seed 0x5A3 << 4, kept in CRC H
    )
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_PIN_OUT, 0)
    await bench.write(A_PIN_OE, 0b11)
    await bench.write(A_CTRL, ctrl(enable=1 << ENGINE, restart=1 << ENGINE))
    await bench.run(8)


async def send(bench, msg):
    words = [int(w) & 0xFFF for w in msg]
    await bench.send(ENGINE, [len(words)] + words)


async def finish(bench):
    # Reads only: wait until the TX FIFO is empty and the engine is back at
    # its idle pull (the last frame and its gap are done).
    while True:
        st = await bench.status(ENGINE)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and pc == IDLE_PC:
            return
        await bench.run(500)
