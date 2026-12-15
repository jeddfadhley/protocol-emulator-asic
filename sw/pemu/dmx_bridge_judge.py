"""The DMX512 -> WS2812 bridge judged by sigrok's own decoders, over many
frames (docs/bridge.md).

Each case runs the bridge on the model with a full pin trace, then decodes
the trace twice with unmodified sigrok decoders: the DMX pin with
uart > dmx512 and the WS2812 pin with rgb_led_ws281x. For every frame, the
channels N .. N+M-1 that sigrok reads on the DMX pin, the bytes sigrok reads
on the WS2812 pin, and the bytes the source sent must be the same. The
latency of every frame must lie inside dmx_bridge.latency_window().

    cd sw
    python3 -m pemu.dmx_bridge_judge run --shard 0 --shards 20 --cases 2 --frames 26 OUT
    python3 -m pemu.dmx_bridge_judge merge OUT          # all shards' results
The first case of each shard is also written as sigrok session files with
the stand-in's annotations (OUT/sr/manifest-<shard>.json), for the real
sigrok-cli to judge (python3 -m pemu.sigrok_cli compare).
"""

import argparse
import asyncio
import glob
import json
import os
import time
from collections import Counter

from . import dmx_bridge as D
from . import sigrok
from .bench import ModelBench
from .independent import CLOCK, anns, inside_breaks, no_problems

U = sigrok.Trace.ui


def decode(samples):
    """(DMX frames as {channel: value} lists, WS2812 frames as byte lists)
    as sigrok reads them, and the two decoder results."""
    dmx_bit = U(D.DMX_PIN - 8)
    r_dmx = sigrok.decode("uart", samples, {"rx": dmx_bit}, CLOCK,
                          {"baudrate": 250000, "stop_bits": 2.0},
                          stack=[("dmx512", {"show_zero": "yes"})])
    no_problems(r_dmx, inside_breaks(r_dmx))
    frames = []
    for _, _, name, text in anns(r_dmx, {"break", "chan_data"}, decoder="dmx512"):
        if name == "break":
            frames.append({})
        else:
            ch, v = text.removeprefix("CHANNEL ").split(": ")
            frames[-1][int(ch)] = int(v)
    r_led = sigrok.decode("rgb_led_ws281x", samples, {"din": D.LED_PIN}, CLOCK,
                          {"wireorder": "grb", "textorder": "grb"})
    no_problems(r_led)
    leds, cur = [], None
    for _, _, name, text in anns(r_led, {"rgb", "reset"}):
        if name == "reset":
            if cur:
                leds.append(cur)
            cur = []
        else:
            if cur is None:
                cur = []
            cur += list(bytes.fromhex(text.lstrip("#")))
    if cur:
        leds.append(cur)
    return frames, leds, r_dmx, r_led


def run_case(seed, n, export=None):
    """One random case of n frames. Returns a result dict; raises on any
    disagreement. `export`: (directory, name) to write the sigrok session
    files and their manifest entries."""
    rng, first, count, base, frames = D.random_case(seed, n)
    b = ModelBench()
    tr = sigrok.Trace(b)
    dmx, led = asyncio.run(D.run(b, frames, first, count, rng, base=base, trace=tr))
    lat = D.check(dmx, led, frames, first, count)
    lo, hi = D.latency_window()
    assert all(lo <= t <= hi for t in lat), (seed, lat)
    calls = []
    if export:
        from . import sigrok_cli
        with sigrok_cli.recording() as calls:
            got_dmx, got_led, _, _ = decode(tr.samples)
    else:
        got_dmx, got_led, _, _ = decode(tr.samples)
    want = [f[first:first + count] for f in frames]
    sig_dmx = [[fr.get(c) for c in range(first, first + count)] for fr in got_dmx]
    assert sig_dmx == want, f"seed {seed}: sigrok DMX {sig_dmx[:3]} != sent {want[:3]}"
    assert got_led == want, f"seed {seed}: sigrok WS2812 {got_led[:3]} != sent {want[:3]}"
    entries = []
    if export:
        from . import sigrok_cli
        outdir, name = export
        for k, call in enumerate(calls):
            entries.append(sigrok_cli.save_call(outdir, f"{name}_{k + 1}", call, {
                "check": "DMX512 -> WS2812 bridge", "scenario": f"dmx_bridge case {seed}",
                "decoders": call["pd"], "check_status": "PASS"}))
    return {"seed": seed, "first": first, "count": count, "base": base, "frames": n,
            "latencies": lat, "clocks": b.cycles}, entries


def cmd_run(a):
    os.makedirs(a.out, exist_ok=True)
    results, entries, t0 = [], [], time.time()
    for i in range(a.cases):
        seed = 1000 + a.shard + i * a.shards
        exp = None
        if i == 0:
            exp = (os.path.join(a.out, "sr"), f"bridge_case{seed}")
            os.makedirs(exp[0], exist_ok=True)
        r, e = run_case(seed, a.frames if i else min(a.frames, a.export_frames), exp)
        results.append(r)
        entries += e
        print(f"case {seed}: N {r['first']} M {r['count']} base {r['base']}: "
              f"{r['frames']} frames OK, latencies {sorted(Counter(r['latencies']).items())} "
              f"({time.time() - t0:.0f} s)", flush=True)
    with open(os.path.join(a.out, f"shard-{a.shard}.json"), "w") as f:
        json.dump(results, f)
    if entries:
        from . import sigrok_cli
        manifest = {"kind": "dmx_bridge", **sigrok_cli.standin_version(), "entries": entries}
        with open(os.path.join(a.out, "sr", f"manifest-{a.shard}.json"), "w") as f:
            json.dump(manifest, f, indent=1)


def cmd_merge(a):
    ms = sorted(glob.glob(os.path.join(a.out, "sr", "manifest-*.json")))
    if ms:   # one manifest for `python3 -m pemu.sigrok_cli compare`
        first = json.load(open(ms[0]))
        first["entries"] = [e for p in ms for e in json.load(open(p))["entries"]]
        with open(os.path.join(a.out, "sr", "manifest.json"), "w") as f:
            json.dump(first, f, indent=1)
    rs = []
    for p in sorted(glob.glob(os.path.join(a.out, "shard-*.json"))):
        rs += json.load(open(p))
    lat = [t for r in rs for t in r["latencies"]]
    lo, hi = D.latency_window()
    hist = Counter(lat)
    lines = [f"DMX512 -> WS2812 bridge on the model: {len(rs)} cases, {len(lat)} frames, "
             f"{sum(r['clocks'] for r in rs)} clocks; sigrok's dmx512 and rgb_led_ws281x "
             f"decoders agree with the sent channels in every frame.",
             f"Predicted window {lo}-{hi} clocks; measured {min(lat)}-{max(lat)}.",
             "", "| latency (clocks) | frames |", "|---|---|"]
    lines += [f"| {t} | {hist[t]} |" for t in sorted(hist)]
    text = "\n".join(lines)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(text + "\n")
    assert lat and lo <= min(lat) and max(lat) <= hi
    assert len(lat) >= a.min_frames, (len(lat), a.min_frames)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m pemu.dmx_bridge_judge")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--shard", type=int, default=0)
    r.add_argument("--shards", type=int, default=1)
    r.add_argument("--cases", type=int, default=1)
    r.add_argument("--frames", type=int, default=26)
    r.add_argument("--export-frames", type=int, default=6)
    r.add_argument("out")
    m = sub.add_parser("merge")
    m.add_argument("--min-frames", type=int, default=0)
    m.add_argument("out")
    a = p.parse_args(argv)
    {"run": cmd_run, "merge": cmd_merge}[a.cmd](a)


if __name__ == "__main__":
    main()
