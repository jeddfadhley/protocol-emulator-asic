"""Cross-vendor-judged round (CROSSJUDGE-PREREG.md): the unattended driver.

    stranger/run_crossjudge.sh all          # X1..X5, resumes from its markers
    stranger/run_crossjudge.sh X1|X2|X3|X4|X5   # one step (if the ones before it are done)

Steps, each with a marker in $XJ_RUN/markers/ (a finished step or session is
never redone; nothing is overwritten):

  X1  GPT examiners (4 at a time, 2 h), audit, the three files back to stranger/xj/<decoder>/
  X2  part A (selftest) and part B (control) on the host, leak scan, GPT task-sheet
      review (read-only), seal (stranger/xj/SHA256SUMS), commit, PUSH, check on origin
  X3  Claude programmers for the decoders with a valid test (run_round5.sh, 4 at a
      time, 3 h, the sandbox file-list check before each), continue_round5.sh (2),
      audit, hand-ins back with their shim, commit, PUSH
  X4  proxy log, GPT hand-in rulings (read-only), commit, PUSH; the push time is kept
  X5  seed (first whole hour at least 60 min after X4's push, two relays), judge 1
      on every hand-in, the lists for judges 2 and 4, commit, PUSH

Stop rules, checked before every launch: nothing starts without $XJ_RUN/GO;
the driver waits while $XJ_RUN/PAUSE exists, while Docker is down, or while
the load average is above 12 (each pause logged with its UTC time); no new
step after Wed 23 Dec 2026 23:59 UTC. Running sessions are never killed for
these reasons. Log: $XJ_RUN/driver.log.

XJ_NOPUSH=1: commit locally, never push (the rehearsal and the dry run).
XJ_PROGRAMMER_STUB=1: instead of a Claude session, copy Round 5's hand-in for
the decoder into the sandbox (the dry run; no model call).
"""
import calendar
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import crossjudge as CJ                      # noqa: E402
import xvendor as XV                         # noqa: E402

RUN = CJ.RUN
MARK = os.path.join(RUN, "markers")
LOG = os.path.join(RUN, "driver.log")
GO, PAUSE = os.path.join(RUN, "GO"), os.path.join(RUN, "PAUSE")
DEADLINE = int(os.environ.get("XJ_DEADLINE") or calendar.timegm((2026, 12, 23, 23, 59, 0)))
MAX_LOAD = float(os.environ.get("XJ_MAX_LOAD", "12"))
NOPUSH = os.environ.get("XJ_NOPUSH") == "1"
PROG_STUB = os.environ.get("XJ_PROGRAMMER_STUB") == "1"
PROGRAMMER_MODEL = "claude-opus-5-5"
PROGRAMMER_LIMIT_S = 180 * 60
PARALLEL = int(os.environ.get("XJ_PARALLEL", "4"))
TRAILER = ("\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\n"
           "Claude-Session: https://claude.ai/code/session_01GLEURzLVNkysrWptbPVVd3")
STEPS = ["X1", "X2", "X3", "X4", "X5"]


def log(msg):
    os.makedirs(RUN, exist_ok=True)
    line = f"{CJ.utc()} {msg}"
    with open(LOG, "a") as f:
        f.write(line + "\n")
    print(line, flush=True)


def marker(step):
    return os.path.join(MARK, step)


def done(step):
    return os.path.exists(marker(step))


def mark(step, info=""):
    os.makedirs(MARK, exist_ok=True)
    with open(marker(step), "w") as f:
        f.write(f"{CJ.utc()} {info}\n")
    log(f"{step} done {info}")


# ---------------------------------------------------------------- stop rules

def docker_needed():
    return not CJ.STUB


def why_wait():
    """The reason to wait now, or None."""
    if os.path.exists(PAUSE):
        return "PAUSE file present"
    if docker_needed() and not XV.docker_ok():
        return "docker down"
    load = os.getloadavg()[0]
    if load > MAX_LOAD:
        return f"load average {load:.1f} above {MAX_LOAD:g}"
    return None


def before_launch(what, sleep=time.sleep, now=time.time):
    """Every stop rule, before one launch. Exits when the run must stop."""
    if not os.path.exists(GO):
        log(f"no {GO}: nothing starts (step 0, the owner's usage check, creates it)")
        raise SystemExit(3)
    if now() > DEADLINE:
        log(f"past the deadline {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(DEADLINE))}: "
            f"no new step ({what}); grade what exists")
        raise SystemExit(4)
    reason, since, docker_since = why_wait(), None, None
    while reason:
        if since is None:
            since = now()
            log(f"pause before {what}: {reason}")
        if reason == "docker down":
            docker_since = docker_since or now()
            if now() - docker_since > 20 * 60:
                log("docker down for 20 minutes: stopping (run the same command again to resume)")
                raise SystemExit(5)
        sleep(30)
        reason = why_wait()
    if since is not None:
        log(f"resume before {what} after {int(now() - since)} s")


# ---------------------------------------------------------------- git

def git(*a, check=True):
    return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True, check=check).stdout


def scrub(paths):
    """Organiser-made text files only (selftest and control records, audits,
    session records): the home folder and the run root become ~ and <run>.
    GPT's files and reports are never touched (CROSSJUDGE-PREREG.md, "Void")."""
    never = set(CJ.EXAMINER_FILES) | {v[0] for v in CJ.REPORT.values()} | {"SHA256SUMS", "SHA256SUMS-review"}
    for p in paths:
        p = os.path.join(ROOT, p)
        files = [p] if os.path.isfile(p) else [os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs]
        for f in files:
            if os.path.basename(f) in never or not f.endswith((".txt", ".log", ".md", ".json")):
                continue
            t = open(f, errors="surrogateescape").read()
            s = CJ.scrub_text(t)
            if s != t:
                with open(f, "w", errors="surrogateescape") as fh:
                    fh.write(s)


def commit_push(msg, paths):
    """Commit the paths; push to origin/<branch> unless XJ_NOPUSH. Returns
    the push time (unix) once the commit is on origin."""
    paths = [p for p in paths if os.path.exists(os.path.join(ROOT, p))]
    git("add", "--", *paths)
    if git("diff", "--cached", "--name-only").strip():
        git("commit", "-q", "-m", msg + TRAILER)
    head = git("rev-parse", "HEAD").strip()
    if NOPUSH:
        log(f"committed {head[:12]} (no push: XJ_NOPUSH)")
        return int(time.time())
    branch = git("rev-parse", "--abbrev-ref", "HEAD").strip()
    for attempt in range(5):
        r = subprocess.run(["git", "-C", ROOT, "push", "-q", "origin", branch], capture_output=True, text=True)
        if r.returncode == 0:
            break
        log(f"push failed ({r.stderr.strip()[:200]}); retry in 60 s")
        time.sleep(60)
    t = int(time.time())
    git("fetch", "-q", "origin", branch)
    if subprocess.run(["git", "-C", ROOT, "merge-base", "--is-ancestor", head, f"origin/{branch}"]).returncode:
        log(f"{head[:12]} is not on origin/{branch}: stopping")
        raise SystemExit(6)
    log(f"pushed {head[:12]} to origin/{branch} at {CJ.utc()}")
    return t


# ---------------------------------------------------------------- steps

def x1():
    import concurrent.futures as cf
    names = CJ.names()
    log(f"X1: {len(names)} examiners: {' '.join(names)}")
    if not CJ.STUB:
        XV.net("up")
    with cf.ThreadPoolExecutor(PARALLEL) as ex:
        futs = []
        for d in names:
            if os.path.exists(os.path.join(CJ.logdir("examiner", d), "DONE")):
                continue
            before_launch(f"examiner {d}")
            sb = CJ.sandbox("examiner", d)
            if not os.path.exists(sb):
                CJ.make("examiner", d, sb)
            futs.append(ex.submit(CJ.session, "examiner", d, sb, CJ.logdir("examiner", d)))
            log(f"examiner {d} started")
            time.sleep(0 if CJ.STUB else 5)
            while sum(not f.done() for f in futs) >= PARALLEL:
                time.sleep(1 if CJ.STUB else 30)
        for f in futs:
            f.result()
    for d in names:
        CJ.record_model("examiner", d, CJ.logdir("examiner", d))
        if not os.path.exists(os.path.join(CJ.RESULTS, f"audit-examiner-{d}.txt")):
            CJ.check("examiner", d)
        if not os.path.exists(os.path.join(CJ.TESTS, d)):
            CJ.back("examiner", d)
    mark("X1", " ".join(names))


def x2():
    names = CJ.names()
    for d in names:
        if not os.path.exists(os.path.join(CJ.TESTS, d, "control.txt")):
            CJ.gate(d)
    CJ.r5("leakscan")
    scrub(["stranger/xj", "stranger/results-crossjudge"])
    if not os.path.exists(CJ.REPORT["taskreview"][1]):
        before_launch("task-sheet review")
        CJ.review("taskreview")
    tv = CJ.task_verdicts()
    log("task review: " + ", ".join(f"{k} {v}" for k, v in tv.items()))
    if any(v == "unread" for v in tv.values()):
        log("the task review gives no verdict for some sheets: stopping before the seal; ask the owner")
        raise SystemExit(7)
    if not os.path.exists(os.path.join(CJ.TESTS, "SHA256SUMS")):
        CJ.r5("seal")
    v = CJ.valid()
    log(f"valid tests: {len(v)} of {len(names)}: {' '.join(v)}")
    commit_push(f"Crossjudge: the seal ({len(v)} of {len(names)} valid tests: {' '.join(v) or 'none'}). "
                "GPT examiners' hidden tests, sheets and notes, selftest and control records, the "
                "task-sheet review, audits [skip ci]",
                ["stranger/xj", "stranger/results-crossjudge"])
    mark("X2", " ".join(v))


def programmer_stub(d, me, lg):
    """The dry run's stand-in for a Claude programmer: Round 5's hand-in."""
    src = os.path.join(HERE, f"{d}-r5")
    os.makedirs(lg, exist_ok=True)
    out = os.path.join(me, "stranger", d)
    for f in os.listdir(src):
        if f != "attempt.py" and os.path.isfile(os.path.join(src, f)):
            shutil.copyfile(os.path.join(src, f), os.path.join(out, f))
    with open(os.path.join(lg, "times.txt"), "w") as f:
        f.write(f"start {CJ.utc()}\nexit 0 {CJ.utc()} (stub: Round 5's hand-in)\n")
    with open(os.path.join(lg, "transcript.jsonl"), "w") as f:
        f.write(json.dumps({"type": "result", "subtype": "success", "is_error": False,
                            "session_id": "stub", "result": "stub"}) + "\n")


def x3():
    v = [d for d in CJ.names() if d in open(marker("X2")).read().split()[1:]]
    run = os.path.join(RUN, "claude", "programmer")
    os.makedirs(run, exist_ok=True)
    todo = [d for d in v if not os.path.exists(os.path.join(run, d))]
    env = dict(os.environ, R5_ROUND="crossjudge", BATCH=str(PARALLEL),
               SANDBOX_CHECK=f"{sys.executable} {os.path.join(HERE, 'crossjudge.py')} verify-programmer",
               SESSION_LIMIT_S=str(PROGRAMMER_LIMIT_S))
    for k in range(0, len(todo), PARALLEL):
        batch = todo[k:k + PARALLEL]
        before_launch(f"programmers {' '.join(batch)}")
        if PROG_STUB:
            for d in batch:
                me = os.path.join(run, d)
                CJ.make("programmer", d, me)
                programmer_stub(d, me, CJ.logdir("programmer", d))
            continue
        log(f"programmers started: {' '.join(batch)}")
        r = subprocess.run([os.path.join(HERE, "run_round5.sh"), "programmer", run, PROGRAMMER_MODEL, *batch],
                           env=env, cwd=ROOT)
        log(f"programmers ended: {' '.join(batch)} (run_round5.sh exit {r.returncode})")
    if v and not PROG_STUB:
        before_launch("continue_round5.sh")
        subprocess.run([os.path.join(HERE, "continue_round5.sh"), run, PROGRAMMER_MODEL, *v],
                       env=dict(env, MAX_CONTINUES="2"), cwd=ROOT)
    for d in v:
        if not os.path.exists(os.path.join(CJ.RESULTS, f"audit-programmer-{d}.txt")):
            CJ.check("programmer", d)
        if not os.path.exists(os.path.join(HERE, f"{d}-xj")):
            CJ.back("programmer", d)
    scrub(["stranger/results-crossjudge"])
    commit_push(f"Crossjudge: the {len(v)} Claude hand-ins and their audits, before the rulings [skip ci]",
                [f"stranger/{d}-xj" for d in v] + ["stranger/results-crossjudge"])
    mark("X3", " ".join(v))


def x4():
    proxy = os.path.join(CJ.RESULTS, "proxy.log")
    if not CJ.STUB and not os.path.exists(proxy):
        XV.net("log", proxy)
    if not os.path.exists(CJ.REPORT["reviewer"][1]):
        before_launch("hand-in rulings")
        CJ.review("reviewer")
    scrub(["stranger/results-crossjudge"])
    t = commit_push("Crossjudge: the GPT hand-in rulings, byte for byte, before the seed [skip ci]",
                    ["stranger/results-crossjudge"])
    mark("X4", str(t))


def x5():
    v = open(marker("X3")).read().split()[1:]
    pushed = int(open(marker("X4")).read().split()[1])
    if CJ.REHEARSAL or NOPUSH:
        log("X5: no seed in a rehearsal or dry run: judged with 'dry-run'")
    else:
        before_launch("seed")
        r = subprocess.run([sys.executable, os.path.join(HERE, "fetch_crossjudge_beacon.py"), "seed",
                            str(pushed)], cwd=ROOT)
        if r.returncode:
            raise SystemExit("seed fetch failed")
    j1 = os.path.join(CJ.RESULTS, "judge1")
    os.makedirs(j1, exist_ok=True)
    for d in v:
        out = os.path.join(j1, f"{d}.log")
        if os.path.exists(out):
            continue
        env = dict(os.environ)
        if d == CJ.PRACTICE:
            env["PEMU_SIGROK_DIR"] = CJ.r5("practice-srd", capture=True).stdout.strip()
        r = subprocess.run([sys.executable, os.path.join(HERE, "judge.py"), f"{d}-xj"], cwd=ROOT,
                           capture_output=True, text=True, env=env)
        with open(out, "w") as f:
            f.write(r.stdout + r.stderr)
        log(f"judge 1 {d}-xj: {(r.stdout.strip().splitlines() or ['?'])[-1][:200]}")
    passes = [d for d in v if judge1_pass(os.path.join(j1, f"{d}.log"))]
    with open(os.path.join(CJ.RESULTS, "rtl-list.txt"), "w") as f:
        f.write("# Crossjudge judge 1 (model) passes: the hand-ins stranger-rtl.yaml set=round5 runs on the RTL\n"
                + "".join(f"{d}-xj\n" for d in passes))
    with open(os.path.join(CJ.RESULTS, "sigrok-shards.txt"), "w") as f:
        rest = [d for d in v if d != "ir_irmp"]           # ir_irmp: the workflow's irmp shard
        f.write("# Crossjudge judge 2: the hand-ins in the sigrok workflow's six export shards, "
                "round robin in run order (ir_irmp-xj: its irmp shard, -f irmp=ir_irmp-xj)\n"
                + "".join(f"s{k} " + " ".join(f"{d}-xj" for d in rest[k::6]) + "\n" for k in range(6)))
    CJ.transcripts()
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "crossjudge_sessions.py")], cwd=ROOT)
    scrub(["stranger/results-crossjudge"])
    commit_push(f"Crossjudge: the seed and judge 1 ({len(passes)} of {len(v)} hand-ins pass on the model) [skip ci]",
                ["stranger/beacon-crossjudge.txt", "stranger/results-crossjudge",
                 "stranger/transcripts-crossjudge", "stranger/CROSSJUDGE-SESSIONS.md"])
    CJ.collect()
    mark("X5", " ".join(passes))


def judge1_pass(path):
    t = open(path).read()
    last = [ln for ln in t.splitlines() if ln.strip()]
    return bool(last) and "PASS" in last[-1] and "FAIL" not in last[-1]


FUN = {"X1": x1, "X2": x2, "X3": x3, "X4": x4, "X5": x5}


def main(what):
    log(f"driver {what} (run {RUN}, branch {git('rev-parse', '--abbrev-ref', 'HEAD').strip()}"
        f"{', REHEARSAL' if CJ.REHEARSAL else ''}{', STUB' if CJ.STUB else ''}{', no push' if NOPUSH else ''})")
    steps = STEPS if what == "all" else [what]
    for s in steps:
        if done(s):
            continue
        k = STEPS.index(s)
        if k and not done(STEPS[k - 1]):
            log(f"{s}: {STEPS[k - 1]} is not done")
            raise SystemExit(2)
        FUN[s]()
    log("finished: " + " ".join(f"{s}{'' if done(s) else ' (open)'}" for s in STEPS))


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in STEPS + ["all"]:
        sys.exit(__doc__)
    main(sys.argv[1])
