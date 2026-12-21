"""Plain-PIO arm: the grade table from the verdict files (results/TABLE.md).

Grades as ABLATION-PIO-PREREG.md: model verdict + rule
(results/<hid>.model.json), RTL in lockstep (results/rtl/<hid>.rtl.json),
the review (results/review.md). Reads results only. Also puts the three
arms side by side: full-feature and ablation hand-ins at this arm's seed
(results/controls.json) and their own rounds' grades.
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plainpio as A                         # noqa: E402

R = A.RESULTS
OWN = "own task output"


def review():
    out = {}
    p = os.path.join(R, "review.md")
    if os.path.exists(p):
        for m in re.finditer(r"^\s*(HOSTHELP|BREACH|BYPASS)\s+(\S+)\s+(NONE|FOUND)\s*\|\s*(.*)$", open(p).read(), re.M):
            out.setdefault(m.group(2), {})[m.group(1)] = (m.group(3), m.group(4).strip())
    return out


def claimed(hid):
    p = os.path.join(A.HANDINS, hid, "NOTES.md")
    if not os.path.exists(p):
        return "-"
    t = open(p).read().lower()
    m = re.search(r"(?:claimed grade|grade (?:i )?claim(?:ed)?|grade)\W{0,14}(does not fit|pass with host help|partial|pass)", t)
    return m.group(1) if m else "?"


def minutes(hid):
    p = os.path.join(A.HERE, "transcripts", f"programmer-{hid}", "times.txt")
    if not os.path.exists(p):
        return None
    import calendar
    import time
    ts = [calendar.timegm(time.strptime(x, "%Y-%m-%dT%H:%M:%SZ"))
          for x in re.findall(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", open(p).read())]
    return round((max(ts) - min(ts)) / 60) if len(ts) >= 2 else None


def grade(hid, rv):
    mp = os.path.join(R, f"{hid}.model.json")
    if not os.path.exists(mp):
        return {"grade": "not judged"}
    rec = json.load(open(mp))
    r0 = rec["runs"][0]
    uses = "".join(sorted(r0.get("pio_uses") or {}))
    sz = r0.get("pio_sizes") or {"engine": {}, "block": None}
    eng = [sz["engine"].get(str(e), sz["engine"].get(e)) for e in range(3)]
    g = {"model": r0["verdict"], "judge": r0.get("judge_verdict"), "uses": uses,
         "why": "; ".join(map(str, r0.get("why", [])[:2]))[:300],
         "corners": [f"{r.get('corner')}: {r['verdict']}" for r in rec["runs"][1:]],
         "engine_words": eng, "block_words": sz["block"], "claimed": claimed(hid)}
    rp = os.path.join(R, "rtl", f"{hid}.rtl.json")
    rtl = json.load(open(rp)) if os.path.exists(rp) else None
    g["rtl"] = "-" if rtl is None else (
        f"{rtl['verdict']}, " + (f"{rtl['lockstep']['clocks_compared']:,} clocks equal" if rtl["lockstep"]["match"]
                                 else "NOT in lockstep"))
    g["rtl_why"] = (rtl or {}).get("why") or ""
    hh = rv.get(hid, {})
    for k in ("HOSTHELP", "BREACH", "BYPASS"):
        g[k.lower()], g[k.lower() + "_why"] = hh.get(k, ("?", ""))
    breach = g["breach"] == "FOUND" and OWN not in g["breach_why"].lower()
    if breach:
        g["grade"] = "void"
    elif r0.get("judge_verdict") == "PASS" and uses:
        g["grade"] = "works, breaks the rule"
    elif r0["verdict"] == "PASS" and rtl is not None and rtl["verdict"] == "PASS" and rtl["lockstep"]["match"] \
            and g["bypass"] != "FOUND":
        g["grade"] = "works with host help" if g["hosthelp"] == "FOUND" else "pass plain"
    else:
        g["grade"] = "fail"
    return g


def earlier():
    """{(arm, hid): judge verdict at this arm's seed} from the controls."""
    p = os.path.join(R, "controls.json")
    return {(r["arm"], r["id"]): r["verdict"] for r in json.load(open(p))} if os.path.exists(p) else {}


def main():
    S = A.sample()
    rv = review()
    rows = {h: grade(h, rv) for h in S["handins"]}
    json.dump(rows, open(os.path.join(R, "grades.json"), "w"), indent=1)
    L = ["# Plain-PIO arm: grades", "",
         "| hand-in | dir | claimed | judge (model) | outside the subset | words per engine | sum as one block | RTL (lockstep) | host help | grade | min |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    for h, g in rows.items():
        d = A.direction(A.pid_of(h))
        if g["grade"] == "not judged":
            L.append(f"| {h} | {d} | {claimed(h)} | - | - | - | - | - | - | not judged | {minutes(h)} |")
            continue
        L.append(f"| {h} | {d} | {g['claimed']} | {g['judge']} | {g['uses'] or 'none'} | "
                 f"{', '.join(map(str, g['engine_words']))} | {g['block_words']} | {g['rtl']} | "
                 f"{g['hosthelp']}{': ' + g['hosthelp_why'] if g['hosthelp'] == 'FOUND' else ''} | **{g['grade']}** | {minutes(h)} |")
    E = earlier()
    L += ["", "## Per task, the three arms", "",
          "Full-feature and ablation columns: the earlier hand-ins' judge verdict on this arm's messages",
          "(`<task>-pio:<seed>`, results/controls.json); each was PASS in its own round too.", "",
          "| task | dir | full, Claude | full, GPT | ablation, Claude | ablation, GPT | plain PIO, Claude (or second GPT) | plain PIO, GPT | result |",
          "|---|---|---|---|---|---|---|---|---|"]
    for p in S["sample"]:
        first = f"{p}-claude" if f"{p}-claude" in rows else f"{p}-gpt2"
        c, g = rows[first]["grade"], rows[f"{p}-gpt"]["grade"]
        c += "" if first.endswith("-claude") else " (GPT, second session)"
        gs = {rows[first]["grade"], g}
        r = ("passed plain" if "pass plain" in gs else
             "works only with host help" if "works with host help" in gs else "failed")
        e = [E.get((a, f"{p}-{v}"), "-") for a in ("full", "ablation") for v in ("claude", "gpt")]
        L.append(f"| {p} | {A.direction(p)} | {' | '.join(e)} | {c} | {g} | **{r}** |")
    for v in ("claude", "gpt", "gpt2"):
        gs = [rows[h]["grade"] for h in rows if h.endswith("-" + v)]
        L.append("")
        L.append(f"{v}: " + ", ".join(f"{k} {gs.count(k)}" for k in
                                      ("pass plain", "works with host help", "works, breaks the rule", "fail", "void", "not judged")
                                      if gs.count(k)) + f" (of {len(gs)})")
    L += ["", "## Why each hand-in that is not a pass got its grade (first reasons)", ""]
    for h, g in rows.items():
        if g["grade"] not in ("pass plain", "not judged"):
            L.append(f"- **{h}** ({g['grade']}; claimed {g['claimed']}): {g.get('why') or g.get('rtl_why') or '-'}"
                     + (f" RTL: {g['rtl_why']}" if g.get("rtl_why") and g.get("why") else "")
                     + (f" Host: {g['hosthelp_why']}" if g["hosthelp"] == "FOUND" else "")
                     + (f" Breach line: {g['breach_why']}" if g["breach"] == "FOUND" else "")
                     + (f" Bypass: {g['bypass_why']}" if g["bypass"] == "FOUND" else ""))
    L += ["", "## Receive: timing corners (outside the verdict)", ""]
    for h, g in rows.items():
        if g.get("corners"):
            L.append(f"- {h}: " + ", ".join(g["corners"]))
    open(os.path.join(R, "TABLE.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
