#!/usr/bin/env python3
"""Helper for .github/workflows/gds-split.yaml (the official LibreLane flow split into parallel jobs).

Subcommands
  mirror               read tt-gds-action@<tag>: LibreLane version and the precheck PDK commit
  args GROUP           LibreLane --from/--to/--skip arguments for a sign-off group (GITHUB_OUTPUT)
  plan RUN             matrix of the sign-off jobs that have work to do (after the route job)
  state RUN            state_out.json of the last step that ran in RUN (resume point)
  magic-shard IN OUT K N   copy LibreLane's magic/drc.tcl with a region box for shard K of N
  report GROUP RUN     JSON summary of one job (metrics of the steps it ran, rc, times)
  precheck ...         TT precheck.py with the SG13CMOS5L KLayout DRC limited to one rule group
  precheck-report DIR  JSON summary of one precheck job (results.xml + the DRC report)
  gl-plan N            split the cocotb chip tests (test/test.py) into N shards (GITHUB_OUTPUT)
  gl-report XML        JSON summary of one gate-level test shard
  verdict DIR          merge the job summaries into one table; exit 1 if any check failed
  compare A B          compare two report JSONs (validation against an official run)

The step lists come from LibreLane itself (librelane.flows.classic.Classic), so a LibreLane
upgrade that renames or reorders steps fails loudly here instead of silently skipping a check.
Only the standard library is imported at module level: `precheck` runs in TT's nix-shell.
"""
import argparse
import glob
import json
import os
import re
import sys
import time

# ---------------------------------------------------------------------------------------------
# Sign-off groups. "keep" = steps this job runs between --from and --to; every other step in the
# range is passed to --skip. Gated steps (RUN_* = false in the design's config) are skipped by
# LibreLane itself, exactly as in the official run; "gate" names the variable that decides
# whether the group has anything to do at all.
GROUPS = {
    # job 1: everything up to the stream-outs; post-route STA and IR drop move to the sta job
    "route": dict(frm=None, to="Odb.CheckDesignAntennaProperties",
                  drop=["OpenROAD.STAPostPNR", "OpenROAD.IRDropReport"]),
    "magic_drc": dict(frm="Magic.DRC", to="Checker.MagicDRC",
                      keep=["Magic.DRC", "Checker.MagicDRC"], gate="RUN_MAGIC_DRC"),
    "klayout_drc": dict(frm="KLayout.DRC", to="Checker.KLayoutDRC",
                        keep=["KLayout.DRC", "Checker.KLayoutDRC"], gate="RUN_KLAYOUT_DRC"),
    "lvs": dict(frm="KLayout.XOR", to="Checker.LVS",
                keep=["KLayout.XOR", "Checker.XOR", "Magic.SpiceExtraction",
                      "Checker.IllegalOverlap", "Netgen.LVS", "Checker.LVS"], gate="RUN_LVS"),
    "sta": dict(frm="OpenROAD.STAPostPNR", to="Checker.MaxCapViolations",
                keep=["OpenROAD.STAPostPNR", "OpenROAD.IRDropReport", "Checker.SetupViolations",
                      "Checker.HoldViolations", "Checker.MaxSlewViolations",
                      "Checker.MaxCapViolations"], gate="RUN_MCSTA"),
}


def gh_out(**kv):
    path = os.environ.get("GITHUB_OUTPUT")
    lines = "".join(f"{k}={v}\n" for k, v in kv.items())
    if path:
        with open(path, "a") as f:
            f.write(lines)
    sys.stdout.write(lines)


def classic_ids():
    from librelane.flows.classic import Classic  # host pip install of the pinned version
    return [s.id for s in Classic.Steps]


def resolved_config(run):
    p = os.path.join(run, "resolved.json")
    return json.load(open(p)) if os.path.exists(p) else {}


# ---------------------------------------------------------------------------------------------
def cmd_mirror(a):
    """Parse the TT action files (downloaded by the workflow) so the versions never drift."""
    gds = open(a.gds_action).read()
    pre = open(a.precheck_action).read()
    m = re.search(r'"\$PDK" == "%s" \]; then\s*(?:#.*\n\s*)*LIBRELANE_VERSION="([^"]+)"'
                  % re.escape(a.pdk), gds)
    m2 = re.search(r'"\$PDK" == "%s" \]; then\s*PDK_VERSION="([0-9a-f]+)"' % re.escape(a.pdk), pre)
    tools = re.search(r"tools-ref:.*?default: '([^']+)'", gds, re.S)
    if not (m and m2 and tools):
        sys.exit(f"::error::could not read versions from tt-gds-action "
                 f"(librelane={bool(m)}, precheck pdk={bool(m2)}, tools-ref={bool(tools)})")
    gh_out(librelane=m.group(1), precheck_pdk=m2.group(1), tools_ref=tools.group(1))


def cmd_args(a):
    g = GROUPS[a.group]
    ids = classic_ids()
    for s in [g["frm"], g["to"], *g.get("keep", []), *g.get("drop", [])]:
        if s is not None and s not in ids:
            sys.exit(f"::error::step {s} is not in LibreLane's Classic flow: {ids}")
    args = []
    if g["frm"]:
        args += ["--from", g["frm"]]
    args += ["--to", g["to"]]
    skip = list(g.get("drop", []))
    if "keep" in g:
        lo, hi = ids.index(g["frm"]), ids.index(g["to"])
        skip += [s for s in ids[lo:hi + 1] if s not in g["keep"]]
    for s in skip:
        args += ["--skip", s]
    enabled = "true" if (not a.run or a.group == "route" or gate_enabled(a.run, a.group)) else "false"
    gh_out(args=" ".join(args), enabled=enabled)


def gate_enabled(run, group):
    g = GROUPS[group].get("gate")
    cfg = resolved_config(run)
    return not (g and g in cfg and not cfg[g])


def cmd_plan(a):
    """Matrix for the sign-off job: one entry per group (Magic DRC: one per shard)."""
    inc, gates = [], {}
    for g in ["magic_drc", "klayout_drc", "lvs", "sta"]:
        gates[g] = gate_enabled(a.run, g)
        if not gates[g]:
            continue
        if g == "magic_drc":
            n = max(1, a.magic_shards)
            inc += [{"group": g, "label": f"magic_drc_{k}" if n > 1 else g, "k": k, "n": n} for k in range(n)]
        else:
            inc.append({"group": g, "label": g, "k": 0, "n": 1})
    json.dump(gates, open(a.gates_out, "w"))
    gh_out(matrix=json.dumps({"include": inc}), gates=json.dumps(gates))


def step_dirs(run):
    out = []
    for d in os.listdir(run):
        m = re.match(r"(\d+)-", d)
        if m and os.path.isdir(os.path.join(run, d)):
            out.append((int(m.group(1)), d))
    return [d for _, d in sorted(out)]


def cmd_state(a):
    for d in reversed(step_dirs(a.run)):
        p = os.path.join(a.run, d, "state_out.json")
        if os.path.exists(p):
            print(p)
            return
    sys.exit("::error::no state_out.json in " + a.run)


def cmd_magic_shard(a):
    src = open(a.src).read()
    anchor = "select top cell\n"
    if src.count(anchor) != 1 or "drc check" not in src:
        sys.exit("::error::LibreLane's magic/drc.tcl changed; cannot shard it (use magic_drc_shards=1)")
    k, n = a.k, a.n
    box = (
        f"# gds-split: Magic DRC shard {k} of {n} (0-based), a vertical stripe of the cell.\n"
        "# drc check / drc listall why below work on the area under the box.\n"
        "set _gs_bb [box values]\n"
        "set _gs_x1 [lindex $_gs_bb 0]; set _gs_y1 [lindex $_gs_bb 1]\n"
        "set _gs_x2 [lindex $_gs_bb 2]; set _gs_y2 [lindex $_gs_bb 3]\n"
        "set _gs_w [expr {$_gs_x2 - $_gs_x1}]\n"
        f"set _gs_a [expr {{$_gs_x1 + ($_gs_w * {k}) / {n}}}]\n"
        f"set _gs_b [expr {{$_gs_x1 + ($_gs_w * {k + 1}) / {n}}}]\n"
        "box values $_gs_a $_gs_y1 $_gs_b $_gs_y2\n"
        f"puts stdout \"\\[INFO\\] gds-split shard {k}/{n}: cell $_gs_bb, checking x $_gs_a..$_gs_b\"\n"
        "flush stdout\n"
    )
    open(a.out, "w").write(src.replace(anchor, anchor + box))


# ---------------------------------------------------------------------------------------------
def corners(m, prefix):
    return {k.split("__corner:", 1)[1]: v for k, v in m.items() if k.startswith(prefix + "__corner:")}


def runtime_of(d):
    p = os.path.join(d, "runtime.txt")
    if not os.path.exists(p):
        return None
    h, mi, s = open(p).read().strip().split(":")
    return round(int(h) * 3600 + int(mi) * 60 + float(s), 1)


def drt_progress(run):
    """Last detailed-routing iteration and violation count from the DRT log (for a slow/failed route)."""
    logs = glob.glob(os.path.join(run, "*-openroad-detailedrouting", "*.log"))
    if not logs:
        return None
    it, vio = None, None
    for line in open(logs[0], errors="replace"):
        m = re.search(r"Start (\d+)\w* optimization iteration", line)
        if m:
            it = int(m.group(1))
        m = re.search(r"Number of violations = (\d+)", line)
        if m:
            vio = int(m.group(1))
    return {"iteration": it, "violations": vio}


def flow_error(log):
    """The 'following error was encountered' block of a LibreLane log, as one line."""
    lines, grab = [], False
    for line in open(log, errors="replace"):
        if "error was encountered" in line or "deferred errors were encountered" in line:
            grab = True
            continue
        if grab:
            if "will now quit" in line or len(lines) > 12:
                break
            t = re.sub(r"\s+\S+\.py:\d+\s*$", "", line[29:] if line[:1] == "[" else line).strip()
            t = re.sub(r"^\[\d\d:\d\d:\d\d\]\s+\w+\s+", "", t)
            if t:
                lines.append(t)
    return " ".join(lines)[:400] or None


def cmd_report(a):
    run = a.run
    dirs = step_dirs(run) if os.path.isdir(run) else []
    since = a.since or 0
    mine = [d for d in dirs if int(d.split("-", 1)[0]) > since]
    metrics = {}
    if os.path.isdir(run):
        # metrics of the last finished step = everything known after this job's part of the flow
        for d in reversed(dirs):
            p = os.path.join(run, d, "state_out.json")
            if os.path.exists(p):
                metrics = json.load(open(p)).get("metrics", {})
                break
    m = metrics.get
    steps = []
    for d in mine:
        steps.append({"step": d, "secs": runtime_of(os.path.join(run, d)),
                      "done": os.path.exists(os.path.join(run, d, "state_out.json"))})
    failed_step = next((s["step"] for s in steps if not s["done"]), None)
    out = {"group": a.group, "label": a.label or a.group, "rc": a.rc, "job_secs": a.job_secs,
           "flow_secs": a.flow_secs, "steps": steps, "failed_step": failed_step,
           "enabled": a.enabled != "false", "note": a.note}
    g = a.group
    if g == "route":
        out.update({
            "cells": m("design__instance__count__stdcell"), "instances": m("design__instance__count"),
            "util": m("design__instance__utilization"), "util_stdcell": m("design__instance__utilization__stdcell"),
            "route_drc": m("route__drc_errors"), "antenna_nets": m("antenna__violating__nets"),
            "antenna_pins": m("antenna__violating__pins"), "wirelength": m("route__wirelength"),
            "disconnected_critical": m("design__critical_disconnected_pin__count"),
            "power_w": m("power__total"), "drt": drt_progress(run),
            "drt_secs": next((s["secs"] for s in steps if s["step"].endswith("-openroad-detailedrouting")), None),
        })
    elif g == "magic_drc":  # noqa
        out["magic_drc"] = m("magic__drc_error__count")
        out["shard"] = a.shard
        for d in mine:
            lg = glob.glob(os.path.join(run, d, "magic-drc.log"))
            if lg:
                for line in open(lg[0], errors="replace"):
                    if "gds-split shard" in line:
                        out["shard_box"] = line.strip()
    elif g == "klayout_drc":
        out["klayout_drc"] = m("klayout__drc_error__count")
    elif g == "lvs":
        out.update({"lvs_errors": m("design__lvs_error__count"),
                    "lvs_unmatched_nets": m("design__lvs_unmatched_net__count"),
                    "lvs_unmatched_devices": m("design__lvs_unmatched_device__count"),
                    "illegal_overlap": m("magic__illegal_overlap__count"),
                    "xor": m("design__xor_difference__count")})
    elif g == "sta":
        out.update({"setup_ws": corners(metrics, "timing__setup__ws"),
                    "setup_tns": corners(metrics, "timing__setup__tns"),
                    "hold_ws": corners(metrics, "timing__hold__ws"),
                    "hold_tns": corners(metrics, "timing__hold__tns"),
                    "setup_vio": corners(metrics, "timing__setup_vio__count"),
                    "hold_vio": corners(metrics, "timing__hold_vio__count"),
                    "max_slew": m("design__max_slew_violation__count"),
                    "max_cap": m("design__max_cap_violation__count"),
                    "ir_drop_worst": m("design_powergrid__drop__worst"),
                    "signoff_corners": resolved_config(run).get("TIMING_VIOLATION_CORNERS")})
    if a.log and os.path.exists(a.log):
        out["error"] = flow_error(a.log)
    if a.extra:
        out.update(json.load(open(a.extra)))
    js = json.dumps(out, indent=1, default=str)
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        open(a.out, "w").write(js)
    print(js)


# ---------------------------------------------------------------------------------------------
# TT precheck, DRC split by rule group. The deck (libs.tech/klayout/tech/drc/ihp-sg13cmos5l.drc)
# has switches no_feol / no_beol / no_pin / no_offgrid / no_angle / no_forbidden; each shard turns
# all groups off but its own, so the three shards together run every rule of the one official
# run. Everything else in precheck.py (pin, boundary, layer, cell name, zero area, LEF, Verilog
# checks) runs unchanged in every shard.
PRECHECK_SHARDS = {
    "feol": ["no_beol", "no_pin", "no_offgrid", "no_angle", "no_forbidden"],
    "beol": ["no_feol", "no_pin", "no_offgrid", "no_angle", "no_forbidden"],
    "misc": ["no_feol", "no_beol"],
}


def cmd_precheck(a):
    sys.path.insert(0, os.getcwd())  # run from tt/precheck inside its nix-shell
    import precheck  # noqa
    if a.shard != "all":
        extra = {k: "true" for k in PRECHECK_SHARDS[a.shard]}
        orig = precheck.klayout_drc
        deck_name = f"{a.tech}.drc"

        def patched(gds, check, script=None, script_dir="tech-files", extra_vars=[]):
            if script and script.endswith("/" + deck_name):
                ev = dict(extra_vars or {})
                ev.update(extra)
                print(f"gds-split precheck shard {a.shard}: {check} with {sorted(extra)}", flush=True)
                return orig(gds, check, script, script_dir, ev)
            if script is None:
                return orig(gds, check, script_dir=script_dir, extra_vars=extra_vars)
            return orig(gds, check, script, script_dir, extra_vars)
        precheck.klayout_drc = patched
    sys.argv = ["precheck.py", "--gds", a.gds, "--tech", a.tech]
    precheck.main()


def cmd_precheck_report(a):
    import xml.etree.ElementTree as ET
    out = {"group": "precheck", "label": a.label, "rc": a.rc, "job_secs": a.job_secs,
           "enabled": True, "shard": a.shard}
    res = os.path.join(a.dir, "results.xml")
    if os.path.exists(res):
        cases = list(ET.parse(res).getroot().iter("testcase"))
        out["checks"] = len(cases)
        out["precheck_failed"] = [f"{c.get('name')}: {e.get('message')}" for c in cases
                                  for e in c.findall("error")] or None
        out["check_secs"] = {c.get("name"): float(c.get("time") or 0) for c in cases}
    else:
        out["precheck_failed"] = ["no results.xml (precheck did not finish)"]
    drc = glob.glob(os.path.join(a.dir, "drc_ihp-sg13*.xml")) + glob.glob(os.path.join(a.dir, "drc_sg13*.xml"))
    if drc:
        root = ET.parse(drc[0]).getroot()
        names = set()

        def walk(node, prefix=""):
            for c in node.findall("category"):
                n = prefix + (c.findtext("name") or "")
                names.add(n)
                cats = c.find("categories")
                if cats is not None:
                    walk(cats, n + ".")
        top = root.find("categories")
        if top is not None:
            walk(top)
        out["drc_categories"] = len(names)
        out["drc_category_names"] = sorted(names)
        items = root.find("items")
        out["drc_items"] = 0 if items is None else len(items.findall("item"))
    if a.rc != 0 and not out.get("precheck_failed"):
        out["precheck_failed"] = [f"exit code {a.rc}"]
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        open(a.out, "w").write(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k != "drc_category_names"}, indent=1))


def cmd_gl_report(a):
    import xml.etree.ElementTree as ET
    out = {"group": "gl", "label": a.label, "rc": a.rc, "job_secs": a.job_secs, "enabled": True,
           "gl_total": a.total, "gl_pass": 0, "gl_fail": 0, "gl_skip": 0, "failed": []}
    if os.path.exists(a.xml):
        for c in ET.parse(a.xml).getroot().iter("testcase"):
            if c.find("skipped") is not None:
                out["gl_skip"] += 1
            elif c.find("failure") is not None or c.find("error") is not None:
                out["gl_fail"] += 1
                out["failed"].append(c.get("name"))
            else:
                out["gl_pass"] += 1
    else:
        out["failed"].append("no results.xml")
    if a.rc == 0 and (out["gl_fail"] or not os.path.exists(a.xml)):
        out["rc"] = 1
    if a.out:
        os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
        open(a.out, "w").write(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


# ---------------------------------------------------------------------------------------------
def cmd_gl_plan(a):
    import importlib
    import xml.etree.ElementTree as ET
    sys.path[:0] = ["test", "sw"]
    # Gate-level: drop tests marked skip=(GATES == "yes"). cocotb runs a skipped
    # test anyway when COCOTB_TEST_FILTER names it, so the shard filters must not.
    os.environ["GATES"] = "yes"
    mod = importlib.import_module("test")
    discovered = [v for v in vars(mod).values() if type(v).__name__ == "Test"]
    tests = [v.name for v in discovered if not (a.runnable_only and v.skip)]
    if not tests or len(tests) != len(set(tests)):
        sys.exit("expected a nonempty suite with unique cocotb test names")
    if a.runnable_only:
        print("Skipped by the testbench:", ", ".join(v.name for v in discovered if v.skip))
    # Weights: the RTL run's simulated time (default), or with --wall its wall-clock seconds, which track gate-level
    # wall time better (the BERT tests cost about 3x more wall time per simulated ns than the rest).
    attr, pad = ("time", 5.0) if a.wall else ("sim_time_ns", 50_000)
    ns = {}
    if a.rtl and os.path.exists(a.rtl):
        for c in ET.parse(a.rtl).getroot().iter("testcase"):
            if c.get(attr):
                ns[c.get("name")] = float(c.get(attr))
    med = sorted(ns.values())[len(ns) // 2] if ns else 1.0
    w = {t: ns.get(t, med) + pad for t in tests}
    n = max(1, min(a.n, len(tests)))
    bins = [[0.0, []] for _ in range(n)]
    for t in sorted(tests, key=lambda t: -w[t]):
        b = min(bins, key=lambda b: b[0])
        b[0] += w[t]
        b[1].append(t)
    inc = [{"shard": i, "n": len(b[1]), "filter": r"\.(" + "|".join(b[1]) + r")\Z"}
           for i, b in enumerate(bins)]
    if a.runnable_only:
        for entry, (_, names) in zip(inc, bins):
            entry["tests"] = names
    unit = "RTL s" if a.wall else "RTL us"
    print(f"{len(tests)} tests in {n} shards; loads ({unit}): {[round(b[0] if a.wall else b[0] / 1000) for b in bins]}")
    gh_out(matrix=json.dumps({"include": inc}), count=len(tests),
           skipped=json.dumps([v.name for v in discovered if v.skip] if a.runnable_only else []))


# ---------------------------------------------------------------------------------------------
def fmt(v, nd=3):
    if v is None:
        return "–"
    if isinstance(v, float):
        return f"{v:.{nd}f}"
    return str(v)


def mins(s):
    return "–" if s is None else f"{s / 60:.1f} min"


def load_sums(d):
    out = {}
    for p in sorted(glob.glob(os.path.join(d, "**", "*.json"), recursive=True)):
        try:
            x = json.load(open(p))
        except Exception:
            continue
        if isinstance(x, dict) and "group" in x and "label" in x:
            out[x["label"]] = x
    return out


def cmd_verdict(a):
    # --reused: summaries of an earlier run whose route (and possibly some sign-off jobs) this run
    # reuses; a job run again in this run replaces that job's earlier summary (same label).
    merged = {}
    if a.reused and os.path.isdir(a.reused):
        for k, v in load_sums(a.reused).items():
            v["reused"] = True
            merged[k] = v
    merged.update(load_sums(a.dir))
    S = list(merged.values())
    by = {}
    for s in S:
        by.setdefault(s["group"], []).append(s)
    results = json.loads(os.environ.get("NEEDS_JSON", "{}"))  # job results from the workflow
    rows, fails = [], []

    def row(check, ok, detail, secs=None):
        mark = {True: "PASS", False: "**FAIL**", None: "–"}[ok]
        rows.append(f"| {check} | {mark} | {detail} | {secs or ''} |")
        if ok is False:
            fails.append(check)

    r = (by.get("route") or [None])[0]
    if r is None:
        row("route (synth → detailed routing → stream-out)", False,
            f"no summary (route job: {results.get('route', {}).get('result', '?')})")
    else:
        ok = r["rc"] == 0
        if ok:
            detail = (f"{r['cells']} cells, util {fmt(r['util'], 3)} (std {fmt(r['util_stdcell'], 3)}), "
                      f"route DRC {r['route_drc']}, antenna nets {r['antenna_nets']}, "
                      f"wire {fmt(r['wirelength'], 0)} um, DRT {mins(r['drt_secs'])}")
        else:
            drt = r.get("drt")
            detail = f"stopped in **{r['failed_step'] or '?'}** (rc {r['rc']}{', ' + r['note'] if r.get('note') else ''})"
            if r.get("error"):
                detail += f": {r['error']}"
            if drt:
                detail += f"; detailed routing reached iteration {drt.get('iteration')} with {drt.get('violations')} violations"
        if r.get("reused") and a.reused_id:
            detail += f" (from run {a.reused_id})"
        row("route (synth → detailed routing → stream-out)", ok, detail, mins(r["job_secs"]))

    gates = (r or {}).get("gates") or {}

    def group_rows(g, title, detail_fn, need):
        L = by.get(g, [])
        res = results.get(need, {}).get("result")
        if not L:
            if r is None or r["rc"] != 0:
                row(title, None, "not run (the route job failed)")
            elif gates.get(g) is False:
                row(title, None, "off in the design's config (as in the official flow)")
            else:
                row(title, False, f"no summary (job result: {res})")
            return
        ok = all(s["rc"] == 0 for s in L)
        reused = " (from run %s)" % a.reused_id if any(s.get("reused") for s in L) and a.reused_id else ""
        row(title, ok, detail_fn(L) + reused, " / ".join(mins(s["job_secs"]) for s in sorted(L, key=lambda s: s["label"])))

    def magic(L):
        n = sum((s.get("magic_drc") or 0) for s in L)
        missing = [s["label"] for s in L if s.get("magic_drc") is None]
        sh = f"{len(L)} shard(s): " + ", ".join(f"{s.get('magic_drc')}" for s in sorted(L, key=lambda s: s.get("shard") or 0))
        return f"{n} errors ({sh})" + (f"; no count from {missing}" if missing else "")
    group_rows("magic_drc", "Magic DRC (LibreLane)", magic, "signoff")
    group_rows("klayout_drc", "KLayout DRC (LibreLane)",
               lambda L: f"{L[0].get('klayout_drc')} errors", "signoff")
    group_rows("lvs", "LVS (Netgen) + illegal overlap" ,
               lambda L: (f"LVS errors {L[0].get('lvs_errors')}, unmatched nets {L[0].get('lvs_unmatched_nets')}, "
                          f"devices {L[0].get('lvs_unmatched_devices')}, illegal overlaps {L[0].get('illegal_overlap')}"
                          + (f", XOR {L[0].get('xor')}" if L[0].get('xor') is not None else "")), "signoff")

    def sta(L):
        s = L[0]
        cs = sorted(set(s.get("setup_ws") or {}) | set(s.get("hold_ws") or {}))
        parts = [f"{c}: setup {fmt((s['setup_ws'] or {}).get(c), 2)} (tns {fmt((s['setup_tns'] or {}).get(c), 2)}), "
                 f"hold {fmt((s['hold_ws'] or {}).get(c), 2)}" for c in cs]
        return ("<br>".join(parts) + f"<br>sign-off corners {s.get('signoff_corners')}; max slew {s.get('max_slew')}, "
                f"max cap {s.get('max_cap')}, IR drop worst {fmt(s.get('ir_drop_worst'), 5)} V")
    group_rows("sta", "STA post-PnR, all corners (+ IR drop)", sta, "signoff")

    def pre(L):
        parts = []
        for s in sorted(L, key=lambda s: s["label"]):
            parts.append(f"{s['label']}: {s.get('precheck_failed') or 'all checks pass'}"
                         + (f" ({s['drc_items']} DRC items, {s['drc_categories']} rule categories)"
                            if s.get("drc_categories") is not None else ""))
        cats = [s.get("drc_categories") for s in L if s.get("drc_categories") is not None]
        tail = f"<br>rule categories over all shards: {sum(cats)}" if len(L) > 1 and cats else ""
        return "<br>".join(parts) + tail
    group_rows("precheck", "Tiny Tapeout precheck", pre, "precheck")

    def gl(L):
        p = sum(s.get("gl_pass") or 0 for s in L)
        f = sum(s.get("gl_fail") or 0 for s in L)
        k = sum(s.get("gl_skip") or 0 for s in L)
        t = L[0].get("gl_total")
        return f"{p} pass, {f} fail, {k} skip of {t} tests ({len(L)} shards)"
    group_rows("gl", "Gate-level test (test/ on the netlist)", gl, "gl")

    total = None
    if a.started:
        total = time.time() - a.started
    md = ["# gds-split verdict", "",
          f"Same flow as gds.yaml (tt-gds-action {a.action_ref}: LibreLane {a.librelane}, "
          f"tt-support-tools {a.tools_sha[:9] if a.tools_sha else '?'}), split into parallel jobs.", "",
          "| check | result | details | job time |", "|---|---|---|---|", *rows, "",
          f"**{'FAIL: ' + ', '.join(fails) if fails else 'PASS: every check passed'}**"
          + (f" — wall clock {mins(total)} (from the run's start)" if total else ""), ""]
    text = "\n".join(md)
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(text + "\n")
    json.dump({"fails": fails, "summaries": S, "wall_secs": total},
              open(os.path.join(a.dir, "verdict.json"), "w"), indent=1, default=str)
    sys.exit(1 if fails else 0)


def cmd_compare(a):
    x, y = json.load(open(a.a)), json.load(open(a.b))
    for k in sorted(set(x) | set(y)):
        if x.get(k) != y.get(k):
            print(f"{k}: {x.get(k)!r}  vs  {y.get(k)!r}")


def main():
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("mirror"); s.add_argument("gds_action"); s.add_argument("precheck_action"); s.add_argument("--pdk", required=True)
    s = sp.add_parser("args"); s.add_argument("group", choices=GROUPS); s.add_argument("--run")
    s = sp.add_parser("state"); s.add_argument("run")
    s = sp.add_parser("magic-shard"); s.add_argument("src"); s.add_argument("out"); s.add_argument("k", type=int); s.add_argument("n", type=int)
    s = sp.add_parser("report"); s.add_argument("group"); s.add_argument("run")
    s.add_argument("--rc", type=int, default=0); s.add_argument("--job-secs", type=float); s.add_argument("--flow-secs", type=float)
    s.add_argument("--since", type=int); s.add_argument("--label"); s.add_argument("--shard", type=int)
    s.add_argument("--enabled", default="true"); s.add_argument("--note"); s.add_argument("--extra"); s.add_argument("--out"); s.add_argument("--log")
    s = sp.add_parser("precheck"); s.add_argument("--shard", default="all", choices=["all", *PRECHECK_SHARDS])
    s.add_argument("--gds", required=True); s.add_argument("--tech", required=True)
    s = sp.add_parser("plan"); s.add_argument("run"); s.add_argument("--magic-shards", type=int, default=1); s.add_argument("--gates-out", required=True)
    s = sp.add_parser("precheck-report"); s.add_argument("dir"); s.add_argument("--label", required=True); s.add_argument("--shard")
    s.add_argument("--rc", type=int, default=0); s.add_argument("--job-secs", type=float); s.add_argument("--out")
    s = sp.add_parser("gl-report"); s.add_argument("xml"); s.add_argument("--label", required=True); s.add_argument("--total", type=int)
    s.add_argument("--rc", type=int, default=0); s.add_argument("--job-secs", type=float); s.add_argument("--out")
    s = sp.add_parser("gl-plan"); s.add_argument("n", type=int); s.add_argument("--rtl")
    s.add_argument("--runnable-only", action="store_true", help="plan only tests enabled in this environment")
    s.add_argument("--wall", action="store_true", help="balance by the RTL run's wall-clock time, not its simulated time")
    s = sp.add_parser("verdict"); s.add_argument("dir"); s.add_argument("--started", type=float)
    s.add_argument("--reused"); s.add_argument("--reused-id", default="")
    s.add_argument("--action-ref", default=""); s.add_argument("--librelane", default=""); s.add_argument("--tools-sha", default="")
    s = sp.add_parser("compare"); s.add_argument("a"); s.add_argument("b")
    a = p.parse_args()
    {"mirror": cmd_mirror, "args": cmd_args, "state": cmd_state, "magic-shard": cmd_magic_shard,
     "report": cmd_report, "precheck": cmd_precheck, "gl-plan": cmd_gl_plan, "plan": cmd_plan,
     "precheck-report": cmd_precheck_report, "gl-report": cmd_gl_report,
     "verdict": cmd_verdict, "compare": cmd_compare}[a.cmd](a)


if __name__ == "__main__":
    main()
