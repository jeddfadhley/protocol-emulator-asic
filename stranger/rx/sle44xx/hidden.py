"""Receive-round hidden test for sle44xx (SLE 4432/4442 memory card protocol).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

The sender is the card READER (interface device): it drives RST and CLK and
drives I/O while it enters a command. One message is one command (control,
address, data byte). The signal is what a bus monitor on the card contacts
sees in a normal session with a real SLE 4442: reset with the card's
answer-to-reset, then the commands, each followed by the card's normal
reply (outgoing data clocked out by the reader, or the processing phase
with I/O held low by the card until it is done). See NOTES.md.

Clock: one sample per chip clock, 50 MHz.
Pins: RST = ui_in[0] (bit 16), CLK = ui_in[1] (bit 17), I/O = ui_in[2]
(bit 18). Idle: RST low, CLK low, I/O high (pull-up, nobody driving).
"""

DECODER = "sle44xx"
CHANNELS = {"rst": 16, "clk": 17, "io": 18}
OPTIONS = {}             # the decoder has no options
STACK = ()
ANNOTATION = "cmd_data"  # one text per command: control code, address, data
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

US = SAMPLERATE / 1e6    # samples per microsecond

# The real command set of the SLE 4442 (data sheet, "Commands"), with the
# reply mode the card enters after the command.
READ_MAIN, READ_SEC, COMPARE, READ_PROT, UPDATE_MAIN, UPDATE_SEC, WRITE_PROT = \
    0x30, 0x31, 0x33, 0x34, 0x38, 0x39, 0x3C
CODES = [READ_MAIN, READ_SEC, COMPARE, READ_PROT, UPDATE_MAIN, UPDATE_SEC, WRITE_PROT]

# ATR of an SLE 4442 (data sheet, "Answer-to-Reset"): A2 13 10 91, LSB first
ATR = [0xA2, 0x13, 0x10, 0x91]

# --- timing (data sheet, AC characteristics), microseconds -----------------
F_MIN, F_MAX = 7e3, 50e3          # CLK frequency
T_HL_MIN = 9.0                    # CLK high time and CLK low time, minimum
T_DSU = 1.0                       # I/O (from reader) setup before CLK rise, minimum
T_DHD = 1.0                       # I/O (from reader) hold after CLK fall, minimum
T_SS = 4.0                        # START/STOP: I/O edge >= 4 us after CLK rise
#                                   and >= 4 us before CLK fall
T_DO_MIN, T_DO_MAX = 0.2, 2.5     # card's I/O output delay after CLK fall
T_RST_SU = 4.0                    # RST high -> CLK rise / CLK fall -> RST low (reset), min
T_RST_SU_MAX = 20.0               # real readers: a few to tens of us
T_BRK_MIN, T_BRK_MAX = 5.0, 50.0  # break: RST high while CLK low
GAP_MAX = 500.0                   # extra CLK-low idle between operations (no spec max)
JITTER = 0.02                     # per-half-period jitter, fraction of the half period


def messages(rng):
    """N_MESSAGES commands. Every code appears at least once; addresses and
    data cover 0x00 and 0xFF; read-main addresses near the end of memory."""
    n = N_MESSAGES
    codes = list(CODES) + [rng.choice(CODES) for _ in range(n - len(CODES))]
    rng.shuffle(codes)
    out = []
    for i, c in enumerate(codes):
        a = rng.choice([0x00, 0xFF, rng.randrange(256), rng.randrange(256)])
        d = rng.choice([0x00, 0xFF, rng.randrange(256), rng.randrange(256)])
        if c == READ_MAIN and rng.random() < 0.4:
            a = rng.choice([0xFF, 0xFE, 0xFD, 0xFC])   # read that runs to the end
        out.append({"control": c, "address": a, "data": d})
    # make sure the extremes appear somewhere
    out[0]["address"], out[1]["data"] = 0x00, 0xFF
    out[2]["address"], out[3]["data"] = 0xFF, 0x00
    return out


def payload_bits(msg):
    """Control byte + address byte + data byte: 24 bits."""
    return 24


def expected(msgs):
    t = []
    for m in msgs:
        c, a, d = m["control"], m["address"], m["data"]
        t.append({
            READ_MAIN: f"read main memory, addr {a:02x}",
            READ_SEC: "read security memory",
            COMPARE: f"compare verification data, addr {a:02x}, data {d:02x}",
            READ_PROT: f"read protection memory, addr {a:02x}",
            UPDATE_MAIN: f"update main memory, addr {a:02x}, data {d:02x}",
            UPDATE_SEC: f"update security memory, addr {a:02x}, data {d:02x}",
            WRITE_PROT: f"write protection memory, addr {a:02x}, data {d:02x}",
        }[c])
    return t


CORNERS = ["fast", "slow"]


class _Wire:
    """Builds the sample list: three lines, segments of constant level."""

    def __init__(self):
        self.rst, self.clk, self.io = 0, 0, 1
        self.out = []

    def level(self):
        return (self.rst << 16) | (self.clk << 17) | (self.io << 18)

    def hold(self, us):
        n = max(1, int(round(us * US)))
        self.out.extend([self.level()] * n)

    def hold_samples(self, n):
        self.out.extend([self.level()] * max(1, int(n)))


def stimulus(msgs, rng, corner=None):
    fast, slow = corner == "fast", corner == "slow"

    def draw(lo, hi, at_fast=None):
        """A parameter in [lo, hi]; at a corner its fast or slow end."""
        if fast:
            return lo if at_fast is None else at_fast
        if slow:
            return hi
        return rng.uniform(lo, hi)

    # session parameters: a reader runs its clock at one frequency
    # (random: nominal kept JITTER inside the range so jittered edges stay in it)
    if corner is None:
        freq = rng.uniform(F_MIN * (1 + JITTER), F_MAX * (1 - JITTER))
    else:
        freq = F_MAX if fast else F_MIN
    period = 1e6 / freq
    # high time anywhere the spec allows (both halves >= 9 us)
    hi_lo, hi_hi = T_HL_MIN, period - T_HL_MIN
    if fast:
        t_high = T_HL_MIN                  # shortest high pulse
    elif slow:
        t_high = hi_hi                     # longest high pulse
    else:
        t_high = rng.uniform(hi_lo, hi_hi)
    t_low = period - t_high
    t_do = draw(T_DO_MIN, T_DO_MAX, at_fast=T_DO_MAX)   # card output delay
    # where in the low phase the reader changes I/O (fraction of the free window)
    d_pos = draw(0.0, 1.0, at_fast=1.0)                  # fast: right at setup minimum
    ss_pos = draw(0.0, 1.0, at_fast=1.0)                 # START/STOP position in high phase
    jit = 0.0 if corner else JITTER

    w = _Wire()

    def half(t):
        """A half period with jitter, never below the 9 us minimum and
        never so long that the period drops below 7 kHz."""
        if jit:
            t = t * (1 + rng.uniform(-jit, jit))
        return max(T_HL_MIN, min(t, 1e6 / F_MIN - T_HL_MIN))

    def clk_high(io_edge=None):
        """One CLK high phase. io_edge: (new level) to change I/O inside it
        (START/STOP) at least T_SS after the rise and before the fall."""
        th = half(t_high)
        th = max(th, 2 * T_SS + 0.1) if io_edge is not None else th
        w.clk = 1
        if io_edge is None:
            w.hold(th)
        else:
            t1 = T_SS + ss_pos * (th - 2 * T_SS)
            w.hold(t1)
            w.io = io_edge
            w.hold(th - t1)
        w.clk = 0

    def clk_low_reader(bit, extra=0.0):
        """CLK low phase in which the reader sets I/O to bit (or leaves it if
        None), with hold after the fall and setup before the next rise."""
        tl = half(t_low) + extra
        if bit is None:
            w.hold(tl)
            return
        t1 = T_DHD + d_pos * (tl - T_DHD - T_DSU)
        w.hold(t1)
        w.io = bit
        w.hold(tl - t1)

    def clk_low_card(bit, extra=0.0):
        """CLK low phase in which the card changes I/O t_do after the fall."""
        tl = half(t_low) + extra
        w.hold(t_do)
        if bit is not None:
            w.io = bit
        w.hold(tl - t_do)

    def gap():
        return draw(0.0, GAP_MAX)

    # idle, at least 1,000 samples
    w.hold_samples(1000 + int(draw(0, 2000)))

    # --- reset and answer-to-reset ------------------------------------------
    w.rst = 1
    w.hold(draw(T_RST_SU, T_RST_SU_MAX))
    clk_high()
    atr_bits = [(b >> k) & 1 for b in ATR for k in range(8)]
    w.hold(t_do)
    w.io = atr_bits[0]                     # first ATR bit after the reset clock's fall
    w.hold(draw(T_RST_SU, T_RST_SU_MAX))
    w.rst = 0
    w.hold(max(half(t_low) - t_do - T_RST_SU, T_HL_MIN))
    for k in range(32):
        clk_high()                         # reader samples bit k
        nxt = atr_bits[k + 1] if k + 1 < 32 else 1   # after bit 31: card releases I/O
        clk_low_card(nxt, extra=gap() if k == 31 else 0.0)

    # --- commands --------------------------------------------------------------
    for m in msgs:
        c, a, d = m["control"], m["address"], m["data"]
        bits = [(byte >> k) & 1 for byte in (c, a, d) for k in range(8)]
        # START: I/O is high (released); CLK rises, I/O falls during CLK high
        clk_high(io_edge=0)
        for k in range(24):
            clk_low_reader(bits[k])
            clk_high()
        # STOP: I/O low during CLK low, then rises during CLK high
        clk_low_reader(0)
        clk_high(io_edge=1)
        # reader releases I/O; the card's reply follows
        if c in (READ_MAIN, READ_SEC, READ_PROT):
            if c == READ_MAIN:
                left = 256 - a
                nbytes = min(left, 1 + int(draw(0, 4.999)))
            else:
                nbytes = 4
            data = [rng.randrange(256) if corner is None else (0x55 if fast else 0xAA)
                    for _ in range(nbytes)]
            out = [(b >> k) & 1 for b in data for k in range(8)]
            for k, bit in enumerate(out):
                clk_low_card(bit)
                clk_high()
            if c != READ_MAIN or nbytes == left:
                # whole reply clocked out: one more clock puts I/O back to high-Z
                clk_low_card(1)
                clk_high()
                clk_low_card(None, extra=gap())
            else:
                # break: RST high while CLK low aborts the read, I/O to high-Z
                tl = half(t_low)
                w.hold(tl / 2)
                w.rst = 1
                w.io = 1
                w.hold(draw(T_BRK_MIN, T_BRK_MAX))
                w.rst = 0
                w.hold(tl / 2 + gap())
        else:
            if c == COMPARE:
                mclk = 2
            elif c == WRITE_PROT:
                mclk = 124
            elif corner is None:
                mclk = rng.choice([124, 255])    # write only, or erase and write
            else:
                mclk = 255 if slow else 124
            # processing: card pulls I/O low after the STOP clock falls and
            # releases it after the m-th processing clock falls
            clk_low_card(0)
            for k in range(mclk):
                clk_high()
                clk_low_card(1 if k == mclk - 1 else None,
                             extra=gap() if k == mclk - 1 else 0.0)

    w.hold_samples(1000)
    assert w.out[-1] == w.out[0]
    return w.out
