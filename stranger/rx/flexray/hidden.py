"""Receive-round hidden test for flexray (from stranger/kit/hidden_template.py).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. The judge
(stranger/kit/rxcommon.py) and the selftest (stranger/kit/selftest.py) use
exactly these names.

Protocol facts: FlexRay Communications System Protocol Specification
v3.0.1 (FlexRay Consortium, 2010), chapter 3 (coding: TSS, FSS, BSS, FES,
DTS, CID), chapter 4 (frame format, header and frame CRC) and appendix A/B
(constants, parameter ranges); FlexRay Electrical Physical Layer
Specification v3.0.1 (asymmetric delay of the bus path). See NOTES.md.

Clock: one sample per chip clock, 50 MHz. At 10 Mbit/s a bit is 5 clocks.

Signal bits: the RxD line of a FlexRay bus driver on channel A (idle and
'1' = high, '0' = low), on ui_in[0] (bit 16). The chip only listens.
"""

DECODER = "flexray"
CHANNELS = {"channel": 16}        # ui_in[0]: RxD of the channel-A bus driver
OPTIONS = {"channel_type": "A", "bitrate": 10000000}
STACK = ()
ANNOTATION = "data-byte"          # the payload bytes: by far most of a message's content
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12                   # messages() draws 10 to 14

# ---- protocol constants (Protocol Spec v3.0.1, appendix A.1 and chapter 4)
BIT_NS = 100.0                    # gdBit at 10 Mbit/s
CLOCK_NS = 1e9 / SAMPLERATE       # 20 ns
CID_BITS = 11                     # cChannelIdleDelimiter
HCRC_INIT, HCRC_POLY, HCRC_SIZE = 0x01A, 0x385, 11
CRC_INIT_A, CRC_POLY, CRC_SIZE = 0xFEDCBA, 0x5D6DCB, 24
ID_MAX, CYCLE_MAX, LEN_MAX = 2047, 63, 127
N_STATIC = 100                    # gNumberOfStaticSlots of this cluster (2..1023)

# ---- sender timing ranges (see NOTES.md for the sections)
PPM_MAX = 1500e-6                 # cClockDeviationMax: bit time 100 ns +-0.15 %
ASYM_NS = 20.0                    # rising edges vs falling edges, per frame
JITTER_NS = 5.0                   # each edge, independently
TSS_TX_RANGE = (3, 15)            # gdTSSTransmitter, gdBit
TSS_TRUNC_MAX_BITS = 1.0          # TSS truncation on the path, up to one bit
IDLE_EXTRA_NS = (1000.0, 10000.0) # idle beyond the CID before the next TSS
DTS_LOW_BITS = (1, 20)            # low part of the dynamic trailing sequence
LEAD_IDLE = (1000, 2000)          # clocks of idle before the first frame


def _frame_kind(rng, kind):
    """One frame of a given kind; fields obey the spec's header rules
    (Protocol Spec 4.2): startup => sync; sync/startup frames and null
    frames only in the static segment (IDs 1..N_STATIC); null frames carry
    all-zero payload and PPI 0; PPI 1 needs room for the NM vector (static,
    up to 12 bytes) or the message ID (dynamic, 2 bytes)."""
    dynamic = kind in ("dyn", "dyn_max", "dyn_ppi")
    m = {"ppi": 0, "nfi": 1, "sync": 0, "startup": 0, "id": 0, "cycle": rng.randint(0, CYCLE_MAX),
         "dynamic": dynamic}
    if dynamic:
        m["id"] = rng.randint(N_STATIC + 1, ID_MAX)
        words = rng.randint(1, 40)
    else:
        m["id"] = rng.randint(1, N_STATIC)
        words = rng.randint(0, 40)
    if kind == "min":
        m.update(id=1, cycle=0)
        words = 0
    elif kind == "dyn_max":
        m.update(id=ID_MAX, cycle=CYCLE_MAX)
        words = LEN_MAX
    elif kind == "static_max":
        m.update(id=N_STATIC)
        words = rng.randint(100, LEN_MAX)
    elif kind == "startup":
        m.update(sync=1, startup=1)
    elif kind == "sync":
        m.update(sync=1)
    elif kind == "null":
        m.update(nfi=0, sync=rng.randint(0, 1))
        words = rng.randint(1, 20)
    elif kind == "ppi":
        m.update(ppi=1)
        words = rng.randint(6, 40)
    elif kind == "dyn_ppi":
        m.update(ppi=1)
        words = rng.randint(1, 30)
    elif kind == "extremes":
        words = rng.randint(4, 30)
    if m["nfi"] == 0:
        data = [0] * (2 * words)
    elif kind == "extremes":
        data = [rng.choice((0x00, 0xFF, 0x80, 0x01, 0x55, 0xAA)) for _ in range(2 * words)]
    else:
        data = [rng.randrange(256) for _ in range(2 * words)]
    m["data"] = data
    return m


def messages(rng):
    """10-14 FlexRay frames. Each message is a dict with the header fields
    as on the wire and the payload bytes:
      ppi, nfi, sync, startup: 0/1 (nfi = the wire's null frame indicator,
      0 = null frame); id: 1..2047; cycle: 0..63; data: list of bytes, even
      length 0..254 (the payload length field is len(data) // 2).
    The reserved bit (always 0) and the CRCs are not part of the message.
    Which segment a frame is in follows from its ID (above N_STATIC =
    dynamic segment, ends with a DTS); it is not a separate field."""
    kinds = ["min", "dyn_max", "static_max", "startup", "sync", "null", "ppi", "dyn_ppi",
             "extremes", "dyn"]
    n = rng.randint(10, 14)
    while len(kinds) < n:
        kinds.append(rng.choice(["static", "static", "dyn", "sync", "null", "ppi"]))
    rng.shuffle(kinds)
    out = []
    for k in kinds:
        m = _frame_kind(rng, k)
        out.append(m)
    for m in out:
        assert m.pop("dynamic") == _is_dynamic(m)
    return out


def _is_dynamic(m):
    """The cluster has N_STATIC static slots (gNumberOfStaticSlots): a frame
    ID above it is sent in the dynamic segment and ends with a DTS."""
    return m["id"] > N_STATIC


def payload_bits(msg):
    """4 indicator bits + 11 (frame ID) + 6 (cycle count) + 7 (payload
    length) + 8 per payload byte. Reserved bit, CRCs and framing excluded."""
    return 4 + 11 + 6 + 7 + 8 * len(msg["data"])


def expected(msgs):
    """One text per payload byte, per frame, in order."""
    out = []
    for m in msgs:
        for i, b in enumerate(m["data"]):
            out.append("Data byte %d: 0x%02x" % (i, b))
    return out


# ---- frame construction (Protocol Spec v3.0.1, chapter 4 and 3.2.1)

def _crc(value, nbits, poly, size, init):
    reg = init
    for i in range(nbits - 1, -1, -1):
        bit = ((reg >> (size - 1)) & 1) ^ ((value >> i) & 1)
        reg = (reg << 1) & ((1 << size) - 1)
        if bit:
            reg ^= poly
    return reg


def frame_bytes(m):
    """Header (5 bytes), payload, frame CRC (3 bytes)."""
    words = len(m["data"]) // 2
    hc_in = (m["sync"] << 19) | (m["startup"] << 18) | (m["id"] << 7) | words
    hcrc = _crc(hc_in, 20, HCRC_POLY, HCRC_SIZE, HCRC_INIT)
    hdr = 0                                     # reserved bit = 0
    for v, w in ((m["ppi"], 1), (m["nfi"], 1), (m["sync"], 1), (m["startup"], 1),
                 (m["id"], 11), (words, 7), (hcrc, 11), (m["cycle"], 6)):
        hdr = (hdr << w) | v
    body = list(hdr.to_bytes(5, "big")) + list(m["data"])
    crc = _crc(int.from_bytes(bytes(body), "big"), 8 * len(body), CRC_POLY, CRC_SIZE, CRC_INIT_A)
    return body + list(crc.to_bytes(3, "big"))


def frame_bits(m):
    """FSS, then BSS (1,0) + 8 bits MSB first per byte, then FES (0,1)."""
    bits = [1]
    for b in frame_bytes(m):
        bits += [1, 0] + [(b >> (7 - k)) & 1 for k in range(8)]
    return bits + [0, 1]


CORNERS = ["fast_lowlong", "fast_lowshort", "slow_lowlong", "slow_lowshort"]


def _params(rng, corner):
    """Per-frame sender timing: bit time, asymmetry, TSS, DTS, idle gap."""
    if corner is None:
        return {
            "bit": BIT_NS * (1 + rng.uniform(-PPM_MAX, PPM_MAX)),
            "asym": rng.uniform(-ASYM_NS, ASYM_NS),
            "jit": lambda rising: rng.uniform(-JITTER_NS, JITTER_NS),
            "trunc": rng.uniform(0, TSS_TRUNC_MAX_BITS),
            "dts": rng.randint(*DTS_LOW_BITS),
            "idle": rng.uniform(*IDLE_EXTRA_NS),
        }
    fast = corner.startswith("fast")
    lowlong = corner.endswith("lowlong")
    s = 1 if lowlong else -1
    return {
        "bit": BIT_NS * (1 - PPM_MAX if fast else 1 + PPM_MAX),
        "asym": s * ASYM_NS,
        # jitter held at the end that adds to the asymmetry
        "jit": lambda rising: s * JITTER_NS if rising else -s * JITTER_NS,
        "trunc": TSS_TRUNC_MAX_BITS if fast else 0.0,
        "dts": DTS_LOW_BITS[0] if fast else DTS_LOW_BITS[1],
        "idle": IDLE_EXTRA_NS[0] if fast else IDLE_EXTRA_NS[1],
    }


def stimulus(msgs, rng, corner=None):
    """RxD of a channel-A FlexRay bus driver carrying msgs at 10 Mbit/s,
    sampled at 50 MHz (bit 16). Each frame: TSS (low, gdTSSTransmitter bits,
    possibly truncated), FSS, BSS+byte ..., FES, then for a dynamic-segment
    frame a DTS (low 1..20 bits, then high), then idle (CID of 11 bits plus
    1..10 us). Per frame: bit time within +-0.15 %, rising-edge asymmetry
    within +-20 ns, per-edge jitter within +-5 ns."""
    if corner is not None and corner not in CORNERS:
        raise ValueError(corner)
    if corner is None:
        tss_tx = rng.randint(*TSS_TX_RANGE)     # one cluster setting per signal
    else:
        tss_tx = TSS_TX_RANGE[0] if corner.startswith("fast") else TSS_TX_RANGE[1]
    lead = rng.randint(*LEAD_IDLE) if corner is None else LEAD_IDLE[0]
    edges = []                                  # (time ns, new level)
    t = lead * CLOCK_NS + (rng.uniform(0, CLOCK_NS) if corner is None else CLOCK_NS / 2)
    for m in msgs:
        p = _params(rng, corner)
        T = p["bit"]
        seq = [0] * tss_tx + frame_bits(m)
        if _is_dynamic(m):
            seq += [0] * p["dts"] + [1]
        level = 1
        for j, v in enumerate(seq):
            if v == level:
                continue
            te = t + j * T
            if v == 1:
                te += p["asym"] + p["jit"](True)
            else:
                te += p["jit"](False)
                if j == 0:
                    te += p["trunc"] * T        # truncation eats the TSS start
            edges.append((te, v))
            level = v
        t = t + len(seq) * T + CID_BITS * T + p["idle"]
    n = int(t / CLOCK_NS) + 1
    hi, lo = 1 << CHANNELS["channel"], 0
    out = []
    level, k = 1, 0
    for i in range(n):
        ti = i * CLOCK_NS
        while k < len(edges) and edges[k][0] <= ti:
            level = edges[k][1]
            k += 1
        out.append(hi if level else lo)
    assert level == 1 and k == len(edges)
    return out
