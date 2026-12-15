"""Receive-round hidden test for ook (sigrok "ook" decoder, Manchester mode).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

The sender is an Oregon Scientific protocol v3.0 OOK weather sensor, as the
demodulated data line of a 433.92 MHz OOK receiver shows it (high = carrier
on). Source: "Oregon Scientific RF Protocol Description" (wmrx00 project,
"OregonScientific-RF-Protocols.pdf"), sections "Version 3.0 Protocol",
"Manchester Coding" / "Version 2.1 Protocol" (bit polarity) and
"Message Formats" (nibble order, sensor id, channel, rolling code, flags,
checksum). See NOTES.md for every choice.

Clock: 50 MHz, one sample per clock. Signal: data on ui_in[0] (bit 16),
idle low (carrier off). The chip only listens; a weather sensor never
expects a reply.
"""

DECODER = "ook"
CHANNELS = {"data": 16}            # ui_in[0]
OPTIONS = {
    "invert": "no",                # high = carrier on
    "decodeas": "Manchester",
    "preamble": "1111",            # preamble of '1' bits = half-bit pulses
    "preamlen": "7",
    "diffmanvar": "1",             # unused in Manchester mode
}
STACK = ()
ANNOTATION = "1111"                # one text per decoded Manchester bit
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 6                     # 6 x up to 116 bits at 1024 bit/s fits 40 M clocks

# --- protocol constants (Oregon Scientific v3.0) -----------------------------
BIT_RATE = 1024.0                  # bit/s, "Version 3.0 Protocol"
PREAMBLE_BITS = 24                 # 24 '1' bits
SYNC_BITS = [0, 1, 0, 1]           # sync nibble, as sent
MIN_DATA, MAX_DATA = 1, 12         # sensor data nibbles per message (test range)

# --- tolerances (spec gives none; see NOTES.md) ------------------------------
RATE_TOL = 0.02                    # bit rate 1024 Hz +-2 %, per message
SKEW = 0.10                        # carrier-on half bits +-10 % of a half bit, per message
JITTER = 0.01                      # each edge +-1 % of a bit period
GAP_MIN, GAP_MAX = 5e-3, 10e-3     # carrier off between messages, seconds
LEAD = 1000                        # idle clocks before the first message
ON = 1 << CHANNELS["data"]       # the sample value with the carrier on

CORNERS = ["fast", "slow"]


# --- messages ----------------------------------------------------------------

def _rand_msg(rng, ndata):
    return {
        "id": rng.randrange(0x10000),
        "channel": rng.randrange(16),
        "rolling": rng.randrange(256),
        "flags": rng.randrange(16),
        "data": [rng.randrange(16) for _ in range(ndata)],
    }


def messages(rng):
    """Six sensor messages. Extremes: shortest (1 data nibble) and longest
    (12) data, all-zero and all-ones fields (long runs of equal bits), the
    rest random with random lengths."""
    lens = [MIN_DATA, MAX_DATA] + [rng.randint(MIN_DATA + 1, MAX_DATA - 1)
                                   for _ in range(N_MESSAGES - 2)]
    msgs = [_rand_msg(rng, n) for n in lens]
    lo, hi = msgs[0], msgs[1]
    lo.update(id=0x0000, channel=0, rolling=0, flags=0, data=[0] * len(lo["data"]))
    hi.update(id=0xFFFF, channel=15, rolling=255, flags=15, data=[15] * len(hi["data"]))
    msgs[2]["data"] = [rng.choice([0, 15]) for _ in msgs[2]["data"]]
    rng.shuffle(msgs)
    return msgs


def payload_bits(msg):
    """id 16 + channel 4 + rolling code 8 + flags 4 + 4 per data nibble
    (the checksum is a check field and not counted)."""
    return 16 + 4 + 8 + 4 + 4 * len(msg["data"])


def _nibbles(msg):
    """The nibbles after the sync nibble, in sending order, checksum last."""
    i, r = msg["id"], msg["rolling"]
    n = [i >> 12 & 15, i >> 8 & 15, i >> 4 & 15, i & 15, msg["channel"],
         r >> 4 & 15, r & 15, msg["flags"]] + list(msg["data"])
    s = sum(n) & 0xFF
    return n + [s & 15, s >> 4]          # checksum: low nibble first


def _bits(msg):
    """Every bit on the wire for one message, in sending order."""
    out = [1] * PREAMBLE_BITS + list(SYNC_BITS)
    for nib in _nibbles(msg):
        out += [nib >> k & 1 for k in range(4)]     # LSB first
    return out


def expected(msgs):
    """One '0'/'1' text per bit, preamble included. When the last bit of a
    message is 0 (carrier on in its second half), the decoder also shows the
    carrier-off edge that ends the transmission as one more '1'."""
    out = []
    for m in msgs:
        b = _bits(m)
        out += [str(x) for x in b]
        if b[-1] == 0:
            out.append("1")
    return out


# --- signal ------------------------------------------------------------------

def stimulus(msgs, rng, corner=None):
    """Manchester OOK: bit 1 = carrier on then off, bit 0 = off then on,
    the transition at mid-bit. Per message: bit rate and on/off skew; per
    edge: jitter; between messages: carrier-off gap."""
    if corner not in (None, "fast", "slow"):
        raise ValueError(corner)
    sig = [0] * LEAD
    t0 = float(LEAD)                    # running time in clocks (float)
    for m in msgs:
        if corner == "fast":
            rate, skew = BIT_RATE * (1 + RATE_TOL), -SKEW
        elif corner == "slow":
            rate, skew = BIT_RATE * (1 - RATE_TOL), +SKEW
        else:
            rate = BIT_RATE * (1 + rng.uniform(-RATE_TOL, RATE_TOL))
            skew = rng.uniform(-SKEW, SKEW)
        T = SAMPLERATE / rate
        jit = JITTER * T
        # half-bit levels
        halves = []
        for b in _bits(m):
            halves += [1, 0] if b else [0, 1]
        # edges: (time, new level). Nominal edge times on a constant clock;
        # a rising edge is moved early and a falling edge late by skew*T/4
        # (so carrier-on runs are longer by skew * T/2), then jittered.
        edges = []
        level = 0
        for k, h in enumerate(halves + [0]):
            if h != level:
                t = t0 + k * T / 2
                shift = (skew * T / 4) * (-1 if h == 1 else 1)
                if corner:              # at the corner: every edge at full
                    j = shift / abs(shift) * jit    # jitter, in the skew's direction
                else:
                    j = rng.uniform(-jit, jit)
                edges.append((t + shift + j, h))
                level = h
        t_end = t0 + len(halves) * T / 2
        for t, h in edges:
            n = int(round(t)) - len(sig)
            sig += [ON if h == 0 else 0] * n
        if corner == "fast":
            gap = GAP_MIN
        elif corner == "slow":
            gap = GAP_MAX
        else:
            gap = rng.uniform(GAP_MIN, GAP_MAX)
        t0 = max(t_end, len(sig)) + gap * SAMPLERATE
    sig += [0] * (int(round(t0)) - len(sig))
    return sig
