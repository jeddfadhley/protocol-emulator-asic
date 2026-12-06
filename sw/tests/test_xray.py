"""The timing X-ray (pemu/more/xray*.py), on the Python model.

Seeds and device counts are fixed. The larger runs behind the published
numbers are in `python3 -m pemu.more.xray_study`; these are a fast subset
(about a minute and a half).
"""

import asyncio
import io
import random

import pytest

from pemu.bench import ModelBench
from pemu.more import xray_study as st
from pemu.more.xray import SCENARIOS, DirectLink, PemuLink, Stim
from pemu.more.xray_devices import (UART_CLASSES, WS2812_CLASSES, UartEcho, Ws2812, drive,
                                    random_uart)
from pemu.more.xray_fit import (SigrokLink, predict_uart_rx, uart_shot, uart_xray, ws_shot)

BIT = st.UART_BIT_BENCH          # 230400 baud: short frames, quick runs


@pytest.mark.parametrize("scenario", SCENARIOS, ids=lambda f: f.__name__)
def test_bench_scenario(scenario):
    asyncio.run(scenario(ModelBench()))


class _Logged:
    """Wraps a device: logs its output changes, clock by clock, on the bench."""

    def __init__(self, dev):
        self.dev, self.log, self.last = dev, [], dev.out

    def step(self, wires):
        v = self.dev.step(wires)
        if v != self.last:
            self.log.append((self.dev.t - 1, v))
            self.last = v
        return v


@pytest.mark.parametrize("kind", ["uart", "ws2812"])
def test_direct_equals_bench(kind):
    """The fast direct path is the bench path: (1) the device saw exactly
    the edges that were asked for, to the clock, through replay; (2) the
    device driven straight from those edges answers identically, clock for
    clock, to the same device stepped by the bench."""
    def make():
        if kind == "uart":
            return UartEcho(BIT, n=16, taps=(7, 8, 9), err=0.013, phase=0.37)
        return Ws2812(tau=5.7, ns=6, out0=4, out1=8, lat=7, rst=50, phase=0.61)
    b = ModelBench()
    w = _Logged(make())
    b.ui(w, 1)
    link = PemuLink(b)
    rng = random.Random(2)
    stims = []
    for i in range(3):
        if kind == "uart":
            stims.append(uart_shot(("G", 8, 0.3 + 0.1 * i, 0.15), 4, BIT, rng))
            asyncio.run(link.shot(stims[-1], "uart", rx_div=BIT // 8 - 1, tail=22 * BIT))
        else:
            stims.append(ws_shot([30 + 3 * i] * 12, lead=500))
            asyncio.run(link.shot(stims[-1], "record", after=24 * 62))
    seen = w.dev.seen
    # (1) every requested interval arrived exactly, shot by shot
    times = [t for t, _ in seen]
    for s in stims:
        k = next(i for i in range(len(times))
                 if [y - x for x, y in zip(times[i:], times[i + 1:i + len(s.edges)])] ==
                 [y - x for x, y in zip(s.edges, s.edges[1:])])
        assert k is not None
    # (2) the same device, driven directly from what it saw
    twin = make()
    out = drive(twin, seen[0][1], [t for t, _ in seen[1:]], w.dev.t)
    assert out == w.log
    assert len(out) > 30


def test_uart_blind_bench():
    """A UART with random hidden insides, X-rayed through the real
    firmware on the model: architecture and clock error recovered; PEMU's
    uart_rx read back every echoed byte exactly."""
    recs = st.blind_uart("bench", 1, 2000, BIT, shots=20)
    for r in recs:
        assert r["readback_ok"]
        assert r["ok"], (r["hidden"], r["found"])


def test_uart_blind_direct():
    recs = st.blind_uart("direct", 2, 1000, BIT)
    assert all(r["ok"] for r in recs), [(r["hidden"], r["found"]) for r in recs if not r["ok"]]


def test_ws2812_blind_bench():
    recs = st.blind_ws("bench", 1, 4004, cls="SK6812")
    assert recs[0]["ok"], recs[0]
    # the shots with a 1.3 ms lead-in overflow record's 16-bit first
    # interval; unwrapped right, every in-to-out delay is within one tick
    assert recs[0]["found"]["lat_spread_ns"] < 200, recs[0]["found"]


def test_ws2812_blind_direct():
    recs = st.blind_ws("direct", 8, 3000)
    assert all(r["ok"] for r in recs), [r for r in recs if not r["ok"]]


def test_fingerprints():
    """One device of three UART classes (a vote, a 1-sample 8x, a 4x) and
    of every LED class is named correctly (direct path; the study runs 20
    of every class)."""
    for i, c in enumerate(sorted(UART_CLASSES)):
        if c not in ("16x-3vote", "8x-1sample", "4x-1sample"):
            continue
        r = st.uart_trial(("direct", 5000 + i, c, BIT, 36))
        assert r["classified"] == c, r
    for i, c in enumerate(sorted(WS2812_CLASSES)):
        r = st.ws_trial(("direct", 6000 + i, c))
        assert r["classified"] == c, r


def test_out_of_family_unknown():
    """The negative control: receivers outside the model family (a 32x
    sampler, a jittery clock) are called "unknown",
    not given a family name. (Not every out-of-family receiver is caught: a
    16x 5-sample vote rejects the same glitches as an 8x 3-sample vote and
    is named that; the study reports how many.)"""
    for cls in ("32x-1sample", "8x-1sample+jitter"):
        r = st.uart_trial(("direct", 9900, cls, BIT, 36))
        assert r["classified"] == "unknown", (cls, r["found"], r["ppc"])


def test_discriminating_frame():
    """From the two fitted models, one frame is made that a 16x
    majority-vote UART passes and a 16x single-sample UART fails."""
    a = random_uart(random.Random(8000), BIT, "16x-3vote")
    b = random_uart(random.Random(8100), BIT, "16x-1sample")
    d = asyncio.run(st.discriminate(a, b, BIT, seed=8200, audit=False))
    assert d["p_a"] > 0.9 and d["p_b"] < 0.1, d
    # 8 frames each: binomial noise allows a stray pass or two
    assert d["passed_a"] >= 7 and d["passed_b"] <= 3 and d["passed_a"] - d["passed_b"] >= 5, d


def test_heldout_baud_prediction():
    """The baud-error tolerance, never used in the fit, is predicted: the
    range where at least half the frames pass matches the measurement to
    one 0.5 % step on each side."""
    dev = random_uart(random.Random(7001), BIT, "16x-3vote")
    _, rows = asyncio.run(st.heldout_baud(dev, BIT, seed=7001, reps=8, audit=False))
    p, m = st._edges_of(rows, 0), st._edges_of(rows, 1)
    assert abs(p[0] - m[0]) <= 0.0051 and abs(p[1] - m[1]) <= 0.0051, (p, m)


def test_self_uart_rx_predicted_exactly():
    """PEMU's own uart_rx: every received byte and the framing flag, for
    glitch maps on bits 1 and 8 and a baud-error x distortion map, equal
    the prediction from its instruction timing."""
    div = 9
    bit = 8 * (div + 1)
    cells = (st.glitch_cells(bit, 1, range(0, bit, 3), range(6, 40, 6))
             + st.glitch_cells(bit, 8, range(0, bit, 5), range(6, 40, 11))
             + st.baud_cells(bit, [-0.06, -0.05, -0.02, 0.0, 0.03, 0.06, 0.07], [0, 16, 32]))
    pred = {}
    res, bad, shots = asyncio.run(st.self_map(ModelBench(), div, cells, predicted=pred))
    assert not bad, bad[:2]
    assert {k: res[k] for k in pred} == pred
    assert all(res[k] is None for k in res if k not in pred)    # glitches replay cannot play
    assert sum(v is False for v in res.values()) > 20      # the maps do have failures


def test_self_generic_xray():
    """The generic X-ray, knowing nothing of uart_rx, calls it what its
    code says: 8 ticks a bit, one sample at tick 4, no start re-check."""
    div = 9
    bit = 8 * (div + 1)
    post = asyncio.run(uart_xray(PemuLink(ModelBench()), bit, shots=24, seed=11, mode="self",
                                 cost=dict(rx_div=div, tail=100 * (div + 1)), audit=False))
    s = post.summary()
    assert (s["n"], s["taps"], s["verify"]) == (8, (4,), False), s
    assert s["err_lo"] - 0.0005 <= 0 <= s["err_hi"] + 0.0005, s


def test_sigrok():
    """sigrok's uart decoder: its answers equal the prediction from its
    source; the sample instant found by bisection is the one in its source;
    the generic X-ray finds no oversampling clock and a 50 % sample point."""
    baud = 115200
    bit = 50e6 / baud
    cells = st.glitch_cells(bit, 1, range(190, 240, 4), [6, 20]) + \
        st.baud_cells(bit, [-0.06, 0.0, 0.06], [0, 100])
    res, bad = st.sigrok_map(baud, cells)
    assert not bad, bad[:2]
    src = st.sigrok_sample_points(baud)
    for k in (1, 8):
        assert st.sigrok_sample_instant(baud, k) == (src[k], src[k])
    post = asyncio.run(uart_xray(SigrokLink(baud), bit, shots=24, seed=12, audit=False))
    s = post.summary()
    assert s["n"] == 0 and abs(s["sample_point"] - 0.5) < 0.02 and s["verify"], s


def test_cli_sim():
    from pemu import xray_cli
    out = io.StringIO()
    assert xray_cli.main(["--sim", "calibrate"], out=out) == 0
    assert "20 clocks" in out.getvalue()
    out = io.StringIO()
    assert xray_cli.main(["--sim", "self", "--clkdiv", "4", "--quick"], out=out) == 0
    assert "0 shots differ" in out.getvalue()


def test_predict_uart_rx_simple():
    """Sanity: a clean frame is predicted as itself."""
    from pemu.more.xray import Wave, uart_wave
    w = Wave(1)
    uart_wave(w, 100, 0xA5, 40)
    assert predict_uart_rx(Stim(1, w.edges()), 4) == ([0xA5], False)


def test_board_link_zero_error_uart():
    """Regression: through the board link (SerialLink + the bridge's byte
    protocol on the model, as `pemu.fpga xray uart` runs), a UART with no
    clock error measures as none. The line is held low for 1 ms first (a
    "break", as after a chip reset on a slow link): the device's echoes of
    that break must not spoil the first shots."""
    import re
    from pemu import fpga
    from test_fpga_host import FakeBridge
    link = fpga.SerialLink(ser=FakeBridge())
    dev = UartEcho(50e6 / 230400, n=8, taps=(4,), verify=False, phase=0.3)
    link.ser.spi.ui_devs.append((dev, 1))
    link.ser.sleep(0.001)                       # pin 8 is low from reset: a break
    out = io.StringIO()
    rc = fpga.main(["xray", "--offset", "8", "uart", "--baud", "230400", "--shots", "4"],
                   link=link, out=out)
    text = out.getvalue()
    assert rc == 0, text
    m = re.search(r"clock error\s+([+-][\d.]+)% \(95 %: ([+-][\d.]+)% to ([+-][\d.]+)%\)", text)
    err, lo, hi = (float(g) for g in m.groups())
    assert abs(err) <= 0.15 and lo <= 0 <= hi, text
    assert "8 ticks per bit" in text and "tick 4" in text, text
    assert dev.rx_log[0][0] == 0 and dev.rx_log[0][1], dev.rx_log[:3]   # the break was seen


def test_small_data_intervals_honest():
    """Regression: with very little data (4 adaptive shots, no audit) the
    clock error is barely measured; its 95 % interval must then be wide,
    not confidently wrong."""
    bit = 50e6 / 230400
    covered = 0
    for seed in range(5):
        dev = UartEcho(bit, n=8, taps=(4,), phase=0.08 * seed)
        post = asyncio.run(uart_xray(DirectLink(dev, seed=seed), bit, shots=4, seed=seed,
                                     audit=False))
        s = post.summary()
        covered += s["err_lo"] <= 0 <= s["err_hi"]
    assert covered >= 4, covered
