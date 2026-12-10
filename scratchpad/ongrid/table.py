"""Summarise engine.json and chip.json into the RESULTS.md table rows.

Usage (repo root): python3 scratchpad/ongrid/table.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from grids import GRID  # noqa: E402


def limit(B):
    return min(3, B // 2)


def worst(groups, key):
    """Max over host-choice groups of a field of the env/frame summary."""
    return max(g[key]["max_phases"] for g in groups)


def const_worst(groups, key):
    return {p: max(g[key]["const_phases"][p] for g in groups) for p in ("const0", "constF")}


def cex(groups, key):
    """The counterexample from the group with the most phases."""
    g = max(groups, key=lambda g: g[key]["max_phases"])
    return g[key]["worst_site"], g["host"]


def verdict(B, ph, const):
    if B <= 3:
        return "fine"
    lim = limit(B)
    if ph <= lim:
        return "yes"
    c0, cF = const["const0"] <= lim, const["constF"] <= lim
    if c0 and cF:
        return "no: data"
    if c0 or cF:
        return "no: bit length depends on the data"
    return "no: cadence (fails with constant data too)"


def main():
    eng = json.load(open(os.path.join(HERE, "engine.json")))
    chip = json.load(open(os.path.join(HERE, "chip.json"))) if os.path.exists(os.path.join(HERE, "chip.json")) else []
    chipres = {}
    for j in chip:
        for r in j["results"]:
            chipres.setdefault(r["name"], []).append(r)
    rows = []
    for r in eng:
        B = r["B"]
        name = r["name"]
        groups = r["groups"]
        row = dict(name=name, cfg=r["cfg"], flagged=r["flagged"], B=B, cls=GRID[name][2],
                   edges=r["edges"])
        if r["edges"]:
            row.update(env=worst(groups, "env"), frame=worst(groups, "frame"),
                       const_env=const_worst(groups, "env"), const_frame=const_worst(groups, "frame"))
            row["v_env"] = verdict(B, row["env"], row["const_env"])
            row["v_frame"] = verdict(B, row["frame"], row["const_frame"])
            row["cex_env"], row["host"] = cex(groups, "env")
            row["cex_frame"], _ = cex(groups, "frame")
        for c in chipres.get(name, []):
            row.setdefault("chip", []).append(dict(job=c["job"], edges=c["edges"], env=c["env"]["max_phases"],
                                                   frame=c["frame"]["max_phases"],
                                                   cex_env=c["env"]["worst_site"], cex_frame=c["frame"]["worst_site"]))
        rows.append(row)
    json.dump(rows, open(os.path.join(HERE, "table.json"), "w"), indent=1, default=str)
    for x in rows:
        ch = "; ".join(f'{c["job"]}: {c["edges"]} e, env {c["env"]}, frame {c["frame"]}' for c in x.get("chip", []))
        print(f'{x["name"]:14s} {"F" if x["flagged"] else "-"} {x["cls"]:8s} B={x["B"]:4d} edges={x["edges"]:7d} '
              f'env={x.get("env")} [{x.get("v_env")}] frame={x.get("frame")} [{x.get("v_frame")}] '
              f'const={x.get("const_env")} | {ch}')


if __name__ == "__main__":
    main()
