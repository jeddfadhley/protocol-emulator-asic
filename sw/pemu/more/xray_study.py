"""The timing X-ray's evidence: blind recovery, fingerprinting, predictions.

    python3 -m pemu.more.xray_study [--quick] [--json FILE]

Every number in the report comes from a run with fixed seeds and device
counts chosen before the run. Two ways to reach a device are used:
  bench    the Python model of the chip running the real firmware (replay on
           engine 1, record / uart_rx on engine 0), the device model
           attached to its pins. Slow (about 150,000 clocks a second), so
           fewer devices.
  direct   the device model driven straight from the same edge lists, which
           is what PEMU's pins do (replay is exact to the clock; the bench
           runs check that edge by edge). Fast, so many devices.
Both are simulation. Nothing here has been measured on real chips yet.
"""

import argparse
import asyncio
import json
import multiprocessing as mp
import random
import sys
import time

import numpy as np

from ..bench import ModelBench
from .xray import DirectLink, PemuLink, ProbeError, RESP_PIN, Stim, Wave
from .xray_devices import (UART_CLASSES, UART_OUT_OF_FAMILY, WS2812_CLASSES, hidden, random_uart,
                           random_ws2812)
from .xray_fit import (EDGE, PPC_MIN, SigrokLink, classify_uart, classify_ws,
                       discriminating_probe, predict_sigrok, predict_uart_rx, self_tail,
                       sigrok_decode, uart_echo_cost, uart_frame_wave, uart_outcome, uart_pool,
                       uart_raster, uart_shot, uart_table, uart_xray, ws_report, ws_xray)

UART_BIT = 434            # 115200 baud at 50 MHz (434.03 clocks a bit)
UART_BIT_BENCH = 217      # 230400 baud: bench runs, to keep them short

# Success criteria, fixed before the runs.
TOL_ERR = 0.001           # UART clock error: within 0.1 % (absolute)
TOL_THR_NS = 20.0         # WS2812 threshold: within one clock
TOL_TAU = 0.01            # WS2812 oscillator period: within 1 %
TOL_OUT_NS = 10.0         # WS2812 regenerated pulse widths: within half a clock


class _Collect(PemuLink):
    """A PemuLink that keeps every byte it read back (to check the
    readback path loses nothing)."""

    def __init__(self, b, dev=None):
        super().__init__(b)
        self.received = []
        self.dev, self.sent_before = dev, None

    async def shot(self, stim, mode="record", **kw):
        await self._set_mode(mode, kw.get("rx_div", 0), stim.level0)
        if self.sent_before is None and self.dev is not None:
            # bytes the device sent before the first shot (echoes of the
            # "break" after reset, absorbed by PemuLink._settle)
            self.sent_before = len(getattr(self.dev, "tx_log", []))
        r = await super().shot(stim, mode, **kw)
        self.received += r.bytes
        return r


def _make_link(kind, dev, seed):
    if kind == "direct":
        return DirectLink(dev, seed=seed)
    b = ModelBench()
    b.ui(dev, RESP_PIN - 8)
    return _Collect(b, dev)


# ======================================================================
# UART blind recovery
# ======================================================================

def uart_trial(args):
    """One device with random hidden insides, X-rayed blind."""
    kind, seed, cls, bit, shots = args
    rng = random.Random(seed)
    dev = random_uart(rng, bit, cls)
    link = _make_link(kind, dev, seed)
    t0 = time.time()
    post = asyncio.run(uart_xray(link, bit, shots=shots, seed=seed))
    s = post.summary()
    h = hidden(dev)
    ok_arch = (s["n"], s["taps"], s["verify"]) == (dev.n, dev.taps, dev.verify)
    ok_err = abs(s["err"] - dev.err) <= TOL_ERR
    rec = dict(kind=kind, seed=seed, cls=cls, hidden=dict(h, taps=list(dev.taps)),
               found=dict(n=s["n"], taps=list(s["taps"]), verify=s["verify"], err=s["err"],
                          err_lo=s["err_lo"], err_hi=s["err_hi"], odds_n=s["odds_n"],
                          odds_votes=s["odds_votes"], odds_tap=s["odds_tap"],
                          odds_verify=s["odds_verify"]),
               ok_arch=ok_arch, ok_err=ok_err, ok=ok_arch and ok_err,
               covered=s["err_lo"] <= dev.err <= s["err_hi"],
               err_error=s["err"] - dev.err, ppc=post.ppc(), shots=link.shots,
               fit_flag=post.ppc() < PPC_MIN or abs(s["err"]) > EDGE,
               clocks=link.clocks, seconds=time.time() - t0)
    if cls not in (None, "any"):
        rec["classified"], _, rec["unknown_because"] = classify_uart(post)
    if kind == "bench":
        rec["readback_ok"] = link.received == dev.tx_log[link.sent_before or 0:]
    return rec


def ws_trial(args):
    kind, seed, cls = args
    rng = random.Random(seed)
    dev = random_ws2812(rng, cls)
    link = _make_link(kind, dev, seed)
    t0 = time.time()
    res = asyncio.run(ws_xray(link))
    h = hidden(dev)
    rec = dict(kind=kind, seed=seed, cls=dev.cls, hidden=h, shots=link.shots, clocks=link.clocks)
    if "error" in res:
        rec.update(ok=False, error=res["error"])
        return rec
    rep = ws_report(res)
    unit = h["tau_ns"] if h["free"] else 20.0
    checks = dict(
        free=rep["free"] == h["free"],
        threshold=abs(rep["threshold_ns"] - h["threshold_ns"]) <= TOL_THR_NS,
        out=abs(rep["out0_ns"] - h["out0_ns"]) <= TOL_OUT_NS
        and abs(rep["out1_ns"] - h["out1_ns"]) <= TOL_OUT_NS,
        reset=rep["reset_us"][0] - unit / 1000 <= h["reset_us"] <= rep["reset_us"][1] + unit / 1000)
    if h["free"]:
        checks["tau"] = rep["tau_ns"] is not None and abs(rep["tau_ns"] / h["tau_ns"] - 1) <= TOL_TAU
        checks["ns"] = rep["ns"] == h["ns"]
    rec.update(found={k: v for k, v in rep.items()}, checks=checks, ok=all(checks.values()),
               classified=classify_ws(rep), seconds=time.time() - t0)
    return rec


def _pool_map(fn, jobs, procs):
    if procs <= 1:
        return [fn(j) for j in jobs]
    with mp.get_context("fork").Pool(procs) as p:
        return p.map(fn, jobs, chunksize=1)


def blind_uart(kind, n, seed0, bit, shots=36, procs=1, cls="any"):
    jobs = [(kind, seed0 + i, cls, bit, shots) for i in range(n)]
    return _pool_map(uart_trial, jobs, procs)


def blind_ws(kind, n, seed0, procs=1, cls=None):
    jobs = [(kind, seed0 + i, cls) for i in range(n)]
    return _pool_map(ws_trial, jobs, procs)


def confusion(recs, classes, labels=None):
    labels = list(labels or classes) + ["unknown"]
    m = {a: {b: 0 for b in labels} for a in classes}
    for r in recs:
        m[r["cls"]][r.get("classified", "unknown")] += 1
    return m


def confusion_uart(kind, per_class, seed0, bit, procs=1, shots=36):
    jobs = [(kind, seed0 + 100 * i + j, c, bit, shots)
            for i, c in enumerate(sorted(UART_CLASSES)) for j in range(per_class)]
    recs = _pool_map(uart_trial, jobs, procs)
    return confusion(recs, sorted(UART_CLASSES)), recs


def confusion_out_of_family(kind, per_class, seed0, bit, procs=1, shots=36):
    """The negative control: receivers outside the model family. The right
    answer for every one of them is "unknown"."""
    jobs = [(kind, seed0 + 100 * i + j, c, bit, shots)
            for i, c in enumerate(UART_OUT_OF_FAMILY) for j in range(per_class)]
    recs = _pool_map(uart_trial, jobs, procs)
    return confusion(recs, list(UART_OUT_OF_FAMILY), sorted(UART_CLASSES)), recs


def confusion_ws(kind, per_class, seed0, procs=1):
    jobs = [(kind, seed0 + 100 * i + j, c)
            for i, c in enumerate(sorted(WS2812_CLASSES)) for j in range(per_class)]
    recs = _pool_map(ws_trial, jobs, procs)
    return confusion(recs, sorted(WS2812_CLASSES)), recs


# ======================================================================
# Held-out prediction, discriminating waveform, adaptive vs raster
# ======================================================================

BETAS = [round(b, 4) for b in np.arange(-0.10, 0.1001, 0.005)]


async def heldout_baud(dev, bit, seed=0, reps=8, kind="direct", audit=True):
    """Fit on glitch/start probes only; then PREDICT the pass rate of the
    classic baud-error sweep (never used in the fit) and measure it."""
    link = _make_link(kind, dev, seed)
    post = await uart_xray(link, bit, seed=seed, audit=audit)
    rng = random.Random(seed + 1)
    rows = []
    cost = uart_echo_cost(bit)
    for beta in BETAS:
        probe = ("B", beta)
        pred = post.predict(probe, samples=60, seed=seed)
        r = await link.shot(uart_shot(probe, reps, bit, rng), "uart", **cost)
        rows.append((beta, pred, uart_outcome(probe, reps, r) / reps))
    return post, rows


def _edges_of(rows, key):
    """The beta range where the pass rate (column key) is at least 1/2."""
    ok = [b for b, *v in rows if v[key] >= 0.5]
    return (min(ok), max(ok)) if ok else None


def _crossings(rows, key):
    """Where the pass rate crosses 1/2 on each side (linear interpolation
    between sweep points): (low edge, high edge) of baud error."""
    bs = np.array([b for b, *_ in rows])
    v = np.array([r[1 + key] for r in rows])
    i0 = int(np.argmax(v))
    out = []
    for rng_ in (range(i0, 0, -1), range(i0, len(bs) - 1)):
        edge = None
        for i in rng_:
            j = i - 1 if rng_.step < 0 else i + 1
            if v[j] < 0.5 <= v[i]:
                edge = bs[i] + (bs[j] - bs[i]) * (v[i] - 0.5) / (v[i] - v[j])
                break
        out.append(None if edge is None else float(edge))
    return tuple(out)


async def discriminate(dev_a, dev_b, bit, seed=0, reps=8, audit=True):
    """Fit both devices, synthesise the one frame A should pass and B
    should fail, send it to both."""
    out = {}
    fits = []
    for d in (dev_a, dev_b):
        post = await uart_xray(DirectLink(d, seed=seed), bit, seed=seed, audit=audit)
        s = post.summary()
        fits.append(((s["n"], s["taps"], s["verify"]), [s["err_lo"], s["err"], s["err_hi"]]))
    probe, pa, pb = discriminating_probe(fits[0][0], fits[1][0], fits[0][1], fits[1][1], bit)
    rng = random.Random(seed + 7)
    got = []
    for d in (dev_a, dev_b):
        link = DirectLink(d, seed=seed + 3)
        r = await link.shot(uart_shot(probe, reps, bit, rng), "uart", **uart_echo_cost(bit))
        got.append(uart_outcome(probe, reps, r))
    out.update(probe=probe, p_a=pa, p_b=pb, passed_a=got[0], passed_b=got[1], reps=reps,
               fit_a=fits[0], fit_b=fits[1])
    return out


async def adaptive_vs_raster(dev_maker, bit, shots=60, seed=0):
    """Posterior entropy after each shot: chosen shots vs a fixed order."""
    pool = uart_pool(bit)
    la, lr = [], []
    await uart_xray(DirectLink(dev_maker(), seed=seed), bit, shots=shots, seed=seed, log=la,
                    audit=False)
    order = list(range(len(pool)))
    random.Random(seed).shuffle(order)
    await uart_raster(DirectLink(dev_maker(), seed=seed), bit, pool, 8, seed=seed,
                      order=order[:shots], log=lr)
    return [e for _, _, e in la], [e for _, _, e in lr]


def _learning_job(args):
    cls, seed, bit, shots = args
    return asyncio.run(adaptive_vs_raster(
        lambda: random_uart(random.Random(seed), bit, cls), bit, shots=shots, seed=seed))


def learning_curves(bit, shots, per_class, seed0, procs=1):
    """Posterior entropy (bits) after each shot, averaged over devices of
    every class: adaptive choice vs the same pool in a random fixed order."""
    jobs = [(c, seed0 + 100 * i + j, bit, shots)
            for i, c in enumerate(sorted(UART_CLASSES)) for j in range(per_class)]
    res = _pool_map(_learning_job, jobs, procs)
    a = np.array([r[0] for r in res]) / np.log(2)
    r = np.array([r[1] for r in res]) / np.log(2)
    return dict(adaptive=a.mean(axis=0).tolist(), raster=r.mean(axis=0).tolist(),
                adaptive_q=np.percentile(a, [25, 75], axis=0).tolist(),
                raster_q=np.percentile(r, [25, 75], axis=0).tolist(), devices=len(res))


# ======================================================================
# Receivers with known insides: PEMU's uart_rx and sigrok's decoder
# ======================================================================

def frame_stim(frames, bit, gap=13.0):
    """One Stim from [(probe, extra clocks)] frames, `gap` bits apart."""
    w = Wave(1)
    t = round(3 * bit)
    for probe, off in frames:
        uart_frame_wave(w, t + off, probe, bit)
        t += round(gap * bit)
    return Stim(1, w.edges(), {"frames": frames})


def _playable(cells, bit, out):
    """Cells whose frame PEMU can play; the others are marked None."""
    keep = []
    for key, p in cells:
        try:
            frame_stim([(p, 0)], bit)
            keep.append((key, p))
        except ProbeError:
            out[key] = None
    return keep


def _cell_results(group, n, data, framing, want_byte, out):
    for j, (key, p) in enumerate(group):
        if n == 1:
            out[key] = data == [want_byte[p[0]]] and not framing
        else:
            out[key] = data[j] == 0xFF if len(data) == len(group) else None


async def self_map(b, div, cells, per_shot=12, phase=0, predicted=None):
    """PEMU's own uart_rx against its prediction, cell by cell.
    cells: [(key, probe)]. Returns ({key: passed}, mismatches, shots);
    the predicted map goes into `predicted` (a dict) if given.
    Glitch probes are packed several to a shot (one byte each); baud /
    distortion probes one to a shot (a framing error gives no byte)."""
    link = PemuLink(b)
    bit = 8 * (div + 1)
    out, bad, shots = {}, [], 0
    want_byte = {"G": 0xFF, "D": 0x55, "B": 0x55}
    cells = _playable(cells, bit, out)
    i = 0
    while i < len(cells):
        n = per_shot if cells[i][1][0] == "G" else 1
        group = cells[i:i + n]
        i += n
        try:
            stim = frame_stim([(p, phase) for _, p in group], bit)
        except ProbeError:
            for key, _ in group:
                out[key] = None
            continue
        r = await link.shot(stim, "self", rx_div=div, tail=self_tail(div))
        shots += 1
        want, fe = predict_uart_rx(stim, div)
        if (r.bytes, r.framing) != (want, fe):
            bad.append((group, r.bytes, r.framing, want, fe))
        _cell_results(group, n, r.bytes, r.framing, want_byte, out)
        if predicted is not None:
            _cell_results(group, n, want, fe, want_byte, predicted)
    return out, bad, shots


def sigrok_map(baud, cells, per_shot=12, predicted=None):
    """sigrok's decoder against the prediction from its source."""
    bit = 50e6 / baud
    out, bad = {}, []
    want_byte = {"G": 0xFF, "D": 0x55, "B": 0x55}
    cells = _playable(cells, bit, out)
    i = 0
    while i < len(cells):
        n = per_shot if cells[i][1][0] == "G" else 1
        group = cells[i:i + n]
        i += n
        try:
            stim = frame_stim([(p, 0) for _, p in group], bit)
        except ProbeError:
            for key, _ in group:
                out[key] = None
            continue
        r = sigrok_decode(stim, baud)
        want, fe = predict_sigrok(stim, baud)
        if (r.bytes, r.framing) != (want, fe):
            bad.append((group, r.bytes, want))
        _cell_results(group, n, r.bytes, r.framing, want_byte, out)
        if predicted is not None:
            _cell_results(group, n, want, fe, want_byte, predicted)
    return out, bad


def glitch_cells(bit, k, positions, widths):
    """Cells for a glitch map: (position, width) in clocks inside frame bit k."""
    return [((p, w), ("G", k, p / bit, w / bit)) for w in widths for p in positions]


def baud_cells(bit, betas, delays):
    """Cells for a baud-error x distortion map: 0x55, every bit (1 + beta)
    long, every rising edge `d` clocks late."""
    return [((b, d), ("D", b, d / bit)) for d in delays for b in betas]


SELF_DIV = 9             # uart_rx at CLKDIV 9: 80 clocks a bit, 625 kbaud


def self_axes(div=SELF_DIV, quick=False):
    """The axes of PEMU's three self maps (clocks; baud error as a fraction)."""
    bit = 8 * (div + 1)
    return dict(pos=list(range(0, bit, 3 if quick else 1)),
                widths=list(range(6, 42, 6 if quick else 2)),
                betas=[round(float(x), 4)
                       for x in np.arange(-0.08, 0.0801, 0.02 if quick else 0.005)],
                delays=list(range(0, 41, 8 if quick else 2)))


def self_cells(div=SELF_DIV, quick=False):
    """{map name: cells} for PEMU's own uart_rx: a glitch walked across
    frame bit 1, the same across frame bit 8, and 0x55 frames with a baud
    error and late rising edges."""
    bit = 8 * (div + 1)
    ax = self_axes(div, quick)
    return {"glitch_1": glitch_cells(bit, 1, ax["pos"], ax["widths"]),
            "glitch_8": glitch_cells(bit, 8, ax["pos"], ax["widths"]),
            "baud": baud_cells(bit, ax["betas"], ax["delays"])}


async def self_map_slice(b, count=120, offset=0, div=SELF_DIV):
    """`count` cells spread evenly over all three full-size self maps
    (every k-th cell, starting at `offset`), measured on bench `b` and
    compared with the prediction. For the RTL bench: run it with larger
    `count` or several offsets. Returns (measured, predicted, mismatched
    shots, shots); every received byte and the framing flag are compared."""
    allc = [c for cells in self_cells(div).values() for c in cells]
    stride = max(1, len(allc) // count)
    pick = allc[offset::stride][:count]
    pred = {}
    res, bad, shots = await self_map(b, div, pick, predicted=pred)
    return res, pred, bad, shots


def sigrok_sample_points(baud):
    """Where sigrok samples bits 1 and 8, in clocks after each bit's start,
    from its source: ceil(F + (bw - 1) / 2 + j * bw) with F = 0."""
    import math
    bw = 50e6 / baud
    return {j: math.ceil((bw - 1) * 0.5 + j * bw) - round(j * bw) for j in (1, 8)}


def sigrok_sample_instant(baud, k, width=6):
    """Where sigrok samples frame bit k, found by bisection on a glitch's
    position (clocks after the bit's start), knowing nothing of its code.
    A glitch [p, p + width) flips the bit when it covers the sample s, so
    the first failing position is s - width + 1 and the last is s."""
    bit = 50e6 / baud

    def fails(p):
        stim = frame_stim([(("G", k, p / bit, width / bit), 0)], bit)
        return sigrok_decode(stim, baud).bytes != [0xFF]

    # a coarse look for one failing position, then bisection on each side
    hit = next(p for p in range(int(0.05 * bit), int(0.95 * bit), width) if fails(p))
    lo, hi = int(0.05 * bit), hit              # passes at lo, fails at hi
    while hi - lo > 1:
        m = (lo + hi) // 2
        lo, hi = (lo, m) if fails(m) else (m, hi)
    first = hi
    lo, hi = hit, int(0.95 * bit) - width       # fails at lo, passes at hi
    while hi - lo > 1:
        m = (lo + hi) // 2
        lo, hi = (m, hi) if fails(m) else (lo, m)
    return first + width - 1, lo


# ======================================================================
# The report
# ======================================================================

def _pct(x):
    return f"{100 * x:+.2f}%"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--quick", action="store_true", help="fewer devices")
    ap.add_argument("--json", help="write all results here")
    ap.add_argument("--procs", type=int, default=max(1, mp.cpu_count() - 1))
    a = ap.parse_args(argv)
    q = a.quick
    out = {}
    t0 = time.time()
    uart_table(uart_pool(UART_BIT), UART_BIT)
    uart_table(uart_pool(UART_BIT_BENCH), UART_BIT_BENCH)

    def say(*x):
        print(*x, flush=True)

    # --- UART blind recovery
    n_direct, n_bench = (20, 4) if q else (100, 20)
    for kind, n, bit, seed in (("direct", n_direct, UART_BIT, 1000),
                               ("bench", n_bench, UART_BIT_BENCH, 2000)):
        recs = blind_uart(kind, n, seed, bit, procs=a.procs)
        ok = sum(r["ok"] for r in recs)
        cov = sum(r["covered"] for r in recs)
        errs = [abs(r["err_error"]) for r in recs]
        say(f"UART blind recovery, {kind}: {ok}/{n} fully recovered "
            f"(architecture {sum(r['ok_arch'] for r in recs)}/{n}, clock error within "
            f"{TOL_ERR:.1%} {sum(r['ok_err'] for r in recs)}/{n}); 95% interval covers the "
            f"truth {cov}/{n}; clock error |error| median {np.median(errs):.4%}, "
            f"max {max(errs):.4%}; {np.mean([r['shots'] for r in recs]):.0f} shots each")
        say(f"  fit check false alarms (in-family devices flagged as not fitting): "
            f"{sum(r['fit_flag'] for r in recs)}/{n}")
        if kind == "bench":
            say(f"  bench readback (uart_rx) equal to the bytes the device sent: "
                f"{sum(r['readback_ok'] for r in recs)}/{n}; clocks per device "
                f"{np.mean([r['clocks'] for r in recs]):,.0f}")
        for r in recs:
            if not r["ok"]:
                say("  MISS", r["seed"], r["hidden"], r["found"])
        out[f"uart_blind_{kind}"] = recs

    # --- WS2812 blind recovery
    n_direct, n_bench = (15, 3) if q else (90, 12)
    for kind, n, seed in (("direct", n_direct, 3000), ("bench", n_bench, 4000)):
        recs = blind_ws(kind, n, seed, procs=a.procs)
        ok = sum(r["ok"] for r in recs)
        say(f"WS2812 blind recovery, {kind}: {ok}/{n} fully recovered; per check: " + ", ".join(
            f"{c} {sum(r.get('checks', {}).get(c, False) for r in recs)}/"
            f"{sum(c in r.get('checks', {}) for r in recs)}"
            for c in ("free", "threshold", "tau", "ns", "out", "reset")))
        thr = [abs(r["found"]["threshold_ns"] - r["hidden"]["threshold_ns"]) for r in recs
               if "found" in r]
        tau = [abs(r["found"]["tau_ns"] / r["hidden"]["tau_ns"] - 1) for r in recs
               if "found" in r and r["hidden"]["free"] and r["found"]["tau_ns"]]
        say(f"  threshold |error| median {np.median(thr):.1f} ns max {max(thr):.1f} ns; "
            f"oscillator period |error| median {np.median(tau):.3%} max {max(tau):.3%}; "
            f"clocks per device {np.mean([r['clocks'] for r in recs]):,.0f}")
        for r in recs:
            if not r["ok"]:
                say("  MISS", r["seed"], r["cls"], r.get("checks"), r.get("error"))
        out[f"ws_blind_{kind}"] = recs

    # --- fingerprints, in family
    per = 4 if q else 20
    m, recs = confusion_uart("direct", per, 5000, UART_BIT, procs=a.procs)
    say(f"UART fingerprint, in family, direct, {per} devices per class "
        f"(rows: truth, cols: verdict):")
    for row, cols in m.items():
        say(f"  {row:13s} " + " ".join(f"{k}={v}" for k, v in cols.items() if v))
    out["uart_confusion"] = m

    # --- the negative control: receivers outside the family
    per = 2 if q else 10
    m, recs = confusion_out_of_family("direct", per, 9000, UART_BIT, procs=a.procs)
    unk = sum(cols["unknown"] for cols in m.values())
    say(f"UART out-of-family control, direct, {per} devices per type (right answer: "
        f"unknown): {unk}/{per * len(m)} called unknown")
    for row, cols in m.items():
        say(f"  {row:19s} " + " ".join(f"{k}={v}" for k, v in cols.items() if v))
    for r in recs:
        if r["classified"] != "unknown":
            f = r["found"]
            say(f"  NAMED {r['cls']} seed {r['seed']} as {r['classified']}: fitted N={f['n']} "
                f"taps={f['taps']} err {f['err']:+.2%} (truth {r['hidden']['err']:+.2%}), "
                f"fit check p={r['ppc']:.2g}")
    out["uart_out_of_family"] = dict(matrix=m, records=recs)

    per = 4 if q else 20
    m, recs = confusion_ws("direct", per, 6000, procs=a.procs)
    say(f"WS2812 fingerprint, direct, {per} devices per class:")
    for row, cols in m.items():
        say(f"  {row:8s} " + " ".join(f"{k}={v}" for k, v in cols.items() if v))
    out["ws_confusion"] = m

    # --- held-out baud tolerance prediction
    rows_all = []
    for i, cls in enumerate(sorted(UART_CLASSES)):
        dev = random_uart(random.Random(7000 + i), UART_BIT, cls)
        post, rows = asyncio.run(heldout_baud(dev, UART_BIT, seed=7000 + i, reps=16))
        pe, me = _crossings(rows, 0), _crossings(rows, 1)
        err = [None if a_ is None or b_ is None else a_ - b_ for a_, b_ in zip(pe, me)]
        say(f"Held-out baud sweep (+-10 %), {cls}: pass edges predicted "
            f"{pe[0]:+.2%} / {pe[1]:+.2%}, measured {me[0]:+.2%} / {me[1]:+.2%}; "
            f"error {err[0]:+.2%} / {err[1]:+.2%}")
        rows_all.append(dict(cls=cls, seed=7000 + i, rows=rows, predicted=pe, measured=me,
                             error=err))
    out["heldout"] = rows_all

    # --- discriminating waveforms
    pairs = [("16x-3vote", "16x-1sample"), ("8x-3vote", "8x-1sample"),
             ("16x-1sample", "8x-1sample"), ("8x-1sample", "4x-1sample")]
    disc = []
    for i, (ca, cb) in enumerate(pairs):
        da = random_uart(random.Random(8000 + i), UART_BIT, ca)
        db = random_uart(random.Random(8100 + i), UART_BIT, cb)
        d = asyncio.run(discriminate(da, db, UART_BIT, seed=8200 + i))
        say(f"Discriminating frame {ca} vs {cb}: {d['probe']} predicted pass {d['p_a']:.2f} / "
            f"{d['p_b']:.2f}; measured {d['passed_a']}/{d['reps']} vs {d['passed_b']}/{d['reps']}")
        disc.append(dict(d, a=ca, b=cb))
    out["discriminate"] = disc

    # --- learning curves, averaged over devices
    lc = learning_curves(UART_BIT, 40 if q else 60, 1 if q else 4, 9500, procs=a.procs)
    say(f"Learning: posterior entropy after 10/20/40 shots, mean of {lc['devices']} devices: "
        f"adaptive {lc['adaptive'][9]:.1f}/{lc['adaptive'][19]:.1f}/{lc['adaptive'][39]:.1f} bits, "
        f"fixed raster {lc['raster'][9]:.1f}/{lc['raster'][19]:.1f}/{lc['raster'][39]:.1f} bits")
    out["learning"] = lc

    # --- PEMU's own uart_rx: predicted vs measured, every cell
    div = SELF_DIV
    bit = 8 * (div + 1)
    tot_bad = tot_cells = tot_shots = tot_diff = 0
    maps = {}
    for name, cells in self_cells(div, q).items():
        pred = {}
        res, bad, shots = asyncio.run(self_map(ModelBench(), div, cells, predicted=pred))
        maps[f"self_{name}"] = dict(measured=res, predicted=pred)
        tot_bad += len(bad)
        tot_shots += shots
        tot_cells += sum(v is not None for v in res.values())
        tot_diff += sum(1 for k in pred if res[k] != pred[k])
    say(f"PEMU uart_rx (CLKDIV {div}, {bit} clocks a bit), predicted from its instruction "
        f"timing vs measured on the model with the real firmware: {tot_bad} of {tot_shots} "
        f"shots differ in any received byte or framing flag; {tot_diff} of {tot_cells} map "
        f"cells differ")
    out["self"] = dict(div=div, mismatched_shots=tot_bad, shots=tot_shots, cells=tot_cells,
                       mismatched_cells=tot_diff, axes=self_axes(div, q))

    # --- PEMU's uart_rx through the generic X-ray (insides "unknown")
    b = ModelBench()
    post = asyncio.run(uart_xray(PemuLink(b), bit, shots=36, seed=11, mode="self",
                                 cost=dict(rx_div=div, tail=self_tail(div))))
    s = post.summary()
    say(f"Generic X-ray of PEMU's own uart_rx: N={s['n']} taps={s['taps']} verify={s['verify']} "
        f"clock error {_pct(s['err'])} [{_pct(s['err_lo'])}, {_pct(s['err_hi'])}], odds on N "
        f"{s['odds_n']:.3g}:1, fit check p={post.ppc():.3g}  (truth from the code: N=8, tap 4, "
        f"no start re-check, 0 %)")
    out["self_generic"] = s

    # --- sigrok's uart decoder
    baud = 115200
    sb = 50e6 / baud
    sax = dict(pos=list(range(150, 290, 2 if q else 1)), widths=list(range(6, 60, 4 if q else 2)),
               betas=self_axes(div, q)["betas"], delays=list(range(0, 201, 20 if q else 10)))
    sbad = scells = sdiff = 0
    pts = {}
    for name, cells in (("glitch_1", glitch_cells(sb, 1, sax["pos"], sax["widths"])),
                        ("glitch_8", glitch_cells(sb, 8, sax["pos"], sax["widths"])),
                        ("baud", baud_cells(sb, sax["betas"], sax["delays"]))):
        pred = {}
        res, bad = sigrok_map(baud, cells, predicted=pred)
        maps[f"sigrok_{name}"] = dict(measured=res, predicted=pred)
        sbad += len(bad)
        scells += sum(v is not None for v in res.values())
        sdiff += sum(1 for k in pred if res[k] != pred[k])
    for k in (1, 8):
        pts[k] = sigrok_sample_instant(baud, k)
    src = sigrok_sample_points(baud)
    say(f"sigrok uart decoder at {baud} baud: {sbad} decodes differ from the prediction from "
        f"its source; {sdiff} of {scells} cells. Sample instant by bisection (clocks into the "
        f"bit, bit 1 / bit 8): {pts[1]} / {pts[8]}; from the source: {src[1]} / {src[8]}")
    post = asyncio.run(uart_xray(SigrokLink(baud), sb, shots=36, seed=12))
    s = post.summary()
    cls, _, why = classify_uart(post)
    say(f"Generic X-ray of sigrok: N={s['n']} (0 = no oversampling clock) sample point "
        f"{s['sample_point']:.0%} start re-check {s['verify']}; fit check p={post.ppc():.3g}; "
        f"verdict {cls} {why}")
    out["sigrok"] = dict(mismatched=sbad, cells=scells, mismatched_cells=sdiff, measured=pts,
                         source=src, axes=sax, baud=baud,
                         best=dict(n=s["n"], taps=list(s["taps"]), verify=s["verify"]))
    out["maps"] = {k: {kind: {str(kk): vv for kk, vv in d.items()} for kind, d in v.items()}
                   for k, v in maps.items()}
    say(f"total {time.time() - t0:.0f} s")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, default=_jsonable, indent=1)
    return out


def _jsonable(x):
    if isinstance(x, (np.floating, np.integer)):
        return x.item()
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, np.ndarray):
        return x.tolist()
    return str(x)


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
