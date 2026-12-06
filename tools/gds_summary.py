#!/usr/bin/env python3
"""LibreLane run summary for the gds-quick / gds-sweep workflows.

  gds_summary.py apply   src/config.json --mode quick|nosignoff|full --overrides '{"K": v}'
      Merge overrides into the config (in the CI runner only). nosignoff also turns
      Magic and KLayout DRC off.
  gds_summary.py report  runs/wokwi --label L --mode M --overrides J --rc N --runtime S
                         [--to-step STEP] [--json out.json] [--md out.md]
      Read metrics (final/metrics.json, or the last step's state_out.json when the flow
      stopped or failed) and logs; write a Markdown summary and a JSON record.
  gds_summary.py combine DIR [--mode M]
      Comparison table of every *.json record in DIR (for the sweep).

Standard library only, so it runs on a bare runner.
"""

import argparse
import glob
import json
import os
import re
import sys

NOSIGNOFF = {"RUN_MAGIC_DRC": False, "RUN_KLAYOUT_DRC": False, "RUN_KLAYOUT_XOR": 0}


# ---------------------------------------------------------------- apply

def cmd_apply(a):
    with open(a.config) as f:
        cfg = json.load(f)  # duplicate "//" comment keys collapse; fine in the runner
    over = json.loads(a.overrides or "{}")
    if not isinstance(over, dict):
        sys.exit("overrides must be a JSON object")
    merged = {}
    if a.mode == "nosignoff":
        merged.update(NOSIGNOFF)
    merged.update(over)
    for k, v in merged.items():
        print(f"config override: {k} = {json.dumps(v)} (was {json.dumps(cfg.get(k))})")
        cfg[k] = v
    with open(a.config, "w") as f:
        json.dump(cfg, f, indent=2)
        f.write("\n")


# ---------------------------------------------------------------- report

def step_dirs(run):
    out = []
    for d in glob.glob(os.path.join(run, "[0-9]*-*")):
        m = re.match(r"(\d+)-(.*)", os.path.basename(d))
        if m and os.path.isdir(d):
            out.append((int(m.group(1)), m.group(2), d))
    return sorted(out)


def load_metrics(run):
    p = os.path.join(run, "final", "metrics.json")
    if os.path.exists(p):
        with open(p) as f:
            return json.load(f), "final/metrics.json"
    for _, _, d in reversed(step_dirs(run)):
        s = os.path.join(d, "state_out.json")
        if os.path.exists(s):
            with open(s) as f:
                return json.load(f).get("metrics", {}), os.path.relpath(s, run)
    return {}, None


def find_log(run, name):
    hits = sorted(glob.glob(os.path.join(run, f"*-{name}", "*.log")))
    return hits[-1] if hits else None


def read(path):
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def corners(metrics, prefix):
    """{corner: value} for keys prefix + '__corner:<corner>'."""
    out = {}
    for k, v in metrics.items():
        if k.startswith(prefix + "__corner:"):
            out[k.split("__corner:", 1)[1]] = v
    return out


def fmt(v, nd=3):
    if v is None:
        return "–"
    if isinstance(v, float):
        if v != v or abs(v) > 1e29:  # nan / OpenROAD's 'inf'
            return "∞"
        return f"{v:.{nd}f}"
    return str(v)


def congestion(run):
    """Overflow from the last global-routing congestion report (GRT 'Total' row)."""
    log = None
    for _, name, d in reversed(step_dirs(run)):
        if name == "openroad-globalrouting":
            log = find_log(run, "openroad-globalrouting")
            break
    if not log:
        return None
    text = read(log)
    # "Total   <resource> <demand> <usage%> <h overflow> / <v overflow> / <total overflow>"
    rows = re.findall(r"^Total\s+(\d+)\s+(\d+)\s+([\d.]+)%\s+(\d+)\s*/\s*(\d+)\s*/\s*(\d+)", text, re.M)
    if not rows:
        return None
    res, dem, usage, h, v, tot = rows[-1]
    return {"usage_pct": float(usage), "overflow_h": int(h), "overflow_v": int(v), "overflow": int(tot)}


def gpl_util(run):
    log = find_log(run, "openroad-globalplacement")
    m = re.search(r"GPL-0019\]\s*(?:Util|Utilization):\s*([\d.]+)", read(log)) if log else None
    return float(m.group(1)) if m else None


def macro_status(run, resolved):
    macros = (resolved or {}).get("MACROS") or {}
    want = sum(len(m.get("instances", {})) for m in macros.values())
    if not want:
        return "no macros", None
    done = {name: os.path.exists(os.path.join(d, "state_out.json")) for _, name, d in step_dirs(run)}
    if "odb-manualmacroplacement" not in done:
        return f"{want} macros: not reached", False
    if not done["odb-manualmacroplacement"]:
        return f"{want} macros: placement FAILED", False
    pdn = done.get("openroad-generatepdn")
    if pdn is None:
        return f"{want} macros placed (PDN not reached)", True
    if not pdn:
        return f"{want} macros placed, PDN FAILED", False
    return f"{want} macros placed, PDN connected", True


def failure(run):
    """(step, first error lines) for the step that started but did not finish."""
    steps = step_dirs(run)
    if not steps:
        return None, []
    n, name, d = steps[-1]
    if os.path.exists(os.path.join(d, "state_out.json")):
        return None, []
    errs = []
    for log in sorted(glob.glob(os.path.join(d, "*.log"))):
        for line in read(log).splitlines():
            if re.search(r"\[ERROR|^Error|ERROR:|Traceback", line):
                errs.append(line.strip())
    return f"{n}-{name}", errs[:8]


def cmd_report(a):
    run = a.run
    metrics, source = load_metrics(run)
    resolved = None
    if os.path.exists(os.path.join(run, "resolved.json")):
        resolved = json.loads(read(os.path.join(run, "resolved.json")) or "null")
    steps = step_dirs(run)
    last_step = f"{steps[-1][0]}-{steps[-1][1]}" if steps else None
    fail_step, fail_errs = failure(run)
    macro_txt, macro_ok = macro_status(run, resolved)
    cong = congestion(run)

    setup = corners(metrics, "timing__setup__ws")
    hold = corners(metrics, "timing__hold__ws")
    setup_tns = corners(metrics, "timing__setup__tns")
    hold_tns = corners(metrics, "timing__hold__tns")
    slew = corners(metrics, "design__max_slew_violation__count")
    cap = corners(metrics, "design__max_cap_violation__count")
    fanout = corners(metrics, "design__max_fanout_violation__count")
    all_corners = sorted(set(setup) | set(hold) | set(slew) | set(cap))

    def m(k):
        return metrics.get(k)

    rec = {
        "label": a.label,
        "mode": a.mode,
        "overrides": json.loads(a.overrides or "{}"),
        "to_step": a.to_step or None,
        "rc": int(a.rc) if str(a.rc).lstrip("-").isdigit() else None,
        "runtime_s": int(a.runtime) if str(a.runtime).isdigit() else None,
        "last_step": last_step,
        "failed_step": fail_step,
        "errors": fail_errs,
        "metrics_source": source,
        "clock_period": (resolved or {}).get("CLOCK_PERIOD"),
        "density_pct": (resolved or {}).get("PL_TARGET_DENSITY_PCT"),
        "cells": m("design__instance__count__stdcell") or m("design__instance__count"),
        "instances": m("design__instance__count"),
        "macros": m("design__instance__count__macros"),
        "utilization": m("design__instance__utilization"),
        "utilization_stdcell": m("design__instance__utilization__stdcell"),
        "setup_vio": m("timing__setup_vio__count"),
        "hold_vio": m("timing__hold_vio__count"),
        "hold_buffers": m("design__instance__count__hold_buffer"),
        "grt_wirelength_um": m("global_route__wirelength"),
        "gpl_util": gpl_util(run),
        "area_um2": m("design__instance__area"),
        "macro_status": macro_txt,
        "macro_ok": macro_ok,
        "setup_ws": m("timing__setup__ws"),
        "hold_ws": m("timing__hold__ws"),
        "setup_tns": m("timing__setup__tns"),
        "hold_tns": m("timing__hold__tns"),
        "setup_ws_corner": setup,
        "hold_ws_corner": hold,
        "setup_tns_corner": setup_tns,
        "hold_tns_corner": hold_tns,
        "max_slew_corner": slew,
        "max_cap_corner": cap,
        "max_fanout_corner": fanout,
        "max_slew": m("design__max_slew_violation__count"),
        "max_cap": m("design__max_cap_violation__count"),
        "congestion": cong,
        "wirelength_um": m("route__wirelength"),
        "est_wirelength_um": m("route__wirelength__estimated"),
        "route_drc": m("route__drc_errors"),
        "antenna": m("route__antenna_violation__count"),
        "magic_drc": m("magic__drc_error__count"),
        "klayout_drc": m("klayout__drc_error__count"),
        "lvs": m("design__lvs_error__count"),
        "power_w": m("power__total"),
    }

    md = []
    ok = rec["rc"] == 0
    rt = rec["runtime_s"]
    rt_txt = f"{rt // 60} min {rt % 60} s" if rt is not None else "?"
    md.append(f"## Layout summary: {a.label} ({a.mode}) {'✅' if ok else '❌'}\n")
    md.append(f"- Overrides: `{json.dumps(rec['overrides'])}`  ")
    md.append(f"- Stop step: `{rec['to_step'] or 'end of flow'}`; last step run: `{last_step}`; "
              f"LibreLane exit {rec['rc']}; flow runtime {rt_txt}  ")
    md.append(f"- CLOCK_PERIOD {rec['clock_period']} ns, PL_TARGET_DENSITY_PCT {rec['density_pct']}  ")
    md.append(f"- Metrics from `{source}`\n")
    if fail_step:
        md.append(f"**Failed in `{fail_step}`**\n")
        if fail_errs:
            md.append("```\n" + "\n".join(fail_errs) + "\n```\n")

    md.append("| Metric | Value |\n|---|---|")
    rows = [
        ("Std cells (instances)", f"{fmt(rec['cells'])} ({fmt(rec['instances'])})"),
        ("Utilization (all / std cells)",
         f"{fmt(rec['utilization'], 3)} / {fmt(rec['utilization_stdcell'], 3)} (GPL log: {fmt(rec['gpl_util'])})"),
        ("Instance area (µm²)", fmt(rec["area_um2"], 0)),
        ("Macros", rec["macro_status"]),
        ("Worst setup slack, all corners (ns)", f"{fmt(rec['setup_ws'])} ({fmt(rec['setup_vio'])} violating paths)"),
        ("Worst hold slack, all corners (ns)", f"{fmt(rec['hold_ws'])} ({fmt(rec['hold_vio'])} violating paths)"),
        ("Hold buffers", fmt(rec["hold_buffers"])),
        ("Max slew / cap violations", f"{fmt(rec['max_slew'])} / {fmt(rec['max_cap'])}"),
    ]
    if cong:
        rows.append(("Global-route congestion: usage / overflow (max H / max V / total)",
                     f"{cong['usage_pct']}% / {cong['overflow_h']} / {cong['overflow_v']} / {cong['overflow']}"))
    for label, key in [("Wire length, estimated / global route / detailed (µm)", None),
                       ("Route DRC errors", "route_drc"),
                       ("Antenna violations", "antenna"), ("Magic DRC", "magic_drc"),
                       ("KLayout DRC", "klayout_drc"), ("LVS errors", "lvs"), ("Power (W)", "power_w")]:
        if key is None:
            wl = [rec["est_wirelength_um"], rec["grt_wirelength_um"], rec["wirelength_um"]]
            if any(v is not None for v in wl):
                rows.append((label, " / ".join(fmt(v, 0) for v in wl)))
        elif rec[key] is not None:
            rows.append((label, fmt(rec[key], 6 if key == "power_w" else 0)))
    md += [f"| {k} | {v} |" for k, v in rows]
    md.append("")

    if all_corners:
        md.append("| Corner | Setup WS (ns) | Setup TNS | Hold WS (ns) | Hold TNS | Max slew | Max cap | Max fanout |")
        md.append("|---|---|---|---|---|---|---|---|")
        for c in all_corners:
            md.append(f"| {c} | {fmt(setup.get(c))} | {fmt(setup_tns.get(c))} | {fmt(hold.get(c))} | "
                      f"{fmt(hold_tns.get(c))} | {fmt(slew.get(c))} | {fmt(cap.get(c))} | {fmt(fanout.get(c))} |")
        md.append("")
    if rec["metrics_source"] and "final" not in rec["metrics_source"]:
        md.append("_Timing is from the last finished step; before RCX it uses estimated parasitics._\n")

    # v5-speed: the ROUTED timing only (STAPostPNR), per corner, with macro-pin slew/cap counts and
    # the worst paths (tools/routed_sta.py); the per-corner reports go next to the summary, since
    # the logs artifact does not keep them
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import routed_sta
        rs = routed_sta.summarise(run, 3)
        md.append(routed_sta.table("Routed (STAPostPNR only)", rs))
        md.append("")
        out_dir = os.path.dirname(a.md or a.json or "") or "."
        step = routed_sta.find_step(run)
        if step:
            import shutil
            for c in routed_sta.CORNERS:
                for r in ("max.rpt", "checks.rpt", "min.rpt"):
                    src = os.path.join(step, c, r)
                    if os.path.exists(src):
                        shutil.copy(src, os.path.join(out_dir, f"{c}.{r}"))
            json.dump(rs, open(os.path.join(out_dir, "routed_sta.json"), "w"), indent=1)
    except Exception as e:  # never fail the summary on this
        md.append(f"_routed_sta: {e}_\n")

    text = "\n".join(md) + "\n"
    if a.md:
        with open(a.md, "w") as f:
            f.write(text)
    else:
        sys.stdout.write(text)
    if a.json:
        with open(a.json, "w") as f:
            json.dump(rec, f, indent=2, default=str)


# ---------------------------------------------------------------- combine

def worst(d, fn=min):
    vals = [v for v in (d or {}).values() if isinstance(v, (int, float))]
    return fn(vals) if vals else None


def cmd_combine(a):
    recs = []
    for p in sorted(glob.glob(os.path.join(a.dir, "**", "*.json"), recursive=True)):
        try:
            with open(p) as f:
                r = json.load(f)
            if isinstance(r, dict) and "label" in r:
                recs.append(r)
        except (OSError, ValueError):
            pass
    recs.sort(key=lambda r: (len(r["label"]), r["label"]))
    print(f"## Sweep comparison ({a.mode or 'mixed'}, {len(recs)} runs)\n")
    if not recs:
        print("No run summaries were found (all variants failed before the summary step?).")
        return
    corners_all = sorted({c for r in recs for c in (r.get("setup_ws_corner") or {})})
    head = ["Variant", "Overrides", "Result", "Runtime", "Cells", "Util", "Macros"]
    head += [f"Setup WS {c}" for c in corners_all] + ["Hold WS (worst)", "Slew/Cap viol",
                                                       "GRT overflow", "Route DRC", "KLayout DRC", "LVS"]
    print("| " + " | ".join(head) + " |")
    print("|" + "---|" * len(head))
    for r in recs:
        rt = r.get("runtime_s")
        res = "✅" if r.get("rc") == 0 else f"❌ {r.get('failed_step') or ''}"
        cong = r.get("congestion") or {}
        row = [r["label"], f"`{json.dumps(r.get('overrides'))}`", res,
               f"{rt // 60} min" if rt is not None else "–", fmt(r.get("cells")),
               fmt(r.get("utilization"), 3), "OK" if r.get("macro_ok") else (r.get("macro_status") or "–")]
        row += [fmt((r.get("setup_ws_corner") or {}).get(c)) for c in corners_all]
        row += [fmt(worst(r.get("hold_ws_corner")) if r.get("hold_ws_corner") else r.get("hold_ws")),
                f"{fmt(r.get('max_slew'))}/{fmt(r.get('max_cap'))}",
                fmt(cong.get("overflow")), fmt(r.get("route_drc")), fmt(r.get("klayout_drc")), fmt(r.get("lvs"))]
        print("| " + " | ".join(row) + " |")
    print()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("apply")
    s.add_argument("config")
    s.add_argument("--mode", default="quick")
    s.add_argument("--overrides", default="{}")
    s.set_defaults(fn=cmd_apply)
    s = sub.add_parser("report")
    s.add_argument("run")
    s.add_argument("--label", default="run")
    s.add_argument("--mode", default="")
    s.add_argument("--overrides", default="{}")
    s.add_argument("--to-step", default="")
    s.add_argument("--rc", default="")
    s.add_argument("--runtime", default="")
    s.add_argument("--json")
    s.add_argument("--md")
    s.set_defaults(fn=cmd_report)
    s = sub.add_parser("combine")
    s.add_argument("dir")
    s.add_argument("--mode", default="")
    s.set_defaults(fn=cmd_combine)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
