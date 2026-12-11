"""SAE J1850 VPW transmitter (1x, 3-byte header, CRC) on Chronium engine 0.

The firmware (j1850_tx.pasm) makes every symbol, the SOF, EOF/IFS and the
CRC (with the engine's CRC unit). The host only passes the message: one word
with the number of bytes, then one word per byte.
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PIN_CLR, A_PC0, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
BUS_PIN = 8          # uo_out[0]
CLKDIV = 199         # one tick = 200 clocks = 4 us at 50 MHz

_prog = None


def _program():
    global _prog
    if _prog is None:
        _prog = assemble_file(os.path.join(HERE, "j1850_tx.pasm"))
    return _prog


async def setup(bench):
    prog = _program()
    cfg = EngineConfig(
        clkdiv=CLKDIV,
        out_base=BUS_PIN, out_count=1,
        set_base=BUS_PIN, set_count=1,
        pull_thresh=8,                 # `jmp !osre`: 8 bits of a byte sent
        crc_out=True,                  # every `out x, 1` feeds the CRC
        crc_poly=0x1D << 8,            # CRC-8 0x1D, left-justified
        crc_init=0xFF00,
    )
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_PIN_CLR, 1 << BUS_PIN)        # bus passive (low)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def send(bench, msg):
    words = [len(msg)] + [int(b) & 0xFF for b in msg]
    await bench.send(ENGINE, words)                   # polls TX FIFO space (reads are free)


async def finish(bench):
    """Return once the engine has sent every word and is back at the idle
    `pull` (EOF and IFS are then already on the wire)."""
    idle_pc = 3          # the idle `pull block` (4th instruction, origin 0)
    base = engine_base(ENGINE)
    for _ in range(2_000_000):
        st = await bench.read(base + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if ((st >> 5) & 7) == 0 and pc == idle_pc and (st >> 11) & 1:
            return
        await bench.run(500)
    raise TimeoutError("transmitter did not finish")
