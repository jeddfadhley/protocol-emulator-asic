"""cJTAG (IEEE 1149.7, OScan1) probe transmitter on Chronium: host side.

The firmware (cjtag.pasm, engine 0) makes every TCKC and TMSC edge: the
escapes, the activation bits, the OScan1 packets (nTDI inverted on chip,
TMS sequence of the TAP walk generated on chip, TDO bit released).
The host only passes the message's fields: one header word
(len | ir << 8) and the TDI value split into 16-bit words, LSB first.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_PC0, A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
TCKC_PIN = 8        # uo_out[0]
TMSC_PIN = 0        # uio[0]

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "cjtag.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=TMSC_PIN, out_count=1, set_base=TMSC_PIN,
                       set_count=1, side_base=TCKC_PIN, in_base=TMSC_PIN,
                       out_right=True, autopull=True, pull_thresh=16)
    # idle levels: TCKC low, TMSC released (pulled up)
    await bench.apply([(A_PIN_OUT, 0), (A_PIN_OE, 0)])
    await bench.apply(load_writes(ENGINE, _prog, 0))
    await bench.apply(config_writes(ENGINE, _prog, 0, cfg))
    await bench.write(0x60, ctrl(enable=1, restart=1))


async def send(bench, msg):
    n = int(msg["len"])
    v = int(msg["tdi"])
    words = [(n & 0xFF) | (int(msg["ir"]) & 1) << 8]
    words += [(v >> (16 * k)) & 0xFFFF for k in range((n + 15) // 16)]
    await bench.send(ENGINE, words)          # polls STATUS (reads) for FIFO room


async def finish(bench):
    """Return once the engine is back at its header pull with nothing queued."""
    top = _prog.labels["top"]
    for _ in range(100_000):
        st = await bench.status(ENGINE)
        pc = await bench.read(A_PC0, pop=False)
        if (st >> 5) & 7 == 0 and pc == top and st >> 11 & 1:
            return
        await bench.run(20)
    raise TimeoutError("cjtag engine never went idle")
