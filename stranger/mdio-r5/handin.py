"""MDIO (Clause 22) STA on Chronium: host side.

The firmware (mdio.pasm, engine 0) makes every bit of the frame: preamble,
ST, OP, TA, MDC timing and the open-drain MDIO levels. The host only pushes
the message's fields, one TX FIFO word each: OP (0 = write, 1 = read),
PHYAD, REGAD and, for a write, DATA.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes

HERE = os.path.dirname(os.path.abspath(__file__))

ENGINE = 0
BASE = 0x40              # engine 0 register block
R_STATUS = 0xD
R_FIFO = 0xF
A_CTRL = 0x60
A_PIN_OUT = 0x63
A_PIN_OE = 0x64
A_PC0 = 0x76

MDC_PIN = 8              # uo_out[0]
MDIO_PIN = 0             # uio[0]

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "mdio.pasm"))
    cfg = EngineConfig(clkdiv=1,
                       out_base=MDIO_PIN, out_count=1,
                       set_base=MDIO_PIN, set_count=1,
                       side_base=MDC_PIN)
    # idle levels: MDC low, MDIO data 0 with its driver off (released, pulled up)
    await bench.write(A_PIN_OE, 0)
    await bench.write(A_PIN_OUT, 0)
    for a, v in load_writes(ENGINE, _prog) + config_writes(ENGINE, _prog, 0, cfg):
        await bench.write(a, v)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))
    await bench.run(4)


async def _tx_level(bench):
    return (await bench.read(BASE + R_STATUS, pop=False) >> 5) & 7


async def _push(bench, word):
    while await _tx_level(bench) >= 4:   # reads are free; wait for FIFO room
        pass
    await bench.write(BASE + R_FIFO, word & 0xFFFF)


async def send(bench, msg):
    op = msg["op"]
    if op not in ("read", "write"):
        raise ValueError(f"unknown op {op!r}")
    words = [1 if op == "read" else 0, int(msg["phy"]) & 31, int(msg["reg"]) & 31]
    if op == "write":
        words.append(int(msg["data"]) & 0xFFFF)
    for w in words:
        await _push(bench, w)


async def finish(bench):
    # done when every word is taken and the engine is back at `top` (PC 0),
    # stalled on its pull: the last frame is completely on the wire.
    while True:
        st = await bench.read(BASE + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and st & (1 << 11) and pc == 0:
            return
        await bench.run(16)
