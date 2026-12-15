"""Receive-round hidden test for st7735 (Sitronix ST7735 4-line serial interface).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

The sender is an MCU driving an ST7735 TFT controller over the 4-line
serial interface (CSX, SCL, SDA, D/CX), write direction only, SPI mode 0
(SCL idles low, SDA sampled on the rising SCL edge, MSB first). One
message = one CSX-low frame: one command byte (D/CX low) followed by its
0..n parameter / pixel bytes (D/CX high). See NOTES.md.

Clock: one sample per chip clock, 50 MHz (20 ns per sample).
"""

DECODER = "st7735"
CHANNELS = {"cs": 16, "clk": 17, "mosi": 18, "dc": 19}   # ui_in[0..3]
OPTIONS = {}             # the decoder has no options
STACK = ()
ANNOTATION = "data"      # every parameter byte, in order (the bulk of the content)
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

CS, CLK, SDA, DC = (1 << CHANNELS[k] for k in ("cs", "clk", "mosi", "dc"))
IDLE = CS | DC           # CSX high, SCL low, SDA low, D/CX high

# Write commands of the ST7735 command list (datasheet section 10.1 system
# function commands, 10.2 panel function commands) with their parameter
# counts. Read commands are left out: in a read the display drives SDA.
# None = variable length (memory write).
COMMANDS = {
    0x00: 0, 0x01: 0, 0x10: 0, 0x11: 0, 0x12: 0, 0x13: 0, 0x20: 0, 0x21: 0,
    0x26: 1, 0x28: 0, 0x29: 0, 0x2A: 4, 0x2B: 4, 0x2C: None, 0x2D: 128,
    0x30: 4, 0x34: 0, 0x35: 1, 0x36: 1, 0x38: 0, 0x39: 0, 0x3A: 1,
    0xB1: 3, 0xB2: 3, 0xB3: 6, 0xB4: 1, 0xB6: 2,
    0xC0: 3, 0xC1: 1, 0xC2: 2, 0xC3: 2, 0xC4: 2, 0xC5: 2, 0xC7: 1,
    0xD1: 1, 0xD2: 1, 0xE0: 16, 0xE1: 16, 0xFC: 2,
}


def _byte(rng):
    r = rng.random()
    if r < 0.1:
        return 0x00
    if r < 0.2:
        return 0xFF
    return rng.randrange(256)


def _msg(rng, cmd, n=None, fill=None):
    if n is None:
        n = COMMANDS[cmd]
    if n is None:
        n = rng.randint(1, 64)
    params = [fill if fill is not None else _byte(rng) for _ in range(n)]
    return {"cmd": cmd, "params": params}


def messages(rng):
    """N_MESSAGES messages {"cmd": 0..255, "params": [0..255, ...]}."""
    msgs = [
        _msg(rng, 0x00),                                    # NOP: command 0x00, no data
        _msg(rng, rng.choice([0x01, 0x11, 0x29, 0x13])),    # no-parameter command
        _msg(rng, 0x2C, rng.randint(200, 256)),             # long memory write
        _msg(rng, 0x2C, 1),                                 # one-byte memory write
        _msg(rng, rng.choice([0xE0, 0xE1])),                # 16 parameters
        _msg(rng, 0xFC, fill=0xFF),                         # top command, all-ones data
        _msg(rng, rng.choice([0x2A, 0x2B]), fill=0x00),     # all-zero data
        {"cmd": 0x36, "params": [rng.choice([0x55, 0xAA, 0x80, 0x01])]},  # alternating / single bits
    ]
    pool = sorted(COMMANDS)
    while len(msgs) < N_MESSAGES:
        msgs.append(_msg(rng, rng.choice(pool)))
    rng.shuffle(msgs)
    return msgs


def payload_bits(msg):
    """8 for the command byte + 8 per parameter byte."""
    return 8 * (1 + len(msg["params"]))


def expected(msgs):
    return ["%02X" % b for m in msgs for b in m["params"]]


CORNERS = ["fast", "slow", "narrow_high", "narrow_low"]

# Timing ranges in clocks (20 ns). See NOTES.md for the spec sections.
CYC_MIN, CYC_MAX = 4, 50        # SCL write cycle: >= 66 ns (tscycw); 12.5 MHz .. 1 MHz
PULSE_MIN = 1                   # SCL high / low: >= 15 ns (tshw, tslw)
BYTE_GAP = (0, 100)             # extra SCL-low time between bytes in a frame, 0 .. 2 us
CSS = (1, 50)                   # CSX fall -> first SCL rise, >= 15 ns (tcss) .. 1 us
CSH = (1, 50)                   # last SCL fall -> CSX rise, >= 15 ns (tcsh) .. 1 us
CHW = (2, 250)                  # CSX high between frames, >= 40 ns (tchw) .. 5 us


def stimulus(msgs, rng, corner=None):
    """Runs of samples; SCL idles low, data changes while SCL is low."""
    out = [IDLE] * 1000
    v = IDLE
    fast = corner in ("fast", "narrow_high", "narrow_low")
    prev_hi = [CYC_MIN]

    def span(lo, hi):
        """A gap or setup time: shortest at the fast corners, longest when slow."""
        if fast:
            return lo
        if corner == "slow":
            return hi
        return rng.randint(lo, hi)

    def where(n, first=0):
        """Offset in a window of n clocks at which a data line changes:
        last possible clock (least setup) when fast, first when slow."""
        if fast:
            return n - 1
        if corner == "slow":
            return first
        return rng.randint(first, n - 1)

    def bit_times(cyc, duty):
        """(SCL low, SCL high) clocks of one bit."""
        if corner == "fast":
            return 2, 2
        if corner == "narrow_high":
            return 3, 1
        if corner == "narrow_low":
            return 1, 3
        if corner == "slow":
            return CYC_MAX // 2, CYC_MAX - CYC_MAX // 2
        # nominal high/low from this transfer's clock and duty, each edge
        # jittered by +-1 clock; both the rise-to-rise and the fall-to-fall
        # period stay >= tscycw (4 clocks) and each phase >= 1 clock
        h_nom = max(PULSE_MIN, min(cyc - PULSE_MIN, round(cyc * duty)))
        lo = max(PULSE_MIN, CYC_MIN - prev_hi[0], cyc - h_nom + rng.randint(-1, 1))
        h = max(PULSE_MIN, CYC_MIN - lo, h_nom + rng.randint(-1, 1))
        prev_hi[0] = h
        return lo, h

    def window(n, changes):
        """n clocks; changes = [(offset, bit, level)] applied at their offset."""
        nonlocal v
        t = 0
        for off, bit, lvl in sorted(changes):
            out.extend([v] * (off - t))
            t = off
            v = (v | bit) if lvl else (v & ~bit)
        out.extend([v] * (n - t))

    for m in msgs:
        cyc = rng.randint(CYC_MIN, CYC_MAX)                 # SPI clock of this transfer
        duty = rng.uniform(0.25, 0.75)
        # CSX high between frames; D/CX goes low for the command meanwhile
        chw = span(*CHW)
        window(chw, [(where(chw, 1), DC, 0)])
        data = [m["cmd"]] + m["params"]
        for k, byte in enumerate(data):
            for i in range(8):
                bit = byte >> (7 - i) & 1
                lo, hi = bit_times(cyc, duty)
                if k == 0 and i == 0:                       # CSX falls, tcss to first rise
                    n = span(*CSS)
                    ch = [(0, CS, 0), (where(n), SDA, bit)]
                elif i == 0:                                # between bytes
                    n = lo + span(*BYTE_GAP)
                    ch = []
                    if k == 1:                              # D/CX goes high: >= 1 clock after
                        n = max(n, 2)                       # the last fall, >= 1 before the rise
                        ch.append((where(n, 1), DC, 1))
                    ch.append((where(n), SDA, bit))
                else:
                    n = lo
                    ch = [(where(n), SDA, bit)]
                window(n, ch)
                window(hi, [(0, CLK, 1)])
                v &= ~CLK                                   # falling edge at the next sample
        window(span(*CSH), [])                              # tcsh, then CSX rises
        v |= CS
    # back to the idle levels after the last frame
    window(span(*CHW), [(0, SDA, 0), (0, DC, 1)])
    out.extend([IDLE] * 10)
    return out


