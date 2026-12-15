#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""All 68 blind attempts on the lock RTL through the real SPI port: the
results table (stranger/RTL-SPI-ALL.md, .github/workflows/rtl-spi-all.yaml).

    python3 test/rtl_spi_all.py UP CLI [--run RUN_ID] > table.md

UP holds each attempt's RTL result (<attempt>.rtl.json, from
test_stranger_rtl.py); CLI holds each attempt's sigrok-cli 0.7.2 comparison
(<attempt>.txt, the output of `python -m pemu.sigrok_cli compare --no-fail`).
The list and order are stranger/rtl-spi-all.txt. An attempt passes only if
the scenario ran to the end on the RTL, the stand-in decoder says PASS on the
RTL trace and sigrok-cli 0.7.2 says PASS on the same trace (judge.py's rule
for both). Exit status 1 if any RTL clock differed from the reference model,
if any attempt has no RTL result, or if fewer than --expect attempts pass
(default 65, the published result of run 48439202059 in
stranger/RTL-SPI-ALL-RESULTS.md).
"""
import argparse
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXPECT_PASS = 65        # stranger/RTL-SPI-ALL-RESULTS.md: 65 of 68
CLK_HZ = {"dcf77": 10_000, "ir_nec": 1_000_000, "ir_irmp-r4": 2_000_000}  # declared in attempt.py


def attempts():
    out = []
    for ln in open(os.path.join(ROOT, "stranger", "rtl-spi-all.txt")):
        if ln.strip() and not ln.startswith("#"):
            rnd, p = ln.split()[:2]
            out.append((rnd, p))
    return out


def cli_verdict(path, proto):
    """(stand-in, sigrok-cli, all annotations identical) from a compare log."""
    if not os.path.exists(path):
        return None, None, None
    text = open(path, errors="replace").read()
    m = re.search(r"\*\*" + re.escape(proto) + r"\*\* \(stranger verdict\): stand-in (PASS|FAIL), "
                  r"sigrok-cli (PASS|FAIL)", text)
    same = re.search(r"(\d+)/(\d+) decoder runs identical", text)
    return (m.group(1) if m else None, m.group(2) if m else None,
            (same.group(1) == same.group(2)) if same else None)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("up")
    ap.add_argument("cli")
    ap.add_argument("--run", default="")
    ap.add_argument("--expect", type=int, default=EXPECT_PASS,
                    help="fewest passes that count as a good run (default %(default)s)")
    a = ap.parse_args()
    rows, npass, mismatch, missing = [], 0, [], []
    for rnd, p in attempts():
        f = os.path.join(a.up, f"{p}.rtl.json")
        r = json.load(open(f)) if os.path.exists(f) else None
        std, cli, same = cli_verdict(os.path.join(a.cli, f"{p}.txt"), p)
        if r is None:
            missing.append(p)
            rows.append(f"| {rnd} | `{p}` | - | no RTL result | - | - | - | **FAIL** (no result) |")
            continue
        ls = r["lockstep"] or {}
        if not ls.get("match"):
            mismatch.append(p)
        ok = (r["crashed"] is None and not r["capped"] and r["verdict"] == "PASS"
              and std == "PASS" and cli == "PASS")
        npass += ok
        clk = CLK_HZ.get(p, 50_000_000)
        sck = clk / 8
        lock = (f"yes ({ls['clocks_compared']:,} clocks)" if ls.get("match") else
                f"**NO** at clock {ls['first_mismatch']['clock']}: {ls['first_mismatch']['what']}")
        standin = f"{r['verdict']} ({r['decoded']}/{r['expected']}, {r['warnings']} warn)"
        if r["crashed"]:
            standin += f", raised {r['crashed'][:60]}"
        rows.append(f"| {rnd} | `{p}` | {clk / 1e6:g} MHz / {sck / 1e6:g} MHz | {r['clocks']:,} | {lock} | "
                    f"{standin} | {cli or 'not judged'}"
                    f"{'' if same in (None, True) else ' (anns differ)'} | "
                    f"{'**PASS**' if ok else '**FAIL**'} |")
    n = len(rows)
    print(f"**{npass} of {n} pass through real SPI on the lock RTL**"
          + (f" (run [{a.run}](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/{a.run}))"
             if a.run else "") + ".\n")
    print("| round | attempt | chip clock / SCK | RTL clocks | RTL pins = model every clock | "
          "stand-in on RTL trace | sigrok-cli 0.7.2 on RTL trace | verdict |")
    print("|---|---|---|---|---|---|---|---|")
    print("\n".join(rows))
    if missing:
        print(f"\nNo RTL result: {', '.join(missing)}")
    print(f"\nRTL differs from the reference model: {', '.join(mismatch) if mismatch else 'none'}.")
    if npass < a.expect:
        print(f"\nFewer passes than expected: {npass} < {a.expect}.")
    sys.exit(1 if (mismatch or missing or npass < a.expect or n == 0) else 0)


if __name__ == "__main__":
    main()
