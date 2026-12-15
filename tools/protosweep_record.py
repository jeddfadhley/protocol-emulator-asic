#!/usr/bin/env python3
"""The coverage sweep's record run (sw/tests/SWEEP-PROTOCOLS.md), chained:
wait for the declared drand round after the seal push, run every variant on
the model, write the coverage report, run the controls, then commit and push
the results to branch `invented` (the push starts the RTL sample on CI).

    python3 tools/protosweep_record.py --pushed <unix time of the seal push> [-j 2]

Resumable: the beacon file and results.jsonl are reused when present."""
import argparse
import fcntl
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "stranger"))
sys.path.insert(0, HERE)
REC = os.path.join(ROOT, "sw", "tests", "sweep-protocols", "record")
TRAILER = ("\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
           "Claude-Session: https://claude.ai/code/session_01GLEURzYmoczv9m2cjHkL7x\n")


def log(*a):
    print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), *a, flush=True)


def git(*a):
    return subprocess.run(["git", "-C", ROOT, *a], check=True, capture_output=True, text=True).stdout


def commit_push(msg, paths):
    lk = open(os.path.join(os.path.expanduser("~"), ".invented-git.lock"), "w")
    fcntl.flock(lk, fcntl.LOCK_EX)
    try:
        import invented_driver as D
        D.scrub(paths)
        git("add", "--", *paths)
        if git("diff", "--cached", "--name-only").strip():
            git("commit", "-q", "-m", msg + TRAILER)
        for _ in range(5):
            r = subprocess.run(["git", "-C", ROOT, "push", "-q", "origin", "invented"],
                               capture_output=True, text=True)
            if r.returncode == 0:
                log("pushed", git("rev-parse", "HEAD").strip()[:12], msg)
                return
            log("push failed:", r.stderr.strip()[:200])
            time.sleep(60)
        raise SystemExit("push failed 5 times")
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pushed", type=int, required=True)
    ap.add_argument("-j", type=int, default=2)
    a = ap.parse_args()
    import invented as I
    import protosweep as P
    os.makedirs(REC, exist_ok=True)
    t = I.after(a.pushed, 600, 300)
    beacon = I.fetch_beacon(t, os.path.join(REC, "beacon.txt"), REC)
    log("beacon", beacon)
    count = 10000
    while True:                          # respect the shared load cap between chunks
        done = sum(1 for _ in open(os.path.join(REC, "results.jsonl"))) if os.path.exists(
            os.path.join(REC, "results.jsonl")) else 0
        if done >= count:
            break
        if os.getloadavg()[0] > I.MAXLOAD:
            log(f"load {os.getloadavg()[0]:.1f}: waiting")
            time.sleep(60)
            continue
        P.run(beacon, min(500, count - done), REC, a.j, first=done)   # chunks of 500 (in order)
    P.report(REC)
    P.controls(beacon, REC, 30)
    commit_push("Coverage sweep: record run, coverage report and controls (the push starts the "
                "RTL sample)", [os.path.relpath(REC, ROOT)])


if __name__ == "__main__":
    main()
