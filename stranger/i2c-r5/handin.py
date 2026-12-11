"""I2C controller (write transfers) on Chronium: host side.

The firmware (i2c_write.pasm, engine 0) makes every edge. The host only
passes the message's fields: len(data), addr, then each data byte, one
16-bit FIFO word each (len(data) + 2 words, limit len(data) + 5).
"""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
BASE = 0x40            # engine 0's register block
R_STATUS = 0xD
A_PC0 = 0x76
A_PIN_CLR = 0x67

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "i2c_write.pasm"))
    cfg = EngineConfig(clkdiv=19,             # 1 tick = 20 clocks = 400 ns
                       out_base=1, out_count=1,   # SDA = pin 1 (out pindirs)
                       set_base=1, set_count=1,   # SDA = pin 1 (set pindirs)
                       side_base=0)               # SCL = pin 0 (side-set pindirs)
    await bench.apply([(A_PIN_CLR, 0x03)])    # PIN_OUT[1:0] = 0: open drain, lines released (OE = 0)
    await bench.setup(ENGINE, _prog, 0, cfg)
    await bench.start(1 << ENGINE)


async def send(bench, msg):
    data = [int(b) & 0xFF for b in msg["data"]]
    words = [len(data), int(msg["addr"]) & 0x7F] + data
    await bench.send(ENGINE, words)           # polls STATUS (free reads) when the FIFO is full


async def finish(bench):
    # Done when the TX FIFO is empty and the engine is stalled on its first
    # `pull` (PC 0), which it reaches only after the last STOP and tBUF.
    while True:
        st = await bench.read(BASE + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and (st >> 11) & 1 and pc == 0:
            return
        await bench.run(200)
