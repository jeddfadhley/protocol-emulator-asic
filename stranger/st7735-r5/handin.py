"""ST7735 4-line serial writer on Chronium engine 0 (firmware: st7735.pasm).

Host words per message: one header word (cmd << 8 | number of parameter
bytes), then the parameter bytes packed two per word, high byte first.
That is 1 + ceil(n / 2) words, within the limit of (1 + n) + 4.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes
from pemu.model import A_CTRL, A_PIN_SET

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
FIFO = 0x40 + 0xF      # engine 0 TX FIFO port
STATUS = 0x40 + 0xD    # engine 0 STATUS
PC0 = 0x76

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "st7735.pasm"))
    cfg = EngineConfig(clkdiv=0,
                       out_base=10, out_count=1,      # SDA
                       set_base=11, set_count=1,      # D/CX
                       side_base=8,                   # CSX (8), SCL (9)
                       autopull=True, pull_thresh=16)
    # CSX high (idle, deselected) before the engine starts.
    await bench.write(A_PIN_SET, 1 << 8)
    await bench.apply(load_writes(ENGINE, _prog))
    await bench.apply(config_writes(ENGINE, _prog, 0, cfg))
    await bench.write(A_CTRL, 1 | 1 << 4)             # enable + restart engine 0
    await bench.run(8)


async def send(bench, msg):
    cmd = int(msg["cmd"]) & 0xFF
    data = [int(b) & 0xFF for b in msg.get("data", [])]
    words = [cmd << 8 | len(data)]
    for i in range(0, len(data), 2):
        hi = data[i]
        lo = data[i + 1] if i + 1 < len(data) else 0
        words.append(hi << 8 | lo)
    # one FIFO write per word; STATUS is read (free) only when the FIFO may
    # be full, so no push is ever dropped
    await bench.send(ENGINE, words)


async def finish(bench):
    # done when the FIFO is empty and the engine is stalled on its `pull`
    # (PC 0) with CSX high again
    while True:
        st = await bench.read(STATUS, pop=False)
        pc = await bench.read(PC0, pop=False)
        if ((st >> 5) & 7) == 0 and pc == 0 and (st >> 11) & 1:
            break
    await bench.run(10)
