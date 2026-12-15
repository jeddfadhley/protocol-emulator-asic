"""Receive-round hidden test for usb_power_delivery.

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. The judge
(stranger/kit/rxcommon.py) and the selftest (stranger/kit/selftest.py) use
exactly these names.

The signal is what a bus monitor on one CC wire sees: USB Power Delivery
packets, BMC coded (USB PD Rev 3.0, chapter 5), from a Source, a Sink and a
cable plug, including the GoodCRC replies each packet gets (they travel on
the same wire). Every packet on the wire is one message. See NOTES.md.

Clock: 50 MHz, one sample per chip clock. The longest signal is about
0.9 M clocks, far below the 40 M limit.
"""
import zlib

DECODER = "usb_power_delivery"
CHANNELS = {"cc1": 16}           # ui_in[0]; the CC wire, idle low
OPTIONS = {"fulltext": "no"}
STACK = ()
ANNOTATION = "sym"               # every 4b5b symbol of the packet: SOP*, header, data, CRC, EOP
SAMPLERATE = 50e6
TAIL_CLOCKS = 60_000             # the decoder closes a packet after 1 ms (50,000 clocks) of idle

N_MESSAGES = 15                  # at most; messages() gives 12 to 15

# ---------------------------------------------------------------- the spec
# USB PD Rev 3.0, Table 5-1 (4b5b symbol encoding). The 5-bit code is
# written bit 4 ... bit 0 and sent bit 0 first.
CODE4B5B = [0b11110, 0b01001, 0b10100, 0b10101, 0b01010, 0b01011, 0b01110, 0b01111,
            0b10010, 0b10011, 0b10110, 0b10111, 0b11010, 0b11011, 0b11100, 0b11101]
SYNC1, SYNC2, SYNC3, RST1, RST2, EOP = 0b11000, 0b10001, 0b00110, 0b00111, 0b11001, 0b01101
# 5.4 and 5.6.1.2 (ordered sets): K-codes of each start of packet and reset
ORDERED_SETS = {
    "SOP": (SYNC1, SYNC1, SYNC1, SYNC2),
    "SOP'": (SYNC1, SYNC1, SYNC3, SYNC3),
    "SOP''": (SYNC1, SYNC3, SYNC1, SYNC3),
    "SOP'_Debug": (SYNC1, RST2, RST2, SYNC3),
    "SOP''_Debug": (SYNC1, RST2, SYNC3, SYNC2),
    "Cable_Reset": (RST1, SYNC1, RST1, SYNC3),
    "Hard_Reset": (RST1, RST1, RST1, RST2),
}
RESETS = ("Hard_Reset", "Cable_Reset")
# the decoder's symbol names (only used by expected())
_KNAME = {SYNC1: "SYNC-1", SYNC2: "SYNC-2", SYNC3: "SYNC-3", RST1: "RST-1", RST2: "RST-2"}

# Timing (USB PD Rev 3.0, 5.8.1, 5.8.5: BMC common and transmitter tables, Tx eye mask)
F_MIN, F_MAX = 270e3, 330e3      # fBitRate
P_BITRATE = 0.0025               # pBitRate: body rate vs preamble rate, at most 0.25 %
JITTER_UI = 0.015                # Tx eye mask X1Tx: each transition within +-0.015 UI
IFG_MIN, IFG_MAX = 25e-6, 195e-6  # tInterFrameGap min; tTransmit max (GoodCRC reply)
CLK = 1 / SAMPLERATE

# ---------------------------------------------------------------- messages
CTRL = {"GoodCRC": 1, "GotoMin": 2, "Accept": 3, "Reject": 4, "Ping": 5, "PS_RDY": 6,
        "Get_Source_Cap": 7, "Get_Sink_Cap": 8, "DR_Swap": 9, "PR_Swap": 10,
        "VCONN_Swap": 11, "Wait": 12, "Soft_Reset": 13, "Not_Supported": 16,
        "Get_Source_Cap_Extended": 17, "Get_Status": 18, "FR_Swap": 19,
        "Get_PPS_Status": 20, "Get_Country_Codes": 21}
REV3_CTRL = {"Not_Supported", "Get_Source_Cap_Extended", "Get_Status", "FR_Swap",
             "Get_PPS_Status", "Get_Country_Codes"}


def header(mtype, ndo, msg_id, power_role, data_role, rev, extended=0):
    """USB PD Rev 3.0, 6.2.1.1, Table 6-1."""
    return ((extended & 1) << 15 | (ndo & 7) << 12 | (msg_id & 7) << 9 | (power_role & 1) << 8
            | (rev & 3) << 6 | (data_role & 1) << 5 | (mtype & 0x1F))


def _pdo(rng, first):
    """A Source/Sink capability PDO (6.4.1)."""
    if first:   # the first PDO is always vSafe5V Fixed (6.4.1.2)
        return (rng.getrandbits(6) << 24) | (100 << 10) | rng.randint(0, 1023)
    kind = rng.randrange(4)
    if kind == 0:     # Fixed: voltage in 50 mV, current in 10 mA
        return (rng.randint(100, 1023) << 10) | rng.randint(0, 1023)
    if kind == 1:     # Battery: max V, min V (50 mV), power (250 mW)
        lo = rng.randint(0, 1023)
        return 1 << 30 | rng.randint(lo, 1023) << 20 | lo << 10 | rng.randint(0, 1023)
    if kind == 2:     # Variable
        lo = rng.randint(0, 1023)
        return 2 << 30 | rng.randint(lo, 1023) << 20 | lo << 10 | rng.randint(0, 1023)
    lo = rng.randint(0, 255)   # PPS APDO
    return (3 << 30 | rng.getrandbits(1) << 27 | rng.randint(lo, 255) << 17 | lo << 8
            | rng.randint(0, 127))


def _word(rng):
    """A 32-bit data object with the extremes now and then."""
    r = rng.random()
    if r < 0.08:
        return 0
    if r < 0.16:
        return 0xFFFFFFFF
    return rng.getrandbits(32)


def messages(rng):
    """A conversation as a CC-wire monitor sees it. One message =
    {"sop": ordered set name, "header": 16-bit header or None for a reset,
    "data": list of 32-bit data objects}."""
    rev_sop = rng.choice([0, 1, 1, 2, 2, 2])        # spec revision field: 1.0, 2.0, 3.0
    rev_cable = rng.choice([0, 1, 2])
    src_dr = rng.choice([1, 1, 0])                  # source is DFP, or swapped roles
    ports = {"src": (1, src_dr), "snk": (0, 1 - src_dr)}
    ids = {k: rng.randrange(8) for k in ("src", "snk")}   # MessageID counters (6.2.1.1.4)

    out = []

    def send(who, sop, mtype, data, rev, ext=0, reply=True):
        if sop == "SOP":
            pr, dr = ports[who]
            key = who
        else:                      # bit 8 = Cable Plug (1: from the cable plug), bit 5 reserved
            pr, dr = (1 if who == "cable" else 0), 0
            key = who + sop        # one counter per SOP* (6.2.1.1.4)
        ids.setdefault(key, rng.randrange(8))
        mid = ids[key]
        ids[key] = (mid + 1) & 7
        out.append({"sop": sop, "header": header(mtype, len(data), mid, pr, dr, rev, ext),
                    "data": list(data)})
        if not reply:
            return
        if sop == "SOP":           # GoodCRC from the other port, same MessageID (6.2.1.1.5)
            pr, dr = ports["snk" if who == "src" else "src"]
        else:                      # GoodCRC from the cable plug, or from the port to it
            pr, dr = (0 if who == "cable" else 1), 0
        out.append({"sop": sop, "header": header(CTRL["GoodCRC"], 0, mid, pr, dr, rev),
                    "data": []})

    r3 = rev_sop == 2
    ctrl_names = [n for n in CTRL if n != "GoodCRC" and (r3 or n not in REV3_CTRL)]
    pool = ["src_cap", "request", "ctrl", "ctrl", "vdm_cable", "snk_cap", "bist", "uvdm"]
    if r3:
        pool += ["ext", "alert", "battery", "country"]
    kinds = rng.sample(pool, 5)
    # always one maximal (7 data objects) packet
    kinds.append(rng.choice(["src_cap7", "bist_data", "ext"] if r3 else ["src_cap7", "bist_data"]))
    rng.shuffle(kinds)
    for k in kinds:
        if k in ("src_cap", "src_cap7", "snk_cap"):
            n = 7 if k == "src_cap7" else rng.randint(1, 7)
            send("src" if k != "snk_cap" else "snk", "SOP", 1 if k != "snk_cap" else 4,
                 [_pdo(rng, i == 0) for i in range(n)], rev_sop)
        elif k == "request":       # RDO (6.4.2): object position 1..7, flags, currents
            rdo = rng.randint(1, 7) << 28 | rng.getrandbits(5) << 23 | rng.getrandbits(20)
            send("snk", "SOP", 2, [rdo], rev_sop)
        elif k == "ctrl":
            send(rng.choice(["src", "snk"]), "SOP", CTRL[rng.choice(ctrl_names)], [], rev_sop)
        elif k == "vdm_cable":     # Discover Identity to the cable plug and its ACK (6.4.4)
            sop = rng.choice(["SOP'", "SOP''"])
            vh = 0xFF00 << 16 | 1 << 15 | (rng.randint(0, 1) if rev_cable == 2 else 0) << 13 | 1
            send("src", sop, 15, [vh], rev_cable)
            ack = 0xFF00 << 16 | 1 << 15 | 1 << 6 | 1
            send("cable", sop, 15, [ack] + [_word(rng) for _ in range(rng.randint(3, 6))],
                 rev_cable)
        elif k == "bist":          # BIST Carrier Mode (6.4.3)
            send("src", "SOP", 3, [5 << 28], rev_sop)
        elif k == "bist_data":     # BIST Test Data: 7 data objects (6.4.3)
            send("snk", "SOP", 3, [8 << 28] + [_word(rng) for _ in range(6)], rev_sop)
        elif k == "uvdm":          # unstructured VDM, vendor data
            send(rng.choice(["src", "snk"]), "SOP", 15,
                 [rng.getrandbits(16) << 16 | rng.getrandbits(15)]
                 + [_word(rng) for _ in range(rng.randint(0, 6))], rev_sop)
        elif k == "ext":           # Source_Capabilities_Extended, one chunk (6.5.1)
            size = 24
            raw = bytes(rng.getrandbits(8) for _ in range(size))
            eh = 1 << 15 | size     # chunked, chunk 0
            b = eh.to_bytes(2, "little") + raw
            b += bytes(-len(b) % 4)
            send("src", "SOP", 1, [int.from_bytes(b[i:i + 4], "little")
                                   for i in range(0, len(b), 4)], rev_sop, ext=1)
        elif k == "alert":
            send("src", "SOP", 6, [rng.getrandbits(8) << 24 | rng.getrandbits(4) << 20], rev_sop)
        elif k == "battery":
            send("src", "SOP", 5, [rng.getrandbits(16) << 16 | rng.getrandbits(4) << 8], rev_sop)
        elif k == "country":
            send("snk", "SOP", 7, [rng.getrandbits(16) << 16], rev_sop)
    if rng.random() < 0.5:         # a debug packet: vendor content, no reply
        n = rng.randint(1, 7)
        out.append({"sop": rng.choice(["SOP'_Debug", "SOP''_Debug"]),
                    "header": rng.getrandbits(1) << 15 | n << 12 | rng.getrandbits(12),
                    "data": [_word(rng) for _ in range(n)]})
    elif rng.random() < 0.7:       # or the conversation ends in a reset
        out.append({"sop": rng.choice(RESETS), "header": None, "data": []})
    return out


def payload_bits(msg):
    """3 bits for which of the 7 ordered sets, 16 for the header, 32 per data object."""
    if msg["header"] is None:
        return 3
    return 3 + 16 + 32 * len(msg["data"])


def crc32(msg):
    """USB PD Rev 3.0, 5.6.2: CRC-32 over header and data objects as sent (LSB
    first), the same CRC as IEEE 802.3."""
    b = msg["header"].to_bytes(2, "little") + b"".join(d.to_bytes(4, "little") for d in msg["data"])
    return zlib.crc32(b) & 0xFFFFFFFF


def _nibbles(value, n):
    return [(value >> (4 * i)) & 0xF for i in range(n)]


def expected(msgs):
    t = []
    for m in msgs:
        t += [_KNAME[k] for k in ORDERED_SETS[m["sop"]]]
        if m["header"] is None:
            continue
        nib = _nibbles(m["header"], 4)
        for d in m["data"]:
            nib += _nibbles(d, 8)
        nib += _nibbles(crc32(m), 8)
        t += ["0x%X" % v for v in nib] + ["EOP"]
    return t


def frame_bits(msg):
    """The bits after the preamble, in the order sent (5.6, 5.8.1)."""
    syms = list(ORDERED_SETS[msg["sop"]])
    if msg["header"] is not None:
        nib = _nibbles(msg["header"], 4)
        for d in msg["data"]:
            nib += _nibbles(d, 8)
        nib += _nibbles(crc32(msg), 8)
        syms += [CODE4B5B[v] for v in nib] + [EOP]
    return [(s >> i) & 1 for s in syms for i in range(5)]


PREAMBLE = [i & 1 for i in range(64)]       # 5.8.1: 64 bits, 0 first, 1 last

# ---------------------------------------------------------------- the signal
CORNERS = ["fast", "slow"]


def _edges(bits, ui_pre, ui_body, jit):
    """Transition times (s, from the first transition) of one BMC packet:
    a transition at every bit start, another mid-bit for a 1 (5.8.1), the
    trailing edge at the end of the last bit and, when that leaves the line
    high, a return low half a UI later (5.8.1 end of transmission)."""
    ts, t = [], 0.0
    for i, b in enumerate(bits):
        ui = ui_pre if i < 64 else ui_body
        ts.append(t)
        if b:
            ts.append(t + ui / 2)
        t += ui
    ts.append(t)
    if len(ts) % 2 == 1:           # line is high after the trailing edge
        ts.append(t + ui_body / 2)
    return [x + jit(k, ui_pre if x < 64 * ui_pre else ui_body) for k, x in enumerate(ts)]


def stimulus(msgs, rng, corner=None):
    assert corner in (None, *CORNERS)
    lo, hi = 0, 1 << CHANNELS["cc1"]
    sig = [lo] * 1000
    now = len(sig) * CLK                     # time of the last sample written
    level = lo

    def put_until(t, v):
        n = int(round(t / CLK)) - len(sig)
        sig.extend([v] * max(n, 0))

    for m in msgs:
        if corner == "fast":
            body, drift, gap, phase = F_MAX, +P_BITRATE, IFG_MIN, 1
        elif corner == "slow":
            body, drift, gap, phase = F_MIN, -P_BITRATE, IFG_MAX, -1
        else:
            body = rng.uniform(F_MIN, F_MAX)
            drift = rng.uniform(-P_BITRATE, P_BITRATE)
            gap = rng.uniform(IFG_MIN, IFG_MAX)
            phase = 0
        pre = min(max(body / (1 + drift), F_MIN), F_MAX)   # preamble rate, inside fBitRate too
        ui_pre, ui_body = 1 / pre, 1 / body

        def jit(k, ui):
            j = JITTER_UI * ui - CLK / 2           # room for rounding to the sample grid
            if phase:
                return j * phase * (1 if k % 2 else -1)
            return rng.uniform(-j, j)

        start = now + gap
        ts = _edges(PREAMBLE + frame_bits(m), ui_pre, ui_body, jit)
        for t in ts:
            put_until(start + t, level)
            level ^= hi
        now = len(sig) * CLK
    assert level == lo
    if corner == "slow":
        end = IFG_MAX
    elif corner == "fast":
        end = IFG_MIN
    else:
        end = rng.uniform(IFG_MIN, IFG_MAX)
    put_until(now + end, lo)
    return sig
