"""SDA 2506-5 (Siemens serial EEPROM) controller on PEMU.

Engine 0 runs sda2506_ctrl.pasm, which makes every CLK, DATA and CE edge.
The host only packs each random command into the two FIFO words the program
takes (the 16 command bits, then the DATA level for the CE edge).

Commands are random writes (address, data), erases (address) and reads
(address). The decoder's "cmd" annotations are "Write to AA: DD",
"Erase: AA" and "read"."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

CLK, CE, DATA = 8, 9, 10      # uo_out[0], uo_out[1], uo_out[2]
DIV = 9                       # 10 clocks per tick, 8 ticks per bit: 625 kbit/s
DECODER = "sda2506"
CHANNELS = {"clk": CLK, "d": DATA, "ce": CE}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "cmd"
N_CMDS = 24
TICKS_PER_CMD = 2 + 16 * 8 + 4 + 4 + 8 + 8 + 4


def encode(kind, addr, data):
    """The two words the firmware takes for one command."""
    cb = 0 if kind == "read" else 1
    word = (data & 0xFF) | (addr & 0x7F) << 8 | cb << 15
    return [word, 1 if kind == "erase" else 0]


async def scenario(b, rng):
    prog = assemble_file(os.path.join(HERE, "sda2506_ctrl.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=DATA, out_count=1, side_base=CLK,
                       out_right=True)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << CE)        # CE idles high, CLK and DATA low
    await b.start(1)

    words, want = [], []
    for _ in range(N_CMDS):
        kind = rng.choice(["write", "write", "erase", "read"])
        addr = rng.randrange(128)
        data = rng.randrange(256) if kind == "write" else 0
        words += encode(kind, addr, data)
        if kind == "write":
            want.append(f"Write to {addr:02X}: {data:02X}")
        elif kind == "erase":
            want.append(f"Erase: {addr:02X}")
        else:
            want.append("read")
    await b.send(0, words)
    await b.run(3 * TICKS_PER_CMD * (DIV + 1))   # the last commands still queued
    return want
