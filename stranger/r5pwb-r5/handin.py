"""PWB transmitter hand-in (round 5, r5pwb).

Firmware pwb_tx.pasm on engine 0 makes every edge on DATA (pin 8, uo_out[0]).
The host only passes the message: per frame one word with the byte count,
then one word per data byte (n + 1 words, limit n + 4).
"""
import os

from pemu import EngineConfig, assemble_file, config_writes, load_writes, ctrl
from pemu.model import A_CTRL, A_PC0, R_STATUS, engine_base

HERE = os.path.dirname(os.path.abspath(__file__))
ENGINE = 0
DATA_PIN = 8          # uo_out[0]
CLKDIV = 49           # 50 clocks per tick = 1 us at 50 MHz

_prog = None


async def setup(bench):
    global _prog
    _prog = assemble_file(os.path.join(HERE, "pwb_tx.pasm"))
    cfg = EngineConfig(clkdiv=CLKDIV, set_base=DATA_PIN, set_count=1,
                       out_base=DATA_PIN, out_count=1, pull_thresh=16)
    await bench.apply(load_writes(ENGINE, _prog, 0))
    await bench.apply(config_writes(ENGINE, _prog, 0, cfg))
    # DATA (pin 8) resets low (reset strap ui_in[7] low) and is always driven:
    # no pin-register writes are needed; the firmware only ever drives it.
    await bench.write(A_CTRL, ctrl(enable=1, restart=1))


async def send(bench, msg):
    words = [len(msg)] + [b & 0xFF for b in msg]
    await bench.send(ENGINE, words)     # polls STATUS (free reads) for FIFO room


async def finish(bench):
    """Return once the engine is back at its first instruction, stalled on
    the next frame's count with an empty FIFO: the last frame's last falling
    edge is out and the 170 us inter-frame low has passed."""
    base = engine_base(ENGINE)
    for _ in range(2_000_000):
        st = await bench.read(base + R_STATUS, pop=False)
        pc = await bench.read(A_PC0, pop=False)
        if pc == 0 and (st >> 11) & 1 and ((st >> 5) & 7) == 0:
            return
        await bench.run(100)
    raise TimeoutError("transmitter did not go idle")
