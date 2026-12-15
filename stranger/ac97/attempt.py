"""AC'97 controller output (SYNC, SDATA_OUT; BIT_CLK also from the firmware).

ac97_out.pasm on engine 0 sends whole 256-bit frames, fed from the packet
RAM by DMA channel 0. Each frame's contents come from rng: a TAG (codec
ready, slot-valid bits, codec ID), a command address/data pair in slots 1-2
when those are valid, and random 20-bit audio samples in the other valid
slots (invalid slots are zero-stuffed). The decoder's "slot-out-raw"
annotation shows every slot of every frame as hex."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_CLR            # noqa: E402

CLK, SYNC, SDO = 8, 9, 10      # uo_out[0..2]
DIV = 1                        # 2 clocks per tick, 4 per bit: 12.5 MHz BIT_CLK
FRAMES = 6
DECODER = "ac97"
CHANNELS = {"sync": SYNC, "clk": CLK, "out": SDO}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "slot-out-raw"

SLOT_BITS = [16] + [20] * 12


def make_frame(rng):
    """One output frame: the 13 slot values (from rng)."""
    cmd = rng.random() < 0.7                 # slots 1 and 2 go together
    valid = (int(cmd) << 11 | int(cmd) << 10 | rng.getrandbits(10))
    tag = rng.getrandbits(1) << 15 | valid << 3 | rng.getrandbits(2)   # bit 2 reserved = 0
    slots = [tag]
    if cmd:
        read = rng.getrandbits(1)
        addr = rng.randrange(64) << 1        # even register address
        data = 0 if read else rng.getrandbits(16)
        slots += [read << 19 | addr << 12, data << 4]
    else:
        slots += [0, 0]
    for i in range(3, 13):
        slots.append(rng.getrandbits(20) if valid >> (12 - i) & 1 else 0)
    return slots


def frame_words(slots):
    bits = []
    for v, n in zip(slots, SLOT_BITS):
        bits += [(v >> (n - 1 - k)) & 1 for k in range(n)]
    assert len(bits) == 256
    return [int("".join(map(str, bits[i:i + 16])), 2) for i in range(0, 256, 16)]


async def scenario(b, rng):
    frames = [make_frame(rng) for _ in range(FRAMES)]
    words = [w for f in frames for w in frame_words(f)]
    prog = assemble_file(os.path.join(HERE, "ac97_out.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=SDO, out_count=1, side_base=CLK,
                       autopull=True, pull_thresh=16, y=238)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_CLR, (1 << CLK) | (1 << SYNC) | (1 << SDO))   # all idle low
    await b.ram_write(0, words)
    await b.dma(0, 0, len(words))
    await b.start(1)
    await b.run(FRAMES * 256 * 4 + 200)      # engine then stalls with BIT_CLK high
    want = []
    for f in frames:
        want += [f"{f[0]:04x}"] + [f"{v:05x}" for v in f[1:]]
    return want
