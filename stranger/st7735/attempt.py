"""ST7735 (4-wire SPI + DC) controller on PEMU engine 0.

Firmware st7735_tx.pasm makes CLK and CS# with side-set, MOSI with `out`,
DC with `set`. The host only pushes one FIFO word per byte:
bit 15 = DC, bits 14..7 = the byte, bit 6 = "another byte follows while
CS# stays low". Transactions are random commands (0x00-0xFF) with random
data, sometimes several commands under one CS# low.

The checked class is "description": one text per command, emitted by the
decoder when the next command byte arrives. A final NOP command flushes
the last description (its own description is never shown, so it is not
expected)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402
from pemu.model import A_PIN_SET            # noqa: E402

CLK, CS, MOSI, DC = 8, 9, 10, 11
DIV = 1                                     # 2 clocks per tick, 8 clocks per bit
DECODER = "st7735"
CHANNELS = {"cs": CS, "clk": CLK, "mosi": MOSI, "dc": DC}
OPTIONS = {}
SAMPLERATE = 50e6
ANNOTATION = "description"

# The decoder's command table (decoder/st7735/pd.py, META): name, description.
META = {
    0x00: ('NOP', 'No operation'),
    0x01: ('SWRESET', 'Software reset'),
    0x04: ('RDDID', 'Read display ID'),
    0x09: ('RDDST', 'Read display status'),
    0x10: ('SLPIN', 'Sleep in & booster off'),
    0x11: ('SLPOUT', 'Sleep out & booster on'),
    0x12: ('PTLON', 'Partial mode on'),
    0x13: ('NORON', 'Partial off (normal)'),
    0x20: ('INVOFF', 'Display inversion off'),
    0x21: ('INVON', 'Display inversion on'),
    0x28: ('DISPOFF', 'Display off'),
    0x29: ('DISPON', 'Display on'),
    0x2A: ('CASET', 'Column address set'),
    0x2B: ('RASET', 'Row address set'),
    0x2C: ('RAMWR', 'Memory write'),
    0x2E: ('RAMRD', 'Memory read'),
    0x30: ('PTLAR', 'Partial start/end address set'),
    0x36: ('MADCTL', 'Memory data address control'),
    0x3A: ('COLMOD', 'Interface pixel format'),
    0xB1: ('FRMCTR1', 'Frame rate control (in normal mode / full colors)'),
    0xB2: ('FRMCTR2', 'Frame rate control (in idle mode / 8-colors)'),
    0xB3: ('FRMCTR3', 'Frame rate control (in partial mode / full colors) '),
    0xB4: ('INVCTR', 'Display inversion control'),
    0xB6: ('DISSET5', 'Display function set 5'),
    0xC0: ('PWCTR1', 'Power control 1'),
    0xC1: ('PWCTR2', 'Power control 2'),
    0xC2: ('PWCTR3', 'Power control 3'),
    0xC3: ('PWCTR4', 'Power control 4'),
    0xC4: ('PWCTR5', 'Power control 5'),
    0xC5: ('VMCTR1', 'VCOM control 1'),
    0xDA: ('RDID1', 'Read ID1'),
    0xDB: ('RDID2', 'Read ID2'),
    0xDC: ('RDID3', 'Read ID3'),
    0xDD: ('RDID4', 'Read ID4'),
    0xFC: ('PWCTR6', 'Power control 6'),
    0xE0: ('GMCTRP1', "Gamma '+'polarity correction characteristics setting"),
    0xE1: ('GMCTRN1', "Gamma '-'polarity correction characteristics setting"),
}


def describe(cmd, data):
    if cmd in META:
        return '%s: %s' % META[cmd]
    return 'Unknown command: %02X. Data: %s' % (
        cmd, ' '.join('%02X' % b for b in data) if data else '(none)')


def word(dc, byte, more):
    return (dc << 15) | (byte << 7) | (int(more) << 6)


def transactions(rng):
    """A list of CS# low transactions, each a list of (cmd, [data])."""
    out = []
    for _ in range(10):
        n = rng.choice([1, 1, 1, 2, 3])
        out.append([(rng.randrange(256), [rng.randrange(256) for _ in range(rng.randrange(13))])
                    for _ in range(n)])
    return out


def scenario_texts(trs):
    """Expected texts for each annotation class (for self-checks too)."""
    cmds = [c for t in trs for c, _ in t]
    datas = ['%02X' % b for t in trs for _, d in t for b in d]
    descs = [describe(c, d) for t in trs for c, d in t]
    return {"command": ['%02X' % c for c in cmds] + ['00'], "data": datas,
            "description": descs}


async def scenario(b, rng):
    trs = transactions(rng)
    prog = assemble_file(os.path.join(HERE, "st7735_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=MOSI, out_count=1, set_base=DC, set_count=1,
                       side_base=CLK)
    await b.setup(0, prog, 0, cfg)
    await b.write(A_PIN_SET, 1 << CS)       # CS# idles high before the engine runs
    await b.start(1)
    words = []
    for t in trs + [[(0x00, [])]]:          # final NOP flushes the last description
        seq = []
        for c, d in t:
            seq.append((0, c))
            seq += [(1, v) for v in d]
        words += [word(dc, v, i + 1 < len(seq)) for i, (dc, v) in enumerate(seq)]
    await b.send(0, words)
    await b.run(4000)                       # drain the FIFO and the last bytes
    return scenario_texts(trs)[ANNOTATION]
