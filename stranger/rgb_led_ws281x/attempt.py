"""WS281x (NeoPixel) controller on PEMU.

Firmware ws281x_tx.pasm makes every bit (high 0.4/0.8 us of a 1.2 us bit)
and the RESET gap after each frame. The host only packs bytes (one per
packet-RAM word, bit 7 = end of frame) and starts a TX DMA, so the stream
never waits for the host. sigrok's rgb_led_ws281x decoder with its default
options (wire order GRB, text #rrggbb) must show one RGB text per LED.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 8                        # uo_out[0]
GAP_Y = 127                    # RESET gap: 1 + 32 * 128 ticks = 82 us
DECODER = "rgb_led_ws281x"
CHANNELS = {"din": PIN}
OPTIONS = {}                   # defaults: wireorder GRB, textorder RGB[W]
SAMPLERATE = 50e6
ANNOTATION = "rgb"


async def scenario(b, rng):
    frames = [[(rng.randrange(256), rng.randrange(256), rng.randrange(256))
               for _ in range(rng.randint(1, 8))] for _ in range(rng.randint(3, 6))]
    words = []
    for leds in frames:
        wire = [c for (r, g, bl) in leds for c in (g, r, bl)]      # GRB on the wire
        for i, c in enumerate(wire):
            words.append(c << 8 | (0x80 if i == len(wire) - 1 else 0))

    prog = assemble_file(os.path.join(os.path.dirname(__file__), "ws281x_tx.pasm"))
    cfg = EngineConfig(clkdiv=0, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
                       y=GAP_Y)
    await b.setup(0, prog, 0, cfg)
    await b.start(1)                          # waits in pull, line low
    await b.ram_write(0, words)
    await b.run(200)                          # some idle low before the first frame
    await b.dma_wide(0, 0, len(words))
    nbits = 8 * len(words)
    await b.run(nbits * 64 + len(frames) * 4200 + 2000)
    return [f"#{r:02x}{g:02x}{bl:02x}" for leds in frames for (r, g, bl) in leds]
