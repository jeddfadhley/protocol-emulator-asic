"""SWD host hand-in for Chronium (Round 5).

The firmware (swd.pasm, engine 0) makes every SWCLK edge and SWDIO bit,
builds the 8-bit request, computes both parities and handles turnaround.
The host only pushes the message's fields into engine 0's TX FIFO:
  reset: [0]
  read:  [1, ap, addr]
  write: [2, ap, addr, data & 0xFFFF, data >> 16]
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
SWDIO, SWCLK = 0, 8
PC0 = 0x76
OPS = {"reset": 0, "read": 1, "write": 2}


def _program():
    prog = assemble_file(os.path.join(HERE, "swd.pasm"))
    # the return addresses are .defines (SET takes no labels): check them
    for label, name in (("top", "P_TOP"), ("idle", "P_IDLE"), ("rd1", "P_RD1"), ("rd2", "P_RD2"),
                        ("wr1", "P_WR1"), ("wr2", "P_WR2"), ("wr3", "P_WR3"), ("wr4", "P_WR4")):
        assert prog.labels[label] == prog.defines[name] < 32, (label, prog.labels[label])
    return prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(clkdiv=0, out_base=SWDIO, out_count=1, set_base=SWDIO, set_count=1,
                       side_base=SWCLK, out_right=True, in_right=True, crc_out=True,
                       crc_poly=0x8000, crc_init=0, pull_thresh=16)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    # idle levels: SWCLK low, SWDIO driven low (written with OE off first)
    await bench.write(A_PIN_OUT, 0)
    await bench.run(2)
    await bench.write(A_PIN_OE, 1 << SWDIO)
    await bench.write(A_CTRL, ctrl(enable=1 << ENGINE, restart=1 << ENGINE))


async def send(bench, msg):
    op = msg["op"]
    words = [OPS[op]]
    if op in ("read", "write"):
        words += [int(msg["ap"]), int(msg["addr"])]
    if op == "write":
        d = int(msg["data"])
        words += [d & 0xFFFF, (d >> 16) & 0xFFFF]
    await bench.send(ENGINE, words)          # pushes only; polls STATUS (reads) for room


async def finish(bench):
    # done when engine 0 is back at its first word, stalled on an empty TX FIFO
    for _ in range(1_000_000):
        st = await bench.status(ENGINE)
        pc = await bench.read(PC0, pop=False)
        if pc == 0 and (st >> 11) & 1 and ((st >> 5) & 7) == 0:
            return
        await bench.run(16)
    raise TimeoutError("SWD engine did not finish")
