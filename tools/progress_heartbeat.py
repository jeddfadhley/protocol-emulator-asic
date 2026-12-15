#!/usr/bin/env python3
"""Live progress heartbeat for a LibreLane layout job (gds-quick / gds-sweep / gds-split).

GitHub only serves a job's log once the job has finished, so a long layout run is a black box.
This script runs in the background next to LibreLane, and every --interval seconds it reads the
LibreLane console output and run directory and writes a one-line JSON status to the orphan
branch `progress` as progress/<run_id>-<job>.json (one file per job, so jobs never conflict).
tools/runs_status.py reads those files while the run is still going.

It must never break the job: every error is caught, logged to stderr and retried next tick.
Stdlib only, a few small API calls per tick.

  python3 tools/progress_heartbeat.py --job quick --run-dir runs/wokwi --console gds-console.log &
  ...LibreLane...
  kill $!; python3 tools/progress_heartbeat.py --job quick ... --once --final --rc $rc

Needs GH_TOKEN (the job token with `permissions: contents: write`), GITHUB_REPOSITORY and
GITHUB_RUN_ID, which Actions sets.
"""
import argparse
import base64
import json
import os
import re
import signal
import sys
import time
import urllib.error
import urllib.request

BRANCH = "progress"
RUNNING = re.compile(r"Running '([^']+)'")
STEPDIR = re.compile(r"'(?:[^']*/)?(\d+-[a-z0-9-]+)'")
ITER = re.compile(r"DRT-0195\]\s+Start (\d+)\w* (?:optimization )?iteration")
VIOL = re.compile(r"DRT-0199\]\s+Number of violations = (\d+)")
PCT = re.compile(r"Completing (\d+)% with (\d+) violations")
DONE = re.compile(r"DRT-0198\]|Complete detail routing")
TOTAL_ROW = re.compile(r"^Total\s+\d+\s+\d+\s+[\d.]+%\s+(\d+)\s*/\s*(\d+)\s*/\s*(\d+)")


def now():
    return time.time()


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def log(msg):
    print(f"[heartbeat {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


class Tail:
    """Reads only the bytes appended to a file since the last call."""

    def __init__(self):
        self.path, self.pos = None, 0

    def new_lines(self, path):
        if path != self.path:
            self.path, self.pos = path, 0
        try:
            size = os.path.getsize(path)
        except OSError:
            return []
        if size < self.pos:  # rewritten
            self.pos = 0
        with open(path, "rb") as f:
            f.seek(self.pos)
            data = f.read(size - self.pos)
        # keep a partial last line for next time
        cut = data.rfind(b"\n") + 1
        self.pos += cut
        return data[:cut].decode("utf-8", "replace").splitlines()


class Status:
    def __init__(self, a):
        self.a = a
        self.t0 = now()
        self.console = Tail()
        self.drt = Tail()
        self.step = None          # (name, dir)
        self.step_no = None
        self.step_started = None
        self.steps_seen = 0
        self.drt_dir = None
        self.drt_iter = None
        self.drt_iter_started = None
        self.drt_hist = []        # final violation count of each finished iteration
        self.drt_pct = None       # (pct, violations) inside the current iteration
        self.drt_done = False
        self.grt = None
        self.last_line = ""

    def _console_path(self):
        # flow.log is plain text; the console (rich) wraps "Running 'X' at\n 'runs/wokwi/NN-x'".
        for p in (os.path.join(self.a.run_dir, "flow.log"), self.a.console):
            if p and os.path.exists(p):
                return p
        return None

    def update(self):
        p = self._console_path()
        if p:
            lines = self.console.new_lines(p)
            for i, line in enumerate(lines):
                s = line.strip()
                if s:
                    self.last_line = s[:160]
                m = RUNNING.search(line)
                if m:
                    name = m.group(1)
                    md = STEPDIR.search(line[m.end():]) or (
                        STEPDIR.search(lines[i + 1]) if i + 1 < len(lines) else None)
                    d = md.group(1) if md else self._find_dir(name)
                    if (name, d) != self.step:
                        self.step = (name, d)
                        self.steps_seen += 1
                        self.step_started = now()
                        num = d.split("-", 1)[0]
                        self.step_no = int(num) if num.isdigit() else None
        if self.step and "DetailedRouting" in self.step[0]:
            d = os.path.join(self.a.run_dir, self.step[1])
            if d != self.drt_dir:
                self.drt_dir, self.drt_iter, self.drt_hist = d, None, []
                self.drt_pct, self.drt_done = None, False
            logs = [f for f in sorted(os.listdir(d)) if f.endswith(".log")] if os.path.isdir(d) else []
            if logs:
                for line in self.drt.new_lines(os.path.join(d, logs[0])):
                    m = ITER.search(line)
                    if m:
                        self.drt_iter = int(m.group(1))
                        self.drt_iter_started = now()
                        self.drt_pct = None
                        continue
                    m = VIOL.search(line)
                    if m:
                        self.drt_hist.append(int(m.group(1)))
                        continue
                    m = PCT.search(line)
                    if m:
                        self.drt_pct = (int(m.group(1)), int(m.group(2)))
                        continue
                    if DONE.search(line):
                        self.drt_done = True
        if self.grt is None:
            self.grt = self._grt_overflow()

    def _find_dir(self, name):
        """Newest run-dir entry NN-<step name> (when the log line did not give the path)."""
        want = "-" + name.lower().replace(".", "-")
        try:
            ds = [d for d in os.listdir(self.a.run_dir) if d.endswith(want) and d.split("-", 1)[0].isdigit()]
        except OSError:
            return ""
        return max(ds, key=lambda d: int(d.split("-", 1)[0])) if ds else ""

    def _grt_overflow(self):
        try:
            dirs = sorted(d for d in os.listdir(self.a.run_dir) if d.endswith("-openroad-globalrouting"))
        except OSError:
            return None
        if not dirs:
            return None
        d = os.path.join(self.a.run_dir, dirs[-1])
        for f in os.listdir(d):
            if f.endswith(".log"):
                with open(os.path.join(d, f), errors="replace") as fh:
                    for line in fh:
                        m = TOTAL_ROW.match(line)
                        if m:
                            return int(m.group(3))
        return None

    def record(self, state, rc=None):
        t = now()
        r = {
            "run_id": os.environ.get("GITHUB_RUN_ID"),
            "attempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
            "workflow": os.environ.get("GITHUB_WORKFLOW"),
            "job": self.a.job,
            "ref": os.environ.get("GITHUB_REF_NAME"),
            "sha": (os.environ.get("GITHUB_SHA") or "")[:9],
            "state": state,
            "t": iso(t),
            "hb_started": iso(self.t0),
            "elapsed_s": int(t - self.t0),
            "step_no": self.step_no,
            "step": self.step[0] if self.step else None,
            "step_started": iso(self.step_started) if self.step_started else None,
            "steps_run": self.steps_seen,
            "grt_overflow": self.grt,
        }
        if self.drt_dir:
            r.update({
                "drt_iter": self.drt_iter,
                "drt_iter_started": iso(self.drt_iter_started) if self.drt_iter_started else None,
                "drt_viol": self.drt_hist[-1] if self.drt_hist else None,
                "drt_hist": self.drt_hist[-12:],
                "drt_pct": list(self.drt_pct) if self.drt_pct else None,
                "drt_done": self.drt_done,
            })
        if rc is not None:
            r["rc"] = rc
        r["last_line"] = self.last_line
        return r


class Publisher:
    def __init__(self, repo, token, path):
        self.api = f"https://api.github.com/repos/{repo}"
        self.token = token
        self.path = path
        self.sha = None

    def _req(self, method, url, body=None):
        req = urllib.request.Request(url, method=method,
                                     data=json.dumps(body).encode() if body is not None else None)
        req.add_header("Authorization", f"Bearer {self.token}")
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("X-GitHub-Api-Version", "2022-11-28")
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read() or b"{}")

    def _fetch_sha(self):
        try:
            return self._req("GET", f"{self.api}/contents/{self.path}?ref={BRANCH}").get("sha")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    def _create_branch(self, content):
        """Create the orphan branch `progress` (a root commit holding just this file)."""
        tree = self._req("POST", f"{self.api}/git/trees", {"tree": [
            {"path": self.path, "mode": "100644", "type": "blob", "content": content}]})
        commit = self._req("POST", f"{self.api}/git/commits", {
            "message": "progress: live layout heartbeats [skip ci]", "tree": tree["sha"], "parents": []})
        self._req("POST", f"{self.api}/git/refs", {"ref": f"refs/heads/{BRANCH}", "sha": commit["sha"]})

    def put(self, record):
        content = json.dumps(record, separators=(",", ":")) + "\n"
        msg = f"heartbeat {record.get('job')} {record.get('step') or ''} [skip ci]"
        for attempt in range(4):
            body = {"message": msg, "branch": BRANCH,
                    "content": base64.b64encode(content.encode()).decode()}
            if self.sha:
                body["sha"] = self.sha
            try:
                out = self._req("PUT", f"{self.api}/contents/{self.path}", body)
                self.sha = out["content"]["sha"]
                return True
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "replace")[:200]
                if e.code == 404 and "ranch" in detail:
                    try:
                        self._create_branch(content)
                        self.sha = self._fetch_sha()
                        return True
                    except urllib.error.HTTPError as e2:
                        log(f"create branch: {e2.code}")  # another job won the race; retry the PUT
                elif e.code in (409, 422):
                    # The file changed under us (or we lost its sha): refetch it and try again.
                    try:
                        self.sha = self._fetch_sha()
                    except Exception as e3:  # noqa: BLE001
                        log(f"refetch sha: {e3}")
                else:
                    log(f"PUT {e.code}: {detail}")
            except Exception as e:  # noqa: BLE001
                log(f"PUT failed: {e}")
            time.sleep(2 + 3 * attempt)
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--job", required=True, help="job label, unique within the run")
    ap.add_argument("--run-dir", default="runs/wokwi")
    ap.add_argument("--console", default="", help="tee'd LibreLane console output")
    ap.add_argument("--interval", type=int, default=180)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--final", action="store_true", help="mark the record finished")
    ap.add_argument("--rc", default=None)
    ap.add_argument("--stop-file", default="",
                    help="when this file appears, publish a final record (rc = its contents) and exit")
    ap.add_argument("--dry-run", action="store_true", help="print records instead of publishing")
    a = ap.parse_args()

    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    run_id = os.environ.get("GITHUB_RUN_ID", "local")
    job = re.sub(r"[^A-Za-z0-9_.-]+", "_", a.job)[:60]
    pub = None
    if not a.dry_run:
        if not (repo and token):
            log("no GITHUB_REPOSITORY / GH_TOKEN: not publishing")
            a.dry_run = True
        else:
            pub = Publisher(repo, token, f"progress/{run_id}-{job}.json")

    st = Status(a)
    stop = {"flag": False}

    def on_term(*_):
        stop["flag"] = True
    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)

    while True:
        try:
            st.update()
            rec = st.record("finished" if a.final else "running", a.rc)
            if a.dry_run:
                print(json.dumps(rec), flush=True)
            elif pub.put(rec):
                log(f"published {rec['step']} drt={rec.get('drt_iter')}/{rec.get('drt_viol')}")
        except Exception as e:  # noqa: BLE001 - never fail the job
            log(f"tick failed: {e!r}")
        if a.once:
            return
        for _ in range(a.interval):
            if stop["flag"]:
                return
            if a.stop_file and os.path.exists(a.stop_file):
                try:
                    a.rc = open(a.stop_file).read().strip() or None
                except OSError:
                    pass
                a.final, a.once, a.stop_file = True, True, ""
                break
            time.sleep(1)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        log(f"fatal (ignored): {e!r}")
    sys.exit(0)
