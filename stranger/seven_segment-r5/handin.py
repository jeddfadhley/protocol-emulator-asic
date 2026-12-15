"""seven_segment hand-in: one common-anode 7-segment digit, segments a..g and
DP on uio pins 0..7, driven by engine 0 (seg7.pasm). The host only pushes the
message byte; the firmware inverts it and times show and blank."""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PIN_OE, A_PIN_OUT

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
FIFO = 0x40 + 0xF      # engine 0 TX FIFO port
STATUS = 0x40 + 0xD    # engine 0 STATUS: [4:0] PC, [7:5] TX level, [11] STALLED


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "seg7.pasm"))
    cfg = EngineConfig(clkdiv=999, out_base=0, out_count=8)
    await bench.apply(load_writes(ENGINE, prog, 0))
    await bench.apply(config_writes(ENGINE, prog, 0, cfg))
    # Blank before driving: data high first (pins still released, pulled up),
    # then enable the drivers a clock later, so no line ever goes low.
    await bench.write(A_PIN_OUT, 0x00FF)
    await bench.write(A_PIN_OE, 0x00FF)
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def _status(bench):
    return await bench.read(STATUS, pop=False)


async def send(bench, msg):
    # Wait (reads are free) until the TX FIFO has room, then push the byte: 1 write.
    while ((await _status(bench)) >> 5) & 7 >= 4:
        pass
    await bench.write(FIFO, int(msg) & 0xFF)


async def finish(bench):
    # Done when the engine is stalled on its pull (PC 0) with an empty FIFO:
    # every message has been shown and the lines are back to blank.
    while True:
        s = await _status(bench)
        if (s & 0x1F) == 0 and ((s >> 5) & 7) == 0 and (s >> 11) & 1:
            return
