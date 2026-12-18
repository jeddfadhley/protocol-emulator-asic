"""Stimuli and cases for test/spacewire (PREREG.md), shared by the model
script (spw_model.py) and the RTL test (test/test_spacewire_rtl.py)."""
import math
import os
import random

import spw_ref as ref

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PROGS = os.path.join(ROOT, "sw", "programs", "added")
TX_PATH = os.path.join(PROGS, "spw_tx.pasm")
RX_PATH = os.path.join(PROGS, "spw_rx.pasm")

TX_D = 8            # uo_out[0]; S on 9 (uo_out[1])
RX_D = 9            # ui_in[1]; S on 10 (ui_in[2])
RX_S = 10


def chars(n, seed):
    """Link start (4 NULLs), FCT, n data characters with 00 FF 55 AA among
    them, an EOP, a Time-Code, EEP and two NULLs, in a fixed order per seed."""
    rnd = random.Random(seed)
    data = [0x00, 0xFF, 0x55, 0xAA] + [rnd.randrange(256) for _ in range(max(0, n - 4))]
    rnd.shuffle(data)
    data = data[:n]
    h = len(data) // 2
    return (["NULL"] * 4 + ["FCT"] + [("D", v) for v in data[:h]] + ["EOP", ("TIME", rnd.randrange(256))]
            + [("D", v) for v in data[h:]] + ["EEP", "NULL", "NULL"])


class DSSource:
    """D and S wires from a bit stream: bit k changes the wires at time
    t0 + k*T + u_k clocks, u_k uniform in [-J, J] (J < T/2, so the order
    holds). At clock n the wires show every change with time <= n. The D
    device must be registered first (it advances the clock)."""

    def __init__(self, bits, period, t0, jitter=0.0, seed=0):
        rnd = random.Random(seed)
        self.levels = ref.ds_encode(bits)
        self.times = [t0 + k * period + (rnd.uniform(-jitter, jitter) if jitter else 0.0)
                      for k in range(len(bits))]
        self.end = math.ceil(self.times[-1]) + 1
        self.n = -1
        self.i = 0
        self.go = False
        self.d = _Wire(self, 0)
        self.s = _Wire(self, 1)

    def tick(self):
        if not self.go:
            return
        self.n += 1
        while self.i < len(self.times) and self.times[self.i] <= self.n:
            self.i += 1

    def level(self, w):
        return self.levels[self.i - 1][w] if self.i else 0


class _Wire:
    def __init__(self, src, w):
        self.src, self.w = src, w

    def step(self, wires):
        if self.w == 0:
            self.src.tick()
        return self.src.level(self.w)


class DSMonitor:
    """Records (clock, D, S) at every change of the TX wires (pins base, base+1)."""

    def __init__(self, base=TX_D):
        self.base = base
        self.n = 0
        self.last = (0, 0)
        self.changes = []

    def step(self, wires):
        lv = ((wires >> self.base) & 1, (wires >> (self.base + 1)) & 1)
        if lv != self.last:
            self.changes.append((self.n, *lv))
            self.last = lv
        self.n += 1


def check_tx(sent_chars, mon, div):
    """PREREG T-criteria: decoded characters equal the sent ones, no step
    changes both wires, every bit interval is CLKDIV + 1 clocks, and the
    first change is on S."""
    lv = [(d, s) for _, d, s in mon.changes]
    bits, both = ref.ds_decode(lv)
    got, perr, left = ref.decode_chars(bits)
    t = [c for c, _, _ in mon.changes]
    iv = sorted(set(b - a for a, b in zip(t, t[1:])))
    first_on_s = bool(mon.changes) and mon.changes[0][1:] == (0, 1)
    ok = (got == sent_chars and not perr and left == 0 and not both
          and iv == [div + 1] and first_on_s)
    return dict(bits=len(bits), chars_sent=len(sent_chars), chars_ok=got == sent_chars,
                parity_errors=len(perr), leftover_bits=left, both_wires_changed=len(both),
                intervals=iv, first_change_on_s=first_on_s,
                rate_mbps=round(50 / (div + 1), 3), passed=ok)


def check_rx(sent_bits, words):
    """PREREG R-criteria: the received bits are the sent bits, bit for bit,
    and every whole word arrived."""
    got = ref.unpack_rx(words)
    want = sent_bits[:16 * len(words)]
    first_bad = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), None)
    full = len(words) == len(sent_bits) // 16
    ok = got == want and full
    chars, perr, _ = ref.decode_chars(got)
    return dict(bits_sent=len(sent_bits), words=len(words), all_words=full,
                first_bad_bit=first_bad, chars_decoded=len(chars),
                parity_errors=len(perr), passed=ok)


# ---- the pre-registered cases ----
TX_DIVS = (0, 4, 24)                     # 50, 10, 2 Mb/s
TX_MODEL_N = {0: 512, 4: 512, 24: 512}   # data characters
TX_RTL_N = {0: 64, 4: 64, 24: 16}

RX_T = (4.0, 4.5, 5.0, 5.5, 6.0, 7.0, 8.0, 10.0, 25.0)   # clocks a bit
RX_T_ERR = (50 / 11, 50 / 9)             # 11 and 9 Mb/s: 10 Mb/s +-10 % (clause 6.6.5)
RX_JITTER = (0.0, 1.0)                   # clocks, uniform +-J per edge
RX_SEEDS = (1, 2, 3, 4)
RX_MODEL_N = 200
RX_RTL = [(5.0, 0.0, 64), (5.0, 1.0, 64), (4.5, 0.0, 64), (50 / 11, 0.0, 64),
          (50 / 9, 0.0, 64), (25.0, 0.0, 16)]
LOOP_DIV = 4
LOOP_N = {"model": 512, "rtl": 64}
