#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Checks and table for the edge-time test (test/test_gl_claim.py).

    python3 test/gl_claim.py OUT [--md] [--json summary.json]

OUT holds <job>.rtl.json and <job>.<level>.json (level: a corner) from
test_gl_claim.py. For every job and gate-level level, over all patterns:

  C1    every gate-level pin change pairs one to one, in order, with an RTL
        change of the same pin and pattern (same new value) and lands in
        [RTL time, RTL time + one clock). A change with no partner fails.
  C1b   on the RTL, the write instants W (clock, pin) are the same for all
        patterns, and every RTL change lies on a write instant of its pin.
  off-grid  gate-level changes whose RTL partner's clock is not in the
        first pattern's W for that pin, plus unpaired changes.
  PASS  C1, C1b and off-grid = 0. The positive control (control: true) must
        instead show off-grid > 0: data moved its edges.
  C2    delay = gate-level time - RTL time (ps after the launching clock
        edge: rising for early writes, falling for late ones); min/max per
        pin, direction and kind, and the largest spread across patterns at
        the same instant, pin and direction (declared expectation <= 100 ps).
"""

import argparse
import collections
import glob
import json
import os
import sys

SPREAD_EXPECT_PS = 100


def pin_changes(run):
    """{pin: [(t, old, new), ...]} from the recorded bus values; pin keys
    ('out', p) for p in 0..14 and ('oe', p) for p in 0..7."""
    def bits(name, v):
        n = len(v)
        for i, ch in enumerate(v):
            b = n - 1 - i
            if name == "uo_out":
                yield ("out", 8 + b), ch
            elif name == "uio_out":
                yield ("out", b), ch
            else:
                yield ("oe", b), ch

    cur = {}
    for name, v in run["init"].items():
        for k, ch in bits(name, v):
            cur[k] = ch
    raw = collections.defaultdict(list)
    for t, name, v in run["edges"]:
        for k, ch in bits(name, v):
            raw[k].append((t, ch))
    out = {}
    for k, lst in raw.items():
        # the last value at each time step, then only real changes
        last = {}
        for t, ch in lst:
            last[t] = ch
        prev, ch_list = cur.get(k), []
        for t in sorted(last):
            if last[t] != prev:
                ch_list.append((t, prev, last[t]))
                prev = last[t]
        if ch_list:
            out[k] = ch_list
    return out


def write_set(run, clk, high):
    """{(clock, pin)}: the rising edges (index from reset release) at which
    pe_core writes each pin, from the RTL strobes (sampled 1 ps after the
    falling edge before that rising edge)."""
    low = clk - high
    w = set()
    for t, om, em in run["strobes"]:
        k = (t - 1 + low) // clk
        for p in range(16):
            if (om | em) >> p & 1:
                w.add((k, p))
    return w


def rtl_clock(t, clk, high):
    """(rising-edge index, 'early'|'late') of an RTL change at time t."""
    k, r = divmod(t, clk)
    if r == 0:
        return k, "early"
    if r == high:
        return k, "late"
    return k, f"odd+{r}"


def direction(old, new):
    if old == "0" and new == "1":
        return "rise"
    if old == "1" and new == "0":
        return "fall"
    return f"{old}->{new}"


def check_job(rtl, gl):
    clk, high = rtl["clk_ps"], rtl["high_ps"]
    # the gate-level run may hold a subset of the RTL's patterns: compare those
    by_pat = {r["pattern"]: r for r in rtl["runs"]}
    rtl = dict(rtl, runs=[by_pat[g["pattern"]] for g in gl["runs"]])
    assert gl["clk_ps"] == clk
    res = {"job": rtl["job"], "level": gl["level"], "control": rtl.get("control", False),
           "patterns": len(rtl["runs"]), "c1_fail": 0, "c1_examples": [], "c1b": True,
           "c1b_notes": [], "offgrid": [], "gl_changes": 0, "rtl_changes": 0,
           "w0_instants": 0, "union_change_ticks": 0}
    ws = [write_set(r, clk, high) for r in rtl["runs"]]
    # data reached the pins: how many different RTL waveforms the patterns gave
    res["distinct_waveforms"] = len({json.dumps(sorted((str(k), v) for k, v in pin_changes(r).items()))
                                     for r in rtl["runs"]})
    w0 = ws[0]
    res["w0_instants"] = len(w0)
    for i, w in enumerate(ws[1:], 1):
        if w != w0:
            res["c1b"] = False
            d = sorted(w ^ w0)
            res["c1b_notes"].append(f"{rtl['runs'][i]['pattern']}: W differs from {rtl['runs'][0]['pattern']} "
                                    f"at {len(d)} (clock, pin), first {d[:3]}")
    delays = collections.defaultdict(list)          # (pin, dir, kind) -> [delay]
    inst = collections.defaultdict(list)            # (pin, dir, kind, rtl t) -> [delay]
    ticks = set()
    for rr, gr, w in zip(rtl["runs"], gl["runs"], ws):
        assert rr["pattern"] == gr["pattern"], (rr["pattern"], gr["pattern"])
        rc, gc = pin_changes(rr), pin_changes(gr)
        off = 0
        for pin in sorted(set(rc) | set(gc)):
            R, G = rc.get(pin, []), gc.get(pin, [])
            res["rtl_changes"] += len(R)
            res["gl_changes"] += len(G)
            for (t, old, new) in R:
                k, kind = rtl_clock(t, clk, high)
                ticks.add((k, pin))
                if (k, pin[1]) not in w or not kind in ("early", "late"):
                    res["c1b"] = False
                    if len(res["c1b_notes"]) < 8:
                        res["c1b_notes"].append(f"{rr['pattern']}: RTL change of {pin} at {t} ps "
                                                f"(clock {k}, {kind}) is not on a write instant")
            n = min(len(R), len(G))
            bad = len(R) != len(G)
            for j in range(n):
                (rt, ro, rn), (gt, go, gn) = R[j], G[j]
                d = gt - rt
                k, kind = rtl_clock(rt, clk, high)
                if rn != gn or not 0 <= d < clk:
                    bad = True
                    if len(res["c1_examples"]) < 8:
                        res["c1_examples"].append(f"{gr['pattern']} {pin}: RTL {rt} ps {ro}->{rn}, "
                                                  f"GL {gt} ps {go}->{gn}")
                    off += 1
                    continue
                if (k, pin[1]) not in w0:
                    off += 1
                key = (pin, direction(ro, rn), kind)
                delays[key].append(d)
                inst[key + (rt,)].append(d)
            if len(R) != len(G):
                off += abs(len(R) - len(G))
                if len(res["c1_examples"]) < 8:
                    res["c1_examples"].append(f"{gr['pattern']} {pin}: {len(R)} RTL changes, {len(G)} GL changes")
            if bad:
                res["c1_fail"] += 1
        res["offgrid"].append(off)
    res["union_change_ticks"] = len(ticks)
    res["delays"] = {f"{p[0]}{p[1]} {dr} {kd}": [min(v), max(v), len(v)]
                     for (p, dr, kd), v in sorted(delays.items())}
    spreads = {}
    for (p, dr, kd, rt), v in inst.items():
        key = f"{p[0]}{p[1]} {dr} {kd}"
        spreads[key] = max(spreads.get(key, 0), max(v) - min(v))
    res["spread"] = spreads
    all_d = [x for v in delays.values() for x in v]
    res["delay_min"] = min(all_d) if all_d else None
    res["delay_max"] = max(all_d) if all_d else None
    res["spread_max"] = max(spreads.values()) if spreads else 0
    moved = sum(res["offgrid"])
    if res["control"]:
        res["verdict"] = "CONTROL OK (edges moved)" if moved > 0 else "CONTROL VOID (no edge moved)"
    else:
        res["verdict"] = "PASS" if res["c1_fail"] == 0 and res["c1b"] and moved == 0 else "FAIL"
    return res


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--md", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    results = []
    missing = []
    for f in sorted(glob.glob(os.path.join(a.out, "*.rtl.json"))):
        rtl = json.load(open(f))
        job = rtl["job"]
        levels = sorted(g for g in glob.glob(os.path.join(a.out, f"{job}.*.json")) if not g.endswith(".rtl.json"))
        if not levels:
            missing.append(job)
        for g in levels:
            results.append(check_job(rtl, json.load(open(g))))
    if a.json:
        json.dump(results, open(a.json, "w"), indent=1)
    print("| program | corner | verdict | patterns | GL edges | C1 pin fails | C1b | off-grid (per pattern) "
          "| distinct waveforms | delay min-max (ps) | max same-instant spread (ps) |")
    print("|---|---|---|---:|---:|---:|---|---|---:|---|---:|")
    for r in sorted(results, key=lambda r: (r["control"], r["job"], r["level"])):
        print(f"| {r['job']}{' (control)' if r['control'] else ''} | {r['level']} | {r['verdict']} | {r['patterns']} "
              f"| {r['gl_changes']} | {r['c1_fail']} | {'yes' if r['c1b'] else 'NO'} | {sum(r['offgrid'])} "
              f"({','.join(map(str, r['offgrid']))}) | {r['distinct_waveforms']} | {r['delay_min']}-{r['delay_max']} | {r['spread_max']} |")
    if missing:
        print(f"\nno gate-level result: {', '.join(missing)}")
    print()
    for r in results:
        notes = r["c1_examples"] + r["c1b_notes"]
        if notes and not r["control"]:
            print(f"- {r['job']} {r['level']}: " + "; ".join(notes[:6]))
        big = {k: v for k, v in r["spread"].items() if v > SPREAD_EXPECT_PS}
        if big:
            print(f"- {r['job']} {r['level']}: same-instant spread over {SPREAD_EXPECT_PS} ps: {big}")
    qual = [r for r in results if not r["control"]]
    ctrl = [r for r in results if r["control"]]
    ok = qual and all(r["verdict"] == "PASS" for r in qual) and ctrl and all(r["verdict"].startswith("CONTROL OK") for r in ctrl)
    print(f"\nOVERALL: {'PASS' if ok else 'FAIL or incomplete'} "
          f"({sum(r['verdict'] == 'PASS' for r in qual)}/{len(qual)} program-corners pass; "
          f"control {[r['verdict'] for r in ctrl]})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
