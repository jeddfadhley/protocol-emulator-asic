"""NEC infrared remote transmitter on PEMU, judged by sigrok's ir_nec decoder.

Firmware: nec_tx.pasm (engine 0) makes every edge of the frame: leader,
32 bits LSB first (addr, ~addr, cmd, ~cmd; the inverted bytes are computed
on chip), stop mark, inter-frame gap, and NEC repeat codes. The host only
sets the pin's idle level, pushes one word (addr | cmd << 8) per frame, and
raises event flag 0 to ask for a repeat code.

Clock: the chip runs at CLK (1 MHz here, so the Python model can simulate
the ~100 ms frames in reasonable time). The firmware counts in ticks of
T/16 (T = 562.5 us); at 50 MHz the same program runs with CLKDIV = 1757.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_FLAGS, A_PIN_SET   # noqa: E402

CLK = 1_000_000                # chip clock (= samples per second)
PIN = 8                        # uo_out[0]
DIV = round(CLK * 562.5e-6 / 16) - 1   # one tick = 1/16 of the NEC unit
IDLE_PC = 1                    # the program's `wait 1 flag 0`

DECODER = "ir_nec"
CHANNELS = {"ir": PIN}
OPTIONS = {"polarity": "active-low"}
SAMPLERATE = float(CLK)
ANNOTATION = "cmd"

FIELDS = []                    # every "fields" row text, for a fuller self-check


async def _wait_idle(b):
    """Until engine 0 waits at `idle` with an empty TX FIFO (the gap after
    the last transmission is over)."""
    while True:
        s = await b.status(0)
        pc = (s & 31) | ((s >> 15) & 1) << 5
        if pc == IDLE_PC and (s >> 5) & 7 == 0 and (s >> 11) & 1:
            return
        await b.run(500)


async def scenario(b, rng):
    FIELDS.clear()
    prog = assemble_file(os.path.join(HERE, "nec_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, set_base=PIN, set_count=1, out_right=True, in_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << PIN)      # the line idles high (no IR)
    await b.start(1)

    want = []
    for _ in range(8):
        addr, cmd = rng.randrange(256), rng.randrange(256)
        await b.send(0, [addr | cmd << 8])
        want.append(f"Command: 0x{cmd:02X}")
        FIELDS.extend(["Leader code", f"Address: 0x{addr:02X}",
                       f"Address#: 0x{addr ^ 0xFF:02X}", f"Command: 0x{cmd:02X}",
                       f"Command#: 0x{cmd ^ 0xFF:02X}"])
        for _ in range(rng.choice([0, 0, 1, 2])):   # the button held down
            await _wait_idle(b)
            await b.flag_set(1)                     # firmware sends a repeat code
            while await b.read(A_FLAGS, pop=False) & 1:
                await b.run(100)
            FIELDS.append("Repeat code")
    await _wait_idle(b)                     # last frame and its gap are out
    await b.run(1000)
    return want
