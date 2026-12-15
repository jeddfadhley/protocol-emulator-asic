"""PS/2 device-to-host transmitter on Chronium, engine 0.

The firmware (ps2_dev_tx.pasm) makes every Clock pulse, every Data bit and
the parity; the host only pushes the message's bytes, one TX FIFO word per
byte (n writes for an n-byte message, limit n + 4).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
CLKDIV = 199            # tick = 200 clocks = 4 us at 50 MHz
A_CTRL, A_PIN_OUT, A_PIN_OE = 0x60, 0x63, 0x64
A_STATUS, A_FIFO, A_PC0 = 0x40 + 0xD, 0x40 + 0xF, 0x76


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "ps2_dev_tx.pasm"))
    cfg = EngineConfig(clkdiv=CLKDIV, out_base=1, out_count=1, set_base=1, set_count=1,
                       side_base=0, out_right=True, pull_thresh=8, y=1)
    # both lines released, PIN_OUT[1:0] = 0 so a direction write pulls low
    await bench.write(A_PIN_OE, 0)
    await bench.write(A_PIN_OUT, 0)
    await bench.apply(load_writes(ENGINE, prog) + config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    # bus idle (Clock high) well over 50 us before the first start bit
    await bench.run(5000)


async def _tx_level(bench):
    return ((await bench.read(A_STATUS, pop=False)) >> 5) & 7


async def send(bench, msg):
    for b in msg:
        while await _tx_level(bench) >= 4:
            await bench.run(200)
        await bench.write(A_FIFO, b & 0xFF)


async def finish(bench):
    # done when the FIFO is empty and the engine is stalled on its pull (PC 0)
    while True:
        st = await bench.read(A_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and (st >> 11) & 1 and pc == 0:
            return
        await bench.run(500)
