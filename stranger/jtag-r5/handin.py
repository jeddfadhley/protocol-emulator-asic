"""JTAG test bus controller hand-in: host side.

The firmware (jtag.pasm, engine 0) makes every TCK/TMS/TDI edge. The host
only passes the message fields: one header word n | (IR << 9), then the TDI
value split into 16-bit words, least significant word first.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PC0, A_PIN_CLR, A_PIN_OE, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENG = 0
TCK, TMS, TDI = 8, 9, 10

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "jtag.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=TDI, out_count=1, set_base=TMS, set_count=0,
                       side_base=TCK, out_right=True, autopull=True, pull_thresh=16)
    # idle levels: TCK, TMS, TDI low (undo a high reset strap); TDO (uio 0) never driven
    await bench.write(A_PIN_OE, 0)
    await bench.write(A_PIN_CLR, (1 << TCK) | (1 << TMS) | (1 << TDI))
    await bench.apply(load_writes(ENG, _prog, 0))
    await bench.apply(config_writes(ENG, _prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def send(bench, msg):
    n = int(msg["bits"])
    v = int(msg["tdi"])
    ir = 1 if msg["reg"] == "IR" else 0
    words = [n | ir << 9] + [(v >> (16 * k)) & 0xFFFF for k in range((n + 15) // 16)]
    await bench.send(ENG, words)      # polls STATUS (reads) for FIFO room


async def finish(bench):
    # wait (reads only) until the TX FIFO is empty and the engine is back at
    # `main`, stalled for the next header with TCK low
    main = _prog.labels["main"]
    base = engine_base(ENG)
    for _ in range(100_000):
        st = await bench.read(base + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and pc == main and (st >> 11) & 1:
            return
        await bench.run(20)
    raise TimeoutError("engine did not finish")
