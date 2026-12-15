"""Draw the timing X-ray's shmoo plots into docs/figures/xray-*.png.

    python3 -m pemu.more.xray_study --json build/xray/study.json   (from sw/)
    python3 docs/figures/make_xray_figures.py --study build/xray/study.json

The PEMU-self, sigrok, held-out baud and learning figures are drawn from the
study's results file, so their numbers are the study's. The WS2812 and UART
glitch maps are measured here, on the Python model of the chip running the
real firmware (replay on engine 1, record / uart_rx on engine 0) with a
simulated device on its pins. Model boundaries are drawn on top. Takes a
few minutes (it uses every CPU). All devices are simulations with invented
parameters, not measurements of real parts.
"""

import argparse
import ast
import asyncio
import json
import re
import multiprocessing as mp
import os
import random
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from pemu.bench import ModelBench  # noqa: E402
from pemu.more import xray_study as st  # noqa: E402
from pemu.more.xray import DirectLink, PemuLink, ProbeError  # noqa: E402
from pemu.more.xray_devices import random_uart, random_ws2812  # noqa: E402
from pemu.more.xray_fit import (p_pass, uart_echo_cost, uart_outcome, uart_shot,  # noqa: E402
                                uart_xray, ws_decode, ws_report, ws_shot, ws_xray)

INK, INK2, GRID = "#191919", "#666666", "#d9d9d9"
BLUE, ORANGE = "#257de0", "#f47230"
FAIL = "#eeeeee"
PASSMAP = LinearSegmentedColormap.from_list("pass", [FAIL, "#a9cbf2", BLUE])
plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.titlesize": 10,
                     "figure.facecolor": "white", "axes.facecolor": "white"})
PROCS = int(os.environ.get("XRAY_PROCS", 0)) or max(1, mp.cpu_count() - 1)  # XRAY_PROCS caps the load


def save(fig, name):
    path = os.path.join(HERE, name)
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    print("wrote", path)


def chunks(items, n):
    k = max(1, (len(items) + n - 1) // n)
    return [items[i:i + k] for i in range(0, len(items), k)]


def pmap(fn, jobs):
    with mp.get_context("fork").Pool(PROCS) as p:
        return p.map(fn, jobs, chunksize=1)


# ---------------------------------------------------------------- WS2812

WS_SEEDS = {"WS2812B": 31, "SK6812": 32, "clone": 33}


def _ws_dev(cls):
    return random_ws2812(random.Random(WS_SEEDS[cls]), cls)


def _ws_cells(job):
    cls, lead, cells = job
    b = ModelBench()
    b.ui(_ws_dev(cls), 1)
    link = PemuLink(b)
    out = {}
    for x, y in cells:
        r = asyncio.run(link.shot(ws_shot([x, y] * 6, lead), "record", after=24 * 62))
        out[(x, y)] = ws_decode(r) == [0, 1] * 6
    return out


def fig_ws(quick):
    step = 2 if quick else 1
    xs = list(range(7, 46, step))          # T0H, clocks (140-900 ns)
    ys = list(range(15, 56, step))         # T1H, clocks (300-1100 ns)
    fig, axs = plt.subplots(1, 3, figsize=(12, 4.2), sharey=True)
    for ax, cls in zip(axs, WS_SEEDS):
        rep = ws_report(asyncio.run(ws_xray(DirectLink(_ws_dev(cls), seed=5))))
        lead = min(65535, int(rep["reset_us"][1] * 50 * 1.25) + 200)
        cells = [(x, y) for y in ys for x in xs]
        res = {}
        for part in pmap(_ws_cells, [(cls, lead, c) for c in chunks(cells, PROCS)]):
            res.update(part)
        grid = np.array([[res[(x, y)] for x in xs] for y in ys], dtype=float)
        ax.pcolormesh(np.array(xs + [xs[-1] + step]) * 20 - 10 * step,
                      np.array(ys + [ys[-1] + step]) * 20 - 10 * step, grid, cmap=PASSMAP,
                      vmin=0, vmax=1, shading="flat")
        d = rep["threshold_ns"]
        tau = rep["tau_ns"] or 0
        ax.axvline(d, color=INK, lw=1.2)
        ax.axhline(d + tau, color=INK, lw=1.2)
        if tau:
            ax.axhspan(d, d + tau, color=ORANGE, alpha=0.12, lw=0)
            ax.axvspan(d, d + tau, color=ORANGE, alpha=0.12, lw=0)
        ax.plot([400], [800], marker="o", ms=5, color=INK, mfc="white")
        osc = (f"oscillator {tau:.0f} ns ({1000 / tau:.1f} MHz)\nsamples {rep['ns']} ticks after "
               f"the edge" if tau else "no oscillator slower than\none 20 ns Chronium clock seen")
        ax.set_title(f"{cls}-like LED (invented parameters)", loc="left", fontsize=10, color=INK)
        ax.text(0.02, 0.03, f"threshold {d:.0f} ns\n{osc}\nreset after {rep['reset_us'][0]:.0f} us",
                transform=ax.transAxes, fontsize=8, color=INK, va="bottom",
                bbox=dict(fc="white", ec="none", alpha=0.85))
        ax.set_xlabel("high time of a 0 bit, T0H (ns)")
        ax.set_xlim(xs[0] * 20 - 10 * step, xs[-1] * 20 + 10 * step)
        ax.set_ylim(ys[0] * 20 - 10 * step, ys[-1] * 20 + 10 * step)
    axs[0].set_ylabel("high time of a 1 bit, T1H (ns)")
    fig.suptitle("WS2812 X-ray: where LED 1 reads every test bit right (blue), measured through "
                 "its data out.\nLines: the threshold Chronium inferred; orange band: one tick of the "
                 "LED's own oscillator (bits there read at random). Circle: datasheet 400/800 ns.\n"
                 "White cells in the SK6812 panel's left column (140 ns high) and top row (1100 ns "
                 "high leaves 150 ns low): a pulse, high or low, shorter than one tick (152 ns)\n"
                 "of its oscillator can fall between two ticks and be missed, so a bit is lost. "
                 "Simulated LEDs with invented parameters, not measured parts.",
                 x=0.01, y=1.06, ha="left", fontsize=9, color=INK)
    save(fig, "xray-ws2812-variants.png")


# ---------------------------------------------------------------- UART devices

UART_DEVS = [("16x-3vote", 41, "16 ticks a bit, 3-sample vote"),
             ("8x-1sample", 42, "8 ticks a bit, one sample")]
BIT = st.UART_BIT_BENCH
REPS = 6


def _u_dev(cls, seed):
    return random_uart(random.Random(seed), BIT, cls)


def _u_cells(job):
    cls, seed, cells = job
    b = ModelBench()
    b.ui(_u_dev(cls, seed), 1)
    link = PemuLink(b)
    rng = random.Random(seed)
    out = {}
    for key, probe in cells:
        try:
            stim = uart_shot(probe, REPS, BIT, rng)
        except ProbeError:
            out[key] = None
            continue
        r = asyncio.run(link.shot(stim, "uart", **uart_echo_cost(BIT)))
        out[key] = uart_outcome(probe, REPS, r) / REPS
    return out


def fig_uart(quick):
    step = 1 / 24 if quick else 1 / 48
    a_s = np.round(np.arange(0.03, 0.97, step), 4)
    w_s = np.round(np.arange(0.03, 0.31, 0.03 if quick else 0.02), 4)
    fig, axs = plt.subplots(2, 2, figsize=(10, 6.6), sharex=True, sharey=True)
    for row, (cls, seed, label) in enumerate(UART_DEVS):
        post = asyncio.run(uart_xray(DirectLink(_u_dev(cls, seed), seed=3), BIT, seed=3))
        s = post.summary()
        for col, k in enumerate((1, 8)):
            ax = axs[row, col]
            cells = [((a, w), ("G", k, float(a), float(w))) for w in w_s for a in a_s
                     if a + w <= 0.98]
            res = {}
            for part in pmap(_u_cells, [(cls, seed, c) for c in chunks(cells, PROCS)]):
                res.update(part)
            grid = np.array([[res.get((a, w)) if res.get((a, w)) is not None else np.nan
                              for a in a_s] for w in w_s])
            da, dw = a_s[1] - a_s[0], w_s[1] - w_s[0]
            ax.pcolormesh(np.append(a_s, a_s[-1] + da) * 100 - da * 50,
                          np.append(w_s, w_s[-1] + dw) * 100 - dw * 50, grid, cmap=PASSMAP,
                          vmin=0, vmax=1, shading="flat")
            fa = np.linspace(0.03, 0.97, 150)
            fw = np.linspace(0.03, 0.30, 60)
            pred = np.array([[float(p_pass(("G", k, a, w), s["n"], s["taps"], s["verify"],
                                           s["err"], BIT)[0]) if a + w <= 0.98 else np.nan
                              for a in fa] for w in fw])
            ax.contour(fa * 100, fw * 100, pred, levels=[0.5], colors=INK, linewidths=1.2)
            if col == 0:
                ax.set_ylabel(f"{label}\nglitch width (% of a bit)")
            if row == 1:
                ax.set_xlabel(f"glitch start (% into data bit {k - 1}, frame bit {k})")
            if row == 0:
                ax.set_title(f"glitch in frame bit {k}" + (" (the start of the byte)" if k == 1
                                                           else " (7 bits later)"), loc="left")
        axs[row, 1].text(1.02, 0.5, f"X-ray says:\nN = {s['n']} ticks/bit\n"
                         f"{'3-sample vote' if s['votes'] == 3 else 'one sample'} at tick "
                         f"{s['tap']}\nclock error {s['err']:+.2%}",
                         transform=axs[row, 1].transAxes, va="center", fontsize=8, color=INK)
    fig.suptitle("UART X-ray: a short low glitch inside a run of 1s, at every position and width. "
                 "Blue: the device echoed 0xFF (fraction of 6 frames).\nBlack line: where the "
                 "fitted receiver model passes half the time. A vote needs the glitch to cover two "
                 "samples (the empty floor);\nthe shift from bit 1 to bit 8 is the receiver's "
                 "clock error times 7 bits. Simulated devices with invented parameters.", x=0.01, y=1.06, ha="left", fontsize=9, color=INK)
    save(fig, "xray-uart-glitch.png")


# ---------------------------------------------------------------- PEMU's own uart_rx, sigrok

def _cells(d):
    """Map keys as the study wrote them, e.g. "(-0.08, 0)" (older files:
    "(np.float64(-0.08), 0)")."""
    return {ast.literal_eval(re.sub(r"np\.float64\(([^)]*)\)", r"\1", k)): v
            for k, v in d.items()}


def _draw(ax, xs, ys, res, pred, xscale, yscale):
    grid = np.array([[np.nan if res.get((x, y)) is None else float(res[(x, y)]) for x in xs]
                     for y in ys])
    pg = np.array([[np.nan if pred.get((x, y)) is None else float(pred[(x, y)]) for x in xs]
                   for y in ys])
    dx, dy = xs[1] - xs[0], ys[1] - ys[0]
    ax.pcolormesh((np.append(xs, xs[-1] + dx) - dx / 2) * xscale,
                  (np.append(ys, ys[-1] + dy) - dy / 2) * yscale, grid, cmap=PASSMAP, vmin=0,
                  vmax=1, shading="flat")
    ax.contour(np.array(xs) * xscale, np.array(ys) * yscale, np.nan_to_num(pg, nan=1.0),
               levels=[0.5], colors=ORANGE, linewidths=1.4)


def fig_self(study):
    st_ = study["self"]
    ax_ = st_["axes"]
    maps = study["maps"]
    fig, axs = plt.subplots(1, 3, figsize=(12, 3.8), gridspec_kw={"wspace": 0.3})
    for ax, k in zip(axs, (1, 8)):
        m = maps[f"self_glitch_{k}"]
        _draw(ax, ax_["pos"], ax_["widths"], _cells(m["measured"]), _cells(m["predicted"]), 20, 20)
        ax.set_xlabel(f"glitch start, ns into frame bit {k}")
        ax.set_title(f"glitch in frame bit {k}", loc="left")
    axs[0].set_ylabel("glitch width (ns)")
    m = maps["self_baud"]
    _draw(axs[2], ax_["betas"], ax_["delays"], _cells(m["measured"]), _cells(m["predicted"]), 100,
          20)
    axs[2].set_xlabel("baud error of the sender (%)")
    axs[2].set_ylabel("every rising edge late by (ns)")
    axs[2].set_title("0x55: baud error x distortion", loc="left")
    fig.suptitle(f"Chronium X-rays its own uart_rx (CLKDIV {st_['div']}, 625 kbaud, loopback, real "
                 f"firmware on the model). Blue: byte received right. Orange line: predicted from "
                 f"uart_rx's instruction timing alone.\n{st_['cells']} cells in {st_['shots']} "
                 f"shots: {st_['mismatched_cells']} cells and {st_['mismatched_shots']} shots differ "
                 f"from the prediction (every byte and the framing flag compared). White: edges "
                 f"closer than 6 clocks, which replay cannot play.", x=0.01, y=1.06, ha="left",
                 fontsize=9, color=INK)
    save(fig, "xray-self-uart_rx.png")


def fig_sigrok(study):
    sg = study["sigrok"]
    ax_ = sg["axes"]
    maps = study["maps"]
    src = {int(k): v for k, v in sg["source"].items()}
    fig, axs = plt.subplots(1, 3, figsize=(12, 3.8), gridspec_kw={"wspace": 0.3})
    for ax, k in zip(axs, (1, 8)):
        m = maps[f"sigrok_glitch_{k}"]
        _draw(ax, ax_["pos"], ax_["widths"], _cells(m["measured"]), _cells(m["predicted"]), 20, 20)
        ax.axvline(src[k] * 20, color=INK, lw=0.8, ls="--")
        ax.text(src[k] * 20 + 30, ax_["widths"][-1] * 20, f"source: samples\n{src[k]} clocks in",
                va="top", fontsize=8, color=INK)
        ax.set_xlabel(f"glitch start, ns into frame bit {k}")
        ax.set_title(f"glitch in frame bit {k}", loc="left")
    axs[0].set_ylabel("glitch width (ns)")
    m = maps["sigrok_baud"]
    _draw(axs[2], ax_["betas"], ax_["delays"], _cells(m["measured"]), _cells(m["predicted"]), 100,
          20)
    axs[2].set_xlabel("baud error of the sender (%)")
    axs[2].set_ylabel("every rising edge late by (ns)")
    axs[2].set_title("0x55: baud error x distortion", loc="left")
    fig.suptitle(f"sigrok's uart decoder (third party, unmodified) X-rayed at {sg['baud']} baud. "
                 f"Blue: decoded right, no framing error. Orange line: predicted from its source's "
                 f"sample-point formula;\n{sg['mismatched_cells']} of {sg['cells']} cells differ. "
                 f"The failing band is a single sample: a glitch flips the bit only when it covers "
                 f"that one clock.", x=0.01, y=1.06, ha="left", fontsize=9, color=INK)
    save(fig, "xray-sigrok-uart.png")


# ---------------------------------------------------------------- adaptive vs raster, held out

def fig_learning(study):
    lc = study["learning"]
    ho = study["heldout"]
    fig, axs = plt.subplots(1, 1 + len(ho), figsize=(3.2 * (1 + len(ho)), 3.3),
                            gridspec_kw={"width_ratios": [1.3] + [1] * len(ho), "wspace": 0.35})
    ax = axs[0]
    x = np.arange(1, len(lc["adaptive"]) + 1)
    for key, col, label in (("adaptive", BLUE, "adaptive"),
                            ("raster", ORANGE, "fixed raster (random order)")):
        q = np.array(lc[key + "_q"])
        ax.fill_between(x, q[0], q[1], color=col, alpha=0.15, lw=0)
        ax.plot(x, lc[key], color=col, lw=2, label=label)
    ax.set_xlabel("shots (8 frames each)")
    ax.set_ylabel("uncertainty left (bits of entropy)")
    ax.set_title(f"mean of {lc['devices']} devices (band: middle half)", loc="left", fontsize=9)
    ax.legend(frameon=False, fontsize=8)
    ax.grid(color=GRID, lw=0.5)
    for ax, h in zip(axs[1:], ho):
        r = h["rows"]
        b = np.array([x_ for x_, _, _ in r]) * 100
        ax.plot(b, [p for _, p, _ in r], color=INK, lw=1.5, label="predicted")
        ax.plot(b, [m for _, _, m in r], "o", ms=3, color=BLUE, label="measured (16 frames)")
        e = h["error"]
        ax.set_title(f"{h['cls']}\nedge error {e[0] * 100:+.2f} / {e[1] * 100:+.2f} pts", loc="left",
                     fontsize=9)
        ax.set_xlabel("sender's baud error (%)")
        ax.set_ylim(-0.05, 1.05)
        ax.grid(color=GRID, lw=0.5)
        ax.tick_params(labelleft=ax is axs[1])
    axs[1].set_ylabel("fraction of 0x55 frames\nechoed right")
    axs[1].legend(frameon=False, fontsize=7, loc="center", bbox_to_anchor=(0.62, 0.5))
    fig.suptitle("Left: how fast the X-ray learns a UART's insides. Right: the classic baud-rate "
                 "tolerance (+-10 %), never used in the fit, predicted from the fitted model and "
                 "then measured; edge error = predicted minus measured 50 % crossing.",
                 x=0.01, y=1.08, ha="left", fontsize=9, color=INK)
    save(fig, "xray-learning.png")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--study", default=os.path.join(HERE, "..", "..", "build", "xray",
                                                    "study.json"))
    ap.add_argument("--only", nargs="*", default=None)
    a = ap.parse_args()
    with open(a.study) as f:
        study = json.load(f)
    figs = {"ws": lambda: fig_ws(a.quick), "uart": lambda: fig_uart(a.quick),
            "self": lambda: fig_self(study), "sigrok": lambda: fig_sigrok(study),
            "learning": lambda: fig_learning(study)}
    for name, f in figs.items():
        if a.only is None or name in a.only:
            f()


if __name__ == "__main__":
    main()
