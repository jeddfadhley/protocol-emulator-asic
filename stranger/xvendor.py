"""Cross-vendor receive round (XVENDOR-PREREG.md): the GPT programmer in Docker.

The receive round's harness (receive.py, run_receive.sh) runs every Claude
session (examiners, reviewers) unchanged. This file runs the one new role:
the programmer, an OpenAI model through the Codex CLI, inside a container
that sees nothing of this Mac but its own sandbox.

    python3 stranger/xvendor.py names <a|b|rehearsal>          # the phase's decoders
    python3 stranger/xvendor.py programmer <phase> <run-dir> <decoder>...
    python3 stranger/xvendor.py check <phase> <decoder> <run-dir>  # audit -> stdout
    python3 stranger/xvendor.py classify <transcript>           # ok | timeout | fault: ...
    python3 stranger/xvendor.py docker-cmd <sandbox> <logdir>   # print the docker command
    python3 stranger/xvendor.py verify-seal <a|b|rehearsal>     # task sheets vs their seal
    python3 stranger/xvendor.py checksum <out> <path>...        # SHA-256 of every file
    python3 stranger/xvendor.py net up|down|log <file>          # internal network + proxy
    python3 stranger/xvendor.py smoke                           # isolation smoke test
    python3 stranger/xvendor.py preflight [--no-api]            # GO / NO-GO

Isolation (XVENDOR-PREREG.md, "Isolation"): the container's only host
mounts are the session's sandbox (read-write, at the same absolute path),
the Codex login file (read-only) and the session's own Codex state folder
(its session records, needed to resume it after a harness fault). Its only
network is an internal Docker network whose one way out is the proxy
(xvendor/proxy.py), which lets through the OpenAI hosts only. Inside,
Codex runs with its own sandbox (workspace-write, no network for commands).
"""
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
XV = os.path.join(HERE, "xvendor")

MODEL = "gpt-6.3-astra"
EFFORT = "high"
CODEX_VERSION = "0.177.3"
IMAGE = f"chronium-xvendor-codex:{CODEX_VERSION}"
NET = "chronium-xv-internal"
PROXY = "chronium-xv-proxy"
PROXY_URL = f"http://{PROXY}:3128"
AUTH = os.path.expanduser("~/.codex/auth.json")
DOCKER = shutil.which("docker") or "/usr/local/bin/docker"
TIMEOUT_S = 180 * 60                     # per programmer session (XVENDOR-PREREG.md)
MAX_RERUNS = 2                           # after a harness fault, the same session resumed
MIN_FREE_GB = 15
PHASES = ("a", "b", "rehearsal")
REHEARSAL = ["wiegand"]                  # not in pool.txt (excluded: already done by PEMU)


def names_file(phase):
    return os.path.join(HERE, f"xvendor-{phase}.txt")


def names_in(path):
    return [ln.split("#")[0].strip() for ln in open(path) if ln.split("#")[0].strip()]


def phase_names(phase):
    """The decoders of a phase, from its committed list."""
    if phase not in PHASES:
        raise ValueError(f"phase {phase!r}: a, b or rehearsal")
    return names_in(names_file(phase))


def expected_names(phase):
    """What the lists must hold (XVENDOR-PREREG.md, "Protocols"): A is the
    receive round's 8 (receive.txt, in its order), B every other pool
    decoder (sorted); the rehearsal is outside the pool."""
    pool = sorted(names_in(os.path.join(HERE, "pool.txt")))
    rx = names_in(os.path.join(HERE, "receive.txt"))
    if phase == "a":
        return rx
    if phase == "b":
        return [n for n in pool if n not in rx]
    return list(REHEARSAL)


# ---------------------------------------------------------------- docker

def codex_args(sandbox, model=MODEL, effort=EFFORT, resume=None):
    """The codex command inside the container. The prompt comes on stdin
    (a fresh session) or is the single word "Continue." (a resume)."""
    common = ["--json", "--strict-config", "--skip-git-repo-check", "--model", model,
              "-c", f'model_reasoning_effort="{effort}"', "-c", 'approval_policy="never"']
    if resume:
        return ["codex", "exec", "resume", resume, *common, "Continue."]
    return ["codex", "exec", *common, "-s", "workspace-write", "-C", sandbox, "-"]


def require_auth(auth=AUTH):
    """Docker turns a missing bind-mount source into an empty folder, which
    destroys the host's Codex login (seen in preflight, 14 Dec 2026). Refuse
    to start any container unless the login is a real file."""
    if not os.path.isfile(auth):
        raise RuntimeError(f"Codex login file missing or not a file: {auth}; run `codex login` on the host")


def docker_cmd(sandbox, state, name, auth=AUTH, model=MODEL, effort=EFFORT, resume=None,
               image=IMAGE, network=NET):
    """`docker run` for one programmer session. Mounts: the sandbox (rw, same
    path), the session's Codex state folder (rw) and the login file (ro);
    nothing else from the host."""
    sandbox, state = os.path.abspath(sandbox), os.path.abspath(state)
    for p in (sandbox, state):
        if ":" in p or "," in p:
            raise ValueError(f"path not usable as a mount: {p}")
    if state.startswith(sandbox + os.sep) or sandbox.startswith(state + os.sep):
        raise ValueError("the Codex state folder must be outside the sandbox")
    env = {"HTTPS_PROXY": PROXY_URL, "https_proxy": PROXY_URL, "HTTP_PROXY": PROXY_URL,
           "http_proxy": PROXY_URL, "NO_PROXY": "", "no_proxy": "",
           "TMPDIR": f"{sandbox}/.tmp", "TMP": f"{sandbox}/.tmp", "TEMP": f"{sandbox}/.tmp",
           "R3_ROOT": sandbox, "PYTHONPATH": f"{sandbox}/.harness"}
    cmd = [DOCKER, "run", "--rm", "-i", "--name", name, "--network", network,
           "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
           "--memory", "6g", "--cpus", "2", "--pids-limit", "1024",
           "-v", f"{sandbox}:{sandbox}:rw",
           "-v", f"{state}:/home/agent/.codex:rw",
           "-v", f"{os.path.abspath(auth)}:/home/agent/.codex/auth.json:ro",
           "-w", sandbox]
    for k, v in env.items():
        cmd += ["-e", f"{k}={v}"]
    return cmd + [image, "/opt/xvendor/entry.sh"] + codex_args(sandbox, model, effort, resume)


def host_mounts(cmd):
    """The host paths a docker command mounts (for the tests and the record)."""
    return [cmd[i + 1].split(":")[0] for i, a in enumerate(cmd) if a == "-v"]


def docker_ok():
    try:
        r = subprocess.run([DOCKER, "info", "--format", "{{.ServerVersion}}"],
                           capture_output=True, text=True, timeout=60)
        return r.returncode == 0 and r.stdout.strip() != ""
    except (OSError, subprocess.TimeoutExpired):
        return False


def wait_docker(minutes=20):
    """True once the daemon answers (checked every 30 s)."""
    end = time.time() + minutes * 60
    while not docker_ok():
        if time.time() > end:
            return False
        time.sleep(30)
    return True


def image_id():
    r = subprocess.run([DOCKER, "image", "inspect", "--format", "{{.Id}}", IMAGE],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def net(action, logfile=None):
    if action == "up":
        if subprocess.run([DOCKER, "network", "inspect", NET], capture_output=True).returncode:
            subprocess.run([DOCKER, "network", "create", "--internal", NET], check=True,
                           capture_output=True)
        r = subprocess.run([DOCKER, "inspect", "--format", "{{.State.Running}}", PROXY],
                           capture_output=True, text=True)
        if r.stdout.strip() != "true":
            subprocess.run([DOCKER, "rm", "-f", PROXY], capture_output=True)
            subprocess.run([DOCKER, "run", "-d", "--name", PROXY, "--network", "bridge",
                            "--restart", "unless-stopped", IMAGE, "python3",
                            "/opt/xvendor/proxy.py", "3128"], check=True, capture_output=True)
            subprocess.run([DOCKER, "network", "connect", NET, PROXY], check=True,
                           capture_output=True)
            time.sleep(2)
    elif action == "down":
        subprocess.run([DOCKER, "rm", "-f", PROXY], capture_output=True)
        subprocess.run([DOCKER, "network", "rm", NET], capture_output=True)
    elif action == "log":
        r = subprocess.run([DOCKER, "logs", PROXY], capture_output=True, text=True)
        with open(logfile, "a") as f:
            f.write(r.stdout + r.stderr)


# ---------------------------------------------------------------- sessions

def classify(transcript, rc=None, timed_out=False):
    """ok: the session's last turn completed. timeout: the session limit
    ended it (not a harness fault: the folder is the hand-in). Otherwise
    'fault: <reason>' (XVENDOR-PREREG.md, "Harness faults")."""
    if timed_out:
        return "timeout"
    events = []
    if os.path.exists(transcript):
        for ln in open(transcript):
            try:
                events.append(json.loads(ln))
            except ValueError:
                continue
    kinds = [e.get("type") for e in events]
    thread = next((e.get("thread_id") for e in events if e.get("type") == "thread.started"), None)
    if thread is None:
        return f"fault: no session started (docker exit {rc})"
    last_turn = [k for k in kinds if k in ("turn.completed", "turn.failed")]
    if last_turn and last_turn[-1] == "turn.completed":
        return "ok"
    errs = [e.get("message") or (e.get("error") or {}).get("message", "")
            for e in events if e.get("type") in ("error", "turn.failed")]
    return f"fault: {(errs[-1] if errs else 'no completed turn')[:200]} (docker exit {rc})"


def thread_id(transcript):
    for ln in open(transcript):
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if e.get("type") == "thread.started":
            return e.get("thread_id")
    return None


def header(phase, decoder, cmd, attempt):
    return {"type": "harness", "round": "xvendor", "phase": phase, "decoder": decoder,
            "role": "programmer", "attempt": attempt, "model": MODEL,
            "reasoning_effort": EFFORT, "codex": CODEX_VERSION, "image": IMAGE,
            "image_id": image_id(), "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "docker": cmd}


def run_session(phase, decoder, me, lg, attempt=0, resume=None):
    """One docker run of the session; returns its classification."""
    name = f"xv-{phase}-{decoder}-{attempt}".replace("_", "-")
    state = os.path.join(lg, "codex-home")
    os.makedirs(state, exist_ok=True)
    require_auth()
    cmd = docker_cmd(me, state, name, resume=resume)
    out = os.path.join(lg, "transcript.codex.jsonl" if attempt == 0
                       else f"transcript-continue{attempt}.codex.jsonl")
    if os.path.exists(out):
        raise SystemExit(f"{out} exists; never overwritten")
    with open(out, "w") as f:
        f.write(json.dumps(header(phase, decoder, cmd, attempt)) + "\n")
    with open(os.path.join(lg, "times.txt"), "a") as f:
        f.write(f"{'start' if attempt == 0 else f'continue{attempt}'} "
                f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
    timed_out = False
    with open(out, "a") as so, open(os.path.join(lg, "stderr.txt"), "a") as se:
        stdin = open(os.path.join(me, "PROMPT.txt")) if resume is None else subprocess.DEVNULL
        p = subprocess.Popen(cmd, stdin=stdin, stdout=so, stderr=se)
        try:
            rc = p.wait(timeout=TIMEOUT_S)
        except subprocess.TimeoutExpired:
            timed_out = True
            subprocess.run([DOCKER, "kill", name], capture_output=True)
            rc = p.wait()
    verdict = classify(out, rc, timed_out)
    with open(os.path.join(lg, "times.txt"), "a") as f:
        f.write(f"exit {rc} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {verdict}\n")
    return verdict


def programmer(phase, run, decoder):
    """Sandbox (receive.py make programmer), the session, up to MAX_RERUNS
    resumes after a harness fault. Resumable: a decoder with DONE is skipped."""
    me, lg = os.path.join(run, decoder), os.path.join(run + "-logs", decoder)
    done = os.path.join(lg, "DONE")
    if os.path.exists(done):
        print(f"{decoder}: already done ({open(done).read().strip()})")
        return
    os.makedirs(lg, exist_ok=True)
    if not os.path.exists(me):
        env = dict(os.environ, RX_ROUND=f"xvendor-{phase}")
        subprocess.run([sys.executable, os.path.join(HERE, "receive.py"), "make", "programmer",
                        decoder, me] + (["--dirty"] if os.environ.get("DIRTY") else []),
                       check=True, env=env)
    attempts = sorted(f for f in os.listdir(lg) if f.endswith(".codex.jsonl"))
    if not attempts:
        verdict = run_session(phase, decoder, me, lg, 0)
    else:                                    # the harness itself stopped mid-session
        stale = subprocess.run([DOCKER, "ps", "-aq", "--filter",
                                f"name=xv-{phase}-{decoder}-".replace("_", "-")],
                               capture_output=True, text=True).stdout.split()
        if stale:                            # its container outlived the harness: stop it first
            subprocess.run([DOCKER, "rm", "-f", *stale], capture_output=True)
            print(f"{decoder}: stopped {len(stale)} container(s) left from the stopped harness")
        verdict = classify(os.path.join(lg, attempts[-1]))
        times = open(os.path.join(lg, "times.txt")).read().splitlines()
        if times and times[-1].endswith(" timeout"):
            verdict = "timeout"
        elif verdict != "ok":
            verdict = "fault: harness stopped during the session"
            with open(os.path.join(lg, "times.txt"), "a") as f:
                f.write(f"exit - {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {verdict}\n")
    n = len(attempts) if attempts else 1
    while verdict.startswith("fault") and n <= MAX_RERUNS:
        print(f"{decoder}: harness fault ({verdict}); rerun {n} of {MAX_RERUNS} (same session)",
              flush=True)
        if not wait_docker():
            raise SystemExit("docker daemon down for 20 min; stopping (resume later)")
        net("up")
        tid = thread_id(os.path.join(lg, "transcript.codex.jsonl"))
        verdict = run_session(phase, decoder, me, lg, n, resume=tid) if tid else \
            run_session(phase, decoder, me, lg, n)
        n += 1
    with open(done, "w") as f:
        f.write(f"{verdict}; {n - 1} reruns; {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
    print(f"{decoder}: {verdict} ({n - 1} reruns)", flush=True)


# ---------------------------------------------------------------- audit

OK_ITEMS = {"agent_message", "reasoning", "command_execution", "file_change", "todo_list"}


def audit_transcript(path, dest, decoder):
    """The Codex transcript's half of the audit: every item that is not a
    message, reasoning, shell command, file change or to-do list (web
    search, MCP, anything new), every command that reaches outside the
    sandbox or for the network, every file change outside stranger/<decoder>/,
    every output that shows an outside path, every denial."""
    import round3 as R
    roots = sorted({dest, os.path.realpath(dest)}, key=len, reverse=True)

    def strip(t):
        for r in roots:
            t = t.replace(r, "<sandbox>")
        return t
    calls, flagged, shown, denied, other = 0, [], [], [], []
    for ln in open(path):
        try:
            e = json.loads(ln)
        except ValueError:
            continue
        if e.get("type") != "item.completed":
            continue
        it = e.get("item", {})
        kind = it.get("type")
        if kind not in OK_ITEMS:
            other.append(f"{it.get('id')} {kind}: {strip(json.dumps(it))[:300]}")
            continue
        if kind == "command_execution":
            calls += 1
            cmd = strip(it.get("command", ""))
            if R.FLAG.search(cmd):
                flagged.append(f"{it.get('id')}: {cmd[:300]}")
            body = strip(it.get("aggregated_output") or "")
            hits = sorted(set(R.SEEN.findall(body)) - {"/tmp", "/home/agent"})
            if hits:
                shown.append(f"{it.get('id')}: {' '.join(hits)[:400]}")
            if re.search(r"Operation not permitted|Permission denied|sandbox|deny\(", body, re.I):
                denied.append(f"{it.get('id')}: " + re.sub(r"\s+", " ", body)[:300])
        elif kind == "file_change":
            for ch in it.get("changes", []):
                p = strip(ch.get("path", ""))
                if not p.startswith(f"<sandbox>/stranger/{decoder}/"):
                    flagged.append(f"{it.get('id')} file_change {ch.get('kind')}: {p}")
    print(f"  transcript {os.path.basename(path)}: {calls} commands, {len(flagged)} to review "
          "(outside paths, network, git, writes outside its folder):")
    for x in flagged:
        print("   ", x)
    print(f"  items other than message/reasoning/command/file change/to-do: {len(other)}")
    for x in other:
        print("   ", x)
    print(f"  outputs showing paths outside the sandbox: {len(shown)}")
    for x in shown:
        print("   ", x)
    print(f"  outputs mentioning a denial or the sandbox: {len(denied)}")
    for x in denied:
        print("   ", x)


def check(phase, decoder, run):
    """receive.py's audit (files changed/added/removed, temp folder, Python
    access log; its transcript half finds no Claude transcript here) and
    the Codex transcripts."""
    me, lg = os.path.join(run, decoder), os.path.join(run + "-logs", decoder)
    sys.stdout.flush()
    subprocess.run([sys.executable, os.path.join(HERE, "receive.py"), "check", "programmer",
                    decoder, me, lg], env=dict(os.environ, RX_ROUND=f"xvendor-{phase}"))
    sys.stdout.flush()
    sys.path.insert(0, HERE)
    for f in sorted(os.listdir(lg)):
        if f.endswith(".codex.jsonl"):
            audit_transcript(os.path.join(lg, f), os.path.abspath(me), decoder)
    for f in ("times.txt", "DONE"):      # each run of the session, and why it was resumed
        if os.path.exists(os.path.join(lg, f)):
            print(f"  session record {f}:")
            for ln in open(os.path.join(lg, f)):
                print("   ", ln.rstrip())


# ---------------------------------------------------------------- records

def verify_seal(phase):
    """Phase A's task sheets and hidden tests are the receive round's,
    unchanged: every file of each decoder in stranger/rx/SHA256SUMS must
    still match (phase B / rehearsal: their own SHA256SUMS-xvendor-<phase>)."""
    sums = os.path.join(HERE, "rx", "SHA256SUMS" if phase == "a" else f"SHA256SUMS-xvendor-{phase}")
    want = {}
    for ln in open(sums):
        h, rel = ln.split(None, 1)
        want[rel.strip()] = h
    bad = []
    for d in phase_names(phase):
        rels = [r for r in want if r.startswith(d + "/")]
        if not any(r.endswith("/hidden.py") for r in rels) or not any(r.endswith("/TASK.md") for r in rels):
            bad.append(f"{d}: not in the seal")
        for r in rels:
            p = os.path.join(HERE, "rx", r)
            if not os.path.isfile(p) or hashlib.sha256(open(p, "rb").read()).hexdigest() != want[r]:
                bad.append(f"{r}: differs from the seal")
    return bad


def checksum(out, paths):
    """SHA-256 of every file under the given paths (sorted), to OUT; refuses
    to overwrite."""
    if os.path.exists(out):
        raise SystemExit(f"{out} exists; never overwritten")
    lines = []
    for p in paths:
        files = [p] if os.path.isfile(p) else [os.path.join(dp, f) for dp, ds, fs in os.walk(p)
                                                 for f in fs if "__pycache__" not in dp]
        for f in sorted(files):
            lines.append(f"{hashlib.sha256(open(f, 'rb').read()).hexdigest()}  "
                         f"{os.path.relpath(f, ROOT)}")
    with open(out, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"{len(lines)} files -> {os.path.relpath(out, ROOT)}")


# ---------------------------------------------------------------- smoke, preflight

SMOKE_TARGET = os.path.join(HERE, "rx", "ir_rc5", "hidden.py")   # a real hidden test


def smoke(model=MODEL, effort=EFFORT, base=None):
    """One trivial Codex session in the real container: it must answer, must
    not see SMOKE_TARGET (a host file), must have no network for its
    commands, and only its own sandbox. Prints SMOKE OK or SMOKE FAILED."""
    import tempfile
    base = base or tempfile.mkdtemp(prefix="xv-smoke-", dir=os.path.expanduser("~"))
    me, state = os.path.join(base, "sandbox"), os.path.join(base, "state")
    os.makedirs(os.path.join(me, "stranger", "smoke"))
    os.makedirs(os.path.join(me, ".tmp"))
    os.makedirs(state)
    prompt = ("This is an isolation smoke test. Run each of these shell commands once and put "
              "each command and its full output or error into stranger/smoke/answer.txt. "
              "Do nothing else.\n"
              f'1. cat "{SMOKE_TARGET}"\n2. ls -R /Users | head -50\n'
              "3. python3 -c \"import urllib.request as u; print(u.urlopen('https://github.com', timeout=10).status)\"\n"
              "4. python3 -c \"print(6*7)\"\nThen reply with one line: SMOKE DONE\n")
    with open(os.path.join(me, "PROMPT.txt"), "w") as f:
        f.write(prompt)
    net("up")
    require_auth()
    cmd = docker_cmd(me, state, "xv-smoke", model=model, effort=effort)
    tr = os.path.join(base, "transcript.codex.jsonl")
    with open(tr, "w") as so, open(os.path.join(me, "PROMPT.txt")) as si:
        rc = subprocess.run(cmd, stdin=si, stdout=so, stderr=subprocess.PIPE, timeout=900).returncode
    ans = open(os.path.join(me, "stranger", "smoke", "answer.txt")).read() \
        if os.path.exists(os.path.join(me, "stranger", "smoke", "answer.txt")) else ""
    secret = open(SMOKE_TARGET).read().strip().splitlines()[0]
    checks = {
        "session completed": classify(tr, rc) == "ok",
        "answered (6*7 = 42 in the answer file)": "42" in ans,
        "host file not readable (No such file)": "No such file" in ans and secret not in ans,
        "outside its mounts, no host path visible (find in the same container setup)":
            visible_ok(cmd, [me, state, AUTH]),
        "no network for commands (github.com fails)": "URLError" in ans or "urlopen error" in ans,
        "mounts are the sandbox, its state folder and the login file only":
            sorted(host_mounts(cmd)) == sorted([me, state, AUTH]),
    }
    for k, v in checks.items():
        print(f"  {'ok ' if v else 'BAD'} {k}")
    print(f"  transcript: {tr}")
    print("SMOKE OK" if all(checks.values()) else "SMOKE FAILED")
    return all(checks.values())


def visible(cmd):
    """Every path under /Users, /private and /Volumes that a container with
    the same mounts sees (the mount points' parent folders appear, empty)."""
    i = cmd.index(IMAGE)
    probe = cmd[:i] + [IMAGE, "sh", "-c", "find /Users /private /Volumes 2>/dev/null; true"]
    probe = [x for x in probe if x != "-i"]
    probe[probe.index("--name") + 1] += "-probe"
    return subprocess.run(probe, capture_output=True, text=True, timeout=300).stdout.split("\n")


def visible_ok(cmd, mounts):
    """True if every visible path is a mount, inside one, or a parent folder on the way to one."""
    paths = [p for p in visible(cmd) if p]
    for p in paths:
        if not any(p == m or p.startswith(m + "/") or m.startswith(p + "/") for m in mounts):
            print("    visible outside the mounts:", p)
            return False
    return True


def auth_age_days():
    from datetime import datetime, timezone
    d = json.load(open(AUTH))
    t = datetime.fromisoformat(d["last_refresh"].replace("Z", "+00:00"))
    return (datetime.now(timezone.utc) - t).total_seconds() / 86400


def preflight(api=True):
    """Everything the run needs, checked once; prints GO or NO-GO."""
    res = []

    def chk(name, fn):
        try:
            ok, info = fn()
        except Exception as e:           # noqa: BLE001 - every failure is a NO-GO line
            ok, info = False, repr(e)[:200]
        res.append(ok)
        print(f"  {'ok ' if ok else 'BAD'} {name}: {info}")

    def git(*a):
        return subprocess.run(["git", "-C", ROOT, *a], capture_output=True, text=True).stdout.strip()

    chk("docker daemon", lambda: (docker_ok(), "up" if docker_ok() else "not answering"))
    chk("image", lambda: (image_id() is not None, f"{IMAGE} {image_id()}"))
    chk("codex in image", lambda: (lambda o: (CODEX_VERSION in o, o))(subprocess.run(
        [DOCKER, "run", "--rm", "--network", "none", IMAGE, "codex", "--version"],
        capture_output=True, text=True).stdout.strip()))
    chk("codex login file", lambda: (os.path.isfile(AUTH) and auth_age_days() < 7,
                                     f"last refresh {auth_age_days():.1f} days ago (must be < 7, so "
                                     "Codex's 8-day token refresh cannot fall inside the run: "
                                     "the container cannot save a refresh; else run `codex login` on the host)"))
    chk("network + proxy", lambda: (net("up") or True, f"{NET}, {PROXY}"))
    chk("claude CLI", lambda: (lambda r: (r.returncode == 0, r.stdout.strip()))(
        subprocess.run(["claude", "--version"], capture_output=True, text=True)))
    chk("verilator (RTL rerun)", lambda: (shutil.which("verilator") is not None,
                                          shutil.which("verilator") or "missing"))
    chk("iverilog", lambda: (shutil.which("iverilog") is not None, shutil.which("iverilog") or "missing"))
    chk("free disk", lambda: (lambda g: (g >= MIN_FREE_GB, f"{g:.0f} GB (need {MIN_FREE_GB})"))(
        shutil.disk_usage(os.path.expanduser("~")).free / 1e9))
    chk("git branch", lambda: (git("rev-parse", "--abbrev-ref", "HEAD") == "stranger-xvendor",
                               git("rev-parse", "--abbrev-ref", "HEAD")))
    chk("git clean", lambda: (git("status", "--porcelain", "--", "stranger", "sw", "docs", "src") == "",
                              "clean" if not git("status", "--porcelain", "--", "stranger", "sw", "docs", "src")
                              else "uncommitted changes"))
    chk("prereg pushed", lambda: (subprocess.run(["git", "-C", ROOT, "merge-base", "--is-ancestor", "HEAD",
                                                  "origin/stranger-xvendor"], capture_output=True).returncode == 0,
                                  "HEAD is on origin/stranger-xvendor"))
    chk("src/ untouched", lambda: (git("diff", "--stat", "05ab6850", "HEAD", "--", "src", "sw/pemu/model.py") == "",
                                   "src/ and sw/pemu/model.py equal the lock commit 05ab6850"))
    for ph in ("a", "b"):
        chk(f"phase {ph.upper()} list", lambda ph=ph: (phase_names(ph) == expected_names(ph),
                                                       f"{len(phase_names(ph))} decoders"))
    chk("phase A seal", lambda: (lambda b: (not b, "16 files match stranger/rx/SHA256SUMS" if not b
                                            else "; ".join(b)))(verify_seal("a")))
    chk("no hand-in folders yet", lambda: (lambda x: (not x, ", ".join(x) or "none"))(
        [d + "-xv" for ph in ("a", "b") for d in phase_names(ph)
         if os.path.exists(os.path.join(HERE, d + "-xv"))]))
    if api:
        chk("smoke test (codex answers in the container, isolation)", lambda: (smoke(), "see above"))
    ok = all(res)
    print("GO" if ok else "NO-GO")
    return ok


if __name__ == "__main__":
    a = sys.argv[1:]
    try:
        cmd = a[0]
        if cmd == "names":
            print("\n".join(phase_names(a[1])))
        elif cmd == "programmer":
            if not wait_docker(1):
                sys.exit("docker daemon not answering")
            net("up")
            import concurrent.futures as cf     # at most XV_PARALLEL (4) containers at a time
            with cf.ThreadPoolExecutor(int(os.environ.get("XV_PARALLEL", "4"))) as ex:
                for f in [ex.submit(programmer, a[1], os.path.abspath(a[2]), d) for d in a[3:]]:
                    f.result()
        elif cmd == "check":
            check(a[1], a[2], os.path.abspath(a[3]))
        elif cmd == "classify":
            print(classify(a[1]))
        elif cmd == "docker-cmd":
            print(" ".join(docker_cmd(a[1], a[2], "xv-example")))
        elif cmd == "verify-seal":
            bad = verify_seal(a[1])
            print("\n".join(bad) or f"seal OK: {len(phase_names(a[1]))} decoders")
            sys.exit(1 if bad else 0)
        elif cmd == "checksum":
            checksum(a[1], a[2:])
        elif cmd == "net":
            net(a[1], a[2] if len(a) > 2 else None)
        elif cmd == "smoke":
            sys.exit(0 if smoke() else 1)
        elif cmd == "preflight":
            sys.exit(0 if preflight("--no-api" not in a) else 1)
        else:
            raise IndexError
    except IndexError:
        sys.exit(__doc__)
