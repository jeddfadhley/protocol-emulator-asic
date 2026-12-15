"""PLAID sender (task f12b) for Chronium: engine 0 runs plaid_tx.pasm.

The host only pushes the message's values: C (the number of channels, i.e.
the message's length) and then the C channel values, one FIFO word each.
All signalling, framing, row/column parity and timing come from the firmware.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_MAC_CTRL, A_PIN_OE, A_PIN_OUT, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0


def _program():
    prog = assemble_file(os.path.join(HERE, "plaid_tx.pasm"))
    # the prep-routine addresses used by `set x, E_*` must match the labels
    for name, label in (("E_D", "D"), ("E_P", "P"), ("E_R", "R"), ("E_END", "END")):
        assert prog.defines[name] == prog.labels[label], (name, prog.labels[label])
    assert len(prog) <= 64
    return prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(clkdiv=0, out_base=1, out_count=1, set_base=1, set_count=1,
                       side_base=0, pull_thresh=16, crc_out=True, crc_poly=0x8000)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_MAC_CTRL, ENGINE | 1 << 2)        # MAC: owner engine 0, EN
    await bench.write(A_PIN_OUT, 0)                       # CLK, DAT idle 0
    await bench.write(A_PIN_OE, 0b11)                     # drive uio[0], uio[1]
    await bench.write(A_CTRL, ctrl(enable=1 << ENGINE, restart=1 << ENGINE))
    await bench.run(16)


async def send(bench, msg):
    vals = [int(v) & 0xFFF for v in msg]
    # bench.send polls STATUS (reads) for TX FIFO room; one write per word
    await bench.send(ENGINE, [len(vals)] + vals)


async def finish(bench):
    # wait until the engine has taken every word and is back waiting for data
    for _ in range(100_000):
        st = await bench.read(engine_base(ENGINE) + R_STATUS, pop=False)
        if (st >> 5) & 7 == 0 and st & (1 << 11):        # TX FIFO empty, stalled (pull)
            return
        await bench.run(200)
