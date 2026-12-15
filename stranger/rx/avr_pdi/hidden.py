"""Receive-round hidden test for avr_pdi (Atmel/Microchip XMEGA Program and
Debug Interface, PDI physical layer over the RESET/PDI_CLK and PDI_DATA pins).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file.

Spec: Atmel XMEGA AU Manual (Atmel-8331), chapter "PDI - Program and Debug
Interface": "PDI Physical" (enabling, disabling, frame format and
characters, serial transmission and reception, direction change / guard
time), "PDI Controller" (instruction set, NVM programming key) and the PDI
control/status register description (STATUS, RESET, CTRL.GUARDTIME).

One message = one PDI instruction sent by the programmer, with its operands
and data, and (for the load instructions) the data the device returned on
the same wire, as a bus monitor sees it. See TASK.md / NOTES.md.

Clock: one sample per chip clock, 50 MHz.
"""
import math

DECODER = "avr_pdi"
CHANNELS = {"reset": 16, "data": 17}   # PDI_CLK on ui_in[0], PDI_DATA on ui_in[1]
OPTIONS = {}
STACK = ()
ANNOTATION = "cmd-data"   # one text per instruction: mnemonic, operands, all data items
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000

N_MESSAGES = 12

OPS = ["LDS", "LD", "STS", "ST", "LDCS", "REPEAT", "STCS", "KEY"]
OPCODE = {op: i for i, op in enumerate(OPS)}
PTR_NICE = ["*(ptr)", "*(ptr++)", "ptr"]
REG_NAME = {0: "status", 1: "reset", 2: "ctrl"}
NVM_KEY = 0x1289AB45CDD888FF          # the NVM programming key (PDI controller)
GT_BITS = [128, 64, 32, 16, 8, 4, 2, 2]   # CTRL.GUARDTIME[2:0] -> idle bits


# ----------------------------------------------------------------- messages

def _val(rng, nbytes):
    """A value of nbytes bytes, with the extremes drawn often."""
    top = (1 << (8 * nbytes)) - 1
    r = rng.random()
    if r < 0.15:
        return 0
    if r < 0.30:
        return top
    return rng.randint(0, top)


def _items(rng, dsize, n):
    return [_val(rng, dsize) for _ in range(n)]


def messages(rng):
    """About 12-16 PDI instructions covering every opcode, address widths
    1-4, data widths 1-4, all three pointer modes, the three control
    registers, REPEAT with every count width, and the NVM key."""
    units = []

    def lds():
        a, d = rng.randint(1, 4), rng.randint(1, 4)
        return [{"op": "LDS", "asize": a, "dsize": d, "addr": _val(rng, a),
                 "data": _items(rng, d, 1)}]

    def sts():
        a, d = rng.randint(1, 4), rng.randint(1, 4)
        return [{"op": "STS", "asize": a, "dsize": d, "addr": _val(rng, a),
                 "data": _items(rng, d, 1)}]

    def ldst(op, n=1):
        d = rng.randint(1, 4)
        return {"op": op, "ptr": rng.randint(0, 2), "dsize": d, "data": _items(rng, d, n)}

    def rep(op):
        w = rng.randint(1, 4)
        count = rng.choice([0, 1, rng.randint(2, 15), 15])
        r = {"op": "REPEAT", "dsize": w, "data": [count]}
        m = ldst(op, count + 1)
        if m["ptr"] == 2:            # repeated access goes through *(ptr++)
            m["ptr"] = 1
        return [r, m]

    def stcs():
        reg = rng.randint(0, 2)
        v = {0: rng.choice([0x00, 0x02]), 1: _val(rng, 1), 2: rng.randint(0, 7)}[reg]
        return [{"op": "STCS", "reg": reg, "data": [v]}]

    def ldcs():
        return [{"op": "LDCS", "reg": rng.randint(0, 2), "data": [0]}]  # reply set below

    units = [lds(), sts(), [ldst("LD")], [ldst("ST")], ldcs(), stcs(),
             [{"op": "KEY", "data": [NVM_KEY]}], rep("LD"), rep("ST")]
    extra = [lds, sts, lambda: [ldst("LD")], lambda: [ldst("ST")], ldcs, stcs,
             lambda: rep(rng.choice(["LD", "ST"]))]
    for _ in range(rng.randint(1, 3)):
        units.append(rng.choice(extra)())
    rng.shuffle(units)
    msgs = [m for u in units for m in u]

    # The device's replies to LDCS follow its state (a monitor sees what the
    # device really returns): STATUS.NVMEN after KEY, RESET reads 1 while
    # 0x59 holds the device in reset, CTRL returns GUARDTIME.
    status, reset, ctrl = 0, 0, 0
    for m in msgs:
        if m["op"] == "KEY":
            status = 0x02
        elif m["op"] == "STCS":
            v = m["data"][0]
            if m["reg"] == 0:
                status = v & 0x02
            elif m["reg"] == 1:
                reset = 1 if v == 0x59 else 0
            else:
                ctrl = v & 0x07
        elif m["op"] == "LDCS":
            m["data"] = [[status, reset, ctrl][m["reg"]]]
    return msgs


def _width(m):
    return {"LDCS": 1, "STCS": 1, "KEY": 8}.get(m["op"], m.get("dsize"))


def payload_bits(msg):
    """8 for the instruction byte, 8 per address byte, 8 per data byte
    (every data item, both directions)."""
    return 8 + 8 * msg.get("asize", 0) + 8 * _width(msg) * len(msg["data"])


def _hex(v, nbytes):
    return "0x{:0{}x}".format(v, 2 * nbytes)


def expected(msgs):
    out = []
    for m in msgs:
        op, w = m["op"], _width(m)
        parts = [op]
        if op in ("LD", "ST"):
            parts.append(PTR_NICE[m["ptr"]])
        if op in ("LDCS", "STCS"):
            parts.append(REG_NAME[m["reg"]])
        if op in ("LDS", "STS"):
            parts.append(_hex(m["addr"], m["asize"]))
        parts += [_hex(v, w) for v in m["data"]]
        out.append(" ".join(parts))
    return out


# ----------------------------------------------------------------- the wire

def _le(v, n):
    return [(v >> (8 * i)) & 0xFF for i in range(n)]


def _wire(m):
    """(programmer bytes, device bytes) of one instruction."""
    op, w = m["op"], _width(m)
    if op in ("LDS", "STS"):
        first = OPCODE[op] << 5 | (m["asize"] - 1) << 2 | (w - 1)
    elif op in ("LD", "ST"):
        first = OPCODE[op] << 5 | m["ptr"] << 2 | (w - 1)
    elif op in ("LDCS", "STCS"):
        first = OPCODE[op] << 5 | m["reg"]
    elif op == "REPEAT":
        first = OPCODE[op] << 5 | (w - 1)
    else:                                   # KEY
        first = OPCODE[op] << 5
    prog = [first]
    if op in ("LDS", "STS"):
        prog += _le(m["addr"], m["asize"])
    data = [b for v in m["data"] for b in _le(v, w)]
    if op in ("LDS", "LD", "LDCS"):
        return prog, data
    return prog + data, []


def _frame(byte):
    """Start (0), 8 data bits LSB first, even parity, two stop bits (1)."""
    bits = [0] + [(byte >> i) & 1 for i in range(8)]
    bits.append(bin(byte).count("1") & 1)
    return bits + [1, 1]


# Timing (see NOTES.md for the sources of each range).
F_NOM = 1.0e6            # PDI_CLK nominal
F_TOL = 0.10             # programmer's clock: +-10 % per session
JIT = 0.05               # each PDI_CLK period: +-5 % around the session's period
DUTY = (0.40, 0.60)      # high fraction of each PDI_CLK period
DATA_DELAY = (0, 5)      # clocks (0-100 ns) from PDI_CLK falling to PDI_DATA change
GAP_BITS = (0, 12)       # idle bits between instructions (up to one IDLE character)
BYTE_GAP = (0, 2)        # idle bits between the programmer's frames in one instruction
ENABLE_IDLE = (16, 24)   # PDI_CLK cycles with PDI_DATA high before the first instruction
TRAIL_IDLE = (2, 12)     # idle bits after the last instruction, then PDI_CLK stops high
LEAD = (1000, 2000)      # clocks of PDI_DATA high before the first PDI_CLK edge (20-40 us)

CORNERS = ["fast", "fast_short_low", "slow"]


def stimulus(msgs, rng, corner=None):
    if corner is not None and corner not in CORNERS:
        raise ValueError(corner)
    fast = corner in ("fast", "fast_short_low")
    slow = corner == "slow"

    def pick(lo, hi, low_end):
        if corner is None:
            return rng.uniform(lo, hi)
        return lo if low_end else hi

    def pick_int(lo, hi, low_end):
        if corner is None:
            return rng.randint(lo, hi)
        return lo if low_end else hi

    f = pick(F_NOM * (1 - F_TOL), F_NOM * (1 + F_TOL), slow)
    period = SAMPLERATE / f

    bits = []          # list of PDI_DATA values, one per PDI_CLK period
    bits += [1] * pick_int(*ENABLE_IDLE, fast)
    gt = 128           # GUARDTIME after enable
    for i, m in enumerate(msgs):
        if i:
            bits += [1] * pick_int(*GAP_BITS, fast)
        prog, dev = _wire(m)
        for k, b in enumerate(prog):
            if k:
                bits += [1] * pick_int(*BYTE_GAP, fast)
            bits += _frame(b)
        if dev:
            bits += [1] * gt                     # the device's guard time
            for b in dev:
                bits += _frame(b)
        if m["op"] == "STCS" and m["reg"] == 2:
            gt = GT_BITS[m["data"][0] & 7]
    bits += [1] * pick_int(*TRAIL_IDLE, fast)

    lead = pick_int(*LEAD, fast)
    sig = [0b11 << 16] * lead
    t = float(lead)
    for b in bits:
        p = period * (1 + (rng.uniform(-JIT, JIT) if corner is None else (-JIT if fast else JIT)))
        if corner is None:
            duty = rng.uniform(*DUTY)
        else:
            duty = DUTY[0] if corner == "fast" else DUTY[1]
        delay = pick_int(*DATA_DELAY, slow)
        t_fall = int(round(t))
        t_rise = int(round(t + p * (1 - duty)))
        t_end = int(round(t + p))
        t_rise = max(t_rise, t_fall + delay + 2)
        t_end = max(t_end, t_rise + 2)
        prev = (sig[-1] >> 17) & 1
        lo_old = (1 << 17) * prev            # clock low, data still the old value
        lo_new = (1 << 17) * b               # clock low, new data
        sig += [lo_old] * delay
        sig += [lo_new] * (t_rise - t_fall - delay)
        sig += [lo_new | 1 << 16] * (t_end - t_rise)
        t = t + p
        if t < t_end:
            t = float(t_end)
    # PDI_CLK stays high, PDI_DATA high: the PDI disables itself after ~100 us
    sig += [0b11 << 16] * 1000
    return sig
