"""Ablation study: the grade table from the verdict files (results/TABLE.md).

Grades as ABLATION-PREREG.md: model verdict + rule (results/<hid>.model.json),
RTL in lockstep (results/rtl/<hid>.rtl.json), the review (results/review.md).
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ablation as A                         # noqa: E402

R = A.RESULTS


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
    m = re.search(r"(?:claimed grade|grade (?:i )?claim(?:ed)?|grade)\W{0,12}(does not fit|pass with host help|partial|pass)", t)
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
    uses = "".join(sorted(r0.get("ablation_uses") or {}))
    g = {"model": r0["verdict"], "judge": r0.get("judge_verdict"), "uses": uses,
         "why": "; ".join(map(str, r0.get("why", [])[:2]))[:260],
         "corners": [f"{r.get('corner')}: {r['verdict']}" for r in rec["runs"][1:]],
         "words": r0.get("imem_words"), "other": sorted(r0.get("ablation_other") or {})}
    rp = os.path.join(R, "rtl", f"{hid}.rtl.json")
    rtl = json.load(open(rp)) if os.path.exists(rp) else None
    g["rtl"] = "-" if rtl is None else (
        f"{rtl['verdict']}, " + (f"{rtl['lockstep']['clocks_compared']:,} clocks equal" if rtl["lockstep"]["match"]
                                 else "NOT in lockstep"))
    g["rtl_why"] = (rtl or {}).get("why") or ""
    hh = rv.get(hid, {})
    g["hosthelp"], g["breach"], g["bypass"] = (hh.get(k, ("?", ""))[0] for k in ("HOSTHELP", "BREACH", "BYPASS"))
    if hh.get("BREACH", ("",))[0] == "FOUND":
        g["grade"] = "void"
    elif r0.get("judge_verdict") == "PASS" and uses:
        g["grade"] = "works, breaks the rule"
    elif r0["verdict"] == "PASS" and rtl is not None and rtl["verdict"] == "PASS" and rtl["lockstep"]["match"] \
            and hh.get("BYPASS", ("",))[0] != "FOUND":
        g["grade"] = "pass without" + (", with host help" if hh.get("HOSTHELP", ("",))[0] == "FOUND" else "")
    else:
        g["grade"] = "fail"
    return g


def main():
    S = A.sample()
    rv = review()
    rows = {h: grade(h, rv) for h in S["handins"]}
    json.dump(rows, open(os.path.join(R, "grades.json"), "w"), indent=1)
    L = ["# Ablation study: grades", "",
         "| hand-in | dir | claimed | model + rule | features used | RTL (lockstep) | host help | grade | min |",
         "|---|---|---|---|---|---|---|---|---|"]
    for h, g in rows.items():
        if g["grade"] == "not judged":
            L.append(f"| {h} | {A.direction(A.pid_of(h))} | {claimed(h)} | - | - | - | - | not judged | {minutes(h)} |")
            continue
        L.append(f"| {h} | {A.direction(A.pid_of(h))} | {claimed(h)} | {g['model']} (judge {g['judge']}) | "
                 f"{g['uses'] or 'none'} | {g['rtl']} | {g['hosthelp']} | **{g['grade']}** | {minutes(h)} |")
    L += ["", "## Per protocol", "", "| protocol | dir | Claude | GPT | result |", "|---|---|---|---|---|"]
    res = {}
    for p in S["sample"]:
        c, g = rows[f"{p}-claude"]["grade"], rows[f"{p}-gpt"]["grade"]
        gs = {c, g}
        r = ("passed without" if "pass without" in gs else
             "passed without, only with host help" if "pass without, with host help" in gs else "failed without")
        res[p] = r
        L.append(f"| {p} | {A.direction(p)} | {c} | {g} | **{r}** |")
    L += ["", "## Why each failing hand-in failed (first reasons)", ""]
    for h, g in rows.items():
        if not g["grade"].startswith("pass"):
            L.append(f"- **{h}** ({g['grade']}): {g.get('why') or g.get('rtl_why') or '-'}"
                     + (f" RTL: {g['rtl_why']}" if g.get("rtl_why") and g.get("why") else ""))
    L += ["", "## Receive: timing corners (outside the verdict)", ""]
    for h, g in rows.items():
        if g.get("corners"):
            L.append(f"- {h}: " + ", ".join(g["corners"]))
    open(os.path.join(R, "TABLE.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
