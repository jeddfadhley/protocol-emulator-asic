"""Invented-protocols round (INVENTED-PREREG.md): the unattended driver.

    python3 stranger/invented_driver.py [--dry] [--until <phase>]

Runs the phases in order; each writes a marker in <run>/markers/ when done,
so a restart resumes where it stopped (a finished session is never redone,
no session output is overwritten). INV_DRY=1 (--dry): the off-record dry
run (family x00, stranger/inv-dryrun/, nothing pushed, seeds "dry-run").

  P1 inventors      P2 novelty review   P3 second decoders   P4 agreement
  P5 repairs        P6 pool seal (push) P7 draw + task sheets (push)
  P8 programmers    P9 hand-in review (push)   P10 seed, judging, controls (push)
"""
import json
import os
import re
import subprocess
import sys
import time

if "--dry" in sys.argv:
    os.environ["INV_DRY"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import invented as I                        # noqa: E402

ROOT = I.ROOT
MARK = os.path.join(I.RUN, "markers")
TRAILER = ("\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
           "Claude-Session: https://claude.ai/code/session_01GLEURzYmoczv9m2cjHkL7x")
BRANCH = "invented"


def git(*a, check=True):
    return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, check=check).stdout


def commit_push(msg, paths, push=True):
    """Commit the paths and push (the dry run commits nothing). Returns the
    push time (unix)."""
    if I.DRY:
        I.log(f"dry run: no commit ({msg.splitlines()[0]})")
        return int(time.time())
    import fcntl
    lk = open(os.path.join(os.path.expanduser("~"), ".invented-git.lock"), "w")
    fcntl.flock(lk, fcntl.LOCK_EX)              # the sweep's runner commits on this branch too
    try:
        return _commit_push(msg, paths, push)
    finally:
        fcntl.flock(lk, fcntl.LOCK_UN)


def scrub(paths):
    """No absolute home paths in committed files: the home folder becomes ~."""
    home = os.path.expanduser("~")
    for p in paths:
        p = os.path.join(ROOT, p)
        files = [p] if os.path.isfile(p) else [os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs]
        for f in files:
            if not f.endswith((".txt", ".md", ".json", ".jsonl", ".log", ".py", ".xml")) or os.path.getsize(f) > 50_000_000:
                continue
            try:
                t = open(f, encoding="utf-8").read()
            except (UnicodeDecodeError, OSError):
                continue
            if home in t:
                mode = os.stat(f).st_mode
                os.chmod(f, mode | 0o200)
                with open(f, "w", encoding="utf-8") as fh:
                    fh.write(t.replace(home, "~"))
                os.chmod(f, mode)


def _commit_push(msg, paths, push):
    scrub(paths)
    git("add", "--", *paths)
    if git("diff", "--cached", "--name-only").strip():
        git("commit", "-q", "-m", msg + TRAILER)
    if not push:
        return int(time.time())
    for k in range(5):
        r = subprocess.run(["git", "-C", ROOT, "push", "-q", "origin", BRANCH], capture_output=True, text=True)
        if r.returncode == 0:
            t = int(time.time())
            I.log(f"pushed {git('rev-parse', 'HEAD').strip()[:12]}: {msg.splitlines()[0]}")
            return t
        I.log(f"push failed ({r.stderr.strip()[:200]}); retry in 60 s")
        time.sleep(60)
    raise SystemExit("push failed 5 times")


def done(p):
    return os.path.exists(os.path.join(MARK, p))


def mark(p, text=""):
    os.makedirs(MARK, exist_ok=True)
    with open(os.path.join(MARK, p), "w") as f:
        f.write(f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {text}\n")


def drop(pid, why):
    I.set_status(pid, dropped=why)
    I.log(f"DROPPED {pid}: {why}")


def p1():
    fams = [f for f, _, _ in I.families()]
    I.parallel([lambda f=f: I.claude_session("inventor", f) for f in fams])
    for f in fams:
        I.audit("inventor", f)
        I.back_inventor(f)
        for pid in I.family_ids(f):
            if I.selftest(pid) != 0:
                drop(pid, "inventor's protocol does not pass the selftest (organiser rerun)")
            else:
                I.set_status(pid, selftest="ok")


def p2():
    I.claude_session("novelty", "all")
    I.audit("novelty", "all")
    src = os.path.join(I.RUN, "novelty", "all", "stranger", "all", "novelty.md")
    if not os.path.isfile(src):
        raise SystemExit("novelty review wrote no novelty.md: stopping (harness)")
    out = os.path.join(I.INV, "novelty.md")
    with open(out, "w") as f:
        f.write(open(src).read())
    seen = set()
    for ln in open(out):
        m = re.match(r"\s*`?VERDICT\s+(\S+)\s+(NOVEL|NEAR-COPY)", ln)
        if m:
            pid, v = m.group(1), m.group(2)
            seen.add(pid)
            I.set_status(pid, novelty=v)
            if v == "NEAR-COPY":
                drop(pid, "novelty review: near-copy of a known protocol")
    for pid in I.all_pids():
        if I.in_pool(pid) and pid not in seen:
            I.set_status(pid, novelty="no verdict line (kept: the rule drops only a NEAR-COPY verdict)")


def p3():
    fams = [f for f, _, _ in I.families() if I.decoder2_pids(f)]
    I.parallel([lambda f=f: I.claude_session("decoder2", f) for f in fams])
    for f in fams:
        I.audit("decoder2", f)
        I.back_decoder2(f)


def p4():
    for pid in I.all_pids():
        if not I.in_pool(pid):
            continue
        ok = os.path.isfile(os.path.join(I.INV, pid, "dec2.py")) and I.agree(pid)
        I.set_status(pid, agree1="AGREE" if ok else "DISAGREE")


def p5():
    """One repair per protocol (INVENTED-PREREG.md, "Agreement")."""
    st = I.status()
    need = [p for p in I.all_pids() if I.in_pool(p) and st.get(p, {}).get("agree1") == "DISAGREE"]
    if not need:
        return
    fams = sorted({p[:-1] for p in need})

    def repair(f):
        pids = [p for p in need if p[:-1] == f]
        me = os.path.join(I.RUN, "inventor", f)
        reports = []
        for pid in pids:
            lines = open(os.path.join(I.INV, pid, "agree.txt")).read().splitlines()
            badl = [ln for ln in lines if ln.startswith("BAD")]
            dst = os.path.join(me, "stranger", f, pid, "disagreements.txt")
            with open(dst, "w") as fh:
                fh.write("\n".join(lines) + "\n")
            reports.append(f"{pid}: {len(badl)} case(s); the first ones:\n" + "\n".join(
                "  " + x[:400] for x in badl[:8]))
        text = open(os.path.join(I.PROMPTS, "repair.txt")).read().replace(
            "{reports}", "\n\n".join(reports)).replace("{work}", f)
        v = I.claude_session("inventor", f, extra_prompt=text, tag="-repair")
        I.audit("inventor", f, tag="-repair")
        for pid in pids:
            # keep the first version; copy the repaired one back
            src = os.path.join(me, "stranger", f, pid)
            v1 = os.path.join(I.INV, pid + ".v1")
            if not os.path.exists(v1):
                os.rename(os.path.join(I.INV, pid), v1)
            import shutil
            shutil.copytree(src, os.path.join(I.INV, pid), ignore=I.IGNORE)
            if I.selftest(pid) != 0:
                drop(pid, "repaired protocol does not pass the selftest")
                continue
            I.claude_session("decoder2", pid + "-r")
            I.audit("decoder2", pid + "-r")
            I.back_decoder2(pid + "-r")
            ok = os.path.isfile(os.path.join(I.INV, pid, "dec2.py")) and I.agree(pid)
            I.set_status(pid, agree2="AGREE" if ok else "DISAGREE", repaired=v)
            if not ok:
                drop(pid, "the two decoders still disagree after the one repair")
    I.parallel([lambda f=f: repair(f) for f in fams])


def p6():
    """The pool seal: SHA-256 of every eligible protocol's files (SPEC.md,
    ref.py, dec2.py, the selftest and agreement records), pushed before the
    draw. Only the hashes and ids are published here: which protocols are
    held out is not known yet."""
    pool = [p for p in I.all_pids() if I.in_pool(p)]
    with open(os.path.join(I.INV, "POOL.txt"), "w") as f:
        f.write("# eligible protocols (selftest, novelty and agreement passed); the draw picks "
                "at most 30 (INVENTED-PREREG.md)\n" + "\n".join(pool) + "\n")
    I.seal("pool", [os.path.join(I.INV, p) for p in pool])
    t = commit_push(f"Invented round: pool sealed, {len(pool)} eligible protocols (hashes only), "
                    "before the draw [skip ci]",
                    [os.path.relpath(os.path.join(I.INV, f), ROOT) for f in
                     ("POOL.txt", "SHA256SUMS-pool", "STATUS.json")] + ["stranger/INVENTED-DEVIATIONS.md"])
    with open(os.path.join(MARK, "pool-pushed-at"), "w") as f:
        f.write(f"{t}\n")


def p7():
    import shutil
    if I.DRY:
        beacon = "dry-run"
    else:
        t0 = int(open(os.path.join(MARK, "pool-pushed-at")).read())
        t = I.after(t0, 600, 300)
        beacon = I.fetch_beacon(t, os.path.join(I.INVD, "beacon-draw.txt"), I.RESULTS)
    dr = I.make_draw(beacon)
    # the held-out reserve leaves the repository (kept privately, hashes published)
    res = os.path.join(I.RUN, "reserve")
    os.makedirs(res, exist_ok=True)
    private_fams = {p[:-1] for p in dr["reserve"]}
    for p in dr["reserve"]:
        if os.path.isdir(os.path.join(I.INV, p)) and not os.path.exists(os.path.join(res, p)):
            shutil.move(os.path.join(I.INV, p), os.path.join(res, p))
    for f in os.listdir(I.INV):
        if f.endswith("-NOTES.md") and f.split("-")[0].replace("-r", "") in private_fams:
            shutil.move(os.path.join(I.INV, f), os.path.join(res, f))
    nov = os.path.join(I.INV, "novelty.md")
    if os.path.exists(nov):
        lines = [ln for ln in open(nov) if re.match(r"\s*`?VERDICT\s+(\S+)", ln)
                 and re.match(r"\s*`?VERDICT\s+(\S+)", ln).group(1) not in dr["reserve"]]
        with open(os.path.join(I.INV, "novelty-verdicts.txt"), "w") as f:
            f.write("".join(lines))
        shutil.move(nov, os.path.join(res, "novelty.md"))
    I.make_tasks()
    I.seal("tasks", [os.path.join(I.INV, p, "TASK.md") for p in dr["entered"]])
    I.deviation("P7", f"draw: {len(dr['entered'])} entered, {len(dr['reserve'])} held out "
                      f"(of {len(dr['eligible'])} eligible); beacon {beacon}")
    commit_push("Invented round: the draw (which protocols enter, directions), the entered "
                "protocols and task sheets, before any programmer [skip ci]",
                [os.path.relpath(I.INV, ROOT), "stranger/invented", os.path.relpath(I.RESULTS, ROOT),
                 "stranger/INVENTED-DEVIATIONS.md"])


def p8():
    hs = I.draw()["handins"]
    jobs = []
    for h in hs:
        if h["vendor"] == "gpt":
            jobs.append(lambda n=h["name"]: I.codex_session(n))
        else:
            jobs.append(lambda n=h["name"]: I.claude_session("programmer", n))
    I.parallel(jobs)
    if any(h["vendor"] == "gpt" for h in hs):
        X = I._xv()
        X.net("log", os.path.join(I.RESULTS, "audit-proxy-programmer.txt"))
    for h in hs:
        I.audit("programmer", h["name"])
        if not os.path.exists(I.handin_dir(h["name"])):
            I.back_programmer(h["name"])


def p9():
    I.claude_session("reviewer", "all")
    I.audit("reviewer", "all")
    src = os.path.join(I.RUN, "reviewer", "all", "stranger", "all", "review.md")
    if os.path.isfile(src):
        with open(os.path.join(I.RESULTS, "review.md"), "w") as f:
            f.write(open(src).read())
    paths = [os.path.relpath(I.RESULTS, ROOT), os.path.relpath(I.INV, ROOT),
             "stranger/INVENTED-DEVIATIONS.md"] + \
        [os.path.relpath(I.handin_dir(h["name"]), ROOT) for h in I.draw()["handins"]
         if os.path.isdir(I.handin_dir(h["name"]))]
    t = commit_push("Invented round: every hand-in, audit and the hand-in review, before the seed "
                    "[skip ci]", paths)
    with open(os.path.join(MARK, "review-pushed-at"), "w") as f:
        f.write(f"{t}\n")


def p10():
    if not I.DRY:
        t0 = int(open(os.path.join(MARK, "review-pushed-at")).read())
        I.fetch_beacon(I.after(t0, 1800, 900), os.path.join(I.INVD, "beacon-seed.txt"), I.RESULTS)
    I.judge()
    I.controls()
    I.table()
    commit_push("Invented round: the seed, model verdicts, controls and table (the push starts "
                "the RTL reruns)", [os.path.relpath(I.RESULTS, ROOT), "stranger/invented",
                                    "stranger/INVENTED-DEVIATIONS.md"])


PHASES = [("P1", p1), ("P2", p2), ("P3", p3), ("P4", p4), ("P5", p5), ("P6", p6), ("P7", p7),
          ("P8", p8), ("P9", p9), ("P10", p10)]


def main():
    until = sys.argv[sys.argv.index("--until") + 1] if "--until" in sys.argv else None
    if not I.DRY and git("rev-parse", "--abbrev-ref", "HEAD").strip() != BRANCH:
        raise SystemExit(f"not on {BRANCH}")
    os.makedirs(MARK, exist_ok=True)
    log = subprocess.Popen(["/usr/bin/log", "stream", "--style", "ndjson", "--predicate",
                            'sender == "Sandbox" AND eventMessage CONTAINS " deny"'],
                           stdout=open(os.path.join(I.RUN, "sandbox-denials.ndjson"), "a"),
                           stderr=subprocess.DEVNULL)
    try:
        for name, fn in PHASES:
            if done(name):
                continue
            I.log(f"phase {name} starts")
            I.current_phase[0] = name
            fn()
            I.deviation(name, None)
            mark(name)
            I.log(f"phase {name} done")
            if name == until:
                break
    finally:
        log.terminate()


if __name__ == "__main__":
    main()
