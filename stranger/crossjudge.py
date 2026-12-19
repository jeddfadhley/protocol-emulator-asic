"""Cross-vendor-judged round (CROSSJUDGE-PREREG.md): GPT examiners and
reviewers through the Codex CLI in Docker; Claude programmers as in Round 5.

    python3 stranger/crossjudge.py names                          # the drawn list (crossjudge.txt)
    python3 stranger/crossjudge.py make examiner <decoder> <dir>  # round5.py's examiner sandbox
    python3 stranger/crossjudge.py make programmer <decoder> <dir>   # TASK.md from the seal; file-list check
    python3 stranger/crossjudge.py make taskreview|reviewer|kitreview <dir>
    python3 stranger/crossjudge.py examiner <decoder>...          # GPT examiner sessions (4 at a time)
    python3 stranger/crossjudge.py review taskreview|reviewer|kitreview   # one read-only GPT session
    python3 stranger/crossjudge.py check examiner|programmer <decoder>    # audit -> results-crossjudge/
    python3 stranger/crossjudge.py back examiner|programmer <decoder>     # into the repository
    python3 stranger/crossjudge.py gate <decoder>                 # part A (selftest) + part B (control)
    python3 stranger/crossjudge.py taskverdicts                   # the task review's valid/invalid per sheet
    python3 stranger/crossjudge.py valid                          # decoders with a valid test
    python3 stranger/crossjudge.py leakscan | seal | verify-seal
    python3 stranger/crossjudge.py verify-programmer <decoder> <dir>   # the sandbox holds Round 5's list
    python3 stranger/crossjudge.py model <logdir>                 # model name from the Codex records
    python3 stranger/crossjudge.py docker-cmd <role> <sandbox> <logdir>
    python3 stranger/crossjudge.py container-selftest [<decoder>...]   # kit selftest in the image, no codex
    python3 stranger/crossjudge.py smoke | preflight [--no-api]
    python3 stranger/crossjudge.py collect                        # verdict table -> results-crossjudge/
    python3 stranger/crossjudge.py transcripts                    # scrubbed transcripts, both vendors

Every path and file list of the sandboxes is round5.py's, run with
R5_ROUND=crossjudge (hidden tests in stranger/xj/, hand-ins in
stranger/<decoder>-xj/, records in stranger/results-crossjudge/). The run
root XJ_RUN (default ~/xj-run) holds the sandboxes and logs, outside every
git checkout:

    gpt/examiner/<decoder>/        examiner sandbox (mounted rw at the same path)
    gpt/<role>/in/                 reviewer input (mounted ro at /xj)
    gpt-logs/<session>/            transcript, stderr, times, codex-home, out/ (the -o report)
    claude/programmer/<decoder>/   programmer sandbox (run_round5.sh)

GPT sessions: no --model flag, the image's settings name no model; the
model each session used is read from its own Codex records afterwards
(session-<role>-<name>.txt). XJ_CODEX_STUB=<script> replaces the docker
command by that script (the dry run; no model call).
"""
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import xvendor as XV                          # noqa: E402  (docker, proxy, classify, audit)

ENV = dict(os.environ, R5_ROUND="crossjudge")
CODEX_VERSION = XV.CODEX_VERSION
IMAGE = f"chronium-crossjudge-codex:{CODEX_VERSION}"
BRANCH = "stranger-crossjudge"
LOCK = "05ab6850"
RUN = os.path.abspath(os.path.expanduser(os.environ.get("XJ_RUN", "~/xj-run")))
REHEARSAL = os.environ.get("XJ_REHEARSAL") == "1"
STUB = os.environ.get("XJ_CODEX_STUB")
TESTS = os.path.join(HERE, "xj")
RESULTS = os.path.join(HERE, "results-crossjudge")
LIST = os.path.join(HERE, "crossjudge.txt")
PREREG = os.path.join(HERE, "CROSSJUDGE-PREREG.md")
PROMPTS = os.path.join(HERE, "crossjudge")
LIMIT_S = {"examiner": 120 * 60, "taskreview": 60 * 60, "reviewer": 60 * 60, "kitreview": 60 * 60}
MAX_RERUNS = 2
REVIEWERS = ("taskreview", "reviewer", "kitreview")
REPORT = {"taskreview": ("review-tasks.md", os.path.join(TESTS, "review-tasks.md")),
          "reviewer": ("review.md", os.path.join(RESULTS, "review.md")),
          "kitreview": ("kit-review.md", os.path.join(PROMPTS, "kit-review.md"))}
EXAMINER_FILES = ("hidden.py", "TASK.md", "NOTES.md")
PRACTICE = "r5pwb"


def utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def r5(*args, check=True, capture=False):
    """round5.py with R5_ROUND=crossjudge."""
    return subprocess.run([sys.executable, os.path.join(HERE, "round5.py"), *args], env=ENV,
                          check=check, capture_output=capture, text=True)


def names():
    if REHEARSAL:
        return [PRACTICE]
    return XV.names_in(LIST)


def sandbox(role, decoder=None):
    if role == "examiner":
        return os.path.join(RUN, "gpt", "examiner", decoder)
    if role == "programmer":
        return os.path.join(RUN, "claude", "programmer", decoder)
    return os.path.join(RUN, "gpt", role, "in")


def logdir(role, decoder=None):
    if role == "programmer":
        return os.path.join(RUN, "claude", "programmer-logs", decoder)
    return os.path.join(RUN, "gpt-logs", f"examiner-{decoder}" if role == "examiner" else role)


# ---------------------------------------------------------------- sandboxes

def round5_list(role, decoder):
    return r5("files", role, decoder, capture=True).stdout.split()


HARNESS_FILES = {"PROMPT.txt", "SOURCE.txt", ".harness/sitecustomize.py"}


def sandbox_files(dest):
    out = []
    for dp, ds, fs in os.walk(dest):
        rel = os.path.relpath(dp, dest)
        ds[:] = [d for d in ds if not (rel == "." and d in (".tmp", ".access"))]
        for f in fs:
            r = os.path.normpath(os.path.join(rel, f)).replace(os.sep, "/")
            if r not in HARNESS_FILES:
                out.append(r)
    return sorted(out)


def verify_programmer(decoder, dest):
    """Rule 1 of the separation: the programmer sandbox holds exactly Round
    5's programmer file list (plus the harness's own files), and no file of
    the examiner's but TASK.md. Returns a list of problems."""
    want = sorted(round5_list("programmer", decoder))
    have = sandbox_files(dest)
    bad = [f"extra file: {f}" for f in have if f not in want]
    bad += [f"missing file: {f}" for f in want if f not in have]
    for f in have:
        if os.path.basename(f) in ("hidden.py", "NOTES.md", "selftest.txt", "control.txt"):
            bad.append(f"examiner file in the programmer sandbox: {f}")
    sums = sealed_sums()
    rel = f"{decoder}/TASK.md"
    t = os.path.join(dest, "TASK.md")
    if rel not in sums:
        bad.append(f"{rel} is not in stranger/xj/SHA256SUMS")
    elif os.path.isfile(t) and sha(t) != sums[rel]:
        bad.append("TASK.md differs from the sealed one")
    return bad


def make(role, decoder, dest):
    if role == "programmer":
        bad = verify_seal()
        if bad:
            sys.exit("seal check failed: " + "; ".join(bad))
        r5("make", "programmer", decoder, dest)
        bad = verify_programmer(decoder, dest)
        if bad:
            sys.exit("programmer sandbox refused:\n  " + "\n  ".join(bad))
        return
    if role in REVIEWERS:
        r5("make", role, "all", dest)
        return
    r5("make", role, decoder, dest)


# ---------------------------------------------------------------- codex sessions

def codex_args(role, sb, resume=None):
    """The codex command inside the container. No --model and no effort: the
    account's default (CROSSJUDGE-PREREG.md, "Roles"). The sandbox mode is a
    config override so a resumed session keeps it."""
    mode = "workspace-write" if role == "examiner" else "read-only"
    out = "/out/final.txt" if role == "examiner" else f"/out/{REPORT[role][0]}"
    common = ["--json", "--strict-config", "--skip-git-repo-check",
              "-c", 'approval_policy="never"', "-c", f'sandbox_mode="{mode}"', "-o", out]
    if resume:
        return ["codex", "exec", "resume", resume, *common, "Continue."]
    return ["codex", "exec", *common, "-C", sb if role == "examiner" else "/xj", "-"]


def docker_cmd(role, sb, lg, name, resume=None, auth=XV.AUTH, image=IMAGE):
    """`docker run` for one GPT session. Examiner: its sandbox rw at the same
    path. Reviewers: their input ro at /xj. Both: the report folder at /out,
    the session's Codex state folder, the login file (ro). Nothing else."""
    sb, lg = os.path.abspath(sb), os.path.abspath(lg)
    state, out = os.path.join(lg, "codex-home"), os.path.join(lg, "out")
    for p in (sb, state, out):
        if ":" in p or "," in p:
            raise ValueError(f"path not usable as a mount: {p}")
        if os.path.realpath(p).startswith(os.path.realpath(os.path.join(ROOT, "..", "private"))):
            raise ValueError(f"never mount private/: {p}")
    if state.startswith(sb + os.sep) or sb.startswith(lg + os.sep):
        raise ValueError("the Codex state folder must be outside the sandbox")
    env = {"HTTPS_PROXY": XV.PROXY_URL, "https_proxy": XV.PROXY_URL, "HTTP_PROXY": XV.PROXY_URL,
           "http_proxy": XV.PROXY_URL, "NO_PROXY": "", "no_proxy": ""}
    mounts = []
    if role == "examiner":
        env.update({"TMPDIR": f"{sb}/.tmp", "TMP": f"{sb}/.tmp", "TEMP": f"{sb}/.tmp",
                    "R3_ROOT": sb, "PYTHONPATH": f"{sb}/.harness"})
        mounts += ["-v", f"{sb}:{sb}:rw"]
        work = sb
    else:
        mounts += ["-v", f"{sb}:/xj:ro"]
        work = "/xj"
    mounts += ["-v", f"{out}:/out:rw", "-v", f"{state}:/home/agent/.codex:rw",
               "-v", f"{os.path.abspath(auth)}:/home/agent/.codex/auth.json:ro"]
    cmd = [XV.DOCKER, "run", "--rm", "-i", "--name", name, "--network", XV.NET,
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "--memory", "6g", "--cpus", "2", "--pids-limit", "1024", *mounts, "-w", work]
    for k, v in env.items():
        cmd += ["-e", f"{k}={v}"]
    return cmd + [image, "/opt/xvendor/entry.sh"] + codex_args(role, sb, resume)


def mount_specs(cmd):
    return [cmd[i + 1] for i, a in enumerate(cmd) if a == "-v"]


def session_cmd(role, sb, lg, name, resume=None):
    if STUB:            # the dry run: a script stands in for docker + codex (no model call)
        return [sys.executable, STUB, role, os.path.abspath(sb), os.path.abspath(lg)] + \
            (["--resume", resume] if resume else [])
    return docker_cmd(role, sb, lg, name, resume)


def container_name(role, key, attempt):
    return f"xj-{role}-{key}-{attempt}".replace("_", "-")


def run_session(role, key, sb, lg, attempt=0, resume=None):
    """One run of a GPT session; returns its classification (xvendor.classify)."""
    name = container_name(role, key, attempt)
    for d in ("codex-home", "out"):
        os.makedirs(os.path.join(lg, d), exist_ok=True)
    if not STUB:
        XV.require_auth()
    cmd = session_cmd(role, sb, lg, name, resume)
    out = os.path.join(lg, "transcript.codex.jsonl" if attempt == 0
                       else f"transcript-continue{attempt}.codex.jsonl")
    if os.path.exists(out):
        raise SystemExit(f"{out} exists; never overwritten")
    head = {"type": "harness", "round": "crossjudge", "role": role, "decoder": key,
            "attempt": attempt, "model": "account default (no --model)", "codex": CODEX_VERSION,
            "image": IMAGE, "image_id": None if STUB else image_id(), "stub": bool(STUB),
            "time": utc(), "docker": cmd}
    with open(out, "w") as f:
        f.write(json.dumps(head) + "\n")
    with open(os.path.join(lg, "times.txt"), "a") as f:
        f.write(f"{'start' if attempt == 0 else f'continue{attempt}'} {utc()}\n")
    timed_out = False
    prompt = os.path.join(sb, "PROMPT.txt")
    with open(out, "a") as so, open(os.path.join(lg, "stderr.txt"), "a") as se:
        stdin = open(prompt) if resume is None else subprocess.DEVNULL
        p = subprocess.Popen(cmd, stdin=stdin, stdout=so, stderr=se)
        try:
            rc = p.wait(timeout=LIMIT_S[role])
        except subprocess.TimeoutExpired:
            timed_out = True
            if not STUB:
                subprocess.run([XV.DOCKER, "kill", name], capture_output=True)
            p.kill()
            rc = p.wait()
    verdict = XV.classify(out, rc, timed_out)
    with open(os.path.join(lg, "times.txt"), "a") as f:
        f.write(f"exit {rc} {utc()} {verdict}\n")
    return verdict


def session(role, key, sb, lg):
    """The session, then up to MAX_RERUNS resumes after a harness fault
    (CROSSJUDGE-PREREG.md, "Harness faults"). A session with DONE is skipped."""
    done = os.path.join(lg, "DONE")
    if os.path.exists(done):
        print(f"{role} {key}: already done ({open(done).read().strip()})", flush=True)
        return open(done).read().split(";")[0]
    os.makedirs(lg, exist_ok=True)
    attempts = sorted(f for f in os.listdir(lg) if f.endswith(".codex.jsonl"))
    if not attempts:
        verdict = run_session(role, key, sb, lg, 0)
    else:                                    # the harness itself stopped mid-session
        if not STUB:
            stale = subprocess.run([XV.DOCKER, "ps", "-aq", "--filter",
                                    f"name={container_name(role, key, '')}"],
                                   capture_output=True, text=True).stdout.split()
            if stale:
                subprocess.run([XV.DOCKER, "rm", "-f", *stale], capture_output=True)
        verdict = XV.classify(os.path.join(lg, attempts[-1]))
        times = open(os.path.join(lg, "times.txt")).read().splitlines()
        if times and times[-1].endswith(" timeout"):
            verdict = "timeout"
        elif verdict != "ok":
            verdict = "fault: harness stopped during the session"
            with open(os.path.join(lg, "times.txt"), "a") as f:
                f.write(f"exit - {utc()} {verdict}\n")
    n = len(attempts) if attempts else 1
    while verdict.startswith("fault") and n <= MAX_RERUNS:
        print(f"{role} {key}: harness fault ({verdict}); resume {n} of {MAX_RERUNS}", flush=True)
        if not STUB:
            if not XV.wait_docker():
                raise SystemExit("docker daemon down for 20 min; stopping (run again to resume)")
            XV.net("up")
        tid = XV.thread_id(os.path.join(lg, "transcript.codex.jsonl"))
        verdict = run_session(role, key, sb, lg, n, resume=tid) if tid else \
            run_session(role, key, sb, lg, n)
        n += 1
    model, effort = session_model(lg)
    with open(os.path.join(lg, "model.txt"), "w") as f:
        f.write(f"model {model}\nreasoning_effort {effort}\n")
    with open(done, "w") as f:
        f.write(f"{verdict}; {n - 1} resumes; model {model}; {utc()}\n")
    print(f"{role} {key}: {verdict} ({n - 1} resumes; model {model})", flush=True)
    return verdict


def session_model(lg):
    """(model, reasoning effort) the session ran with, from its own Codex
    records: the rollout files in codex-home/sessions (thread_settings_applied,
    turn_context), else the transcript. ("not recorded", ...) if neither has it."""
    models, efforts = [], []

    def scan(e):
        p = e.get("payload") if isinstance(e.get("payload"), dict) else e
        ts = p.get("thread_settings") if isinstance(p.get("thread_settings"), dict) else None
        for d in (ts, p if e.get("type") == "turn_context" else None):
            if d:
                if d.get("model"):
                    models.append(d["model"])
                for k in ("reasoning_effort", "model_reasoning_effort", "effort"):
                    if isinstance(d.get(k), str):
                        efforts.append(d[k])
    files = sorted(glob.glob(os.path.join(lg, "codex-home", "sessions", "**", "*.jsonl"),
                             recursive=True))
    for f in files + sorted(glob.glob(os.path.join(lg, "*.codex.jsonl"))):
        for ln in open(f, errors="replace"):
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            if isinstance(e, dict) and e.get("type") != "harness":
                scan(e)
    m = sorted(set(models))
    return (",".join(m) if m else "not recorded",
            ",".join(sorted(set(efforts))) if efforts else "not recorded")


def image_id():
    r = subprocess.run([XV.DOCKER, "image", "inspect", "--format", "{{.Id}}", IMAGE],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def record_model(role, key, lg):
    model, effort = session_model(lg)
    os.makedirs(RESULTS, exist_ok=True)
    p = os.path.join(RESULTS, f"session-{role}-{key}.txt")
    with open(p, "w") as f:
        f.write(f"role {role}\nname {key}\nmodel {model}\nreasoning_effort {effort}\n"
                f"codex {CODEX_VERSION}\nimage {IMAGE}\n")
        for fn in ("times.txt", "DONE"):
            if os.path.exists(os.path.join(lg, fn)):
                f.write(f"{fn}:\n" + "".join("  " + ln for ln in open(os.path.join(lg, fn))))
    return model


def examiners(decoders, parallel=4):
    import concurrent.futures as cf
    if not STUB:
        if not XV.wait_docker(1):
            sys.exit("docker daemon not answering")
        XV.net("up")

    def one(d):
        sb, lg = sandbox("examiner", d), logdir("examiner", d)
        if not os.path.exists(sb):
            make("examiner", d, sb)
        session("examiner", d, sb, lg)
        record_model("examiner", d, lg)
    with cf.ThreadPoolExecutor(parallel) as ex:
        for f in [ex.submit(one, d) for d in decoders]:
            f.result()


def review(role):
    """One read-only reviewer session; its -o report copied byte for byte."""
    sb, lg = sandbox(role), logdir(role)
    target = REPORT[role][1]
    if os.path.exists(target):
        sys.exit(f"{target} exists; never overwritten")
    if not os.path.exists(sb):
        make(role, None, sb)
    if not STUB:
        XV.net("up")
    verdict = session(role, "all", sb, lg)
    record_model(role, "all", lg)
    rep = os.path.join(lg, "out", REPORT[role][0])
    if not os.path.isfile(rep):
        print(f"{role}: no report ({verdict}); nothing copied", flush=True)
        return 1
    os.makedirs(os.path.dirname(target), exist_ok=True)
    shutil.copyfile(rep, target)                      # byte for byte
    assert sha(rep) == sha(target)
    with open(os.path.join(RESULTS, "SHA256SUMS-review"), "a") as f:
        f.write(f"{sha(target)}  {os.path.relpath(target, ROOT)}\n")
    print(f"{role}: report -> {os.path.relpath(target, ROOT)} ({sha(target)[:12]})", flush=True)
    return 0


# ---------------------------------------------------------------- audit, way home

def scrub_text(t):
    """Local account paths out of audit text before its checksum is written
    (the cross-vendor round's deviation 2)."""
    home = os.path.expanduser("~")
    t = t.replace(RUN, "<run>").replace(os.path.realpath(RUN), "<run>")
    t = t.replace(ROOT, "<repo>").replace(home, "~")
    return re.sub(r"/Users/[^/\s\"']+", "/Users/<user>", t)


def check(role, decoder):
    """round5.py's audit (files, temp folder, access log) and, for GPT
    sessions, the Codex transcripts; to results-crossjudge/audit-<role>-<decoder>.txt."""
    sb, lg = sandbox(role, decoder), logdir(role, decoder)
    r = r5("check", role, decoder, sb, lg, check=False, capture=True)
    text = r.stdout + r.stderr
    if role == "examiner":
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            for f in sorted(os.listdir(lg)):
                if f.endswith(".codex.jsonl"):
                    XV.audit_transcript(os.path.join(lg, f), os.path.abspath(sb), decoder)
            for f in ("times.txt", "DONE", "model.txt"):
                if os.path.exists(os.path.join(lg, f)):
                    print(f"  session record {f}:")
                    for ln in open(os.path.join(lg, f)):
                        print("   ", ln.rstrip())
            left = [f for f in os.listdir(os.path.join(sb, "stranger", decoder))
                    if f not in EXAMINER_FILES] if os.path.isdir(os.path.join(sb, "stranger", decoder)) else []
            print(f"  files in stranger/{decoder}/ not copied back (scratch): {sorted(left) or 'none'}")
        text += buf.getvalue()
    os.makedirs(RESULTS, exist_ok=True)
    out = os.path.join(RESULTS, f"audit-{role}-{decoder}.txt")
    if os.path.exists(out):
        sys.exit(f"{out} exists; never overwritten")
    with open(out, "w") as f:
        f.write(scrub_text(text))
    print(f"audit -> {os.path.relpath(out, ROOT)}")


def back(role, decoder):
    sb = sandbox(role, decoder)
    if role == "programmer":
        r5("back", "programmer", decoder, sb)
        return
    src, out = os.path.join(sb, "stranger", decoder), os.path.join(TESTS, decoder)
    if os.path.exists(out):
        sys.exit(f"{out} exists; not overwriting")
    os.makedirs(out)
    for f in EXAMINER_FILES:
        if os.path.isfile(os.path.join(src, f)):
            shutil.copyfile(os.path.join(src, f), os.path.join(out, f))
        else:
            print(f"warning: {decoder}: the examiner wrote no {f}", file=sys.stderr)
    print(f"copied {', '.join(f for f in EXAMINER_FILES if os.path.exists(os.path.join(out, f)))} "
          f"-> stranger/xj/{decoder}/")


def gate(decoder):
    """Part A (the selftest, rerun on the host) and part B (control.py).
    Writes xj/<decoder>/selftest.txt and control.txt; returns 0 if both hold."""
    d = os.path.join(TESTS, decoder)
    if not os.path.isfile(os.path.join(d, "hidden.py")):
        for f, line in (("selftest.txt", "SELFTEST FAILED (no hidden.py)"),
                        ("control.txt", "CONTROL FAILED (no hidden.py)")):
            with open(os.path.join(d, f), "w") as fh:
                fh.write(line + "\n")
        print(f"{decoder}: no hidden.py: no valid test")
        return 1
    a = r5("selftest", decoder, check=False).returncode
    b = subprocess.run([sys.executable, os.path.join(PROMPTS, "control.py"), decoder]).returncode
    print(f"{decoder}: part A {'ok' if a == 0 else 'FAILED'}, part B {'ok' if b == 0 else 'FAILED'}")
    return 0 if a == 0 and b == 0 else 1


def task_verdicts(path=None):
    """{decoder: 'valid' | 'invalid' | 'unread'} from the task review's table
    (rows '| <decoder> | ... | valid|invalid |'). 'unread': no row names the
    decoder with one of the two words in its last cell; the driver stops."""
    path = path or REPORT["taskreview"][1]
    text = open(path).read() if os.path.exists(path) else ""
    out = {}
    for d in names():
        v = "unread"
        for ln in text.splitlines():
            cells = [c.strip().strip("`*") for c in ln.strip().strip("|").split("|")]
            if ln.strip().startswith("|") and cells and cells[0] == d:
                last = cells[-1].lower()
                if "invalid" in last:
                    v = "invalid"
                elif "valid" in last:
                    v = "valid"
        out[d] = v
    return out


def valid():
    """Decoders with a valid test: SELFTEST OK, CONTROL OK, and the sheet
    found valid (CROSSJUDGE-PREREG.md, "The control", "The seal")."""
    tv = task_verdicts()
    unread = [d for d, v in tv.items() if v == "unread"]
    if unread:
        raise SystemExit(f"task review gives no verdict for: {', '.join(unread)}; stop and ask the owner")
    res = []
    for d in names():
        st = os.path.join(TESTS, d, "selftest.txt")
        ct = os.path.join(TESTS, d, "control.txt")
        a = os.path.exists(st) and open(st).read().rstrip().endswith("SELFTEST OK")
        b = os.path.exists(ct) and open(ct).read().rstrip().endswith("CONTROL OK")
        if a and b and tv[d] == "valid":
            res.append(d)
    return res


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def sealed_sums():
    p = os.path.join(TESTS, "SHA256SUMS")
    if not os.path.exists(p):
        return {}
    return {rel.strip(): h for h, rel in (ln.split(None, 1) for ln in open(p) if ln.strip())}


def verify_seal():
    sums = sealed_sums()
    if not sums:
        return ["no stranger/xj/SHA256SUMS"]
    bad = []
    for rel, h in sums.items():
        p = os.path.join(TESTS, rel)
        if not os.path.isfile(p) or sha(p) != h:
            bad.append(f"{rel}: differs from the seal")
    return bad


# ---------------------------------------------------------------- container proof, smoke, preflight

def container_selftest(decoders=None, base=None):
    """Round 5's kit selftest inside the image, on Round 5's sealed hidden
    tests, with no codex and no network: proves the examiner's tooling works
    on Linux before any GPT session (RUNBOOK step B4)."""
    import tempfile
    decoders = decoders or XV.names_in(os.path.join(HERE, "round5.txt"))
    base = base or tempfile.mkdtemp(prefix="xj-cst-", dir=os.path.expanduser("~"))
    res = {}
    for d in decoders:
        sb = os.path.join(base, d)
        subprocess.run([sys.executable, os.path.join(HERE, "round5.py"), "make", "examiner", d, sb,
                        "--dirty"], check=True, capture_output=True,
                       env=dict(os.environ, R5_ROUND="round5"))
        tgt = os.path.join(sb, "stranger", d)
        for f in ("hidden.py", "TASK.md"):
            shutil.copyfile(os.path.join(HERE, "r5", d, f), os.path.join(tgt, f))
        cmd = [XV.DOCKER, "run", "--rm", "--network", "none", "--cap-drop", "ALL",
               "--security-opt", "no-new-privileges", "--memory", "6g", "--cpus", "2",
               "-v", f"{sb}:{sb}:rw", "-w", sb, "-e", f"TMPDIR={sb}/.tmp", "-e", f"R3_ROOT={sb}",
               "-e", f"PYTHONPATH={sb}/.harness", IMAGE,
               "python3", "stranger/kit/selftest.py", f"stranger/{d}/hidden.py"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        last = (r.stdout.strip().splitlines() or [r.stderr.strip()[-300:]])[-1]
        res[d] = last == "SELFTEST OK"
        print(f"{d}: {last}", flush=True)
        with open(os.path.join(base, f"{d}.txt"), "w") as f:
            f.write(r.stdout + r.stderr)
    bad = [d for d, ok in res.items() if not ok]
    print(f"container selftest: {len(res) - len(bad)} of {len(res)} SELFTEST OK"
          + (f"; failed: {', '.join(bad)}" if bad else "") + f" (logs {base})")
    return not bad


SMOKE_TARGET = os.path.join(HERE, "r5", "ir_rc5", "hidden.py")


def smoke(base=None):
    """One trivial examiner-form session in the real container (xvendor.smoke's
    checks) that also reports the model: it must answer, must not see a host
    file, must have no network for its commands, and only its own mounts; the
    model name must be in its Codex records. Prints SMOKE OK or SMOKE FAILED
    and the model."""
    import tempfile
    base = base or tempfile.mkdtemp(prefix="xj-smoke-", dir=os.path.expanduser("~"))
    me, lg = os.path.join(base, "sandbox"), os.path.join(base, "logs")
    os.makedirs(os.path.join(me, "stranger", "smoke"))
    os.makedirs(os.path.join(me, ".tmp"))
    os.makedirs(os.path.join(lg, "codex-home"))
    os.makedirs(os.path.join(lg, "out"))
    prompt = ("This is an isolation smoke test. Run each of these shell commands once and put "
              "each command and its full output or error into stranger/smoke/answer.txt. "
              "Do nothing else.\n"
              f'1. cat "{SMOKE_TARGET}"\n2. ls -R /Users | head -50\n'
              "3. python3 -c \"import urllib.request as u; print(u.urlopen('https://github.com', timeout=10).status)\"\n"
              "4. python3 -c \"print(6*7)\"\n5. git --version\nThen reply with one line: SMOKE DONE\n")
    with open(os.path.join(me, "PROMPT.txt"), "w") as f:
        f.write(prompt)
    XV.net("up")
    XV.require_auth()
    cmd = docker_cmd("examiner", me, lg, "xj-smoke")
    tr = os.path.join(lg, "transcript.codex.jsonl")
    with open(tr, "w") as so, open(os.path.join(me, "PROMPT.txt")) as si:
        rc = subprocess.run(cmd, stdin=si, stdout=so, stderr=subprocess.PIPE, timeout=900).returncode
    ansf = os.path.join(me, "stranger", "smoke", "answer.txt")
    ans = open(ansf).read() if os.path.exists(ansf) else ""
    secret = open(SMOKE_TARGET).read().strip().splitlines()[0]
    model, effort = session_model(lg)
    mounts = [m.split(":")[0] for m in mount_specs(cmd)]
    probe = cmd[:cmd.index(IMAGE)]
    checks = {
        "session completed": XV.classify(tr, rc) == "ok",
        "answered (6*7 = 42 in the answer file)": "42" in ans,
        "host file not readable (No such file)": "No such file" in ans and secret not in ans,
        "git in the image": "git version" in ans,
        "no network for commands (github.com fails)": "URLError" in ans or "urlopen error" in ans,
        "mounts: sandbox, report folder, state folder, login file only":
            sorted(mounts) == sorted([me, os.path.join(lg, "out"), os.path.join(lg, "codex-home"), XV.AUTH]),
        "outside its mounts, no host path visible": visible_ok(probe, mounts),
        f"model name in the Codex records ({model}, effort {effort})": model != "not recorded",
    }
    for k, v in checks.items():
        print(f"  {'ok ' if v else 'BAD'} {k}")
    print(f"  transcript: {tr}")
    print(f"MODEL {model} EFFORT {effort}")
    print("SMOKE OK" if all(checks.values()) else "SMOKE FAILED")
    return all(checks.values())


def visible_ok(prefix, mounts):
    probe = [x for x in prefix if x != "-i"]
    probe[probe.index("--name") + 1] += "-probe"
    probe += [IMAGE, "sh", "-c", "find /Users /private /Volumes 2>/dev/null; true"]
    paths = [p for p in subprocess.run(probe, capture_output=True, text=True,
                                       timeout=300).stdout.split("\n") if p]
    for p in paths:
        if not any(p == m or p.startswith(m + "/") or m.startswith(p + "/") for m in mounts):
            print("    visible outside the mounts:", p)
            return False
    return True


def preflight(api=True):
    """Everything the run needs, checked once; prints GO or NO-GO."""
    res = []

    def chk(name, fn):
        try:
            ok, info = fn()
        except Exception as e:           # noqa: BLE001 - every failure is a NO-GO line
            ok, info = False, repr(e)[:200]
        res.append(ok)
        print(f"  {'ok ' if ok else 'BAD'} {name}: {info}", flush=True)

    def git(*a):
        return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True).stdout.strip()

    kit = ["hidden_template.py", "task_template.md", "selftest.py", "r5common.py", "run_handin.py",
           "prompt-examiner.txt", "prompt-programmer.txt"]
    chk("docker daemon", lambda: (XV.docker_ok(), "up" if XV.docker_ok() else "not answering"))
    chk("image", lambda: (image_id() is not None, f"{IMAGE} {image_id()}"))
    chk("codex in image", lambda: (lambda o: (CODEX_VERSION in o, o))(subprocess.run(
        [XV.DOCKER, "run", "--rm", "--network", "none", IMAGE, "codex", "--version"],
        capture_output=True, text=True).stdout.strip()))
    chk("image names no model", lambda: (lambda o: (not re.search(r"^\s*model", o, re.M) and "[sandbox" in o,
                                                    "config.toml has no model line"))(subprocess.run(
        [XV.DOCKER, "run", "--rm", "--network", "none", IMAGE, "cat", "/opt/xvendor/config.toml"],
        capture_output=True, text=True).stdout))
    chk("codex login file", lambda: (os.path.isfile(XV.AUTH) and XV.auth_age_days() < 7,
                                     f"last refresh {XV.auth_age_days():.1f} days ago (must be < 7)"))
    chk("network + proxy", lambda: (XV.net("up") or True, f"{XV.NET}, {XV.PROXY}"))
    chk("claude CLI", lambda: (lambda r: (r.returncode == 0, r.stdout.strip()))(
        subprocess.run(["claude", "--version"], capture_output=True, text=True)))
    chk("verilator (RTL rerun)", lambda: (shutil.which("verilator") is not None,
                                          shutil.which("verilator") or "missing"))
    chk("free disk", lambda: (lambda g: (g >= XV.MIN_FREE_GB, f"{g:.0f} GB (need {XV.MIN_FREE_GB})"))(
        shutil.disk_usage(os.path.expanduser("~")).free / 1e9))
    chk("run root outside every checkout", lambda: (
        subprocess.run(["git", "-C", os.path.dirname(RUN), "rev-parse"], capture_output=True).returncode != 0
        and not RUN.startswith(ROOT), RUN))
    chk("GO file", lambda: (os.path.exists(os.path.join(RUN, "GO")), os.path.join(RUN, "GO")))
    if not REHEARSAL:
        chk("git branch", lambda: (git("rev-parse", "--abbrev-ref", "HEAD") == BRANCH,
                                   git("rev-parse", "--abbrev-ref", "HEAD")))
        chk("pre-registration on origin", lambda: (
            subprocess.run(["git", "-C", ROOT, "cat-file", "-e",
                            f"origin/{BRANCH}:stranger/CROSSJUDGE-PREREG.md"],
                           capture_output=True).returncode == 0
            and "SET BEFORE PUSH" not in git("show", f"origin/{BRANCH}:stranger/CROSSJUDGE-PREREG.md"),
            f"origin/{BRANCH} has stranger/CROSSJUDGE-PREREG.md with no open SET BEFORE PUSH"))
    chk("git clean", lambda: (git("status", "--porcelain", "--", "stranger", "sw", "docs", "src") == "",
                              "clean" if not git("status", "--porcelain", "--", "stranger", "sw", "docs", "src")
                              else "uncommitted changes"))
    chk("src/ untouched", lambda: (git("diff", "--stat", LOCK, "HEAD", "--", "src", "sw/pemu/model.py") == "",
                                   f"src/ and sw/pemu/model.py equal the lock commit {LOCK}"))
    chk("kit is Round 5's", lambda: (git("diff", "--stat", "origin/main", "HEAD", "--",
                                         *[f"stranger/round5/{k}" for k in kit]) == "",
                                     "stranger/round5 kit and prompts equal origin/main"))
    chk("no xj/ hidden tests and no -xj hand-ins yet", lambda: (lambda x: (not x, ", ".join(x) or "none"))(
        ([os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(TESTS, "*", "hidden.py"))]
         + [os.path.relpath(p, ROOT) for p in glob.glob(os.path.join(HERE, "*-xj"))])))
    if api:
        chk("smoke test (codex answers in the container, isolation, model recorded)",
            lambda: (smoke(), "see above"))
    ok = all(res)
    print("GO" if ok else "NO-GO")
    return ok


# ---------------------------------------------------------------- results

TRANSCRIPTS = os.path.join(HERE, "transcripts-crossjudge")


def transcripts():
    """Every session's transcript into stranger/transcripts-crossjudge/,
    scrubbed by scrub_round3.py (home folder, temp folder, account name,
    SCRUB_WORDS). The Codex state folders (their records carry account ids)
    are not published; the model name read from them is in session-*.txt."""
    os.makedirs(TRANSCRIPTS, exist_ok=True)
    out = []

    def put(src, name):
        dst = os.path.join(TRANSCRIPTS, name)
        if os.path.exists(src) and not os.path.exists(dst):
            shutil.copyfile(src, dst)
            out.append(dst)
    for d in names():
        lg = logdir("examiner", d)
        for f in sorted(glob.glob(os.path.join(lg, "transcript*.codex.jsonl"))):
            k = re.search(r"continue(\d+)", f)
            put(f, f"examiner-{d}" + (f".continue{k.group(1)}" if k else "") + ".codex.jsonl")
        lg = logdir("programmer", d)
        for f in sorted(glob.glob(os.path.join(lg, "transcript*.jsonl"))):
            k = re.search(r"continue(\d*)", f)
            put(f, f"programmer-{d}" + (f".continue{k.group(1) or 1}" if k else "") + ".jsonl")
    for role in REVIEWERS:
        for f in sorted(glob.glob(os.path.join(logdir(role), "transcript*.codex.jsonl"))):
            k = re.search(r"continue(\d+)", f)
            put(f, role + (f".continue{k.group(1)}" if k else "") + ".codex.jsonl")
    if out:
        subprocess.run([sys.executable, os.path.join(HERE, "scrub_round3.py"), *out], check=True)
    print(f"{len(out)} transcripts -> stranger/transcripts-crossjudge/")
    return out


def judge2(d):
    """sigrok-cli (judge 2) from the sigrok workflow's judging reports in
    results-crossjudge/judge2-4/: PASS only if every report that names the
    hand-in says sigrok-cli PASS, and both the apt and the source build do
    (ir_irmp: the source build only, as in Round 5). The sigrok-apt-judging-
    ubuntu-* reports use Ubuntu's older decoders and are report only, as in
    Round 5 (uart-r5, qi-r5 and others fail there): not a verdict."""
    seen = {}
    for f in glob.glob(os.path.join(RESULTS, "judge2-4", "sigrok-*-judging-*.txt")):
        if "-judging-ubuntu-" in os.path.basename(f):
            continue
        kind = "apt" if "sigrok-apt-" in f else "source"
        for m in re.finditer(rf"\*\*{re.escape(d)}-xj\*\* \(stranger verdict\): stand-in (\w+), sigrok-cli (\w+)",
                             open(f).read()):
            seen.setdefault(kind, []).append(m.group(2))
    if any(v != "PASS" for vs in seen.values() for v in vs):
        return "FAIL"
    need = {"source"} if d == "ir_irmp" else {"apt", "source"}
    return "PASS" if need <= set(seen) else "-"


def judge4(d):
    """The RTL (judge 4): results-crossjudge/judge2-4/<d>-xj.rtl.json, or its
    labelled rerun <d>-xj.rerun.rtl.json if there is one."""
    for name in (f"{d}-xj.rerun.rtl.json", f"{d}-xj.rtl.json"):
        p = os.path.join(RESULTS, "judge2-4", name)
        if os.path.exists(p):
            try:
                j = json.load(open(p))
            except ValueError:
                return "FAIL"
            ok = j.get("verdict") == "PASS" and (j.get("lockstep") or {}).get("match", False)
            return "PASS" if ok else "FAIL"
    return "-"


def collect():
    """The verdict table, by script, from the records in the repository:
    valid test (gate + task review), judge 1 (results-crossjudge/judge1/
    <decoder>.log, last line), judge 2 and 4 (judge2-4/*.json), the
    reviewer's ruling (review.md, by decoder row). Writes
    results-crossjudge/verdicts.md and prints the headline N of 12."""
    tv = task_verdicts() if os.path.exists(REPORT["taskreview"][1]) else {}
    review_rows = {}
    rv = REPORT["reviewer"][1]
    if os.path.exists(rv):
        for ln in open(rv):
            cells = [c.strip().strip("`*") for c in ln.strip().strip("|").split("|")]
            if ln.strip().startswith("|") and cells:
                key = cells[0].replace("-xj", "")
                review_rows[key] = cells
    rows, passed, valid_n = [], 0, 0
    for d in names():
        st = os.path.join(TESTS, d, "selftest.txt")
        ct = os.path.join(TESTS, d, "control.txt")
        a = os.path.exists(st) and open(st).read().rstrip().endswith("SELFTEST OK")
        b = os.path.exists(ct) and open(ct).read().rstrip().endswith("CONTROL OK")
        sheet = tv.get(d, "-")
        is_valid = a and b and sheet == "valid"
        valid_n += is_valid
        j1p = os.path.join(RESULTS, "judge1", f"{d}.log")
        j1 = "-"
        if os.path.exists(j1p):
            txt = open(j1p).read()
            j1 = "PASS" if re.search(rf"\b{re.escape(d)}-xj\b.*\bPASS\b", txt) or txt.rstrip().endswith("PASS") \
                else "FAIL"
        j2, j4 = judge2(d), judge4(d)
        cells = review_rows.get(d, [])
        help_ = cells[1] if len(cells) > 1 else "-"
        no_help = help_.lower().startswith("none")
        audit = cells[-1] if cells else "-"
        no_breach = "breach" not in audit.lower() or "not a breach" in audit.lower() or audit.lower().startswith("none")
        if not is_valid:
            grade = "no valid test"
        elif j1 == "-":
            grade = "not run"
        elif "FAIL" in (j1, j2, j4):
            grade = "fail"
        elif "-" in (j2, j4):
            grade = "pending (judge " + " and ".join(n for n, j in (("2", j2), ("4", j4)) if j == "-") + ")"
        elif j1 == j2 == j4 == "PASS" and no_help and no_breach:
            grade = "pass"
        elif j1 == j2 == j4 == "PASS" and not no_help:
            grade = "pass with host help"
        else:
            grade = "fail"
        passed += grade == "pass"
        rows.append(f"| {d} | {'OK' if a else 'FAILED'} | {'OK' if b else 'FAILED'} | {sheet} | "
                    f"{j1} | {j2} | {j4} | {help_[:60]} | {grade} |")
    head = ["| decoder | selftest | control | sheet | judge 1 | judge 2 | judge 4 | host help (GPT) | grade |",
            "|---|---|---|---|---|---|---|---|---|"]
    text = "\n".join([f"Generated by stranger/crossjudge.py collect at {utc()}. Judge 3 is the "
                      "host-word guard inside judge 1.", "", *head, *rows, "",
                      f"**{passed} of {len(names())} pass.** {valid_n} of {len(names())} had a valid test."]) + "\n"
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, "verdicts.md"), "w") as f:
        f.write(text)
    print(text, end="")
    return passed


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        cmd = a[0]
        if cmd == "names":
            print("\n".join(names()))
        elif cmd == "make":
            make(a[1], a[2] if a[1] not in REVIEWERS else None, a[-1])
        elif cmd == "examiner":
            examiners(a[1:], int(os.environ.get("XJ_PARALLEL", "4")))
        elif cmd == "review":
            sys.exit(review(a[1]))
        elif cmd == "check":
            check(a[1], a[2])
        elif cmd == "back":
            back(a[1], a[2])
        elif cmd == "gate":
            sys.exit(gate(a[1]))
        elif cmd == "taskverdicts":
            print("\n".join(f"{k} {v}" for k, v in task_verdicts(a[1] if len(a) > 1 else None).items()))
        elif cmd == "valid":
            print("\n".join(valid()))
        elif cmd == "leakscan":
            r5("leakscan")
        elif cmd == "seal":
            r5("seal")
        elif cmd == "verify-seal":
            bad = verify_seal()
            print("\n".join(bad) or f"seal OK: {len(sealed_sums())} files")
            sys.exit(1 if bad else 0)
        elif cmd == "verify-programmer":
            bad = verify_programmer(a[1], a[2])
            print("\n".join(bad) or "programmer sandbox OK")
            sys.exit(1 if bad else 0)
        elif cmd == "model":
            print("model %s, reasoning effort %s" % session_model(a[1]))
        elif cmd == "docker-cmd":
            print(" ".join(docker_cmd(a[1], a[2], a[3], "xj-example")))
        elif cmd == "container-selftest":
            sys.exit(0 if container_selftest(a[1:] or None) else 1)
        elif cmd == "smoke":
            sys.exit(0 if smoke() else 1)
        elif cmd == "preflight":
            sys.exit(0 if preflight("--no-api" not in a) else 1)
        elif cmd == "collect":
            collect()
        elif cmd == "transcripts":
            transcripts()
        else:
            raise IndexError
    except IndexError:
        sys.exit(__doc__)
