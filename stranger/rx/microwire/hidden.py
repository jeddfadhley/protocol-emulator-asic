"""Receive-round hidden test for microwire.

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

The sender is a Microwire bus master talking to a 93Cx6-family serial
EEPROM (National Semiconductor MICROWIRE; Microchip 93XX46/56/66/76/86
datasheets, "Functional Description" and the instruction-set tables; AC
characteristics table, 2.5 V <= Vcc < 4.5 V column). The chip listens on
CS, SK, DI (= the decoder's SI) and DO (= SO). A message is the string of
DI bits the master clocks in after the start bit while CS is high.

DO is driven only by the EEPROM. The decoder needs that channel, so the
signal carries DO as a bus monitor sees it with the usual pull-up: high
(released) except during a READ (dummy 0 then data) and during the
master's ready/busy poll after a programming instruction (low = busy, then
high = ready). See NOTES.md.

Clock: one sample per chip clock, 50 MHz (20 ns).
"""

DECODER = "microwire"
CHANNELS = {"cs": 16, "sk": 17, "si": 18, "so": 19}   # ui_in[0..3]
OPTIONS = {}             # the decoder has no options
STACK = ()
ANNOTATION = "si-bit"    # one text per DI bit after the start bit: the whole message
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

CS, SK, SI, SO = (1 << b for b in (16, 17, 18, 19))
IDLE = SO                # CS low, SK low, DI low, DO released (pulled high)

# ---- timing, in clocks of 20 ns (spec values: see NOTES.md) ----
HALF_MIN = 13            # tCKH, tCKL >= 250 ns  -> 13 clocks (260 ns); f_SK <= 1.92 MHz
HALF_MAX = 100           # slowest sender: 250 kHz SK (2 us high, 2 us low)
JITTER = 0.10            # each half period = nominal/2 * (1 +- 10 %), inside [13, 100]
T_DIS = 5                # DI setup before SK rise >= 100 ns
T_CSS = 5                # CS rise to first SK rise >= 100 ns
T_CSL = 13               # CS low between instructions >= 250 ns
T_CSL_MAX = 500          # real senders: up to 10 us between instructions
T_CSH_MIN = 1            # last SK fall to CS fall: spec 0 ns; 1 clock so the edges are distinct
T_PD_MAX = 12            # DO valid after SK rise <= 250 ns (READ data)
T_SV_MAX = 12            # DO status valid after CS rise <= 250 ns
PROG_MIN = 50_000        # self-timed programming: >= 1 ms (fast part)
PROG_MAX = 300_000       # WRITE / ERASE / ERAL <= 6 ms
PROG_MAX_WRAL = 750_000  # WRAL <= 15 ms
REACT = (5, 500)         # master sees READY, drops CS: 100 ns .. 10 us
LEAD = (1000, 2000)      # idle before the first instruction
END_IDLE = 100

WIDTHS = [6, 7, 8, 9, 10, 11]   # address bits: 93x46 x16/x8, 93x56/66 x16/x8, 93x76/86 x16/x8


def _word(a):
    return 16 if a % 2 == 0 else 8   # even address width = x16 organization, odd = x8


def _bits(v, n):
    return format(v, f"0{n}b") if n else ""


def _val(rng, n, kind=None):
    kind = kind or rng.choice(["zero", "ones", "rand", "rand"])
    return {"zero": 0, "ones": (1 << n) - 1}.get(kind, rng.getrandbits(n))


def _frame(rng, op, a=None, kind_addr=None, kind_data=None, k=None):
    a = a if a is not None else rng.choice(WIDTHS)
    w = _word(a)
    if op == "EWEN":
        return "0011" + _bits(rng.getrandbits(a - 2), a - 2)
    if op == "EWDS":
        return "0000" + _bits(rng.getrandbits(a - 2), a - 2)
    if op == "ERAL":
        return "0010" + _bits(rng.getrandbits(a - 2), a - 2)
    if op == "WRAL":
        return "0001" + _bits(rng.getrandbits(a - 2), a - 2) + _bits(_val(rng, w, kind_data), w)
    if op == "WRITE":
        return "01" + _bits(_val(rng, a, kind_addr), a) + _bits(_val(rng, w, kind_data), w)
    if op == "ERASE":
        return "11" + _bits(_val(rng, a, kind_addr), a)
    if op == "READ":
        k = k or rng.choice([1, 2])
        return "10" + _bits(_val(rng, a, kind_addr), a) + "0" * (w * k)
    raise ValueError(op)


PROGRAMMING = {"01", "11"}      # WRITE, ERASE; and 00 01 (WRAL), 00 10 (ERAL)


def _op(msg):
    if msg[:2] == "00":
        return {"11": "EWEN", "00": "EWDS", "10": "ERAL", "01": "WRAL"}[msg[2:4]]
    return {"01": "WRITE", "10": "READ", "11": "ERASE"}[msg[:2]]


def messages(rng):
    """12 instruction frames, as DI bit strings after the start bit."""
    mid = [
        _frame(rng, "WRITE", kind_addr="ones", kind_data="ones"),
        _frame(rng, "WRITE", kind_addr="zero", kind_data="zero"),
        _frame(rng, "WRITE"),
        _frame(rng, "READ", a=10, k=2),          # longest frame: 2 + 10 + 32 = 44 bits
        _frame(rng, "READ", a=rng.choice([7, 9, 11]), k=1),
        _frame(rng, "READ"),
        _frame(rng, "ERASE"),
        _frame(rng, "ERAL"),
        _frame(rng, "WRAL"),
        _frame(rng, rng.choice(["WRITE", "READ", "ERASE"])),
    ]
    rng.shuffle(mid)
    return [_frame(rng, "EWEN", a=6)] + mid + [_frame(rng, "EWDS", a=rng.choice(WIDTHS))]


def payload_bits(msg):
    return len(msg)


def expected(msgs):
    return ["SI bit: %s" % b for m in msgs for b in m]


CORNERS = ["fast", "slow"]


def _pick(rng, corner, lo, hi, fast_is_lo=True):
    if corner == "fast":
        return lo if fast_is_lo else hi
    if corner == "slow":
        return hi if fast_is_lo else lo
    return rng.randint(lo, hi)


def stimulus(msgs, rng, corner=None):
    ev = []                     # (time, mask, level)

    def put(t, m, v):
        ev.append((t, m, v))

    t = _pick(rng, corner, *LEAD)
    for i, msg in enumerate(msgs):
        op = _op(msg)
        # nominal SK half period for this instruction (sender's clock setting)
        if corner == "fast":
            nom = HALF_MIN
        elif corner == "slow":
            nom = HALF_MAX
        else:
            nom = rng.uniform(HALF_MIN, HALF_MAX)

        def half():
            if corner:
                return nom
            return max(HALF_MIN, min(HALF_MAX, round(nom * (1 + rng.uniform(-JITTER, JITTER)))))

        # CS rises; start bit on DI; first SK rise after tCSS (and DI setup)
        put(t, CS, 1)
        css = _pick(rng, corner, T_CSS, T_CSS + 2 * HALF_MAX if corner else T_CSS + 2 * round(nom))
        put(t, SI, 1)           # DI set with CS (setup = tCSS >= tDIS)
        rise = t + css
        bits = "1" + msg        # start bit, then the message
        # READ: DO goes to dummy 0 on the rising edge that clocks A0 in, then
        # a data bit on every later rising edge
        if op == "READ":
            a_end = None
            # address width (the 12 READ lengths are distinct for every A and k): frame = 2 + A + w*k, w = 16 (A even) or 8 (A odd)
            for a in WIDTHS:
                rest = len(msg) - 2 - a
                if rest > 0 and rest % _word(a) == 0 and rest // _word(a) in (1, 2):
                    a_end = 1 + 2 + a          # index in bits of A0's rising edge (0 = start bit)
                    break
            assert a_end is not None, msg
        for j, b in enumerate(bits):
            hi = half()
            lo = half()
            put(rise, SK, 1)
            if op == "READ" and j >= a_end - 1:
                tpd = _pick(rng, corner, 1, min(T_PD_MAX, hi - 1))
                level = 0 if j == a_end - 1 else rng.getrandbits(1)
                put(rise + tpd, SO, level)
            fall = rise + hi
            put(fall, SK, 0)
            if j + 1 < len(bits):
                # DI changes during SK low: >= tDIS before the next rise
                d = _pick(rng, corner, 0, lo - T_DIS, fast_is_lo=False)
                put(fall + d, SI, int(bits[j + 1]))
                rise = fall + lo
            else:
                csh = _pick(rng, corner, T_CSH_MIN, HALF_MAX if corner else max(T_CSH_MIN, round(nom)))
                t = fall + csh
                cs_fall = t     # the self-timed cycle starts here
                put(t, CS, 0)
                put(t, SI, 0)
                put(t, SO, 1)   # DO released
        if i + 1 == len(msgs):
            t += END_IDLE
            break
        t += _pick(rng, corner, T_CSL, T_CSL_MAX)
        if msg[:2] in PROGRAMMING or op in ("ERAL", "WRAL"):
            # the master polls ready/busy: CS high, DO low (busy) until the
            # self-timed cycle ends, then high (ready); master drops CS
            pmax = PROG_MAX_WRAL if op == "WRAL" else PROG_MAX
            prog = _pick(rng, corner, PROG_MIN, pmax)
            put(t, CS, 1)
            sv = _pick(rng, corner, 1, T_SV_MAX)
            put(t + sv, SO, 0)
            ready = max(cs_fall + prog, t + sv + 1)
            put(ready, SO, 1)
            t = ready + _pick(rng, corner, *REACT)
            put(t, CS, 0)
            t += _pick(rng, corner, T_CSL, T_CSL_MAX)
    # render
    ev.sort(key=lambda e: e[0])
    out = []
    v = IDLE
    pos = 0
    for when, m, level in ev:
        if when > pos:
            out.extend([v] * (when - pos))
            pos = when
        v = (v | m) if level else (v & ~m)
    out.extend([v] * (t - pos + 1))
    assert out[-1] == IDLE, hex(out[-1])
    return out
