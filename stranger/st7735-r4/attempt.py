"""ST7735 (Sitronix TFT controller) 4-wire serial writes from PEMU.

Firmware st7735_tx.pasm (engine 0) drives CS#, CLK, MOSI and D/C. The host
only packs each byte with its D/C bit into a FIFO word: (dc << 15) | (byte << 7).

The scenario sends rng-chosen commands (half from the ST7735 command set,
half any byte 0-255), each followed by an rng-chosen number of parameter
bytes (D/C high). The checked annotation class is "description": the
decoder emits a command's description when the NEXT command byte arrives,
so the session ends with one extra NOP command (0x00) that flushes the last
real command; the NOP's own description is never emitted and is not
expected.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

CS, CLK, MOSI, DC = 8, 9, 10, 11             # uo_out[0..3]
DIV = 1                                      # 2 clocks per tick, CLK = 12.5 MHz
DECODER = "st7735"
CHANNELS = {"cs": CS, "clk": CLK, "mosi": MOSI, "dc": DC}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "description"

MAX_DATA_LEN = 128

# The ST7735 command set (datasheet names) as the decoder describes it.
NAMES = {
    0x00: ("NOP", "No operation"),
    0x01: ("SWRESET", "Software reset"),
    0x04: ("RDDID", "Read display ID"),
    0x09: ("RDDST", "Read display status"),
    0x10: ("SLPIN", "Sleep in & booster off"),
    0x11: ("SLPOUT", "Sleep out & booster on"),
    0x12: ("PTLON", "Partial mode on"),
    0x13: ("NORON", "Partial off (normal)"),
    0x20: ("INVOFF", "Display inversion off"),
    0x21: ("INVON", "Display inversion on"),
    0x28: ("DISPOFF", "Display off"),
    0x29: ("DISPON", "Display on"),
    0x2A: ("CASET", "Column address set"),
    0x2B: ("RASET", "Row address set"),
    0x2C: ("RAMWR", "Memory write"),
    0x2E: ("RAMRD", "Memory read"),
    0x30: ("PTLAR", "Partial start/end address set"),
    0x36: ("MADCTL", "Memory data address control"),
    0x3A: ("COLMOD", "Interface pixel format"),
    0xB1: ("FRMCTR1", "Frame rate control (in normal mode / full colors)"),
    0xB2: ("FRMCTR2", "Frame rate control (in idle mode / 8-colors)"),
    0xB3: ("FRMCTR3", "Frame rate control (in partial mode / full colors) "),
    0xB4: ("INVCTR", "Display inversion control"),
    0xB6: ("DISSET5", "Display function set 5"),
    0xC0: ("PWCTR1", "Power control 1"),
    0xC1: ("PWCTR2", "Power control 2"),
    0xC2: ("PWCTR3", "Power control 3"),
    0xC3: ("PWCTR4", "Power control 4"),
    0xC4: ("PWCTR5", "Power control 5"),
    0xC5: ("VMCTR1", "VCOM control 1"),
    0xDA: ("RDID1", "Read ID1"),
    0xDB: ("RDID2", "Read ID2"),
    0xDC: ("RDID3", "Read ID3"),
    0xDD: ("RDID4", "Read ID4"),
    0xFC: ("PWCTR6", "Power control 6"),
    0xE0: ("GMCTRP1", "Gamma '+'polarity correction characteristics setting"),
    0xE1: ("GMCTRN1", "Gamma '-'polarity correction characteristics setting"),
}


def describe(cmd, data):
    """What the decoder's description row shows for one command + params."""
    if cmd in NAMES:
        name, desc = NAMES[cmd]
        return f"{name}: {desc}"
    data = data[:MAX_DATA_LEN]               # the decoder keeps at most 128
    dots = ""
    if len(data) == MAX_DATA_LEN:
        data, dots = data[:-1], "..."
    s = " ".join(f"{b:02X}" for b in data) if data else "(none)"
    return f"Unknown command: {cmd:02X}. Data: {s}{dots}"


def word(dc, byte):
    return (dc << 15) | (byte << 7)


async def scenario(b, rng):
    msgs = []
    for i in range(14):
        if rng.random() < 0.5:
            cmd = rng.choice(sorted(NAMES))
        else:
            cmd = rng.randrange(256)
        n = rng.randrange(0, 7)
        if i == 7:
            n = rng.randrange(126, 132)       # one long parameter run
        msgs.append((cmd, [rng.randrange(256) for _ in range(n)]))

    prog = assemble_file(os.path.join(os.path.dirname(__file__), "st7735_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=MOSI, out_count=2, side_base=CS)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << CS)        # CS# idles high
    await b.start(1)
    await b.run(20)

    words = []
    for cmd, data in msgs:
        words.append(word(0, cmd))
        words += [word(1, v) for v in data]
    words.append(word(0, 0x00))              # NOP: flushes the last description
    await b.send(0, words)
    await b.run(6 * 40 * (DIV + 1))          # let the FIFO and last byte drain
    return [describe(c, d) for c, d in msgs]
