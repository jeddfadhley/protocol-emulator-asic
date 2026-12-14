"""The CAN -> UART bridge judged by sigrok's own decoders, over many frames
(docs/can-uart-bridge.md).

Each case runs the bridge on the model with a full pin trace: random
standard and extended frames (DLC 0-8, stuff-heavy data half the time),
random gaps, a random bit rate (1 Mbit/s, 500 or 250 kbit/s), a clock error
of up to +-0.15 % and a random sample point in the sender. The trace is
then decoded with unmodified sigrok decoders: the bus (as Chronium's RXD
sees it) with `can` and the UART pin with `uart`. For every frame, what
the sender sent, what sigrok reads on the bus (acknowledged) and the record
sigrok reads on the UART must agree. Every latency, from Chronium's ACK
edge to the record's first start bit, must be inside
can_bridge.latency_window(), unless the UART was still sending the
previous record (then the record must start TX_TURN ticks after it).

    cd sw
    python3 -m pemu.can_bridge_judge run --shard 0 --shards 20 --cases 2 --frames 25 OUT
    python3 -m pemu.can_bridge_judge merge --min-frames 1000 OUT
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

from . import can_bridge as C
from . import sigrok
from .bench import ModelBench


def run_case(seed, n, export=None):
    rng, rate, frames, gaps, ppm, base = C.random_case(seed, n)
    sp = rng.choice([0.75, 0.8, 0.875, 16 / 18])
    b = ModelBench()
    tr = sigrok.Trace(b)
    junk = sum(len(f.record()) + 8 for f in frames) + 16
    src, uart, txd = asyncio.run(C.run(b, frames, rate, gaps=gaps, ppm=ppm, sp=sp, base=base,
                                       junk=junk, trace=tr))
    lat = C.check(src, uart, txd, frames, rate=rate)
    rxd = sigrok.Trace.ui(C.RXD - 8)
    samples = tr.samples
    first = next(i for i, v in enumerate(samples) if (v >> rxd) & 1 and (v >> C.UART) & 1)
    samples = samples[first:]
    calls = []
    if export:
        from . import sigrok_cli
        with sigrok_cli.recording() as calls:
            cf, ub, problems = C.sigrok_decode(samples, C.CLOCK, rxd, C.UART, rate, C.baud())
    else:
        cf, ub, problems = C.sigrok_decode(samples, C.CLOCK, rxd, C.UART, rate, C.baud())
    assert not problems, (seed, problems[:5])
    j = C.judge(cf, ub, C.CLOCK, want=frames)
    assert j["acked"] == len(frames) and j["mismatches"] == 0 and j["want_ok"], (seed, j["rows"][:3])
    assert j["extra_records"] == 0 and j["error_records"] == 0, (seed, j)
    sl = C.capture_latencies(samples, C.CLOCK, C.TXD, ub, rate)
    assert [round(s * C.CLOCK) for s, _ in sl] == [t for t, _ in lat], (seed, sl[:4], lat[:4])
    entries = []
    if export:
        from . import sigrok_cli
        outdir, name = export
        for k, call in enumerate(calls):
            entries.append(sigrok_cli.save_call(outdir, f"{name}_{k + 1}", call, {
                "check": "CAN -> UART bridge", "scenario": f"can_bridge case {seed}",
                "decoders": call["pd"], "check_status": "PASS"}))
    return {"seed": seed, "rate": rate, "frames": n, "ext": sum(f.ext for f in frames),
            "ppm": ppm, "sp": sp, "base": base, "latencies": [t for t, _ in lat],
            "busy": [busy for _, busy in lat], "offsets": C.ack_offsets(src),
            "clocks": b.cycles}, entries


def cmd_run(a):
    os.makedirs(a.out, exist_ok=True)
    results, entries, t0 = [], [], time.time()
    for i in range(a.cases):
        seed = 3000 + a.shard + i * a.shards
        exp = None
        if i == 0:
            exp = (os.path.join(a.out, "sr"), f"can_bridge_case{seed}")
            os.makedirs(exp[0], exist_ok=True)
        r, e = run_case(seed, a.frames if i else min(a.frames, a.export_frames), exp)
        results.append(r)
        entries += e
        free = [t for t, busy in zip(r["latencies"], r["busy"]) if not busy]
        print(f"case {seed}: {r['rate'] // 1000} kbit/s, {r['frames']} frames ({r['ext']} extended) OK; "
              f"latencies {sorted(Counter(free).items())}, {sum(r['busy'])} behind "
              f"({time.time() - t0:.0f} s)", flush=True)
    with open(os.path.join(a.out, f"shard-{a.shard}.json"), "w") as f:
        json.dump(results, f)
    if entries:
        from . import sigrok_cli
        manifest = {"kind": "can_bridge", **sigrok_cli.standin_version(), "entries": entries}
        with open(os.path.join(a.out, "sr", f"manifest-{a.shard}.json"), "w") as f:
            json.dump(manifest, f, indent=1)


def cmd_merge(a):
    ms = sorted(glob.glob(os.path.join(a.out, "sr", "manifest-*.json")))
    if ms:
        first = json.load(open(ms[0]))
        first["entries"] = [e for p in ms for e in json.load(open(p))["entries"]]
        with open(os.path.join(a.out, "sr", "manifest.json"), "w") as f:
            json.dump(first, f, indent=1)
    rs = []
    for p in sorted(glob.glob(os.path.join(a.out, "shard-*.json"))):
        rs += json.load(open(p))
    n = sum(r["frames"] for r in rs)
    lines = [f"CAN -> UART bridge on the model: {len(rs)} cases, {n} frames "
             f"({sum(r['ext'] for r in rs)} extended), {sum(r['clocks'] for r in rs)} clocks; every frame "
             "acknowledged, and sigrok's can and uart decoders agree with the sent frames in every one.",
             "", "| rate | window (clocks) | latency: frames | behind the previous record | ACK edge vs slot start (clocks) |",
             "|---|---|---|---|---|"]
    for rate in sorted({r["rate"] for r in rs}, reverse=True):
        sub = [r for r in rs if r["rate"] == rate]
        free = [t for r in sub for t, busy in zip(r["latencies"], r["busy"]) if not busy]
        busy = sum(sum(r["busy"]) for r in sub)
        offs = Counter(round(o) for r in sub for o in r["offsets"])
        lo, hi = C.latency_window(rate)
        assert free and lo <= min(free) and max(free) <= hi, (rate, min(free), max(free))
        h = Counter(free)
        lines.append(f"| {rate // 1000} kbit/s | {lo}-{hi} | " + ", ".join(f"{t}: {h[t]}" for t in sorted(h))
                     + f" | {busy} | " + ", ".join(f"{o:+d}: {offs[o]}" for o in sorted(offs)) + " |")
    text = "\n".join(lines)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as f:
            f.write(text + "\n")
    assert n >= a.min_frames, (n, a.min_frames)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m pemu.can_bridge_judge")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--shard", type=int, default=0)
    r.add_argument("--shards", type=int, default=1)
    r.add_argument("--cases", type=int, default=1)
    r.add_argument("--frames", type=int, default=25)
    r.add_argument("--export-frames", type=int, default=6)
    r.add_argument("out")
    m = sub.add_parser("merge")
    m.add_argument("--min-frames", type=int, default=0)
    m.add_argument("out")
    a = p.parse_args(argv)
    {"run": cmd_run, "merge": cmd_merge}[a.cmd](a)


if __name__ == "__main__":
    main()
