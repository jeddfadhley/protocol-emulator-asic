#!/usr/bin/env python3
"""What is running on GitHub Actions right now, with live progress for layout runs.

  python3 tools/runs_status.py              # table of in-progress and queued runs
  python3 tools/runs_status.py --watch 120  # refresh every 2 min
  python3 tools/runs_status.py --markdown   # the same as a Markdown table (morning report)
  python3 tools/runs_status.py --json

For every running job it shows how long it has really been running (from the job's start, not
the run's creation) and the step it is on. Layout jobs (gds-quick, gds-sweep, gds-split) write a
heartbeat every ~3 min to the `progress` branch (tools/progress_heartbeat.py); for those the
table shows the LibreLane step, detailed-routing iteration and violations, global-routing
overflow and the age of the last heartbeat, and flags:
  STALLED      no new LibreLane step and no new routing iteration for over 40 min
  DRT-FLAT     detailed-routing violations not down by 2% over the last 3 iterations
  NO-HEARTBEAT the last heartbeat is over 10 min old (job killed, or the heartbeat died)
Needs the GitHub CLI (`gh`), logged in.
"""
import argparse
import base64
import json
import subprocess
import sys
import time
from datetime import datetime, timezone

REPO = "jeddfadhley/protocol-emulator-asic"
LAYOUT = ("gds-quick", "gds-sweep", "gds-split")
STALL_MIN = 40
HB_STALE_MIN = 10


def gh(path, allow_404=False):
    p = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github+json", path],
                       capture_output=True, text=True)
    if p.returncode != 0:
        if allow_404 and ("404" in p.stderr or "Not Found" in p.stdout + p.stderr):
            return None
        raise RuntimeError(f"gh api {path}: {p.stderr.strip() or p.stdout.strip()}")
    return json.loads(p.stdout or "null")


def ts(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp() if s else None


def dur(sec):
    if sec is None:
        return "-"
    sec = int(max(0, sec))
    h, m = divmod(sec // 60, 60)
    return f"{h}h{m:02d}m" if h else f"{m}m"


def heartbeats(repo):
    """{run_id: [record, ...]} from progress/*.json on the `progress` branch."""
    out = {}
    listing = gh(f"repos/{repo}/contents/progress?ref=progress", allow_404=True) or []
    for f in listing:
        name = f.get("name", "")
        if not name.endswith(".json"):
            continue
        out.setdefault(name.split("-", 1)[0], []).append(f)
    return out


def load_hb(repo, f):
    try:
        blob = gh(f"repos/{repo}/git/blobs/{f['sha']}")
        return json.loads(base64.b64decode(blob["content"]).decode())
    except Exception:  # noqa: BLE001
        return None


def describe_hb(hb, t):
    """(progress text, flags) for one heartbeat record."""
    parts, flags = [], []
    if hb.get("step"):
        n = hb.get("step_no")
        parts.append(f"{'#%s ' % n if n is not None else ''}{hb['step']} for {dur(t - (ts(hb.get('step_started')) or t))}")
    else:
        parts.append("starting")
    if hb.get("drt_iter") is not None or hb.get("drt_hist"):
        it = hb.get("drt_iter")
        s = f"DRT iter {it}" if it is not None else "DRT"
        if hb.get("drt_viol") is not None:
            s += f", {hb['drt_viol']} viol"
        pct = hb.get("drt_pct")
        if pct and not hb.get("drt_done"):
            s += f" (now {pct[0]}%: {pct[1]})"
        if hb.get("drt_done"):
            s += ", done"
        parts.append(s)
    if hb.get("grt_overflow") is not None:
        parts.append(f"GRT overflow {hb['grt_overflow']}")
    hb_t = ts(hb.get("t"))
    age = t - hb_t if hb_t else None
    if hb.get("state") == "finished":
        parts.append(f"LibreLane finished rc={hb.get('rc')}")
    else:
        last_change = max(x for x in (ts(hb.get("step_started")), ts(hb.get("drt_iter_started")), 0) if x is not None)
        if last_change and hb_t and hb_t - last_change > STALL_MIN * 60:
            flags.append("STALLED")
        h = hb.get("drt_hist") or []
        if len(h) >= 4 and not hb.get("drt_done") and h[-1] > 0 and h[-1] >= 0.98 * h[-4]:
            flags.append("DRT-FLAT")
        if age is not None and age > HB_STALE_MIN * 60:
            flags.append("NO-HEARTBEAT")
    parts.append(f"hb {dur(age)} ago")
    return "; ".join(parts), flags


def match_hb(job_name, hbs):
    for hb in hbs:
        lab = str(hb.get("job", ""))
        if job_name == lab or f"({lab}," in job_name or job_name.endswith(" " + lab) or job_name.endswith("/" + lab):
            return hb
    return None


def collect(repo):
    t = time.time()
    runs = []
    for status in ("in_progress", "queued", "waiting", "pending"):
        r = gh(f"repos/{repo}/actions/runs?status={status}&per_page=100")
        runs += r.get("workflow_runs", [])
    seen, uniq = set(), []
    for r in runs:
        if r["id"] not in seen:
            seen.add(r["id"]); uniq.append(r)
    runs = sorted(uniq, key=lambda r: r["created_at"])
    hb_files = heartbeats(repo) if any(r["name"] in LAYOUT for r in runs) else {}

    rows = []
    for r in runs:
        rid = str(r["id"])
        base = {"run": rid, "workflow": r["name"], "branch": r["head_branch"], "url": r["html_url"]}
        hbs = [x for x in (load_hb(repo, f) for f in hb_files.get(rid, [])) if x]
        jobs = gh(f"repos/{repo}/actions/runs/{rid}/jobs?per_page=100").get("jobs", [])
        live = [j for j in jobs if j["status"] in ("in_progress", "queued", "waiting", "pending")]
        if not live:
            rows.append({**base, "job": "-", "status": r["status"],
                         "running": dur(t - ts(r["created_at"])) + " (queued)", "progress": "", "flags": []})
            continue
        used = set()
        for j in live:
            if j["status"] != "in_progress":
                rows.append({**base, "job": j["name"], "status": j["status"],
                             "running": "queued " + dur(t - ts(j.get("created_at") or r["created_at"])),
                             "progress": "", "flags": []})
                continue
            step = next((s["name"] for s in j.get("steps") or [] if s["status"] == "in_progress"), "")
            progress, flags = f"step: {step}" if step else "", []
            hb = match_hb(j["name"], hbs) if hbs else None
            if hb:
                used.add(id(hb))
                progress, flags = describe_hb(hb, t)
            elif r["name"] in LAYOUT and "LibreLane" in step:
                progress += " (no heartbeat)"
            rows.append({**base, "job": j["name"], "status": "running",
                         "running": dur(t - ts(j["started_at"])), "progress": progress, "flags": flags})
        for hb in hbs:  # heartbeats whose job we could not name-match
            if id(hb) not in used and hb.get("state") != "finished":
                progress, flags = describe_hb(hb, t)
                rows.append({**base, "job": f"[{hb.get('job')}]", "status": "running",
                             "running": dur(t - ts(hb.get("hb_started"))), "progress": progress, "flags": flags})
    return rows


def table(rows, markdown=False):
    if not rows:
        return "No runs in progress or queued."
    cols = [("RUN", "run"), ("WORKFLOW", "workflow"), ("BRANCH", "branch"), ("JOB", "job"),
            ("RUNNING", "running"), ("PROGRESS", "progress"), ("FLAGS", "flags")]
    cells = [[(", ".join(r[k]) if isinstance(r[k], list) else str(r[k])) for _, k in cols] for r in rows]
    if markdown:
        out = ["| " + " | ".join(h for h, _ in cols) + " |", "|" + "---|" * len(cols)]
        for r, c in zip(rows, cells):
            c[0] = f"[{c[0]}]({r['url']})"
            out.append("| " + " | ".join(x.replace("|", "/") for x in c) + " |")
        return "\n".join(out)
    w = [max(len(h), *(len(c[i]) for c in cells)) for i, (h, _) in enumerate(cols)]
    w[3] = min(w[3], 34)
    fmt = lambda c: "  ".join((x if len(x) <= w[i] else x[:w[i] - 1] + "~").ljust(w[i]) for i, x in enumerate(c)).rstrip()
    return "\n".join([fmt([h for h, _ in cols]), fmt(["-" * x for x in w])] + [fmt(c) for c in cells])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("-R", "--repo", default=REPO)
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--watch", type=int, default=0, help="refresh every N seconds")
    a = ap.parse_args()
    while True:
        try:
            rows = collect(a.repo)
            if a.json:
                print(json.dumps(rows, indent=1))
            else:
                if a.watch:
                    print("\033[2J\033[H", end="")
                print(f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {a.repo}\n")
                print(table(rows, a.markdown))
        except Exception as e:  # noqa: BLE001
            print(f"error: {e}", file=sys.stderr)
            if not a.watch:
                sys.exit(1)
        if not a.watch:
            break
        time.sleep(a.watch)


if __name__ == "__main__":
    main()
