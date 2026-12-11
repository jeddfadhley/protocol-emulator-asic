"""SDA 2506-5 erase/write controller on Chronium (engine 0).

The host only passes the message's fields: op (0 = write, 1 = erase), the
data byte (writes only) and the address, one FIFO word each. The firmware
(sda2506.pasm) adds the control bit, shifts LSB first, sets the mode select,
and times CE and the 10 ms programming pulse.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))
ENG_BASE = 0x40
STATUS = ENG_BASE + 0xD
FIFO = ENG_BASE + 0xF
PIN_OUT = 0x63
CTRL = 0x60

CLK, DATA, CE = 8, 9, 10


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "sda2506.pasm"))
    cfg = EngineConfig(clkdiv=49, out_base=DATA, out_count=1, set_base=CE, set_count=1,
                       side_base=CLK, out_right=True)
    for a, v in load_writes(0, prog) + config_writes(0, prog, 0, cfg):
        await bench.write(a, v)
    await bench.write(PIN_OUT, 1 << CE)          # idle: CE high, CLK low, DATA low
    await bench.write(CTRL, ctrl(enable=1, restart=1))
    await bench.run(500)                         # 10 us of idle with CE high


async def _tx_level(bench):
    return (await bench.read(STATUS, pop=False) >> 5) & 7


async def send(bench, msg):
    if msg["op"] == "write":
        words = [0, msg["data"] & 0xFF, msg["addr"] & 0x7F]
    elif msg["op"] == "erase":
        words = [1, msg["addr"] & 0x7F]
    else:
        raise ValueError(msg)
    while await _tx_level(bench) > 4 - len(words):
        await bench.run(2000)
    for w in words:
        await bench.write(FIFO, w)


async def finish(bench):
    # done when the TX FIFO is empty and the engine stalls on its first pull
    while True:
        st = await bench.read(STATUS, pop=False)
        if ((st >> 5) & 7) == 0 and st & (1 << 11) and (st & 0x1F) == 0 and not st & 0x8000:
            return
        await bench.run(2000)
