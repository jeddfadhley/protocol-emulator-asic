"""DALI controller (forward frames) on PEMU, judged by sigrok's "dali" decoder.

Firmware: stranger/dali/dali_tx.pasm (engine 0). Each TX FIFO word is one
forward frame, (address byte << 8) | data byte, sent MSB first after a
start bit, Manchester coded at 1200 bit/s (Te = 20832 clocks at 50 MHz).
The decoder's "raw" annotations show each frame as
"Startbit: 1", "Raw data: <address>", "Raw data: <data>"."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

PIN = 12                       # uo_out[4]
DIV = 650                      # 651 clocks per tick, 32 ticks per half bit (Te)
DECODER = "dali"
CHANNELS = {"dali": PIN}
OPTIONS = {"polarity": "active-low"}   # idle high on the trace
SAMPLERATE = 50e6
ANNOTATION = "raw"

FRAMES = 6
# pull + 17 bits of 64 ticks + nop/set/set + 24 Te gap, with a little margin.
TICKS_PER_FRAME = 1 + 17 * 64 + 3 + 24 * 32 + 4
CLOCKS_PER_FRAME = TICKS_PER_FRAME * (DIV + 1)


async def scenario(b, rng):
    frames = [(rng.randrange(256), rng.randrange(256)) for _ in range(FRAMES)]
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "dali_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN,
                       set_count=1, out_right=False)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << PIN)      # the line idles high
    await b.start(1)
    # The pin rises from its reset level (low) at PIN_SET; the decoder takes
    # that edge as the start of a frame and only resets after 2.5 Te of idle
    # high. Idle 8 Te before the first frame (DALI also wants the bus idle).
    await b.run(8 * 32 * (DIV + 1))
    want = []
    for addr, data in frames:
        # One frame per FIFO word; the host waits a frame time between words
        # instead of polling STATUS through a 26 ms frame.
        await b.push(0, (addr << 8) | data)
        await b.run(CLOCKS_PER_FRAME)
        want += ["Startbit: 1", f"Raw data: {addr:02X}", f"Raw data: {data:02X}"]
    await b.run(CLOCKS_PER_FRAME // 4)       # idle tail after the last frame
    return want
