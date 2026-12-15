"""LIRC raw pulse/space transmitter on Chronium (TASK.md). The firmware
(timing_tx.pasm) makes every edge; the host only streams the message's
16-bit values (durations, then gap) into engine 0's TX FIFO."""
import os

from pemu import EngineConfig, assemble_file, config_writes, ctrl, load_writes
from pemu.model import A_CTRL, A_PIN_CLR, R_FIFO, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
IR_PIN = 8          # uo_out[0]


async def setup(bench):
    prog = assemble_file(os.path.join(HERE, "timing_tx.pasm"))
    cfg = EngineConfig(clkdiv=49, side_base=IR_PIN, y=0xFFFC)
    await bench.write(A_PIN_CLR, 1 << IR_PIN)          # idle low (whatever the strap)
    await bench.apply(load_writes(ENGINE, prog) + config_writes(ENGINE, prog, 0, cfg))
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def send(bench, msg):
    words = [int(v) & 0xFFFF for v in msg["durations"]] + [int(msg["gap"]) & 0xFFFF]
    # One FIFO write per value; waiting for room uses only STATUS reads (free).
    # A value can last 65535 us (3.3M clocks), so poll without a count limit.
    st = engine_base(ENGINE) + R_STATUS
    fifo = engine_base(ENGINE) + R_FIFO
    level = 4
    for w in words:
        while level >= 4:
            level = ((await bench.read(st, pop=False)) >> 5) & 7
            if level >= 4:
                await bench.run(200)
        await bench.write(fifo, w)
        level += 1


async def finish(bench):
    # The last gap word is in the OSR/X once the TX FIFO is empty; the
    # engine then stalls on its final pull with the line low.
    st = engine_base(ENGINE) + R_STATUS
    while True:
        s = await bench.read(st, pop=False)
        if ((s >> 5) & 7) == 0 and (s >> 11) & 1:
            return
        await bench.run(500)
