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
from .xray_devices import UART_CLASSES, WS2812_CLASSES, hidden, random_uart, random_ws2812
from .xray_fit import (SigrokLink, classify_uart, classify_ws,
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

    def __init__(self, b):
        super().__init__(b)
        self.received = []

    async def shot(self, stim, mode="record", **kw):
        r = await super().shot(stim, mode, **kw)
        self.received += r.bytes
        return r


def _make_link(kind, dev, seed):
    if kind == "direct":
        return DirectLink(dev, seed=seed)
    b = ModelBench()
    b.ui(dev, RESP_PIN - 8)
    return _Collect(b)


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
               clocks=link.clocks, seconds=time.time() - t0)
    if cls not in (None, "any"):
        rec["classified"] = classify_uart(post)[0]
    if kind == "bench":
        rec["readback_ok"] = link.received == dev.tx_log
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


def confusion(recs, classes):
    labels = list(classes) + ["unknown"]
    m = {a: {b: 0 for b in labels} for a in classes}
    for r in recs:
        m[r["cls"]][r.get("classified", "unknown")] += 1
    return m


def confusion_uart(kind, per_class, seed0, bit, procs=1, shots=36):
    jobs = [(kind, seed0 + 100 * i + j, c, bit, shots)
            for i, c in enumerate(sorted(UART_CLASSES)) for j in range(per_class)]
    recs = _pool_map(uart_trial, jobs, procs)
    return confusion(recs, sorted(UART_CLASSES)), recs


def confusion_ws(kind, per_class, seed0, procs=1):
    jobs = [(kind, seed0 + 100 * i + j, c)
            for i, c in enumerate(sorted(WS2812_CLASSES)) for j in range(per_class)]
    recs = _pool_map(ws_trial, jobs, procs)
    return confusion(recs, sorted(WS2812_CLASSES)), recs


# ======================================================================
# Held-out prediction, discriminating waveform, adaptive vs raster
# ======================================================================

BETAS = [round(b, 4) for b in np.arange(-0.07, 0.0701, 0.005)]


async def heldout_baud(dev, bit, seed=0, reps=8, kind="direct"):
    """Fit on glitch/start probes only; then PREDICT the pass rate of the
    classic baud-error sweep (never used in the fit) and measure it."""
    link = _make_link(kind, dev, seed)
    post = await uart_xray(link, bit, seed=seed)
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


async def discriminate(dev_a, dev_b, bit, seed=0, reps=8):
    """Fit both devices, synthesise the one frame A should pass and B
    should fail, send it to both."""
    out = {}
    fits = []
    for d in (dev_a, dev_b):
        post = await uart_xray(DirectLink(d, seed=seed), bit, seed=seed)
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
    await uart_xray(DirectLink(dev_maker(), seed=seed), bit, shots=shots, seed=seed, log=la)
    order = list(range(len(pool)))
    random.Random(seed).shuffle(order)
    await uart_raster(DirectLink(dev_maker(), seed=seed), bit, pool, 8, seed=seed,
                      order=order[:shots], log=lr)
    return [e for _, _, e in la], [e for _, _, e in lr]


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
    uart_table(uart_pool(UART_BIT))
    uart_table(uart_pool(UART_BIT_BENCH))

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

    # --- fingerprints
    per = 4 if q else 20
    m, recs = confusion_uart("direct", per, 5000, UART_BIT, procs=a.procs)
    say(f"UART fingerprint, direct, {per} devices per class (rows: truth, cols: verdict):")
    for row, cols in m.items():
        say(f"  {row:11s} " + " ".join(f"{k}={v}" for k, v in cols.items() if v))
    out["uart_confusion"] = m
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
        diff = max(abs(p - m_) for _, p, m_ in rows)
        say(f"Held-out baud sweep, {cls}: predicted pass range {_edges_of(rows, 0)}, measured "
            f"{_edges_of(rows, 1)}; max |predicted - measured pass rate| {diff:.2f}")
        rows_all.append((cls, rows))
    out["heldout"] = rows_all

    # --- discriminating waveforms
    pairs = [("16x-vote", "16x-single"), ("8x-vote", "8x-single"), ("16x-single", "8x-single"),
             ("8x-single", "4x-single")]
    disc = []
    for i, (ca, cb) in enumerate(pairs):
        da = random_uart(random.Random(8000 + i), UART_BIT, ca)
        db = random_uart(random.Random(8100 + i), UART_BIT, cb)
        d = asyncio.run(discriminate(da, db, UART_BIT, seed=8200 + i))
        say(f"Discriminating frame {ca} vs {cb}: {d['probe']} predicted pass {d['p_a']:.2f} / "
            f"{d['p_b']:.2f}; measured {d['passed_a']}/{d['reps']} vs {d['passed_b']}/{d['reps']}")
        disc.append(dict(d, a=ca, b=cb))
    out["discriminate"] = disc

    # --- PEMU's own uart_rx: predicted vs measured, every cell
    div = 9
    bit = 8 * (div + 1)
    pos = list(range(0, bit, 1 if not q else 3))
    widths = list(range(6, 42, 2 if not q else 6))
    total_bad, total_cells, total_shots = 0, 0, 0
    maps = {}
    for k in (1, 8):
        b = ModelBench()
        res, bad, shots = asyncio.run(self_map(b, div, glitch_cells(bit, k, pos, widths)))
        maps[f"self_glitch_{k}"] = res
        total_bad += len(bad)
        total_cells += sum(v is not None for v in res.values())
        total_shots += shots
    betas = [round(x, 4) for x in np.arange(-0.08, 0.0801, 0.005 if not q else 0.02)]
    delays = list(range(0, 41, 2 if not q else 8))
    b = ModelBench()
    res, bad, shots = asyncio.run(self_map(b, div, baud_cells(bit, betas, delays)))
    maps["self_baud"] = res
    total_bad += len(bad)
    total_cells += sum(v is not None for v in res.values())
    total_shots += shots
    say(f"PEMU uart_rx (CLKDIV {div}, {bit} clocks a bit), predicted from its instruction "
        f"timing vs measured on the model with the real firmware: {total_bad} of "
        f"{total_shots} shots differ in any received byte or framing flag; {total_cells} map "
        f"cells")
    out["self"] = dict(div=div, mismatched_shots=total_bad, shots=total_shots, cells=total_cells)

    # --- PEMU's uart_rx through the generic X-ray (insides "unknown")
    b = ModelBench()
    post = asyncio.run(uart_xray(PemuLink(b), bit, shots=36, seed=11, mode="self",
                                 cost=dict(rx_div=div, tail=self_tail(div))))
    s = post.summary()
    say(f"Generic X-ray of PEMU's own uart_rx: N={s['n']} taps={s['taps']} verify={s['verify']} "
        f"clock error {_pct(s['err'])} [{_pct(s['err_lo'])}, {_pct(s['err_hi'])}], odds on N "
        f"{s['odds_n']:.3g}:1, PPC p={post.ppc():.3f}  (truth from the code: N=8, tap 4, no "
        f"start re-check, 0 %)")
    out["self_generic"] = s

    # --- sigrok's uart decoder
    baud = 115200
    sb = 50e6 / baud
    spos = list(range(0, 434, 2 if not q else 6))
    sw = list(range(6, 60, 3 if not q else 9))
    sbad, scells = 0, 0
    pts = {}
    for k in (1, 8):
        res, bad = sigrok_map(baud, glitch_cells(sb, k, spos, sw))
        maps[f"sigrok_glitch_{k}"] = res
        sbad += len(bad)
        scells += sum(v is not None for v in res.values())
        pts[k] = sigrok_sample_instant(baud, k)
    res, bad = sigrok_map(baud, baud_cells(sb, betas, [d * 5 for d in delays]))
    maps["sigrok_baud"] = res
    sbad += len(bad)
    scells += sum(v is not None for v in res.values())
    src = sigrok_sample_points(baud)
    say(f"sigrok uart decoder at {baud} baud: {sbad} shots differ from the prediction from its "
        f"source over {scells} cells. Sample instant from the glitch map (clocks into the bit, "
        f"bit 1 / bit 8): {pts[1]} / {pts[8]}; from the source: {src[1]} / {src[8]}")
    post = asyncio.run(uart_xray(SigrokLink(baud), sb, shots=36, seed=12))
    s = post.summary()
    pval = post.ppc()
    say(f"Generic X-ray of sigrok: best family member N={s['n']} taps={s['taps']}; PPC "
        f"p={pval:.4f} -> {'no model in the family fits (unknown architecture)' if pval < 1e-3 else 'fits'}")
    out["sigrok"] = dict(mismatched=sbad, cells=scells, measured=pts, source=src, ppc=pval,
                         best=dict(n=s["n"], taps=list(s["taps"])))
    out["maps"] = {k: {str(kk): vv for kk, vv in v.items()} for k, v in maps.items()}
    say(f"total {time.time() - t0:.0f} s")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, default=str, indent=1)
    return out


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
