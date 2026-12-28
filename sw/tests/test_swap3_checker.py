"""The swap3 checker (pico/swap3_checker) without hardware.

The model's swap3 run (pemu.swap3_sim) gives Chronium's pins every clock.
They are resampled at the XIAO's 200 MHz (4 cycles a Chronium clock, with
a clock error and a phase), the PIO programs (swap3.pio) run on them in
pemu.piosim, and their stamps and SPI words go to the checker's own C
judging code (checker_core.h, built for the host by cc), with the I2C
target's events from the model's target. The report must say GO for the
real run and NO-GO for both negative controls (IMEM_SEL = 7; one 1-clock
freeze of engine 0 per swap).
"""

import json
import os
import random
import shutil
import subprocess
from collections import Counter

import pytest

from pemu import piosim, swap3 as S, swap3_sim

HERE = os.path.dirname(os.path.abspath(__file__))
FW = os.path.join(HERE, "..", "..", "pico", "swap3_checker")
GP = {"mosi": 0, "sck": 1, "uart": 2, "ws": 3}
CHIP_PIN = {"mosi": S.MOSI, "sck": S.SCK, "uart": S.UART_PIN, "ws": S.WS_PIN}
X0 = 0xFFFFFFFF


def programs():
    return piosim.assemble(open(os.path.join(FW, "swap3.pio")).read())


@pytest.fixture(scope="module")
def harness(tmp_path_factory):
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        pytest.skip("no C compiler")
    exe = str(tmp_path_factory.mktemp("h") / "harness")
    subprocess.run([cc, "-O2", "-Wall", "-Werror", "-o", exe, os.path.join(FW, "host_harness.c")],
                   check=True)
    return exe


def test_tables_header_is_current():
    assert open(os.path.join(FW, "swap3_tables.h")).read() == S.c_header()


@pytest.mark.parametrize("seed", range(8))
def test_edge_stamp_time_reconstruction(seed):
    """checker_core.h's stamp_time formula, against edges at known cycles:
    every stamp is the edge's cycle + 0 or + 1 (after a constant offset)."""
    prog = programs()["edge_stamp"]
    rng = random.Random(seed)
    edges, t = [], 20 + rng.randrange(8)
    for _ in range(300):
        t += rng.randint(4, 300)
        edges.append(t)
    start = seed % 2
    pio = piosim.Pio()
    sm = piosim.SM(pio, prog)
    pio.sms = [sm]
    sm.jmp_pin, sm.autopush, sm.push_th, sm.in_right = 5, True, 32, False
    sm.x, sm.enabled, sm.pc = X0, True, sm.labels["hi" if start else "lo"]
    lvl, k = start, 0
    for c in range(edges[-1] + 20):
        if k < len(edges) and c == edges[k]:
            lvl ^= 1
            k += 1
        pio.clock({5: lvl})
    extra, errs = 0, Counter()
    for i, x in enumerate(sm.rxf):
        rise = (i % 2 == 0) != bool(start)
        errs[2 * (X0 - x) + extra - (1 if rise else 2) - edges[i]] += 1
        extra += 2 if rise else 1
    assert sum(errs.values()) == len(edges) and set(errs) <= {0, 1}, errs


@pytest.mark.parametrize("seed", range(8))
def test_uart_pair_is_exact(seed):
    """Two edge_stamp copies, the second entered at lo_late/hi_late (one cycle
    behind): the earlier of the two times (late + 1) is the edge's cycle, +0,
    after the same constant offset as one copy (checker_core.h, uart_pair)."""
    prog = programs()["edge_stamp"]
    rng = random.Random(200 + seed)
    edges, t = [], 20 + rng.randrange(8)
    for _ in range(300):
        t += rng.randint(4, 300)
        edges.append(t)
    start = seed % 2
    pio = piosim.Pio()
    a, b = piosim.SM(pio, prog), piosim.SM(pio, prog)
    pio.sms = [a, b]
    for sm, lab in ((a, ""), (b, "_late")):
        sm.jmp_pin, sm.autopush, sm.push_th, sm.in_right = 5, True, 32, False
        sm.x, sm.enabled, sm.pc = X0, True, sm.labels[("hi" if start else "lo") + lab]
    lvl, k = start, 0
    for c in range(edges[-1] + 20):
        if k < len(edges) and c == edges[k]:
            lvl ^= 1
            k += 1
        pio.clock({5: lvl})
    assert len(a.rxf) == len(b.rxf) == len(edges)

    def times(rxf):
        out, extra = [], 0
        for i, x in enumerate(rxf):
            rise = (i % 2 == 0) != bool(start)
            out.append(2 * (X0 - x) + extra - (1 if rise else 2))
            extra += 2 if rise else 1
        return out
    errs = Counter(min(ta, tb + 1) - e for ta, tb, e in zip(times(a.rxf), times(b.rxf), edges))
    assert set(errs) == {0}, errs


@pytest.mark.parametrize("seed", range(8))
def test_rise_stamp_periods(seed):
    """rise_stamp (SCK): one stamp per rise, and a rise-to-rise period is
    2 * (x_prev - x) + 3 cycles to within one cycle (checker_core.h, sck_rise)."""
    prog = programs()["rise_stamp"]
    rng = random.Random(100 + seed)
    edges, t = [], 20 + rng.randrange(8)
    for _ in range(300):
        t += rng.randint(4, 300)
        edges.append(t)
    start = seed % 2
    pio = piosim.Pio()
    sm = piosim.SM(pio, prog)
    pio.sms = [sm]
    sm.jmp_pin, sm.autopush, sm.push_th, sm.in_right = 5, True, 32, False
    sm.x, sm.enabled, sm.pc = X0, True, sm.labels["hi" if start else "lo"]
    lvl, k = start, 0
    for c in range(edges[-1] + 20):
        if k < len(edges) and c == edges[k]:
            lvl ^= 1
            k += 1
        pio.clock({5: lvl})
    rises = [e for i, e in enumerate(edges) if (i % 2 == 0) != bool(start)]
    assert len(sm.rxf) == len(rises)
    errs = Counter(2 * (a - b) + 3 - (r1 - r0)
                   for a, b, r0, r1 in zip(sm.rxf, list(sm.rxf)[1:], rises, rises[1:]))
    assert set(errs) <= {-1, 0, 1}, errs


def xiao_run(trace, arm, ppm, phase, tgt_log):
    """Run the four PIO programs over the chip's pins from clock `arm`
    sampled at 200 MHz; returns the harness input."""
    progs = programs()
    pio = piosim.Pio()
    sms = {}
    for name in ("uart", "sck", "ws"):
        sm = piosim.SM(pio, progs["rise_stamp" if name == "sck" else "edge_stamp"], name=name)
        sm.jmp_pin, sm.autopush, sm.push_th, sm.in_right = GP[name], True, 32, False
        sms[name] = sm
    # the second UART copy (PIO 1 on the XIAO, same start), one cycle behind
    late = piosim.SM(pio, progs["edge_stamp"], name="uart_late")
    late.jmp_pin, late.autopush, late.push_th, late.in_right = GP["uart"], True, 32, False
    spi = piosim.SM(pio, progs["spi_sniff"], name="spi")
    spi.in_base, spi.autopush, spi.push_th, spi.in_right = GP["mosi"], True, 16, False
    pio.sms = [sms["uart"], late, sms["sck"], sms["ws"], spi]
    lv0 = {n: trace[arm] >> CHIP_PIN[n] & 1 for n in GP}
    for n, sm in sms.items():
        sm.x, sm.pc = X0, sm.labels["hi" if lv0[n] else "lo"]
    late.x, late.pc = X0, late.labels["hi_late" if lv0["uart"] else "lo_late"]
    for sm in pio.sms:
        sm.enabled = True
    scale = 4 * (1 + ppm * 1e-6)          # XIAO cycles per Chronium clock
    n = int((len(trace) - arm - 2) * scale)
    for j in range(n):
        v = trace[arm + int((j + phase) / scale)]
        pio.clock({g: v >> CHIP_PIN[name] & 1 for name, g in GP.items()})
    lines = [f"L {lv0['uart']} {lv0['sck']} {lv0['ws']}"]
    # each SM's words, in its own order (the firmware drains each ring alone)
    assert len(sms["uart"].rxf) == len(late.rxf)
    lines += [f"U {x:x} {y:x}" for x, y in zip(sms["uart"].rxf, late.rxf)]
    lines += [f"S {x:x}" for x in sms["sck"].rxf]
    lines += [f"W {x:x}" for x in sms["ws"].rxf] + [f"P {x & 0xFFFF:x}" for x in spi.rxf]
    lines += i2c_events(tgt_log) + ["E"]
    return "\n".join(lines) + "\n"


def i2c_events(log):
    """The model target's log as an RP2040 target's events: bytes received
    after the address, bytes requested, FINISH at STOP or repeated START."""
    out, state = [], None
    for e in log:
        if e == "start":
            if state is not None:
                out.append("F")
            state = "addr"
        elif e == "stop":
            out.append("F")
            state = None
        elif e[0] == "byte":
            _, v, acked = e
            if state == "addr":
                state = "read" if v & 1 else "write"
            elif state == "write":
                out.append(f"R {v:x}")
            elif state == "read":
                out.append("Q")
    return out


def judge_with_checker(harness, control, swaps=2, ppm=37.0, phase=1.3):
    io, h, start, res = swap3_sim.run(swaps, seed=2, control=control, ws_clocks=4000)
    arm = int(round(h.events[0]["t"] * S.CLOCK))      # armed after setup, before start
    text = xiao_run(io.core.trace, arm, ppm, phase, io.tgt.log)
    out = subprocess.run([harness], input=text, capture_output=True, text=True, check=True).stdout
    return json.loads(out), S.judge(io.core.trace[start:], res, swaps)


def test_checker_go_on_the_real_run(harness):
    rep, ref = judge_with_checker(harness, None)
    assert ref["go"]
    assert rep["go"], rep
    assert rep["uart"]["frames"] == ref["uart_bytes"] and rep["uart"]["first_byte"] == 0
    assert rep["spi"]["words"] == ref["spi_words"] and rep["spi"]["err"] == 0
    assert rep["ws"]["phases"] == ref["ws_phases"] and rep["ws"]["byte_err"] == 0
    # within 1 PIO sample (2 cycles, 10 ns) of the mean, rounded up
    assert rep["uart"]["iv_dev"] <= 2 and rep["sck"]["iv_dev"] <= 2
    assert rep["i2c"]["wr_ok"] == 4 and rep["i2c"]["rd"] == 4 and rep["i2c"]["wr_bad"] == 0
    # nominal widths (360/720 ns high, 600/960 ns low) to within 10 ns
    assert 350 <= rep["ws"]["h0_ns"][0] <= rep["ws"]["h0_ns"][1] <= 370
    assert 710 <= rep["ws"]["h1_ns"][0] <= rep["ws"]["h1_ns"][1] <= 730
    assert 590 <= rep["ws"]["lo_ns"][0] and rep["ws"]["lo_ns"][1] <= 970


def full_run():
    """What an unbroken run of the same length sends: (UART bytes, SPI words)."""
    if not hasattr(full_run, "n"):
        io, _, start, res = swap3_sim.run(2, seed=2, ws_clocks=4000)
        ref = S.judge(io.core.trace[start:], res, 2)
        assert ref["go"]
        full_run.n = ref["uart_bytes"], ref["spi_words"]
    return full_run.n


@pytest.mark.parametrize("control", ["freeze1", "imem7"])
def test_checker_catches_the_negative_controls(harness, control):
    """A broken run must fail the GO rule or stop early. The GO rule judges
    what was sent, not how much: "imem7" overwrites engines 0 and 1, and with
    some random power-up contents (PEMU_MEMINIT) both go silent between two
    bytes, with nothing wrong in what they had sent. The byte counts show it."""
    rep, ref = judge_with_checker(harness, control)
    uart, spi = full_run()
    if control == "imem7" and (ref["go"] or rep["go"]):
        assert ref["uart_bytes"] < uart - 1 and ref["spi_words"] < spi - 1, ref
        assert rep["uart"]["frames"] < uart - 1 and rep["spi"]["words"] < spi - 1, rep
        return
    assert not ref["go"] and not rep["go"], rep
    if control == "freeze1":
        # one clock (20 ns = 4 cycles) on one UART interval; everything else intact
        assert rep["uart"]["iv_dev"] >= 3 and rep["sck"]["iv_dev"] <= 2
        assert rep["uart"]["seq_err"] == 0 and rep["spi"]["err"] == 0


def test_the_board_run_never_went_silent():
    """The board's record (2026-12-14): the UART and SPI counts, times their
    fixed periods, must each span the run from ARMED to the host's finish.
    An engine that had stopped early would fall short."""
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    d = os.path.join(root, "test", "board", "2026-12-14-lab", "swap3")
    rep = json.load(open(os.path.join(d, "checker.json")))
    ev = {e["what"]: e["t"] for e in json.load(open(os.path.join(d, "host.json")))["events"]}
    uart = rep["uart"]["frames"] * S.UART_FRAME / S.CLOCK
    spi = rep["spi"]["words"] * 16 * S.SCK_PERIOD / S.CLOCK
    assert abs(uart - spi) < 1e-3
    assert min(uart, spi) >= ev["finish"] - ev["armed"]
