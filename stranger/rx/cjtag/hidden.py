"""Receive-round hidden test for cjtag (IEEE 1149.7 cJTAG, OScan1 scan format).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. Names are the contract used by
stranger/kit/rxcommon.py and stranger/kit/selftest.py.

The sender is a cJTAG debug probe (the DTS of IEEE 1149.7) on a two-wire
TCKC/TMSC link. A bus monitor sees: a reset escape, a selection escape, the
12-bit online activation (OAC, EC, CP), a TAP reset, and then JTAG scans in
OScan1 packets (nTDI, TMS, TDO slots). One message = one IR or DR scan: the
register and the TDI bits shifted in. The TDO slot is driven by the target
(TS) and is not part of a message (see NOTES.md).

Clock: 50 MHz, one sample per clock (20 ns).
Signal bits: TCKC = bit 16 (ui_in[0]), TMSC = bit 17 (ui_in[1]).
"""

DECODER = "cjtag"
CHANNELS = {"tckc": 16, "tmsc": 17}     # ui_in[0], ui_in[1]
OPTIONS = {}                            # the decoder has no options
STACK = ()
ANNOTATION = "bitstring-tdi"            # register + all TDI bits + count
SAMPLERATE = 50e6
TAIL_CLOCKS = 1_000

N_MESSAGES = 12

TCK = 1 << 16
TMS = 1 << 17

# ---- timing, in clocks of 20 ns (see NOTES.md / TASK.md) -----------------
HALF_MIN, HALF_MAX = 20, 30        # TCKC high time and low time: 400..600 ns each
DLY_MIN, DLY_MAX = 1, 10           # TMSC change after TCKC falls: 20..200 ns
PAUSE_MIN, PAUSE_MAX = 0, 1000     # extra TCKC-low stop between scans: 0..20 us
RTI_MIN, RTI_MAX = 0, 4            # Run-Test/Idle packets between scans
RESET_MIN, RESET_MAX = 5, 8        # TMS=1 packets after activation
RTI0_MIN, RTI0_MAX = 1, 4          # Run-Test/Idle packets before the first scan
ESC_RESET_MIN, ESC_RESET_MAX = 8, 10   # TMSC edges in the reset escape
ESC_SELECT = 6                     # TMSC edges in the selection escape
LEAD_MIN, LEAD_MAX = 1000, 2000    # idle before the first edge
END_IDLE = 200                     # idle after the last packet

# Online activation (IEEE 1149.7, online activation / OScan1 selection):
# OAC = 1100b, EC = 1000b, CP = OAC xor EC = 0100b, each sent LSB first.
OAC, EC = 0b1100, 0b1000
CP = OAC ^ EC
ACTIVATION = [(v >> i) & 1 for v in (OAC, EC, CP) for i in range(4)]

IR_LEN = (2, 32)
DR_LEN = (1, 128)


def _value(rng, n, kind):
    if kind == "zeros":
        return 0
    if kind == "ones":
        return (1 << n) - 1
    if kind == "alt":
        return int(("10" * n)[:n], 2)
    return rng.getrandbits(n)


def messages(rng):
    """12 scans: forced extremes (shortest/longest IR and DR, all-0, all-1,
    alternating, common real lengths) plus random ones, shuffled."""
    fixed = [
        ("IR", IR_LEN[0], "rand"),
        ("IR", IR_LEN[1], "ones"),
        ("IR", 5, "rand"),              # RISC-V debug IR length
        ("DR", DR_LEN[0], "ones"),
        ("DR", DR_LEN[0], "zeros"),
        ("DR", DR_LEN[1], "rand"),
        ("DR", 32, "zeros"),            # IDCODE length
        ("DR", 41, "alt"),              # RISC-V DMI length
    ]
    specs = list(fixed)
    while len(specs) < N_MESSAGES:
        reg = rng.choice(["IR", "DR"])
        lo, hi = IR_LEN if reg == "IR" else DR_LEN
        specs.append((reg, rng.randint(lo, hi), "rand"))
    rng.shuffle(specs)
    out = []
    for reg, n, kind in specs:
        v = _value(rng, n, kind)
        if kind == "rand" and n >= 4 and v in (0, (1 << n) - 1):
            v ^= 1
        out.append({"reg": reg, "bits": n, "tdi": v})
    return out


def payload_bits(msg):
    """The TDI bits of the scan, plus one bit for IR versus DR."""
    return int(msg["bits"]) + 1


def expected(msgs):
    out = []
    for m in msgs:
        n, v = m["bits"], m["tdi"]
        b = format(v, "0%db" % n)       # last-shifted bit leftmost
        out.append("%s TDI: %s (0x%x), %d bits" % (m["reg"], b, v, n))
    return out


CORNERS = ["fast", "slow"]


class _Wire:
    """Builds the TCKC/TMSC trace. TMSC only changes while TCKC is low,
    except inside an escape."""

    def __init__(self, rng, corner):
        self.rng, self.corner = rng, corner
        self.sig = []
        self.tms = 1

    def pick(self, lo, hi, fast_end):
        """A timing parameter in [lo, hi]; at a corner, its fast or slow end."""
        if self.corner == "fast":
            return fast_end
        if self.corner == "slow":
            return hi if fast_end == lo else lo
        return self.rng.randint(lo, hi)

    def hold(self, tck, n):
        v = (TCK if tck else 0) | (TMS if self.tms else 0)
        self.sig.extend([v] * n)

    def low(self, tms_next, extra=0):
        """One TCKC-low phase (falling edge already happened); TMSC moves to
        tms_next after the driver's output delay."""
        half = self.pick(HALF_MIN, HALF_MAX, HALF_MIN) + extra
        dly = self.pick(DLY_MIN, DLY_MAX, DLY_MAX)       # fast: least setup
        self.hold(0, dly)
        self.tms = tms_next
        self.hold(0, half - dly)

    def high(self):
        self.hold(1, self.pick(HALF_MIN, HALF_MAX, HALF_MIN))

    def bit(self, tms_level, extra=0):
        """One TCKC cycle carrying tms_level at its rising edge."""
        self.low(tms_level, extra)
        self.high()

    def escape(self, edges):
        """TCKC high with `edges` TMSC transitions, then TCKC falls."""
        self.low(1)
        for _ in range(edges):
            self.hold(1, self.pick(HALF_MIN, HALF_MAX, HALF_MIN))
            self.tms ^= 1
        self.hold(1, self.pick(HALF_MIN, HALF_MAX, HALF_MIN))

    def packet(self, tdi, tms, tdo=None, extra=0):
        """One OScan1 packet: nTDI, TMS, TDO. tdo None: nobody drives the
        TDO slot and the bus keeper holds the TMS level."""
        self.bit(1 - tdi, extra)
        self.bit(tms)
        self.bit(tms if tdo is None else tdo)


def stimulus(msgs, rng, corner=None):
    if corner not in (None,) + tuple(CORNERS):
        raise ValueError(corner)
    w = _Wire(rng, corner)
    junk = lambda: rng.getrandbits(1)       # don't-care TDI outside Shift
    w.hold(0, w.pick(LEAD_MIN, LEAD_MAX, LEAD_MIN))
    # reset escape, then selection escape + online activation
    w.escape(w.pick(ESC_RESET_MIN, ESC_RESET_MAX, ESC_RESET_MIN))
    w.escape(ESC_SELECT)
    for b in ACTIVATION:
        w.bit(b)
    # OScan1: TAP reset, then Run-Test/Idle
    for _ in range(w.pick(RESET_MIN, RESET_MAX, RESET_MIN)):
        w.packet(junk(), 1)
    for _ in range(w.pick(RTI0_MIN, RTI0_MAX, RTI0_MIN)):
        w.packet(junk(), 0)
    for k, m in enumerate(msgs):
        n, v = m["bits"], m["tdi"]
        pause = w.pick(PAUSE_MIN, PAUSE_MAX, PAUSE_MIN) if k else 0
        w.packet(junk(), 1, extra=pause)            # -> Select-DR-Scan
        if m["reg"] == "IR":
            w.packet(junk(), 1)                     # -> Select-IR-Scan
        w.packet(junk(), 0)                         # -> Capture
        w.packet(junk(), 0)                         # -> Shift
        for i in range(n):                          # Shift, LSB first
            w.packet((v >> i) & 1, 1 if i == n - 1 else 0, tdo=rng.getrandbits(1))
        w.packet(junk(), 1)                         # Exit1 -> Update
        last = k == len(msgs) - 1
        idle = w.pick(max(RTI_MIN, 1 if last else 0), RTI_MAX, max(RTI_MIN, 1 if last else 0))
        for _ in range(idle):                       # -> / stay Run-Test/Idle
            w.packet(junk(), 0)
    # stop the clock low; TMSC released to its idle high level
    w.low(1)
    w.hold(0, END_IDLE)
    return w.sig
