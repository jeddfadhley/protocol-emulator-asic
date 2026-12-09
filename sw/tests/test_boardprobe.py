"""The XIAO board probe (sw/xiao/probe.py, sw/pemu/boardprobe.py) checked
without hardware:

- reflex: the model's per-edge latencies (3 clocks, 4 under imem writes)
  are turned into pin times with a uniformly random input phase, sampled
  the way the XIAO's PIO samples them, packed into its FIFO words, decoded
  by probe.py's own decoder and fitted by boardprobe.band();
- bridge: probe.py's DMX frames (with the marker) drive the model's bridge;
  sigrok's decoders read the frames back from the trace, and the latency
  from the marked edge equals the latency from the last kept slot's start
  bit, inside the window; then the capture/calibration arithmetic is
  checked on simulated FIFO words.
"""

import asyncio
import importlib.util
import os
import random

import pytest

from pemu import boardprobe as BP
from pemu import bridge_measure as M
from pemu import dmx_bridge as D
from pemu import sigrok
from pemu.bench import ModelBench

HERE = os.path.dirname(__file__)


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


probe = _load("xiao_probe", os.path.join(HERE, "..", "xiao", "probe.py"))


def model_reflex_latencies(mode):
    tr = _load("test_reflexbench_", os.path.join(HERE, "test_reflexbench.py"))
    return tr._bench(mode, 2)


def reflex_words(lat_clk, rng, ts=5.0, clk=20.0, pad=7.3, own=1.1, sync=2):
    """FIFO words of the XIAO's reflex capture for one edge. The XIAO drops
    IN on its cycle 0 (pad low `own` ns later); the chip's sampling edge k
    comes u in (0, clk] after that, OUT rises lat_clk clocks after edge k
    plus `pad` ns. Sample s (taken on cycle s+1) shows the pins as they
    were `sync` cycles earlier."""
    u = rng.uniform(0, clk)
    t_out = own + u + lat_clk * clk + pad
    words = []
    for w in range(4):
        v = 0
        for k in range(16):
            s = w * 16 + k
            t = (s + 1 - sync) * ts + 0.2
            in_lvl = 0 if t >= own else 1
            out_lvl = 1 if t >= t_out else 0
            v |= (in_lvl | out_lvl << 1) << (30 - 2 * k)
        words.append(v)
    return words, u + lat_clk * clk + pad


@pytest.mark.parametrize("ts", [5.0, 8.0])
def test_reflex_probe_on_model_latencies(ts):
    rng = random.Random(3)
    res = {}
    for mode in ("hammer", "imem"):
        lat = model_reflex_latencies(mode)
        lat = lat * max(1, 4000 // len(lat))
        h = {}
        for c in lat:
            w, true = reflex_words(c, rng, ts=ts)
            i_in, i_out, st = probe.reflex_decode(w)
            assert st == "ok" and i_in == 2
            d = i_out - i_in
            # bin j holds ((j-1) ts, j ts] of the true delay, to within the
            # sub-sample offset of the XIAO's own read-back
            assert (d - 1) * ts - ts <= true <= d * ts + ts
            probe.hist_add(h, d)
        res[mode] = probe.pairs(h)
    text, bands = BP.reflex_report({m: {"events": sum(v for _, v in h), "hist": h,
                                        "bad": {}, "i_in": [[2, 1]], "sys_hz": 1e9 / ts}
                                    for m, h in res.items()}, ts)
    b = bands["hammer"]
    assert b["outliers"] == {}
    assert abs(b["width_ns"] - 20) < 3 * b["width_sd_ns"] + 0.5
    assert 60 + 7.3 - ts <= b["start_ns"] <= 60 + 7.3 + ts
    n = -(-20 // ts)                          # 4 bins at 5 ns, 3 at 8 ns
    assert b["span_ns"] in ((n - 1) * ts, n * ts)
    bi = bands["imem"]
    assert (bi["min_ns"], bi["max_ns"]) == (b["min_ns"], b["max_ns"])
    assert bi["outliers"]                     # the +1 clock edges
    for j in bi["outliers"]:
        assert b["min_ns"] + 20 - ts <= j * ts <= b["max_ns"] + 20 + ts
    assert "same bins" in text


def test_dmx_frames_drive_the_model_bridge(tmp_path):
    """probe.py's frames on the model: sigrok reads the channels back, the
    strip carries them, and the marked edge is the last kept slot's start
    bit, so the probe measures exactly the documented latency."""
    first, count, nfr = 2, 6, 3
    total = 1300 * 250_000 // 1_000_000 // 16 + 1
    words = [w for k in range(nfr) for w in probe.dmx_frame_words(k, first, count, total)]
    pairs = [(w >> (2 * i)) & 3 for w in words for i in range(16)]
    bits = [p & 1 for p in pairs]
    marks = [i for i, p in enumerate(pairs) if p & 2]
    assert len(marks) == nfr
    for i in marks:
        assert bits[i] == 1 and bits[i + 1] == 0          # one bit before a start bit

    class Player:
        lead, bit = 777, 200

        def __init__(self):
            self.t = 0

        def step(self, wires):
            k = (self.t - self.lead) // self.bit
            self.t += 1
            return bits[k] if 0 <= k < len(bits) else 1

    b = ModelBench()
    asyncio.run(D.setup(b, first, count, base=0))
    play = b.ui(Player(), D.DMX_PIN - 8)
    tr = b.monitor(sigrok.Trace(b))
    asyncio.run(b.run(play.lead + len(bits) * play.bit + 20_000))
    res = M.analyse(tr.samples, 50e6, sigrok.Trace.ui(D.DMX_PIN - 8), D.LED_PIN,
                    first, count)
    assert [c for _, c in res] == [[(k * 7 + c * 31) & 255 for c in range(first, first + count)]
                                   for k in range(nfr)]
    # latency from the marked edge to the first WS2812 rise, on the trace
    led = [(s >> D.LED_PIN) & 1 for s in tr.samples]
    lo, hi = D.latency_window()
    for (t_sig, _), i in zip(res, marks):
        edge = play.lead + (i + 1) * play.bit
        rise = next(t for t in range(edge, len(led)) if led[t] and not led[t - 1])
        assert rise - edge - 1 == round(t_sig * 50e6)    # the trace shows ui_in a clock late
        assert lo <= rise - edge <= hi


def test_bridge_capture_arithmetic():
    """Simulated capture words: the DMX edge comes bit_cyc after the marker,
    the WS edge L ns later; (d2 + i2) - (d1 + i1) recovers L to a sample."""
    rng = random.Random(5)
    ts, bit_cyc = 5.0, 800
    d1 = bit_cyc - 32
    k0 = 3                                      # cycles from marker seen to sample 0 at delay 0
    h = {}
    for _ in range(3000):
        lat_ns = rng.uniform(1983 * 20, 1989 * 20) + 6.0
        d2 = bit_cyc + int(39.72e3 / ts) - 64

        def words(d, t_edge_cyc, level):
            v = []
            for w in range(4):
                x = 0
                for k in range(32):
                    t = d + w * 32 + k + k0
                    b = (1 - level) if t < t_edge_cyc else level
                    x |= b << (31 - k)
                v.append(x)
            return v
        i1, s1 = probe.cap_decode(words(d1, bit_cyc, 0), 0)
        i2, s2 = probe.cap_decode(words(d2, bit_cyc + lat_ns / ts, 1), 1)
        assert s1 == s2 == "ok"
        L = (d2 + i2) - (d1 + i1)
        assert 0 <= L * ts - lat_ns < ts
        probe.hist_add(h, L)
    res = {"sys_hz": 2e8, "frames": 3000, "hist": probe.pairs(h), "cal": [[i1, 3000]],
           "bad": {}, "recentred": [], "coarse": [], "bit_cyc": bit_cyc, "period_us": 2560,
           "first": 1, "count": 30}
    text, b = BP.bridge_report(res)
    assert "3000 of 3000 inside" in text
    assert abs(b["width_ns"] - 120) < 3 * b["width_sd_ns"] + 1


def test_cap_decode_edges():
    assert probe.cap_decode([0xFFFFFFFF] * 4, 1) == (0, "early")
    assert probe.cap_decode([0] * 4, 1) == (None, "late")
    assert probe.cap_decode([0, 0x80000000, 0, 0], 1) == (32, "ok")
