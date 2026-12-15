"""v5 stage 3.4: the on-chip recogniser firmware (sw/pemu/nn/firmware.py) on
the reference model, bit-exact with sw/pemu/nn/onchip.py on the artefact's
test vectors (recogniser_vectors.json)."""

import json
import os

import pytest

from pemu.model import Core
from pemu.nn import firmware as F
from pemu.nn import onchip as O

VEC = json.load(open(O.ART_VECTORS))
RAM = O.load_ram()
QUICK = int(os.environ.get("REC_VECTORS", "80"))   # all 80 by default (about 3 min); fewer for quick runs


def test_phases_fit():
    for n in F.SEGMENTS:
        assert len(F.program(n).code) <= 512


def run_window(v):
    core = Core()
    h = F.model_host(core)
    h.load_model(RAM)
    h.window_from_stamps(v["L"], v["stamps"])
    return core, h


@pytest.mark.parametrize("k", range(len(VEC["windows"])))
def test_vector(k):
    if k >= QUICK:
        pytest.skip("REC_VECTORS limits the vectors run")
    v = VEC["windows"][k]
    core, h = run_window(v)
    ram = core.ram
    assert ram[O.HID:O.HID + O.NHID] == v["hidden"], "hidden layer"
    z = [ram[O.LOGIT + 2 * c] | ram[O.LOGIT + 2 * c + 1] << 16 for c in range(O.NOUT)]
    assert [x - (1 << 32) if x >> 31 else x for x in z] == v["logits"], "logits"
    ans = ram[O.VOTES]
    assert ans == (7 if v["answer"] is None else v["answer"]), "answer"


def test_vote_first5():
    """K = 5 windows through all phases; the result word in engine 0's RX FIFO."""
    core = Core()
    h = F.model_host(core)
    h.load_model(RAM)
    for k, v in enumerate(VEC["windows"][:5]):
        assert h.result() is None
        h.window_from_stamps(v["L"], v["stamps"])
    assert h.result() == VEC["vote_first5"]


# Round 7's L1 vote (ROUND7.md, owner decision 6 Dec): window sets from the
# vectors where it differs from the old majority vote. Answers by vector:
# 0, 1, 2, 4 abstain; 3, 5, 7 answer class 0 (NRZ); 15 answers class 2
# (10 until round 9's vectors).
L1_CASES = [
    ([3, 5, 0, 1, 2], 0, 2),        # two agree, three abstain: answers (majority did not)
    ([3, 5, 15, 0, 1], None, 2),    # two say 0, one says 2: not sure
    ([3, 0, 1, 2, 4], None, 1),     # one answer only: not sure
    ([3, 5, 7, 0, 1], 0, 3),        # three agree
    ([0, 1, 2, 4, 0], None, 0),     # nobody answers
]


@pytest.mark.parametrize("picks,cls,votes", L1_CASES)
def test_vote_l1_model(picks, cls, votes):
    answers = [VEC["windows"][k]["answer"] for k in picks]
    assert O.vote(answers) == (cls, votes)
    _, nb = O.vote(answers)
    old_majority = nb * 2 > len(answers)
    if picks == L1_CASES[0][0]:
        assert not old_majority          # the case L1 adds


@pytest.mark.parametrize("engines", [0, 3])
@pytest.mark.parametrize("picks,cls,votes", L1_CASES)
def test_vote_l1_firmware(picks, cls, votes, engines):
    """The firmware's vote (host mode on engine 0, or chip mode on three
    engines) gives onchip.result_word for the same five windows."""
    core = Core(engines=3)
    h = F.model_host(core) if engines == 0 else chip_host(core, engines)
    h.load_model(RAM)
    for k in picks:
        v = VEC["windows"][k]
        h.window_from_stamps(v["L"], v["stamps"])
    assert h.result() == O.result_word(cls, votes, 5)


# Round 9's vote V9 (ROUND9.md): one answering window is enough when every
# other window was abandoned (a recording that ends); a "not sure" window
# still blocks it. "A" = an abandoned window (window_from_stamps with a
# single stamp: N - 1 = 0xFFFF, as a capture abandoned after 16 timeouts).
V9_CASES = [
    ([3, "A", "A", "A", "A"], 0, 1),   # one answer, the rest abandoned: answers (V8 did not)
    ([3, 0, "A", "A", "A"], None, 1),  # one answer and one "not sure": not sure
    (["A"] * 5, None, 0),              # nothing captured
    ([15, 3, "A", "A", "A"], None, 1), # two classes: not sure
    ([3, 5, "A", "A", "A"], 0, 2),     # two agree
]


def _answer(k):
    return O.ABANDONED if k == "A" else VEC["windows"][k]["answer"]


@pytest.mark.parametrize("picks,cls,votes", V9_CASES)
def test_vote_v9_model(picks, cls, votes):
    answers = [_answer(k) for k in picks]
    assert O.vote(answers) == (cls, votes)
    ws = [None if k == "A" else (VEC["windows"][k]["L"], VEC["windows"][k]["stamps"]) for k in picks]
    assert O.recognise(RAM, ws)[0] == O.result_word(cls, votes, 5)
    if picks == V9_CASES[0][0]:
        assert O.vote_r8(answers) == (None, 1)        # the case V9 adds


@pytest.mark.parametrize("engines", [0, 3])
@pytest.mark.parametrize("picks,cls,votes", V9_CASES)
def test_vote_v9_firmware(picks, cls, votes, engines):
    """Abandoned windows (answer code 8) and the V9 vote in the firmware
    (host mode, and chip mode on three engines) == onchip.result_word."""
    core = Core(engines=3)
    h = F.model_host(core) if engines == 0 else chip_host(core, engines)
    h.load_model(RAM)
    for k in picks:
        if k == "A":
            h.window_from_stamps(0, [0])
        else:
            v = VEC["windows"][k]
            h.window_from_stamps(v["L"], v["stamps"])
    assert h.result() == O.result_word(cls, votes, 5)


def edges_for(runs, level0, start=200):
    """Edge times (clocks) for a window: the first edge at `start`."""
    t, out = start, [start]
    for r in runs:
        t += r
        out.append(t)
    return out


@pytest.mark.parametrize("k", [2, 3, 5, 28])
def test_capture_from_pin(k):
    """Phase a captures from the pin (4 ticks per edge, CLKDIV 0), closing at
    128 runs or on the timeout; the answer is the vector's."""
    v = VEC["windows"][k]
    assert max(v["runs"]) < 5000
    edges = edges_for(v["runs"], v["L"] ^ 1, start=5000)
    core = Core()
    lvl = [v["L"] ^ 1]
    clk = [0]

    def pins():
        t = clk[0]
        n = sum(1 for e in edges if e <= t)
        return ((lvl[0] ^ (n & 1)) << 8)

    def run(n):
        for _ in range(n):
            core.clock(ui_in=pins() >> 8, uio_in=pins() & 255)
            clk[0] += 1
    h = F.model_host(core)
    h.run = run
    h.write = lambda a, d: (core.clock(ui_in=pins() >> 8, uio_in=pins() & 255, we=True, addr=a, wdata=d),
                            clk.__setitem__(0, clk[0] + 1))
    h.load_model(RAM)
    clk[0] = 0
    h.phase("a", timeout=4_000_000)    # a window of < 128 runs closes on the 65,536-tick timeout
    for name in F.SEGMENTS[1:]:
        h.phase(name)
    assert core.ram[O.VOTES] == (7 if v["answer"] is None else v["answer"])


def capture_on_model(ticks, level0=0, start=5000, clocks=None):
    """Run phase a on the model with edges at start + ticks; returns (core, host)."""
    edges = [start + t for t in ticks]
    core = Core()
    clk = [0]

    def pins():
        n = 0
        for e in edges:
            if e > clk[0]:
                break
            n += 1
        return (level0 ^ (n & 1)) << 8

    def run(n):
        for _ in range(n):
            p = pins()
            core.clock(ui_in=p >> 8, uio_in=p & 255)
            clk[0] += 1
    h = F.model_host(core)
    h.run = run

    def write(a, d):
        p = pins()
        core.clock(ui_in=p >> 8, uio_in=p & 255, we=True, addr=a, wdata=d)
        clk[0] += 1
    h.write = write
    h.load_model(RAM)
    h.phase("a", timeout=clocks or 3_000_000)
    return core, h


@pytest.mark.parametrize("case", ["gap2", "abandon"])
def test_capture_timeouts(case):
    """Timeouts while fewer than N_MIN runs are stored are counted (the run
    across the gap is kept mod 2^16); 16 of them abandon the window
    (onchip.capture)."""
    t, ticks = 0, []
    for k in range(20):
        ticks.append(t)
        t += 50 + 7 * k
    if case == "gap2":
        t += 140_000                    # two timeouts, then more runs
        for k in range(60):
            ticks.append(t)
            t += 60 + 5 * (k % 7)
    else:
        ticks.append(t)
        ticks.append(t + 1_100_000)     # 16 timeouts first
    ref = O.capture(0, ticks, windows=1)[0]
    core, h = capture_on_model(ticks, clocks=3_000_000)
    n1 = core.ram[O.FEAT + F.S_RB + 1]
    if ref is None:
        assert n1 == 0xFFFF
        return
    runs = ref[2][2:]
    rb = core.ram[O.FEAT + F.S_RB]
    assert n1 == len(runs) - 1 and rb & 1 == ref[2][0] & 1
    assert core.ram[rb:rb + len(runs)] == runs


@pytest.mark.parametrize("kind,seed,cls,verdict", [
    ("uart", 1, "NRZ", "confirmed"),          # classify -> uart_rx -> decodes the text
    ("uart_8e1", 11, "NRZ", "not sure"),      # NRZ, but the 8N1 stop-bit check fails
    ("noise", 1, None, "not sure"),           # random toggles: no majority
])
def test_end_to_end(kind, seed, cls, verdict):
    """The decoder path, end to end, on the r5_irall model (rebuilt from the
    committed weights_r5_irall.json), which recognises this synthetic UART
    line. The shipped r6_ft model does not (every window's margin is below
    t = 32; test_end_to_end_shipped), so this path needs a pinned model."""
    from pemu.nn import scenario as S
    r = S.run(kind, seed=seed, ram=S.r5_ram())
    assert r["word"] == r["ref_word"], (hex(r["word"]), hex(r["ref_word"]), r["ref_answers"])
    assert r["cls"] == cls and r["verdict"].startswith(verdict), r["verdict"]
    if verdict == "confirmed":
        assert len(r["decoded"]) == 24 and not r["framing_error"]


@pytest.mark.parametrize("kind,seed", [("uart", 1), ("uart_8e1", 11), ("uart_inverted", 1), ("noise", 1)])
def test_end_to_end_shipped(kind, seed):
    """The shipped model (recogniser.hex): the chip's result word for
    the windows it captured equals onchip.py's for the same windows, and the
    verdict follows from it (only NRZ goes on to the UART decoder)."""
    from pemu.nn import scenario as S
    r = S.run(kind, seed=seed)
    assert r["word"] == r["ref_word"], (hex(r["word"]), hex(r["ref_word"]), r["ref_answers"])
    if r["cls"] != "NRZ":
        assert r["verdict"].startswith("not sure") or r["verdict"].endswith("not sure"), r["verdict"]


# ----- chip mode: three programs, the MAC handed on by GIVE -----

def test_chip_programs_fit():
    for e in range(3):
        assert len(F.chip_program(e).code) <= 496, e


def chip_host(core, engines=2):
    return F.ChipHost(lambda a, d: core.clock(we=True, addr=a, wdata=d), core.read,
                      lambda n: [core.clock() for _ in range(n)], engines=engines)


@pytest.mark.parametrize("k", range(len(VEC["windows"])))
def test_chip_vector(k):
    """Chip mode (engine 2 emulated on engine 0) == onchip.py."""
    if k >= QUICK:
        pytest.skip("REC_VECTORS limits the vectors run")
    v = VEC["windows"][k]
    core = Core()
    h = chip_host(core)
    h.load_model(RAM)
    h.window_from_stamps(v["L"], v["stamps"])
    ram = core.ram
    assert ram[O.HID:O.HID + O.NHID] == v["hidden"]
    z = [ram[O.LOGIT + 2 * c] | ram[O.LOGIT + 2 * c + 1] << 16 for c in range(O.NOUT)]
    assert [x - (1 << 32) if x >> 31 else x for x in z] == v["logits"]
    assert ram[O.VOTES] == (7 if v["answer"] is None else v["answer"])
    assert core.mac.owner == 0          # handed back for the next window


@pytest.mark.parametrize("k", range(len(VEC["windows"])))
def test_chip_vector_three_engines(k):
    """Chip mode on three engines (v5 stage 4: each program in its own
    engine, the MAC handed on by GIVE between them) == onchip.py."""
    if k >= QUICK:
        pytest.skip("REC_VECTORS limits the vectors run")
    v = VEC["windows"][k]
    core = Core(engines=3)
    h = chip_host(core, engines=3)
    h.load_model(RAM)
    h.window_from_stamps(v["L"], v["stamps"])
    ram = core.ram
    assert ram[O.HID:O.HID + O.NHID] == v["hidden"]
    z = [ram[O.LOGIT + 2 * c] | ram[O.LOGIT + 2 * c + 1] << 16 for c in range(O.NOUT)]
    assert [x - (1 << 32) if x >> 31 else x for x in z] == v["logits"]
    assert ram[O.VOTES] == (7 if v["answer"] is None else v["answer"])
    assert core.mac.owner == 0          # handed back for the next window


@pytest.mark.parametrize("engines", [2, 3])
def test_chip_vote_first5(engines):
    core = Core(engines=3)
    h = chip_host(core, engines)
    h.load_model(RAM)
    for v in VEC["windows"][:5]:
        assert h.result() is None
        h.window_from_stamps(v["L"], v["stamps"])
    assert h.result() == VEC["vote_first5"]
