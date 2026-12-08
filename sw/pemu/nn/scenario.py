"""v5 stage 3.4 end to end: record an unknown signal -> classify it on chip
(the recogniser firmware, sw/pemu/nn/firmware.py) -> load the decoder the
class names -> the decoder's own checks confirm the class (decode) or not
("not sure").

Runs on the reference model (sw/pemu/model.py) by default; `ops` records
every clock's bus and pin inputs, which test/test_cosim.py replays on the
RTL. Decoders: NRZ -> uart_rx (8N1, rate from the recogniser's unit U, about
one bit), its check is the stop bit (framing error = event flag 0). Classes
with no decoder here, UNKNOWN, and a "not sure" vote give "not sure".
"""

import bisect
import random

from ..asm import assemble_file
from ..model import Core
from . import firmware as F
from . import onchip as O
import os

PIN = 8            # ui_in[0]: the recogniser's and the decoder's input
PROGRAMS = os.path.join(os.path.dirname(__file__), "..", "..", "programs")


def uart_wave(text, bit, start, rng, gap=(1, 4), parity=False):
    """Edge times of 8N1 (or 8E1) frames (idle high) for the bytes of `text`."""
    edges, level, t = [], 1, start
    for ch in text:
        bits = [0] + [(ch >> i) & 1 for i in range(8)] + ([bin(ch).count("1") & 1] if parity else []) + [1]
        for b in bits:
            if b != level:
                edges.append(t)
                level = b
            t += bit
        t += bit * rng.randint(*gap)
    return edges, t


def noise_wave(n, start, rng, lo=40, hi=4000):
    """Random toggles: no protocol."""
    edges, t = [], start
    for _ in range(n):
        t += rng.randint(lo, hi)
        edges.append(t)
    return edges, t


class Bench:
    """The model chip with a waveform on PIN, a host driver and a recording
    of every clock's inputs (we, re, rc, addr, wdata, pins)."""

    def __init__(self, edges, idle=1):
        self.core, self.edges, self.idle, self.t = Core(), edges, idle, 0
        self.ops, self.starts = [], []
        self.arms = []
        self.await_capture_start = self.check_capture_arm = False

    def pins(self):
        n = bisect.bisect_right(self.edges, self.t)
        return (self.idle ^ (n & 1)) << PIN

    def clock(self, we=0, re=0, rc=0, addr=0, wdata=0, pre=0):
        p = self.pins()
        self.ops.append((we, re, rc, addr, wdata, p, pre))
        self.core.clock(ui_in=p >> 8, uio_in=p & 255, we=bool(we), re=bool(re), rc=bool(rc),
                        addr=addr, wdata=wdata, pre=bool(pre))
        if self.await_capture_start and we and addr == 0x60 and wdata & 0x10:
            # RESTART acts at t+1; the first evaluation is t+3. Phase a
            # falls through the two-clock JMP at PC 0, then runs PCs 1..13
            # in one clock each. Its first edge WAIT arms at t+18.
            self.arms.append(self.t + 18)
            self.await_capture_start = False
            self.check_capture_arm = True
        if self.check_capture_arm:
            assert bool(self.core.engines[0].armed) == (self.t == self.arms[-1])
            if self.t == self.arms[-1]:
                self.check_capture_arm = False
        self.t += 1

    def host(self):
        return F.Host(lambda a, d: self.clock(1, 0, 0, a, d), self.core.read,
                      lambda n: [self.clock() for _ in range(n)], pin=PIN,
                      pre=lambda a: self.clock(addr=a, pre=1))

    def pop(self, port):
        """Read one word from an RX FIFO port (load, then commit)."""
        v = self.core.read(port)
        self.clock(re=1, addr=port)
        self.clock(rc=1, addr=port)
        return v


def r5_ram():
    """The r5_irall model image (t 32 / t_short 8), rebuilt from the committed
    weights_r5_irall.json exactly as round 6 replaced it. Kept for the end-to-end
    decoder tests: unlike r6_ft it recognises this synthetic UART line."""
    from .model import IntMLP
    return O.pack(IntMLP.load(os.path.join(os.path.dirname(__file__), "weights_r5_irall.json")), 32, 8)


def classify(bench, h, k=5, ram=None):
    """K windows from the pin; the result word. Also records, per window, the
    clock at which phase a (the capture) started, in bench.starts."""
    h.load_model(O.load_ram() if ram is None else ram)
    phase = h.phase

    def tracked(name, *a, **kw):
        if name == "a":
            bench.starts.append(bench.t)
            bench.await_capture_start = True
        return phase(name, *a, **kw)
    h.phase = tracked
    try:
        for _ in range(k):
            h.window()
    finally:
        h.phase = phase
    return h.result()


def reference_word(ram, edges, idle, arms, k=5):
    """onchip.py's answer for the windows the chip captured: for each window,
    the edges the chip can see once its first edge wait has armed (CLKDIV 0:
    one tick per clock), cut by onchip.capture, then features, inference,
    the window's vote and the K-window vote. arms: per window, the clock in
    which that wait first ran; it sees the pin as it was 2 clocks earlier
    (the input synchronizer), so it catches every edge after arm - 2.
    Bench predicts the arm edge from the CTRL write and the firmware's
    instruction counts and checks it against the model each window."""
    answers = []
    for a in arms[:k]:
        s0 = a - 2
        later = [e - s0 for e in edges if e > s0]
        level = idle ^ (sum(e <= s0 for e in edges) & 1)
        w = O.capture(level, later, windows=1)
        if not w or w[0] is None:
            answers.append(None)
            continue
        L, runs = O.window_of(w[0][2])
        c, mg, _ = O.infer(ram, O.extract(L, runs))
        answers.append(O.window_answer(ram, c, mg, len(runs)))
    cls, nv = O.vote(answers)
    return O.result_word(cls, nv, len(answers)), answers


def decode_uart(bench, unit, nbytes, settle=8, timeout=600_000):
    """Load uart_rx on engine 1 at the rate the unit gives; after `settle`
    bytes (it may start mid-frame) collect `nbytes` and the framing check."""
    prog = assemble_file(os.path.join(PROGRAMS, "uart_rx.pasm"))
    w = bench.clock
    w(1, 0, 0, 0x6D, 0xFF)                   # clear the flags (flag 0: framing error)
    w(1, 0, 0, 0x70, 2)
    for a, v in enumerate(prog.code):
        w(1, 0, 0, a, v)
    w(1, 0, 0, 0x70, 3)
    clkdiv = max(0, round(unit / 8) - 1)
    for off, v in ((0, clkdiv), (1, prog.prog_reg(0)), (2, PIN << 12), (3, PIN << 12), (4, 1)):
        w(1, 0, 0, 0x50 + off, v)
    w(1, 0, 0, 0x60, 1 | 2 | 1 << 5)         # restart + enable engine 1 (engine 0 stays on)
    got, n = [], 0
    while len(got) < settle + nbytes and n < timeout:
        if (bench.core.read(0x5D) >> 8) & 7:
            got.append(bench.pop(0x5F) & 0xFF)
            if len(got) == settle:
                w(1, 0, 0, 0x6D, 1)          # locked on: from here a framing error counts
        else:
            bench.clock()
            n += 1
    return got[settle:], bool(bench.core.read(0x61) & 1)


def run(kind="uart", seed=1, k=5, ram=None):
    """The whole scenario. Returns a dict: class, result word, verdict,
    decoded text, clocks, and onchip.py's result word for the same windows
    (ref_word). ram: the model image (default: the shipped artefact)."""
    rng = random.Random(seed)
    text = b""
    if kind in ("uart", "uart_inverted", "uart_8e1"):
        text = bytes(rng.choice(b"PEMU v5 recogniser on chip 0123456789 ") for _ in range(2000))
        edges, _ = uart_wave(text, 160, 2000, rng, parity=kind == "uart_8e1")
    else:
        edges, _ = noise_wave(6000, 2000, rng)
    # uart_inverted: the same frames on an inverted line (idle low): still NRZ
    # to the recogniser, but the UART decoder's stop-bit check disagrees
    bench = Bench(edges, idle=0 if kind == "uart_inverted" else 1)
    h = bench.host()
    ram = O.load_ram() if ram is None else ram
    word = classify(bench, h, k, ram)
    ref_word, ref_answers = reference_word(ram, edges, bench.idle, bench.arms, k)
    cls = word & 7
    out = dict(word=word, cls=None if cls == 7 else O.net_of().classes[cls], votes=word >> 4 & 7,
               windows=word >> 8 & 7, clocks_classify=bench.t, phase_clocks=dict(h.cycles),
               ref_word=ref_word, ref_answers=ref_answers)
    if out["cls"] == "NRZ":
        unit = h.unit
        t0 = bench.t
        got, framing = decode_uart(bench, unit, 24)
        ok = len(got) == 24 and not framing and bytes(got) in text
        out.update(unit=unit, decoded=bytes(got), framing_error=framing,
                   verdict="confirmed: NRZ, decoded as UART 8N1" if ok else "not sure")
    else:
        out["verdict"] = "not sure" if out["cls"] in (None, "UNKNOWN") else f"{out['cls']}: no decoder here, not sure"
    out["ops"] = bench.ops
    return out


if __name__ == "__main__":
    for kind in ("uart", "uart_8e1", "uart_inverted", "noise"):
        r = run(kind)
        r.pop("ops")
        print(kind, r)
