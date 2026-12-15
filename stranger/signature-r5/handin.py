"""Signature-analysis stimulus (START/STOP/CLOCK/DATA) on Chronium, engine 0.

The host only passes the message fields: the bit count N, then the data
bytes packed two per 16-bit word (first byte in the high half). The firmware
(sig.pasm) makes every edge.
"""
import os

from pemu import EngineConfig, assemble_file

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
FIFO = 0x40 + 0xF          # engine 0 TX FIFO port
STATUS = 0x40 + 0xD
PIN_CLR = 0x67
CTRL = 0x60
PINS = 0x0F00              # pins 8-11: START, STOP, CLOCK, DATA


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "sig.pasm"))
    cfg = EngineConfig(clkdiv=0,
                       out_base=11, out_count=1,
                       set_base=8, set_count=2,
                       side_base=10,
                       autopull=True, pull_thresh=16)
    await bench.write(PIN_CLR, PINS)        # all four low (they are, unless strapped high)
    await bench.setup(ENGINE, prog, 0, cfg)
    await bench.write(CTRL, 1 | 1 << 4)     # enable + restart engine 0


async def send(bench, msg):
    n = int(msg["bits"])
    data = [int(b) & 0xFF for b in msg["data"]][:(n + 7) // 8]
    if len(data) % 2:
        data.append(0)
    words = [n] + [data[i] << 8 | data[i + 1] for i in range(0, len(data), 2)]
    await bench.send(ENGINE, words)         # polls STATUS (reads) for FIFO room


async def finish(bench):
    # done when the TX FIFO is empty and the engine is stalled on its header
    # pull (PC 0), i.e. the last closing sequence has run. Reads only.
    while True:
        s = await bench.read(STATUS, pop=False)
        if (s >> 5) & 7 == 0 and s & 0x1F == 0 and not s >> 15 & 1 and s >> 11 & 1:
            return
        await bench.run(50)
