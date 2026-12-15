"""Board timing with a Seeed XIAO RP2040 as stimulus and sampled edge timer
(docs/board-probe.md). No scope and no logic analyser: the XIAO's PIO
samples its pins once per system clock (5 ns at 200 MHz), so every time
below is a whole number of samples.

    cd sw
    python3 -m pemu.boardprobe selftest        # XIAO only, pins not on its headers
    python3 -m pemu.boardprobe reflex          # docs/reflex-bench.md, 3 traffic modes
    python3 -m pemu.boardprobe bridge          # docs/bridge.md, DMX in, WS2812 out
    python3 -m pemu.boardprobe all             # reflex, then bridge, then VGA back

Wiring (XIAO pins as printed; all on the 5V/GND/3V3/D10/D9/D8/D7 side):
    GND -> JC5     D8 -> JC3 (IN, pin 11)     D10 <- JB2 (OUT, pin 9)
    D9 -> JC2 (DMX, pin 10)     D7 <- JB8 (WS2812, pin 13)
Never connect 3V3 or 5V.
"""

import argparse
import glob
import json
import math
import os
import random
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = os.path.join(HERE, "..", "xiao", "probe.py")

CHIP_HZ = 50e6
REFLEX_BAND_NS = (60.0, 80.0)            # docs/reflex-bench.md, plus pad delay
BRIDGE_WINDOW_CLK = (1982, 1988)         # docs/bridge.md, "What the board should show"


# ---------- running the XIAO ----------

def xiao_port(port=None):
    if port:
        return port
    ports = sorted(glob.glob("/dev/cu.usbmodem*")) + sorted(glob.glob("/dev/ttyACM*"))
    if not ports:
        raise SystemExit("no XIAO found (/dev/cu.usbmodem*); give --xiao")
    return ports[0]


def run_xiao(port, cfg, timeout):
    """Run sw/xiao/probe.py on the XIAO with CFG prepended; return its
    RESULT dict."""
    with open(PROBE) as f:
        src = f.read()
    d = tempfile.mkdtemp(prefix="boardprobe-")
    path = os.path.join(d, "probe_run.py")
    with open(path, "w") as f:
        f.write("CFG = " + repr(cfg) + "\n" + src)
    p = subprocess.run(["mpremote", "connect", port, "run", path],
                       capture_output=True, text=True, timeout=timeout)
    for line in p.stdout.splitlines():
        if line.startswith("RESULT "):
            return json.loads(line[7:])
    raise RuntimeError(f"XIAO gave no result (exit {p.returncode}):\n{p.stdout}\n{p.stderr}")


# ---------- analysis ----------

def band(hist, ts_ns, bins=None):
    """The main band of a histogram {samples: count} of delays measured in
    whole samples of ts_ns: the non-empty bins contiguous with the mode, or
    the bins range `bins` = (first, last) when given (the band of a run
    without imem writes, so that the +1 clock edges count as outliers even
    when they land next to it). Everything else is an outlier.

    If the true delay is spread uniformly over an interval of width W (the
    XIAO's clock is not locked to the chip's, so the phase is uniform), each
    bin wholly inside the interval holds ts/W of the events. W is therefore
    ts_ns divided by the mean share of the inner bins (all but the first and
    last), and the edge bins' shares place the interval's ends. Bin j holds
    delays in ((j-1) ts, j ts]. Needs at least 3 bins."""
    hist = {int(k): v for k, v in dict(hist).items()}
    n = sum(hist.values())
    if not n:
        return None
    if bins:
        lo_j, hi_j = bins
    else:
        lo_j = hi_j = max(hist, key=hist.get)
        while hist.get(lo_j - 1, 0):
            lo_j -= 1
        while hist.get(hi_j + 1, 0):
            hi_j += 1
    main = {j: hist.get(j, 0) for j in range(lo_j, hi_j + 1)}
    nm = sum(main.values())
    out = {j: c for j, c in hist.items() if j not in main}
    r = {"n": n, "n_band": nm, "bins": hi_j - lo_j + 1, "min_ns": lo_j * ts_ns,
         "max_ns": hi_j * ts_ns, "span_ns": (hi_j - lo_j) * ts_ns,
         "mean_ns": sum(j * c for j, c in main.items()) / nm * ts_ns,
         "outliers": {j: c for j, c in sorted(out.items())}}
    inner = [main[j] for j in range(lo_j + 1, hi_j)]
    if inner:
        p = sum(inner) / (len(inner) * nm)
        w = ts_ns / p
        sd_p = math.sqrt(p * (1 - p) / (len(inner) * nm))
        r["width_ns"] = w
        r["width_sd_ns"] = w * sd_p / p
        r["start_ns"] = lo_j * ts_ns - main[lo_j] / nm * w
        r["end_ns"] = (hi_j - 1) * ts_ns + main[hi_j] / nm * w
    return r


def ts_ns(res):
    return 1e9 / res["sys_hz"]


def fmt_hist(hist, ts, ref=None, width=50):
    hist = {int(k): v for k, v in dict(hist).items()}
    if not hist:
        return "  (empty)"
    top = max(hist.values())
    lines = []
    for j in range(min(hist), max(hist) + 1):
        c = hist.get(j, 0)
        bar = "#" * (round(c / top * width) if c else 0)
        mark = ""
        if ref and ref[0] <= j * ts <= ref[1] + ts:
            mark = "  |"
        lines.append(f"  {j * ts:9.1f} ns  {bar:<{width}} {c}{mark}")
    return "\n".join(lines)


def reflex_report(results, ts):
    """Text report of {mode: XIAO result} for the reflex test."""
    out = []
    bands = {}
    ref = None
    for mode, res in results.items():
        h = dict((k, v) for k, v in res["hist"])
        b = band(h, ts, bins=ref if mode == "imem" else None)
        if b and mode != "imem" and ref is None:
            ref = (round(b["min_ns"] / ts), round(b["max_ns"] / ts))
        bands[mode] = b
        out.append(f"\n== reflex, traffic '{mode}': {res['events']} falling edges "
                   f"({res['sys_hz'] / 1e6:g} MHz, {ts:g} ns samples)")
        if res["bad"]:
            out.append(f"  not measured: {res['bad']}")
        out.append(f"  XIAO's own IN read back at sample {dict(res['i_in'])} (constant = good)")
        out.append(fmt_hist(h, ts))
        if not b:
            continue
        out.append(f"  band: {b['min_ns']:.1f} to {b['max_ns']:.1f} ns in whole samples "
                   f"({b['bins']} bins, {b['n_band']} edges)")
        if "width_ns" in b:
            out.append(f"  uniform-phase fit: {b['start_ns']:.1f} to {b['end_ns']:.1f} ns, "
                       f"width {b['width_ns']:.1f} +- {b['width_sd_ns']:.1f} ns (1 sd)"
                       f" [claim: 20 ns wide, 60-80 ns + fixed pad delay]")
        if b["outliers"]:
            out.append("  outside the band: " + ", ".join(
                f"{j * ts:.0f} ns x{c} ({(j * ts - b['max_ns']):+.0f} ns past its last bin)"
                for j, c in b["outliers"].items()))
    base = "none" if bands.get("none") else next(iter(bands))
    if bands.get(base):
        a = bands[base]
        for mode in bands:
            if mode != base and bands.get(mode):
                b = bands[mode]
                same = (a["min_ns"], a["max_ns"]) == (b["min_ns"], b["max_ns"])
                out.append(f"  '{mode}' band vs '{base}': {b['min_ns']:.0f}-{b['max_ns']:.0f} vs "
                           f"{a['min_ns']:.0f}-{a['max_ns']:.0f} ns: "
                           f"{'same bins' if same else 'DIFFERENT'}")
    return "\n".join(out), bands


def bridge_report(res, clock=CHIP_HZ):
    ts = ts_ns(res)
    h = dict((k, v) for k, v in res["hist"])
    lo = BRIDGE_WINDOW_CLK[0] / clock * 1e9
    hi = BRIDGE_WINDOW_CLK[1] / clock * 1e9
    out = [f"\n== bridge: {res['frames']} DMX frames, channels {res['first']}-"
           f"{res['first'] + res['count'] - 1}, a frame every {res['period_us']} us "
           f"({res['sys_hz'] / 1e6:g} MHz, {ts:g} ns samples)"]
    if res["bad"]:
        out.append(f"  not measured: {res['bad']}")
    out.append(f"  DMX edge read back at sample {dict(res['cal'])} (constant = good); "
               f"window re-centred {res['recentred'] or 'never'}")
    out.append(f"  predicted (docs/bridge.md): {lo / 1e3:.2f}-{hi / 1e3:.2f} us "
               f"({BRIDGE_WINDOW_CLK[0]}-{BRIDGE_WINDOW_CLK[1]} clocks at "
               f"{clock / 1e6:g} MHz) + fixed pad delay, +-1 sample; marked |")
    out.append(fmt_hist(h, ts, ref=(lo, hi), width=40))
    b = band(h, ts)
    if b:
        lat = [int(k) * ts for k, v in h.items() for _ in range(v)]
        inside = sum(1 for t in lat if lo - ts <= t <= hi + 15 + ts)
        out.append(f"  measured {min(lat) / 1e3:.4f}-{max(lat) / 1e3:.4f} us; {inside} of "
                   f"{len(lat)} inside {lo / 1e3:.2f}-{(hi + 15) / 1e3:.3f} us "
                   "(window + up to 15 ns pad delay, +-1 sample)")
        if "width_ns" in b:
            out.append(f"  uniform-phase fit: width {b['width_ns']:.0f} +- "
                       f"{b['width_sd_ns']:.0f} ns [predicted 120 ns]")
    if res["coarse"]:
        cs = [int(k) for k, v in res["coarse"] for _ in range(v)]
        cs.sort()
        med = cs[len(cs) // 2]
        out.append(f"  coarse cross-check (2-cycle counter from the marker): median "
                   f"{(2 * med + 3 - res['bit_cyc']) * ts / 1e3:.3f} us after the DMX edge")
    return "\n".join(out), b


def plot(hists, ts, path, title, ref=None):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None
    fig, ax = plt.subplots(figsize=(7, 3.2))
    if ref:
        ax.axvspan(ref[0], ref[1], color="#dddddd", label="predicted")
    w = ts / max(1, len(hists))
    for i, (name, h) in enumerate(hists.items()):
        xs = [int(k) * ts + (i - (len(hists) - 1) / 2) * w for k, _ in h]
        ax.bar(xs, [v for _, v in h], width=w, label=name)
    ax.set_xlabel("delay (ns), whole XIAO samples of %g ns" % ts)
    ax.set_ylabel("events")
    ax.set_title(title, fontsize=10)
    ax.legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    return path


# ---------- the board ----------

def open_chip(port):
    from .fpga import SerialLink, pemu_board
    link = SerialLink(port)
    link.reset()
    return link, pemu_board.Pemu(link)


def cmd_reflex(a, outdir):
    from . import reflexbench as rb
    results = {}
    for mode in a.traffic:
        link, chip = open_chip(a.port)
        rb.run(chip, "none", out=sys.stdout)
        stop, rounds = threading.Event(), [0]

        def hammer():
            rnd = random.Random(1)
            while not stop.is_set():
                rb.traffic_round(chip, mode, rnd)
                rounds[0] += 1
        th = None
        if mode != "none":
            th = threading.Thread(target=hammer, daemon=True)
            th.start()
            time.sleep(2)
        ev = a.events * (4 if mode == "imem" else 1)
        print(f"reflex '{mode}': {ev} edges on the XIAO ...", flush=True)
        try:
            res = run_xiao(a.xiao_port, {"mode": "reflex", "mhz": a.mhz, "events": ev,
                                         "seconds": a.seconds}, a.seconds + 60)
        finally:
            stop.set()
            if th:
                th.join()
            link.close()
        res["traffic_rounds"] = rounds[0]
        results[mode] = res
        print(f"  {res['events']} edges, {rounds[0]} traffic rounds", flush=True)
    ts = ts_ns(next(iter(results.values())))
    text, bands = reflex_report(results, ts)
    print(text)
    with open(os.path.join(outdir, "reflex.json"), "w") as f:
        json.dump({"results": results, "bands": bands}, f, indent=1)
    with open(os.path.join(outdir, "reflex.txt"), "w") as f:
        f.write(text + "\n")
    plot({m: r["hist"] for m, r in results.items()}, ts, os.path.join(outdir, "reflex.png"),
         "Reflex: IN falls (JC3) to OUT rises (JB2), XIAO RP2040 PIO samples")
    return 0


def cmd_bridge(a, outdir):
    import asyncio
    from . import dmx_bridge as D
    from .fpga import _Bench
    link, chip = open_chip(a.port)
    try:
        asyncio.run(D.setup(_Bench(chip), a.first, a.count, base=0, junk=True))
    finally:
        link.close()
    print(f"bridge running (channels {a.first}-{a.first + a.count - 1}); "
          f"{a.events} frames on the XIAO ...", flush=True)
    res = run_xiao(a.xiao_port, {"mode": "bridge", "mhz": a.mhz, "events": a.events,
                                 "seconds": a.seconds, "first": a.first, "count": a.count},
                   a.seconds + 60)
    text, b = bridge_report(res)
    print(text)
    with open(os.path.join(outdir, "bridge.json"), "w") as f:
        json.dump({"result": res, "band": b}, f, indent=1)
    with open(os.path.join(outdir, "bridge.txt"), "w") as f:
        f.write(text + "\n")
    ts = ts_ns(res)
    plot({"measured": res["hist"]}, ts, os.path.join(outdir, "bridge.png"),
         "Bridge: DMX last-slot start edge (JC2) to first WS2812 rise (JB8)",
         ref=(BRIDGE_WINDOW_CLK[0] / CHIP_HZ * 1e9, BRIDGE_WINDOW_CLK[1] / CHIP_HZ * 1e9))
    return 0


def cmd_selftest(a, outdir):
    r1 = run_xiao(a.xiao_port, {"mode": "selftest_reflex", "mhz": a.mhz,
                                "events": a.events, "seconds": a.seconds}, a.seconds + 60)
    ts = ts_ns(r1)
    text1, _ = reflex_report({"selftest (stand-in at %.2f MHz)" % (r1["emu_hz"] / 1e6): r1}, ts)
    r2 = run_xiao(a.xiao_port, {"mode": "selftest_bridge", "mhz": a.mhz, "events": 500,
                                "seconds": a.seconds}, a.seconds + 60)
    text2, _ = bridge_report(r2)
    text = ("XIAO self-test: the reflex stand-in should give a band one tick of "
            f"{1e9 / r1['emu_hz']:.2f} ns wide; the bridge stand-in one tick of "
            f"{1e9 / r2['emu_hz']:.1f} ns (its 'predicted' window does not apply)." + text1 + text2)
    print(text)
    with open(os.path.join(outdir, "selftest.json"), "w") as f:
        json.dump({"reflex": r1, "bridge": r2}, f, indent=1)
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m pemu.boardprobe", description=__doc__.split("\n")[0])
    p.add_argument("cmd", choices=("selftest", "reflex", "bridge", "all"))
    p.add_argument("--xiao", help="XIAO serial port (default: the first /dev/cu.usbmodem*)")
    p.add_argument("--port", default=os.environ.get("PEMU_PORT"), help="Basys 3 serial port")
    p.add_argument("--mhz", type=int, default=200, help="XIAO system clock (125 or 200)")
    p.add_argument("--events", type=int, default=5000)
    p.add_argument("--seconds", type=float, default=60.0, help="XIAO time limit per run")
    p.add_argument("--traffic", nargs="+", default=["none", "hammer", "imem"])
    p.add_argument("--first", type=int, default=1)
    p.add_argument("--count", type=int, default=30)
    p.add_argument("--out", default=None, help="results folder")
    p.add_argument("--no-vga", action="store_true", help="do not put a VGA scene back")
    p.add_argument("--restore", help="register-write JSON to load at the end (pemu.fpga load); "
                   "default: the VGA demo picture")
    a = p.parse_args(argv)
    a.xiao_port = xiao_port(a.xiao)
    outdir = a.out or "probe-results-" + time.strftime("%Y%m%d-%H%M%S")
    os.makedirs(outdir, exist_ok=True)
    rc = 0
    try:
        if a.cmd == "selftest":
            return cmd_selftest(a, outdir)
        if a.cmd in ("reflex", "all"):
            rc |= cmd_reflex(a, outdir)
        if a.cmd in ("bridge", "all"):
            rc |= cmd_bridge(a, outdir)
    finally:
        if a.cmd != "selftest" and not a.no_vga:
            what = ["load", a.restore] if a.restore else ["vga"]
            r = subprocess.run([sys.executable, "-m", "pemu.fpga"]
                               + (["--port", a.port] if a.port else []) + what,
                               cwd=os.path.join(HERE, ".."), capture_output=True, text=True)
            print(f"VGA scene restored ({' '.join(what)}): exit {r.returncode}")
        print(f"results in {os.path.abspath(outdir)}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
