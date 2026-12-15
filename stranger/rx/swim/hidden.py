"""Receive-round hidden test for swim (STM8 SWIM, low-speed mode).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

The signal is one SWIM session as a bus monitor on the SWIM line sees it:
the host's entry sequence, the target's synchronization frame, then one
SWIM command per message (SRST, ROTF or WOTF), every frame acknowledged
(the normal reply). For ROTF the data bytes are sent by the target and
acknowledged by the host, as on a real bus.

Spec: ST UM0470 "STM8 SWIM communication protocol and debug module"
(entry sequence, synchronization frame, low-speed bit format, frame
format, SRST/ROTF/WOTF commands).
"""

DECODER = "swim"
CHANNELS = {"swim": 16}            # ui_in[0]; open drain with pull-up, idles high
OPTIONS = {"debug": "no"}
STACK = ()
ANNOTATION = "byte-write"          # every host frame: command, count, address bytes, written data
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

HIGH = 1 << CHANNELS["swim"]
CMD_CODE = {"SRST": 0, "ROTF": 1, "WOTF": 2}

# ---- timing tolerances (see NOTES.md / TASK.md) ----
F_SWIM_NOM = 8e6                   # SWIM clock = HSI(16 MHz)/2, low speed
F_SWIM_TOL = 0.05                  # HSI RC oscillator, over temperature/voltage
HOST_TOL = 0.01                    # host bit clock vs the target's (host syncs on the sync frame)
JITTER_S = 10e-9                   # edge jitter, +-10 ns
ENTRY_F_TOL = 0.01                 # host's 1 kHz / 2 kHz entry pulses
ENTRY_LOW_S = (50e-6, 500e-6)      # initial low before the entry pulses
SYNC_DELAY_S = (1e-6, 8e-6)        # end of entry sequence -> target's sync frame
TURN_CLK = (0, 2)                  # turnaround before the ACK bit, in SWIM clocks
FRAME_GAP_S = (0.0, 2e-6)          # ACK end -> next frame's start bit within one command
MSG_GAP_S = (2e-6, 10e-6)          # between commands (and after the sync frame)


def _bytes(rng, n):
    pool = [0x00, 0xFF, 0x55, 0xAA, 0x01, 0x80]
    return [rng.choice(pool) if rng.random() < 0.25 else rng.randrange(256) for _ in range(n)]


def messages(rng):
    """SWIM commands. SRST: {"cmd": "SRST"}. ROTF / WOTF:
    {"cmd": "ROTF"|"WOTF", "addr": 0..0xFFFFFF, "data": [1..255 bytes]}
    (for ROTF the data the target returned, for WOTF the data the host
    wrote; the byte count on the wire is len(data))."""
    n = rng.randint(11, 14)
    kinds = ["SRST", "SRST", "ROTF", "ROTF", "ROTF", "WOTF", "WOTF", "WOTF", "WOTF"]
    while len(kinds) < n:
        kinds.append(rng.choice(["ROTF", "WOTF", "WOTF", "SRST"]))
    rng.shuffle(kinds)
    # first command of a real session: write SWIM_CSR (0x7F80)
    kinds.remove("WOTF")
    kinds.insert(0, "WOTF")
    rw = [i for i, k in enumerate(kinds) if k != "SRST"]
    special_addr = {rw[1]: 0x000000, rw[2]: 0xFFFFFF}
    long_one = rng.choice(rw[1:])               # one command with the maximum 255 bytes
    one_byte = rng.choice([i for i in rw if i != long_one])
    msgs = []
    for i, k in enumerate(kinds):
        if k == "SRST":
            msgs.append({"cmd": "SRST"})
            continue
        if i == 0:
            addr, nbytes = 0x007F80, 1
        else:
            addr = special_addr.get(i, rng.choice([rng.randrange(1 << 24), rng.randrange(0x8000),
                                                   0x008000 + rng.randrange(0x8000)]))
            nbytes = 255 if i == long_one else 1 if i == one_byte else rng.randint(1, 24)
        msgs.append({"cmd": k, "addr": addr, "data": _bytes(rng, nbytes)})
    return msgs


def payload_bits(msg):
    """3 command bits; ROTF/WOTF add 8 (count) + 24 (address) + 8 per data byte."""
    if msg["cmd"] == "SRST":
        return 3
    return 3 + 8 + 24 + 8 * len(msg["data"])


def expected(msgs):
    """The value of every host-sent frame: command, then for ROTF/WOTF the
    count, the three address bytes (E, H, L) and, for WOTF, the data."""
    out = []
    for m in msgs:
        out.append("0x%02x" % CMD_CODE[m["cmd"]])
        if m["cmd"] == "SRST":
            continue
        a = m["addr"]
        out += ["0x%02x" % v for v in (len(m["data"]), a >> 16 & 0xFF, a >> 8 & 0xFF, a & 0xFF)]
        if m["cmd"] == "WOTF":
            out += ["0x%02x" % v for v in m["data"]]
    return out


CORNERS = ["fast", "slow"]


def _pick(rng, corner, lo, hi):
    if corner == "fast":
        return lo
    if corner == "slow":
        return hi
    return rng.uniform(lo, hi)


def stimulus(msgs, rng, corner=None):
    edges = []                      # (time in s, level) transitions
    t = 0.0
    lead = 40e-6                    # idle high before the session (>= 1,000 samples)
    t = lead

    def low(dur):
        nonlocal t
        edges.append((t, 0))
        edges.append((t + dur, 1))
        t += dur

    # SWIM clock of the target for this session (fast: +5 %, slow: -5 %)
    f_t = F_SWIM_NOM * (1 + _pick(rng, corner, F_SWIM_TOL, -F_SWIM_TOL))

    # entry sequence: low, then 4 pulses at 1 kHz and 4 at 2 kHz (high half, low half)
    fe = 1e3 * (1 + _pick(rng, corner, ENTRY_F_TOL, -ENTRY_F_TOL))
    edges.append((t, 0))
    t += _pick(rng, corner, *ENTRY_LOW_S)
    for k in range(8):
        half = 0.5 / fe if k < 4 else 0.25 / fe
        edges.append((t, 1))
        t += half
        edges.append((t, 0))
        t += half
    edges.append((t, 1))
    # target's synchronization frame: 128 SWIM clocks low
    t += _pick(rng, corner, *SYNC_DELAY_S)
    low(128 / f_t)

    def send_bits(bits, f):
        nonlocal t
        for b in bits:
            lo = (2 if b else 20) / f
            edges.append((t, 0))
            edges.append((t + lo, 1))
            t += 22 / f

    def frame(value, nbits, from_host, f_h):
        nonlocal t
        bits = [value >> i & 1 for i in range(nbits - 1, -1, -1)]
        par = 0
        for b in bits:
            par ^= b
        f_send, f_ack = (f_h, f_t) if from_host else (f_t, f_h)
        send_bits([0 if from_host else 1] + bits + [par], f_send)
        t += _pick(rng, corner, TURN_CLK[0] / f_ack, TURN_CLK[1] / f_ack)
        send_bits([1], f_ack)                   # ACK from the receiving side

    for m in msgs:
        t += _pick(rng, corner, *MSG_GAP_S)
        f_h = f_t * (1 + _pick(rng, corner, HOST_TOL, -HOST_TOL))
        frame(CMD_CODE[m["cmd"]], 3, True, f_h)
        if m["cmd"] == "SRST":
            continue
        a = m["addr"]
        for v in (len(m["data"]), a >> 16 & 0xFF, a >> 8 & 0xFF, a & 0xFF):
            t += _pick(rng, corner, *FRAME_GAP_S)
            frame(v, 8, True, f_h)
        for v in m["data"]:
            t += _pick(rng, corner, *FRAME_GAP_S)
            frame(v, 8, m["cmd"] == "WOTF", f_h)
    t += 20e-6

    jit = 0.0 if corner else JITTER_S
    sig = []
    level, pos = 1, 0
    for (te, lv) in edges:
        n = int(round((te + (rng.uniform(-jit, jit) if jit else 0.0)) * SAMPLERATE))
        n = max(n, pos + 1)
        sig += [HIGH if level else 0] * (n - pos)
        pos, level = n, lv
    n = int(round(t * SAMPLERATE))
    sig += [HIGH if level else 0] * (n - pos)
    assert level == 1
    return sig
