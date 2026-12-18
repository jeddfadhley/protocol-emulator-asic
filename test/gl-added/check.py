#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Verdict for test/gl-added/PREREG.md: the five added programs on the
signed-off gate-level netlist (gl-programs.yaml shard artifacts).

    gh run download <run> -R jeddfadhley/protocol-emulator-asic -p 'glp-shard-*' -D DIR
    python3 test/gl-added/check.py DIR [--md]

DIR holds each shard's artifact, one folder each or merged. Exit 0 only if
every criterion C1-C6 of the pre-registration holds.
"""

import glob
import json
import os
import sys

FIVE = ["spi_master_mode1", "spi_master_mode2", "spi_master_mode3",
        "spi_device_modes", "i2c_target"]
JOBS = ["spi_master_mode1", "spi_master_mode2", "spi_master_mode3", "spi_master_mode_limit",
        "spi_device_modes", "i2c_target_100k", "i2c_target_400k", "i2c_target_host"]


def find(d, name):
    hits = glob.glob(os.path.join(d, name)) + glob.glob(os.path.join(d, "*", name))
    return hits[0] if hits else None


def load(d, job, level):
    p = find(d, f"{job}.{level}.json")
    return json.load(open(p)) if p else None


def main(argv):
    d, md = argv[0], "--md" in argv
    bad = []
    res = {}
    for j in JOBS:
        r, g = load(d, j, "rtl"), load(d, j, "gl")
        why = []
        if not r:
            why.append("no RTL result")
        elif not r["match"] or r["crashed"]:
            why.append(f"C1 RTL: {r['first_mismatch'] or r['crashed']}")
        if not g:
            why.append("no gate-level result")
        else:
            if not g["match"] or g["crashed"]:
                why.append(f"C2 gates: {g['first_mismatch'] or g['crashed']}")
            if not (g["vs_rtl"] or {}).get("match"):
                why.append(f"C3 vs RTL: {g['vs_rtl']}")
            if r and g["clocks_compared"] != r["clocks_compared"]:
                why.append(f"C4 clocks: gates {g['clocks_compared']}, RTL {r['clocks_compared']}")
        res[j] = (r, g, why)
        if why:
            bad.append(f"{j}: " + "; ".join(why))
    # C5: the SDF check and both cocotb result files of every shard
    for log in glob.glob(os.path.join(d, "**", "gl_log_*.txt"), recursive=True):
        if "SDF ERROR" in open(log, errors="replace").read():
            bad.append(f"C5 SDF not fully read: {log}")
    for x in glob.glob(os.path.join(d, "**", "*_results_*.xml"), recursive=True):
        t = open(x).read()
        if "<failure" in t or "<error" in t:
            bad.append(f"C5 cocotb failure in {x}")
    # C6: the self-test
    st = find(d, "selftest.txt")
    if not st or "caught at clock 3000" not in open(st).read():
        bad.append("C6 self-test missing or not caught at clock 3000")

    sdf = next((g["sdf"] for _, g, _ in res.values() if g), None)
    rows = []
    for p in FIVE:
        js = [j for j, (r, g, _) in res.items() if p in ((g or r or {}).get("programs") or [])]
        gl = [res[j][1] for j in js if res[j][1]]
        rows.append((p, js, sum(g["clocks_compared"] for g in gl),
                     sum(g["edges_compared"] for g in gl),
                     sum(res[j][0]["reads_compared"] or 0 for j in js if res[j][0]),
                     "PASS" if js and not any(res[j][2] for j in js) else "FAIL"))
        if not js:
            bad.append(f"{p}: no job loaded it")
    if md:
        print(f"SDF: `{sdf}`\n")
        print("| program | jobs | clocks compared (gates) | pin edges compared | host reads compared (RTL) | verdict |")
        print("|---|---|---:|---:|---:|---|")
        for p, js, c, e, n, v in rows:
            print(f"| `{p}` | {', '.join(js)} | {c:,} | {e:,} | {n:,} | {v} |")
        print("\n| job | RTL clocks | gate clocks | gates = RTL trace |")
        print("|---|---:|---:|---|")
        for j, (r, g, why) in res.items():
            print(f"| {j} | {r and r['clocks_compared']:,} | {g and g['clocks_compared']:,} | "
                  f"{bool(g and (g['vs_rtl'] or {}).get('match'))} |")
    else:
        print(f"SDF {sdf}")
        for p, js, c, e, n, v in rows:
            print(f"{v}  {p:18} {len(js)} jobs {c:>9,} clocks {e:>7,} edges {n:>5,} reads  ({' '.join(js)})")
    print(("\nself-test: " + open(st).read().strip()) if st else "\nself-test: none")
    for b in bad:
        print("BAD", b)
    print("ALL PASS" if not bad else f"{len(bad)} problem(s)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
