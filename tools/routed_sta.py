#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Routed timing summary of one LibreLane run directory (v5-speed, 6 Dec 2026).

Reads ONLY the post-route STA step (OpenROAD.STAPostPNR, after detailed routing and RCX), never
the pre-route estimates, and prints one row per corner: setup worst slack, TNS, failing
endpoints, hold worst slack and violations, max slew / max cap violations (all pins and the
SRAM macro pins only), plus utilisation and the worst setup path's start and end.

    python3 tools/routed_sta.py RUN_DIR [--label NAME] [--json OUT] [--paths N]

RUN_DIR is runs/wokwi (or any directory holding the NN-openroad-stapostpnr step).
"""
import argparse
import glob
import json
import math
import os
import re
import sys

CORNERS = ["nom_slow_1p08V_125C", "nom_typ_1p20V_25C", "nom_fast_1p32V_m40C"]


def find_step(run):
    steps = sorted(glob.glob(os.path.join(run, "*-openroad-stapostpnr")),
                   key=lambda p: int(os.path.basename(p).split("-")[0]))
    return steps[-1] if steps else None


def checks_violations(rpt):
    """(slew, cap, macro slew, macro cap) violator counts from checks.rpt."""
    out = {"slew": 0, "cap": 0, "macro_slew": 0, "macro_cap": 0, "macro_pins": []}
    if not os.path.exists(rpt):
        return {"slew": None, "cap": None, "macro_slew": "?", "macro_cap": "?", "macro_pins": []}
    section = None
    for line in open(rpt, errors="replace"):
        s = line.strip()
        if s == "max slew":
            section = "slew"
        elif s == "max capacitance":
            section = "cap"
        elif s.startswith("max fanout"):
            section = None
        elif section and s.endswith("(VIOLATED)"):
            out[section] += 1
            pin = s.split()[0]
            if ".sram/" in pin or "RM_IHPSG13" in pin:
                out["macro_" + section] += 1
                out["macro_pins"].append(f"{section}:{pin}:{s.split()[3]}")
    return out


PATH_LINE = re.compile(r"^\s*(?:\d+\s+)?(?:[\d.]+\s+)?[\d.]+\s+-?[\d.]+\s+-?[\d.]+\s+[\^v]\s+(\S+)\s+\((\S+)\)")


def worst_paths(rpt, n):
    """First n paths of max.rpt: start, end, slack, cell count, the first and last data nets."""
    if not os.path.exists(rpt):
        return []
    txt = open(rpt, errors="replace").read()
    rows = []
    for block in txt.split("Startpoint: ")[1:]:
        lines = block.split("\n")
        sp = lines[0].split()[0]
        ep = next((l.split()[1] for l in lines if l.startswith("Endpoint:")), "?")
        slack = None
        for l in lines:
            if l.strip().endswith("slack (VIOLATED)") or l.strip().endswith("slack (MET)"):
                slack = float(l.split()[0])
                break
        # data nets: "(net)" lines after the launching register's output
        nets, cells, started = [], 0, False
        for l in lines:
            if "data arrival time" in l:
                break
            m = PATH_LINE.match(l)
            if m:
                inst = m.group(1).rpartition("/")[0]
                if inst == sp:
                    started = True
                elif started and not m.group(1).startswith(("clkbuf", "clknet")):
                    cells += 1
            elif started and l.strip().endswith("(net)"):
                nets.append(l.split()[0])
        rows.append({"start": sp, "end": ep, "slack": slack, "cells": cells // 2,
                     "first_net": nets[0] if nets else "", "last_net": nets[-1] if nets else ""})
        if len(rows) >= n:
            break
    return rows


def q_net_names(run, insts):
    """Name of the net on each instance's Q output, from the final DEF (register names)."""
    defs = glob.glob(os.path.join(run, "final", "def", "*.def"))
    want = {i for i in insts if i.startswith("_")}
    names = {}
    if not defs or not want:
        return names
    net = None
    in_nets = False
    for line in open(defs[0], errors="replace"):
        if line.startswith("NETS"):
            in_nets = True
            continue
        if not in_nets:
            continue
        if line.startswith("END NETS"):
            break
        s = line.strip()
        if s.startswith("- "):
            net = s.split()[1]
        for inst, pin in re.findall(r"\(\s*(\S+)\s+(\S+)\s*\)", s):
            if inst in want and pin in ("Q", "Q_N"):
                names[inst] = net.replace("\\", "")
    return names


def summarise(run, npaths=1):
    step = find_step(run)
    if not step:
        return {"error": f"no *-openroad-stapostpnr step under {run} (not routed?)"}
    m = json.load(open(os.path.join(step, "state_out.json")))["metrics"]
    res = {"step": os.path.basename(step), "corners": {},
           "util": m.get("design__instance__utilization"),
           "util_stdcell": m.get("design__instance__utilization__stdcell"),
           "cells": m.get("design__instance__count")}
    for c in CORNERS:
        k = lambda name: m.get(f"{name}__corner:{c}")
        chk = checks_violations(os.path.join(step, c, "checks.rpt"))
        res["corners"][c] = {
            "setup_ws": k("timing__setup__ws"), "setup_tns": k("timing__setup__tns"),
            "setup_vio": k("timing__setup_vio__count"),
            "hold_ws": k("timing__hold__ws"), "hold_vio": k("timing__hold_vio__count"),
            "slew_vio": k("design__max_slew_violation__count"),
            "cap_vio": k("design__max_cap_violation__count"),
            "macro_slew_vio": chk["macro_slew"], "macro_cap_vio": chk["macro_cap"],
            "macro_pins": chk["macro_pins"][:12],
            "paths": worst_paths(os.path.join(step, c, "max.rpt"), npaths),
        }
    insts = [p[e] for d in res["corners"].values() for p in d["paths"] for e in ("start", "end")]
    names = q_net_names(run, insts)
    for d in res["corners"].values():
        for p in d["paths"]:
            p["start_reg"] = names.get(p["start"], p["first_net"])
            p["end_reg"] = names.get(p["end"], p["last_net"])
    return res


def fmt(v, p=2):
    return "?" if v is None else (f"{v:+.{p}f}" if isinstance(v, float) else str(v))


def table(label, r):
    if "error" in r:
        return f"{label}: {r['error']}"
    out = [f"### {label} (routed, {r['step']}; util {r['util']}, stdcell {r['util_stdcell']}, "
           f"cells {r['cells']})", "",
           "| corner | setup WS | TNS | failing | hold WS | hold vio | slew vio | cap vio | macro slew | macro cap |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for c, d in r["corners"].items():
        out.append(f"| {c} | {fmt(d['setup_ws'])} | {fmt(d['setup_tns'], 1)} | {d['setup_vio']} | "
                   f"{fmt(d['hold_ws'])} | {d['hold_vio']} | {d['slew_vio']} | {d['cap_vio']} | "
                   f"{d['macro_slew_vio']} | {d['macro_cap_vio']} |")
    for c in ("nom_slow_1p08V_125C", "nom_typ_1p20V_25C"):
        for p in r["corners"][c]["paths"]:
            out.append(f"- worst {c.split('_')[1]}: {p['start']} ({p['start_reg']}) -> {p['end']} "
                       f"({p['end_reg']}), slack {fmt(p['slack'])}, ~{p['cells']} cells")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--label", default="")
    ap.add_argument("--json")
    ap.add_argument("--paths", type=int, default=1)
    ap.add_argument("--check-slack", action="store_true",
                    help="require nonnegative post-route setup and hold slack at every corner")
    a = ap.parse_args()
    r = summarise(a.run, a.paths)
    print(table(a.label or a.run, r))
    if a.json:
        json.dump(r, open(a.json, "w"), indent=1)
    if a.check_slack:
        for corner in CORNERS:
            for metric in ("setup_ws", "hold_ws"):
                slack = r.get("corners", {}).get(corner, {}).get(metric)
                if not isinstance(slack, (int, float)) or not math.isfinite(slack) or slack < 0:
                    print(f"{corner} {metric}: {slack}", file=sys.stderr)
                    return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
