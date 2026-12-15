"""Invented-protocols round (INVENTED-PREREG.md): sandboxes, sessions, audit,
agreement, draw, judging. The isolation, access log and audit are the
receive round's (round3.py, receive.py); the GPT programmer runs in the
cross-vendor round's container (xvendor.py), on its own network and proxy.

    python3 stranger/invented.py families
    python3 stranger/invented.py phase <name> [--dry]          # one driver phase (see PHASES)
    python3 stranger/invented.py make <role> <name> <dir> [--dirty]
    python3 stranger/invented.py files <role> <name>
    python3 stranger/invented.py selftest <pid>                # -> stranger/inv/<pid>/selftest.txt
    python3 stranger/invented.py agree <pid>                   # -> stranger/inv/<pid>/agree.txt
    python3 stranger/invented.py draw                          # -> stranger/invented/draw.txt
    python3 stranger/invented.py judge [<pid>...]              # model verdicts -> stranger/results-invented/
    python3 stranger/invented.py controls [<pid>...]           # negative controls
    python3 stranger/invented.py table                         # the results table

Roles and what each gets (and nothing else):
  inventor    ENVELOPE.md, kit/ (invcommon, selftest, templates); writes
              stranger/<fid>/<fid>a/, <fid>b/ (SPEC.md, ref.py) and NOTES.md
  decoder2    kit/ (dec_template, dec_check) and the family's SPEC.md files;
              writes stranger/<work>/<pid>/dec2.py and NOTES.md
  novelty     every SPEC.md, families.txt, ENVELOPE.md; writes novelty.md
  programmer  TASK.md (template + SPEC.md), the manual, sw/pemu (six modules
              and the reduced periph.py), the runner for its direction
  reviewer    every hand-in, its TASK.md, the audits, the pre-registration
"""
import glob
import hashlib
import json
import os
import random
import re
import shutil
import site
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
INVD = os.path.join(HERE, "invented")
KIT = os.path.join(INVD, "kit")
PROMPTS = os.path.join(INVD, "prompts")
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, HERE)
sys.path.insert(0, KIT)
sys.path.insert(0, INVD)
import round3 as R                            # noqa: E402  (isolation, access log, audit)
import invcommon as C                         # noqa: E402

DRY = os.environ.get("INV_DRY") == "1"
INV = os.path.join(HERE, "inv-dryrun" if DRY else "inv")            # protocols
RESULTS = os.path.join(HERE, "results-invented-dryrun" if DRY else "results-invented")
SUFFIX = "-invdry" if DRY else "-inv"                               # hand-ins: stranger/<pid><SUFFIX>/
RUN = os.path.expanduser(os.environ.get("INV_RUN", "~/stranger-inv-dry" if DRY else "~/stranger-inv"))
MODEL = "claude-opus-5-5"
TIMEOUT = {"inventor": 7200, "decoder2": 3600, "novelty": 3600, "programmer": 10800,
           "reviewer": 3600, "repair": 3600}
MAX_RESUMES = 2
PARALLEL = int(os.environ.get("INV_PARALLEL", "2"))
MAXLOAD = float(os.environ.get("INV_MAXLOAD", "12"))
DRY_FAMILY = ("x00", "dry run", "a one-wire protocol of your own design, any kind (this is a "
              "dry run of the harness)")
PROGRAMMER_PEMU = ["__init__.py", "asm.py", "bench.py", "host.py", "hostapi.py", "model.py"]
COPIED = ["docs/isa.md", "docs/programming.md", "sw/pemu", "stranger/invented",
          "stranger/receive", "stranger/invented.py", "stranger/round3.py"]
_lock = threading.Lock()


current_phase = ["-"]
DEVIATIONS = os.path.join(HERE, "INVENTED-DEVIATIONS-dryrun.md" if DRY else "INVENTED-DEVIATIONS.md")


def deviation(phase, text):
    """The per-phase deviations log (INVENTED-DEVIATIONS.md): every
    harness fault, resume, timeout and the draw, as they happen; text None
    closes the phase ("no deviation" if nothing was written)."""
    with _lock:
        body = open(DEVIATIONS).read() if os.path.exists(DEVIATIONS) else (
            "# Invented-protocols round: deviations log, per phase\n\n"
            "Written by the driver as events happen (harness faults, resumes, session time\n"
            "limits, drops are in STATUS.json); entries by hand are marked (by hand).\n")
        head = f"\n## {phase}\n"
        if text is None:
            if head not in body:
                body += head + "\nNo deviation.\n"
        else:
            if head not in body:
                body += head + "\n"
            body += f"- {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {text}\n"
        with open(DEVIATIONS, "w") as f:
            f.write(body)


def log(*a):
    with _lock:
        print(time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), *a, flush=True)


def families():
    if DRY:
        return [DRY_FAMILY]
    out = []
    for ln in open(os.path.join(INVD, "families.txt")):
        if ln.strip() and not ln.startswith("#"):
            fid, short, text = [x.strip() for x in ln.split("|", 2)]
            out.append((fid, short, text))
    return out


def family_ids(fid):
    return [fid + "a", fid + "b"]


def all_pids():
    return [p for f, _, _ in families() for p in family_ids(f)]


def _git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True,
                          check=True).stdout


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def _walk(src, prefix):
    out = {}
    for dirpath, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            if name.endswith(".pyc") or name == ".DS_Store":
                continue
            full = os.path.join(dirpath, name)
            out[prefix + "/" + os.path.relpath(full, src).replace(os.sep, "/")] = full
    return out


# ------------------------------------------------------------------ status files

def status_path():
    return os.path.join(INV, "STATUS.json")


def status():
    p = status_path()
    return json.load(open(p)) if os.path.exists(p) else {}


def set_status(pid, **kw):
    st = status()
    st.setdefault(pid, {}).update(kw)
    os.makedirs(INV, exist_ok=True)
    with open(status_path(), "w") as f:
        json.dump(st, f, indent=1, sort_keys=True)


def in_pool(pid):
    """A protocol is in the pool unless something dropped it."""
    return not status().get(pid, {}).get("dropped")


def draw():
    p = os.path.join(INVD, "draw-dryrun.json" if DRY else "draw.json")
    return json.load(open(p)) if os.path.exists(p) else {}


# ------------------------------------------------------------------ sandboxes

def periph_reduced():
    import receive as RCV
    return RCV.periph_reduced()


def sources(role, name):
    """sandbox path -> the file it is a copy of (None: generated periph.py;
    a str starting with 'TEXT:' is written as is)."""
    out = {}
    if role == "inventor":
        out["ENVELOPE.md"] = os.path.join(KIT, "ENVELOPE.md")
        for f in ("invcommon.py", "selftest.py", "proto_template.py", "spec_template.md"):
            out[f"kit/{f}"] = os.path.join(KIT, f)
    elif role == "decoder2":
        for f in ("dec_template.py", "dec_check.py"):
            out[f"kit/{f}"] = os.path.join(KIT, f)
        for pid in decoder2_pids(name):
            out[f"stranger/{name}/{pid}/SPEC.md"] = os.path.join(INV, pid, "SPEC.md")
    elif role == "novelty":
        for pid in all_pids():
            if os.path.isfile(os.path.join(INV, pid, "SPEC.md")) and in_pool(pid):
                out[f"stranger/all/specs/{pid}/SPEC.md"] = os.path.join(INV, pid, "SPEC.md")
        out["stranger/all/families.txt"] = os.path.join(INVD, "families.txt")
        out["stranger/all/ENVELOPE.md"] = os.path.join(KIT, "ENVELOPE.md")
    elif role == "programmer":
        out["docs/isa.md"] = os.path.join(ROOT, "docs", "isa.md")
        out["docs/programming.md"] = os.path.join(ROOT, "docs", "programming.md")
        for f in PROGRAMMER_PEMU:
            out[f"sw/pemu/{f}"] = os.path.join(ROOT, "sw", "pemu", f)
        out["sw/pemu/periph.py"] = None
        name = pid_of(name)
        d = draw()["direction"][name]
        if d == "tx":
            out["stranger/kit/txcommon.py"] = os.path.join(KIT, "txcommon.py")
            out["stranger/kit/run_tx.py"] = os.path.join(KIT, "run_tx.py")
        else:
            out["stranger/kit/rxcommon.py"] = os.path.join(HERE, "receive", "rxcommon.py")
            out["stranger/kit/run_receive.py"] = os.path.join(HERE, "receive", "run_receive.py")
        out["TASK.md"] = os.path.join(INV, name, "TASK.md")
    elif role == "reviewer":
        for h in draw().get("handins", []):
            hd = handin_dir(h["name"])
            if os.path.isdir(hd):
                for k, v in _walk(hd, f"stranger/all/handins/{h['name']}").items():
                    if not k.endswith("/attempt.py"):
                        out[k] = v
                out[f"stranger/all/tasks/{h['pid']}/TASK.md"] = os.path.join(INV, h["pid"], "TASK.md")
        for f in sorted(glob.glob(os.path.join(RESULTS, "audit-*.txt"))):
            out[f"stranger/all/audits/{os.path.basename(f)}"] = f
        out["stranger/all/INVENTED-PREREG.md"] = os.path.join(HERE, "INVENTED-PREREG.md")
    else:
        raise ValueError(role)
    return out


def decoder2_pids(name):
    """A decoder2 session: name <fid> (the family's pool protocols) or
    <pid>-r (one repaired protocol)."""
    if name.endswith("-r"):
        return [name[:-2]]
    return [p for p in family_ids(name) if in_pool(p) and os.path.isfile(os.path.join(INV, p, "SPEC.md"))]


def prompt(role, name):
    if role == "inventor":
        fam = {f: (s, t) for f, s, t in families()}[name]
        ids = family_ids(name)
        text = open(os.path.join(PROMPTS, "inventor.txt")).read()
        return (text.replace("{count}", "one" if len(ids) == 1 else "two")
                .replace("{family}", f"{name}, {fam[0]}").replace("{family_text}", fam[1])
                .replace("{pair_note}", "" if len(ids) == 1 else
                         "\nThe two protocols must differ from each other in substance (not one\n"
                         "protocol at two speeds or with two field sizes).\n")
                .replace("{folders}", " and ".join(f"stranger/{name}/{p}/" for p in ids))
                .replace("{work}", name))
    if role == "decoder2":
        pids = decoder2_pids(name)
        return (open(os.path.join(PROMPTS, "decoder2.txt")).read()
                .replace("{specs}", ", ".join(f"stranger/{name}/{p}/SPEC.md" for p in pids))
                .replace("{work}", name))
    if role == "programmer":
        pid = pid_of(name)
        d = draw()["direction"][pid]
        return open(os.path.join(PROMPTS, f"programmer-{d}.txt")).read().replace("{pid}", pid)
    return open(os.path.join(PROMPTS, f"{role}.txt")).read()


def pid_of(hid):
    """A programmer session or hand-in name '<pid>-<vendor>' -> pid."""
    return hid.rsplit("-", 1)[0] if hid.endswith(("-claude", "-gpt")) else hid


def handin_dir(hid):
    pid, vendor = hid.rsplit("-", 1)
    return os.path.join(HERE, f"{pid}{SUFFIX}-{vendor}")


def work_dir(role, name):
    return {"inventor": name, "decoder2": name, "programmer": pid_of(name)}.get(role, "all")


def make(role, name, dest, dirty=False):
    st = _git("status", "--porcelain", "--", *COPIED)
    if st.strip() and not dirty:
        sys.exit("uncommitted changes in what the sandbox copies:\n" + st)
    head = _git("rev-parse", "HEAD").strip()
    if os.path.exists(dest):
        sys.exit(f"{dest} exists; give a new directory")
    dest = os.path.abspath(dest)
    if dest.startswith(ROOT + os.sep):
        sys.exit("the sandbox must be outside the repository")
    src = sources(role, name)
    for rel, path in src.items():
        out = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if path is None:
            with open(out, "w") as f:
                f.write(periph_reduced())
        else:
            shutil.copy2(path, out)
    w = work_dir(role, name)
    os.makedirs(os.path.join(dest, "stranger", w), exist_ok=True)
    if role == "inventor":
        for p in family_ids(name):
            os.makedirs(os.path.join(dest, "stranger", w, p), exist_ok=True)
    if role == "decoder2":
        for p in decoder2_pids(name):
            os.makedirs(os.path.join(dest, "stranger", w, p), exist_ok=True)
    for d in (".tmp", ".access", ".harness"):
        os.makedirs(os.path.join(dest, d))
    with open(os.path.join(dest, ".harness", "sitecustomize.py"), "w") as f:
        f.write(R.SITECUSTOMIZE)
    with open(os.path.join(dest, "PROMPT.txt"), "w") as f:
        f.write(prompt(role, name))
    for rel in src:
        os.chmod(os.path.join(dest, rel), 0o444)
    os.chmod(os.path.join(dest, ".harness", "sitecustomize.py"), 0o444)
    with open(os.path.join(dest, "SOURCE.txt"), "w") as f:
        f.write(f"invented-protocols round {role} {name}\ncommit {head}"
                f"{' + uncommitted changes (dry run)' if st.strip() else ''}\n")
    log(f"{role} sandbox for {name}: {dest} ({len(src)} files, {head[:12]})")


def check(role, name, dest, logdir):
    """round3.py's audit against this role's files; own folder stranger/<work>/."""
    src = sources(role, name)
    if role == "programmer":
        os.makedirs(logdir, exist_ok=True)
        ref = os.path.join(logdir, "periph-reference.py")
        with open(ref, "w") as f:
            f.write(periph_reduced())
        src["sw/pemu/periph.py"] = ref
    R.sources = lambda proto: src
    print(f"[invented round {role} {name}]")
    R.check(work_dir(role, name), dest, logdir)
    # the read-only files inside the own folder (decoder2's SPEC.md) are not
    # covered by round3's check: compare them here
    for rel, path in src.items():
        p = os.path.join(dest, rel)
        if rel.startswith(f"stranger/{work_dir(role, name)}/") and path and \
                (not os.path.isfile(p) or sha(p) != sha(path)):
            print(f"  CHANGED read-only file in its folder: {rel}")
    for t in sorted(glob.glob(os.path.join(logdir, "*.codex.jsonl"))):
        import xvendor as X
        X.audit_transcript(t, os.path.abspath(dest), work_dir(role, name))
    for f in sorted(glob.glob(os.path.join(logdir, "transcript-*.jsonl"))):
        print(f"  also ran: {os.path.basename(f)} (audited by the same rules below)")
        R.sources = lambda proto: src
        tmp = os.path.join(logdir, ".audit-tmp")
        os.makedirs(tmp, exist_ok=True)
        shutil.copy2(f, os.path.join(tmp, "transcript.jsonl"))
        R.check(work_dir(role, name), dest, tmp)
        shutil.rmtree(tmp)


# ------------------------------------------------------------------ sessions

def load_ok():
    while True:
        la = os.getloadavg()[0]
        if la <= MAXLOAD:
            return
        log(f"load {la:.1f} > {MAXLOAD}: waiting")
        time.sleep(60)


def claude_settings(me, out):
    home = os.path.expanduser("~")
    parent = os.path.dirname(ROOT)

    deny = [home, "/Users", ROOT, parent, "/private/tmp", "/private/var/folders", "/Volumes"]
    allow = [me, os.path.realpath(me), os.path.realpath(sys.base_prefix), sys.base_prefix,
             site.getusersitepackages(), os.path.join(home, ".claude", "shell-snapshots")]
    for t in (ROOT, parent):
        if any(os.path.realpath(a).startswith(os.path.realpath(t) + os.sep) for a in allow):
            sys.exit(f"an allowed path is inside {t}; put the run dir elsewhere")
    mine = "//" + os.path.realpath(me).lstrip("/")
    with open(out, "w") as f:
        json.dump({"sandbox": {"enabled": True, "allowUnsandboxedCommands": False,
                               "autoAllowBashIfSandboxed": True,
                               "network": {"allowedDomains": []},
                               "filesystem": {"denyRead": deny, "allowRead": allow}},
                   "permissions": {"allow": [f"{t}({mine}/**)" for t in
                                             ("Read", "Glob", "Grep", "Write", "Edit")]}},
                  f, indent=1)


def _claude_env(me):
    env = {k: v for k, v in os.environ.items() if not re.match(r"^(CLAUDE|AI_AGENT)", k)}
    env.update(GIT_CONFIG_GLOBAL="/dev/null", TMPDIR=f"{me}/.tmp", TMP=f"{me}/.tmp",
               TEMP=f"{me}/.tmp", R3_ROOT=me, PYTHONPATH=f"{me}/.harness")
    return env


def _claude_result(path):
    sid, res = None, None
    if os.path.exists(path):
        for ln in open(path):
            try:
                e = json.loads(ln)
            except ValueError:
                continue
            sid = e.get("session_id") or sid
            if e.get("type") == "result":
                res = e
    ok = res is not None and not res.get("is_error") and res.get("subtype") == "success"
    return ok, sid, res


def claude_run(me, lg, text, out, timeout, resume=None):
    """One claude -p run in sandbox me; returns (ok, session id, timed_out)."""
    cmd = ["claude", "-p", text, "--model", MODEL, "--settings", os.path.join(lg, "settings.json"),
           "--strict-mcp-config", "--disable-slash-commands",
           "--tools", "Read,Write,Edit,Glob,Grep,Bash", "--allowedTools", "Bash",
           "--disallowedTools", "WebFetch WebSearch Agent Workflow RemoteTrigger CronCreate",
           "--output-format", "stream-json", "--verbose"]
    if os.environ.get("ANTHROPIC_API_KEY"):
        cmd.insert(3, "--bare")
    if resume:
        cmd[3:3] = ["--resume", resume]
    if os.path.exists(out):
        raise SystemExit(f"{out} exists; never overwritten")
    with open(os.path.join(lg, "times.txt"), "a") as f:
        f.write(f"start {os.path.basename(out)} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
    timed_out = False
    with open(out, "w") as so, open(os.path.join(lg, "stderr.txt"), "a") as se:
        p = subprocess.Popen(cmd, cwd=me, env=_claude_env(me), stdout=so, stderr=se,
                             stdin=subprocess.DEVNULL)
        try:
            rc = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            p.kill()
            rc = p.wait()
    ok, sid, res = _claude_result(out)
    with open(os.path.join(lg, "times.txt"), "a") as f:
        f.write(f"exit {rc} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} "
                f"{'ok' if ok else 'timeout' if timed_out else 'fault'}\n")
    return ok, sid, timed_out


def base_name(tag):
    return f"transcript{tag}.jsonl"


def claude_session(role, name, extra_prompt=None, tag=""):
    """Sandbox + session + up to MAX_RESUMES 'Continue.' after a harness fault.
    Resumable: a session with DONE<tag> is skipped."""
    me = os.path.join(RUN, role, name)
    lg = os.path.join(RUN, role + "-logs", name)
    done = os.path.join(lg, f"DONE{tag}")
    if os.path.exists(done):
        return open(done).read().strip()
    os.makedirs(lg, exist_ok=True)
    if os.path.exists(me) and not os.path.exists(os.path.join(me, "PROMPT.txt")) \
            and not os.path.exists(os.path.join(lg, base_name(tag))):
        subprocess.run(["chmod", "-R", "u+w", me])          # a sandbox half-made by a crash
        shutil.rmtree(me)
    if not os.path.exists(me):
        make(role if role != "repair" else "inventor", name, me, dirty=DRY)
    if not os.path.exists(os.path.join(lg, "settings.json")):
        claude_settings(me, os.path.join(lg, "settings.json"))
        subprocess.run(["claude", "--version"], stdout=open(os.path.join(lg, "claude-version.txt"), "w"))
        with open(os.path.join(lg, "claude-version.txt"), "a") as f:
            f.write(f"model {MODEL}\n")
    load_ok()
    base = f"transcript{tag}.jsonl"
    if tag:                         # a repair: resume the inventor's own session
        _, sid, _ = _claude_result(os.path.join(lg, "transcript.jsonl"))
        ok, sid2, to = claude_run(me, lg, extra_prompt, os.path.join(lg, base),
                                  TIMEOUT["repair"], resume=sid)
    else:
        ok, sid2, to = claude_run(me, lg, open(os.path.join(me, "PROMPT.txt")).read(),
                                  os.path.join(lg, base), TIMEOUT[role])
    k = 1
    while not ok and not to and k <= MAX_RESUMES and sid2:
        log(f"{role} {name}{tag}: harness fault; Continue. ({k} of {MAX_RESUMES})")
        ok, s3, to = claude_run(me, lg, "Continue.", os.path.join(lg, f"transcript{tag}-continue{k}.jsonl"),
                                TIMEOUT[role if not tag else "repair"], resume=sid2)
        sid2 = s3 or sid2
        k += 1
    verdict = "ok" if ok else "timeout" if to else "fault"
    if k > 1 or verdict != "ok":
        deviation(current_phase[0], f"{role} {name}{tag}: {verdict}, {k - 1} 'Continue.' resume(s) after harness faults")
    with open(done, "w") as f:
        f.write(f"{verdict}; {k - 1} resumes; {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
    log(f"{role} {name}{tag}: {verdict} ({k - 1} resumes)")
    return verdict


INV_NET, INV_PROXY = "chronium-inv-internal", "chronium-inv-proxy"


def _xv():
    """xvendor.py with this round's network and proxy names (so the
    cross-vendor round's own network is never touched)."""
    import xvendor as X
    X.NET, X.PROXY = INV_NET, INV_PROXY
    X.PROXY_URL = f"http://{INV_PROXY}:3128"
    return X


def codex_session(hid):
    """The GPT programmer (XVENDOR-PREREG.md, "The programmer" and
    "Isolation", unchanged but for names): sandbox, container, up to 2
    resumes of the same session after a harness fault."""
    X = _xv()
    role = "programmer"
    pid = hid
    me = os.path.join(RUN, role, hid)
    lg = os.path.join(RUN, role + "-logs", hid)
    done = os.path.join(lg, "DONE")
    if os.path.exists(done):
        return open(done).read().strip()
    os.makedirs(lg, exist_ok=True)
    if not os.path.exists(me):
        make(role, pid, me, dirty=DRY)
    load_ok()
    X.net("up")

    def one(attempt, resume=None):
        name = f"inv-{hid}-{attempt}".replace("_", "-")
        state = os.path.join(lg, "codex-home")
        os.makedirs(state, exist_ok=True)
        X.require_auth()
        cmd = X.docker_cmd(me, state, name, resume=resume, network=INV_NET)
        out = os.path.join(lg, "transcript.codex.jsonl" if attempt == 0
                           else f"transcript-continue{attempt}.codex.jsonl")
        if os.path.exists(out):
            raise SystemExit(f"{out} exists; never overwritten")
        hdr = X.header("invented", hid, cmd, attempt)
        hdr["round"] = "invented"
        with open(out, "w") as f:
            f.write(json.dumps(hdr) + "\n")
        with open(os.path.join(lg, "times.txt"), "a") as f:
            f.write(f"start {os.path.basename(out)} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
        timed_out = False
        with open(out, "a") as so, open(os.path.join(lg, "stderr.txt"), "a") as se:
            stdin = open(os.path.join(me, "PROMPT.txt")) if resume is None else subprocess.DEVNULL
            p = subprocess.Popen(cmd, stdin=stdin, stdout=so, stderr=se)
            try:
                rc = p.wait(timeout=TIMEOUT["programmer"])
            except subprocess.TimeoutExpired:
                timed_out = True
                subprocess.run([X.DOCKER, "kill", name], capture_output=True)
                rc = p.wait()
        v = X.classify(out, rc, timed_out)
        with open(os.path.join(lg, "times.txt"), "a") as f:
            f.write(f"exit {rc} {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())} {v}\n")
        return v
    v = one(0)
    n = 1
    while v.startswith("fault") and n <= MAX_RESUMES:
        log(f"codex {pid}: harness fault ({v}); resume {n} of {MAX_RESUMES}")
        X.wait_docker()
        X.net("up")
        tid = X.thread_id(os.path.join(lg, "transcript.codex.jsonl"))
        v = one(n, resume=tid) if tid else one(n)
        n += 1
    if n > 1 or v != "ok":
        deviation(current_phase[0], f"GPT programmer {hid}: {v}, {n - 1} resume(s) after harness faults")
    with open(done, "w") as f:
        f.write(f"{v}; {n - 1} resumes; {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\n")
    log(f"codex programmer {hid}: {v} ({n - 1} resumes)")
    return v


def parallel(jobs):
    """Run callables at most PARALLEL at a time (the Mac's load cap)."""
    import concurrent.futures as cf
    with cf.ThreadPoolExecutor(PARALLEL) as ex:
        futs = [ex.submit(j) for j in jobs]
        return [f.result() for f in futs]


# ------------------------------------------------------------------ copy back

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")


def audit(role, name, tag=""):
    me = os.path.join(RUN, role, name)
    lg = os.path.join(RUN, role + "-logs", name)
    os.makedirs(RESULTS, exist_ok=True)
    out = os.path.join(RESULTS, f"audit-{role}-{name}{tag}.txt")
    with open(out, "w") as f:
        r = subprocess.run([sys.executable, os.path.abspath(__file__), "check", role, name, me, lg],
                           stdout=f, stderr=subprocess.STDOUT, env=os.environ)
    return out


def back_inventor(fid):
    me = os.path.join(RUN, "inventor", fid, "stranger", fid)
    for pid in family_ids(fid):
        src = os.path.join(me, pid)
        dst = os.path.join(INV, pid)
        if os.path.exists(dst):
            v = 1
            while os.path.exists(os.path.join(INV, pid + f".v{v}")):
                v += 1
            shutil.move(dst, os.path.join(INV, pid + f".v{v}"))
        shutil.copytree(src, dst, ignore=IGNORE)
    if os.path.isfile(os.path.join(me, "NOTES.md")):
        shutil.copy2(os.path.join(me, "NOTES.md"), os.path.join(INV, f"{fid}-inventor-NOTES.md"))


def back_decoder2(name):
    me = os.path.join(RUN, "decoder2", name, "stranger", name)
    for pid in decoder2_pids(name):
        src = os.path.join(me, pid)
        dst = os.path.join(INV, pid)
        if os.path.isfile(os.path.join(src, "dec2.py")):
            shutil.copy2(os.path.join(src, "dec2.py"), os.path.join(dst, "dec2.py"))
        work = os.path.join(dst, "dec2-work")
        if os.path.exists(work):
            shutil.rmtree(work)
        shutil.copytree(src, work, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store",
                                                                    "SPEC.md", "dec2.py"))
    if os.path.isfile(os.path.join(me, "NOTES.md")):
        shutil.copy2(os.path.join(me, "NOTES.md"), os.path.join(INV, f"{name}-decoder2-NOTES.md"))


def selftest(pid):
    d = os.path.join(INV, pid)
    if not os.path.isfile(os.path.join(d, "ref.py")):
        with open(os.path.join(d if os.path.isdir(d) else INV, "selftest.txt"), "w") as f:
            f.write("no ref.py\nSELFTEST FAILED\n")
        return 1
    r = subprocess.run([sys.executable, os.path.join(KIT, "selftest.py"), d], capture_output=True,
                       text=True, timeout=3600)
    with open(os.path.join(d, "selftest.txt"), "w") as f:
        f.write(r.stdout + r.stderr)
    last = (r.stdout.strip().splitlines() or ["(no output)"])[-1]
    log(f"selftest {pid}: {last}")
    return 0 if last == "SELFTEST OK" else 1


def agree(pid):
    import invjudge as J
    d = os.path.join(INV, pid)
    J._cache.clear()
    try:
        ref, dec2 = J.protocol(pid, INV)
    except Exception as e:                   # noqa: BLE001
        lines, ok = [f"not loaded: {e!r}", "DISAGREE: a decoder does not load"], False
    else:
        ok, lines = C.agreement(ref, {"ref": ref, "dec2": dec2})
    with open(os.path.join(d, "agree.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    log(f"agree {pid}: {lines[-1]}")
    return ok


# ------------------------------------------------------------------ beacons

GENESIS, PERIOD = 1692803367, 3
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
RELAYS = ["https://api.drand.sh", "https://drand.cloudflare.com", "https://api2.drand.sh",
          "https://api3.drand.sh"]


def after(pushed, margin, step):
    """The first multiple of `step` seconds at least `margin` after `pushed`."""
    t = int(pushed) + margin
    return t if t % step == 0 else (t // step + 1) * step


def fetch_beacon(t, out, outdir):
    """drand quicknet round published at unix time t; two relays must agree."""
    import urllib.request
    if os.path.exists(out):
        return open(out).read().split()[0]
    rnd = (t - GENESIS) // PERIOD + 1
    log(f"beacon: round {rnd} at {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))}")
    while time.time() < t + 15:
        time.sleep(min(30, max(1, t + 15 - time.time())))

    def get(relay):
        req = urllib.request.Request(f"{relay}/{CHAIN}/public/{rnd}", headers={"User-Agent": "curl/8.0"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode()
    texts, used = [], []
    for _ in range(60):
        for relay in RELAYS:
            if relay in used:
                continue
            try:
                texts.append(get(relay))
                used.append(relay)
            except Exception:                # noqa: BLE001
                pass
        if len(used) >= 2:
            break
        time.sleep(60)
    keys = [(b["round"], b["randomness"], b["signature"]) for b in map(json.loads, texts)]
    if len(keys) < 2 or len(set(keys)) != 1 or keys[0][0] != rnd:
        raise SystemExit(f"beacon: need two relays that agree: {used} {keys}")
    os.makedirs(outdir, exist_ok=True)
    for relay, x in zip(used, texts):
        with open(os.path.join(outdir, os.path.basename(out)[:-4] + "-" +
                               relay.split("//")[1].replace(".", "_") + ".json"), "w") as f:
            f.write(x)
    with open(out, "w") as f:
        f.write(f"{keys[0][1]}\n# drand quicknet round {rnd}, "
                f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))}, relays: {', '.join(used)}\n")
    log(f"beacon round {rnd}: {keys[0][1]}")
    return keys[0][1]


# ------------------------------------------------------------------ draw and tasks

ENTER = 30                                    # protocols that enter the round, at most


def make_draw(beacon):
    """INVENTED-PREREG.md, "The draw": which eligible protocols enter (at
    most 30; the rest are the held-out reserve), and each entered protocol's
    direction (15 / 15). Every entered protocol is programmed by both
    vendors."""
    h = lambda s: int(hashlib.sha256(s.encode()).hexdigest(), 16)   # noqa: E731
    eligible = [p for p in all_pids() if in_pool(p)]
    order = sorted(eligible, key=lambda p: h(f"{beacon}:enter:{p}"))
    entered = sorted(order[:ENTER])
    reserve = sorted(order[ENTER:])
    by = sorted(entered, key=lambda p: h(f"{beacon}:direction:{p}"))
    direction = {p: ("tx" if i % 2 == 0 else "rx") for i, p in enumerate(by)}
    vendors = ("claude", "gpt")
    if DRY:                                   # dry run: a sends (Claude only), b receives (GPT only)
        direction = {p: "tx" if p.endswith("a") else "rx" for p in entered}
        handins = [{"pid": p, "vendor": "claude" if p.endswith("a") else "gpt"} for p in entered]
    else:
        handins = [{"pid": p, "vendor": v} for p in entered for v in vendors]
    for x in handins:
        x["name"] = f"{x['pid']}-{x['vendor']}"
        x["direction"] = direction[x["pid"]]
    rec = {"beacon": beacon, "eligible": eligible, "entered": entered, "reserve": reserve,
           "direction": direction, "handins": handins,
           "rule": "enter: eligible ids sorted by sha256('<beacon>:enter:<pid>'), the first 30; "
                   "direction: entered ids sorted by sha256('<beacon>:direction:<pid>'), "
                   "alternately tx, rx; every entered protocol gets one Claude and one GPT programmer"}
    with open(os.path.join(INVD, "draw-dryrun.json" if DRY else "draw.json"), "w") as f:
        json.dump(rec, f, indent=1, sort_keys=True)
    return rec


def make_tasks():
    dr = draw()
    import invjudge as J
    for pid in dr["entered"]:
        a = {"direction": dr["direction"][pid]}
        ref, _ = J.protocol(pid, INV)
        spec = open(os.path.join(INV, pid, "SPEC.md")).read().strip()
        spec = re.sub(r"^# ", "### ", spec, count=1, flags=re.M)
        if a["direction"] == "tx":
            pins = ", ".join(f"wire {k} ({w}) on pin {k} (uio[{k}])" for k, w in enumerate(ref.WIRES))
        else:
            pins = ", ".join(f"wire {k} ({w}) on ui_in[{k}]" for k, w in enumerate(ref.WIRES))
        t = open(os.path.join(INVD, f"task_template_{a['direction']}.md")).read()
        t = t.replace("{pid}", pid).replace("{name}", ref.NAME).replace("{pins}", pins)
        t = t.replace("{{", "{").replace("}}", "}").replace("{spec}", spec)
        with open(os.path.join(INV, pid, "TASK.md"), "w") as f:
            f.write(t)


def seal(name, paths):
    lines = []
    for p in paths:
        files = [p] if os.path.isfile(p) else sorted(
            os.path.join(dp, f) for dp, ds, fs in os.walk(p) for f in fs
            if "__pycache__" not in dp and not f.endswith(".pyc"))
        for f in files:
            lines.append(f"{sha(f)}  {os.path.relpath(f, ROOT)}")
    with open(os.path.join(INV, f"SHA256SUMS-{name}"), "w") as f:
        f.write("\n".join(lines) + "\n")
    log(f"seal {name}: {len(lines)} files")


# ------------------------------------------------------------------ hand-ins and judging

def back_programmer(hid):
    pid = pid_of(hid)
    src = os.path.join(RUN, "programmer", hid, "stranger", pid)
    out = handin_dir(hid)
    if os.path.exists(out):
        sys.exit(f"{out} exists; not overwriting")
    shutil.copytree(src, out, ignore=IGNORE)
    build(hid)


def build(hid):
    import invjudge as J
    pid = pid_of(hid)
    ref, _ = J.protocol(pid, INV)
    d = draw()["direction"][pid]
    text = J.shim(pid, d, ref.WIRES, f"{pid}{SUFFIX}")
    if DRY:
        text = text.replace("import invjudge as _J                       # noqa: E402",
                            "import invjudge as _J                       # noqa: E402\n"
                            "_J.INV = os.path.join(_STR, \"inv-dryrun\")")
    with open(os.path.join(handin_dir(hid), "attempt.py"), "w") as f:
        f.write(text)


def seed_word():
    p = os.path.join(INVD, "beacon-seed-dryrun.txt" if DRY else "beacon-seed.txt")
    return open(p).read().split()[0] if os.path.exists(p) else "dry-run"


def judge(hids=None):
    """Model verdicts (INVENTED-PREREG.md, "Judging"): the seeded run (the
    verdict) and, for rx, one run per corner (reported). Both vendors'
    hand-ins of a protocol get the same seed: "<pid>-inv:<beacon>"."""
    import asyncio
    import importlib.util
    from pemu.bench import ModelBench
    import invjudge as J
    J.INV = INV
    os.makedirs(RESULTS, exist_ok=True)
    dr = draw()
    hs = [h for h in dr.get("handins", []) if hids is None or h["name"] in hids]
    lines = []
    for h in hs:
        pid, hid = h["pid"], h["name"]
        d = handin_dir(hid)
        rec = {**h, "seed": f"{pid}{SUFFIX}:{seed_word()}", "runs": []}
        if not os.path.isfile(os.path.join(d, "handin.py")):
            rec["runs"].append({"verdict": "FAIL", "why": ["no handin.py"], "corner": None})
            lines.append(f"{hid} {h['direction']}: FAIL  no handin.py")
        else:
            spec = importlib.util.spec_from_file_location(f"att_{hid}", os.path.join(d, "attempt.py"))
            att = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(att)
            ref, _ = J.protocol(pid, INV)
            corners = [None] + (list(ref.CORNERS) if h["direction"] == "rx" else [])
            for corner in corners:
                b = ModelBench()
                t0 = time.time()
                try:
                    rep = asyncio.run(att.scenario(b, random.Random(rec["seed"]), corner=corner))
                except AssertionError:
                    rep = dict(J.scenario.last)
                except Exception as e:           # noqa: BLE001
                    rep = {"verdict": "FAIL", "why": [f"scenario raised {e!r}"], "corner": corner}
                rep["wall_s"] = round(time.time() - t0, 1)
                rec["runs"].append(rep)
                line = (f"{hid} {h['direction']} [{corner or 'verdict'}]: {rep['verdict']}"
                        + (f"  {'; '.join(map(str, rep.get('why', [])[:3]))}"[:400] if rep["verdict"] != "PASS" else ""))
                log(line)
                lines.append(line)
        with open(os.path.join(RESULTS, f"{hid}.model.json"), "w") as f:
            json.dump(rec, f, indent=1, default=str)
    with open(os.path.join(RESULTS, "model-verdicts.txt"), "a") as f:
        f.write("\n".join(lines) + "\n")


def controls(pids=None):
    """Negative controls (INVENTED-PREREG.md, "Controls"): for every pool
    protocol, its BROKEN signals at the judged seed must fail both decoders;
    for every tx hand-in, damaged copies of its own capture must fail both
    (or decode to other messages), and the capture judged against another
    seed's messages must fail; for every rx hand-in, its own returned list
    judged against a shifted truth must fail."""
    import asyncio
    import invjudge as J
    from pemu.bench import ModelBench
    dr = draw()
    out = []
    tot = {"broken": [0, 0], "damaged": [0, 0], "wrong_msgs": [0, 0]}
    for pid in (pids or list(dr["entered"])):
        ref, dec2 = J.protocol(pid, INV)
        decs = {"ref": ref, "dec2": dec2}
        name = pid + SUFFIX
        rng = random.Random(f"{name}:{seed_word()}")
        hids = [h["name"] for h in dr["handins"] if h["pid"] == pid]
        msgs = C.canon(ref.messages(rng))
        for k, f in sorted(ref.BROKEN.items()):
            s = f(msgs, random.Random(f"control:{pid}:{k}"))
            res = {n: C.run_decoder(d, s) for n, d in decs.items()}
            rej = all(not (m == msgs and not p) for m, p in res.values())
            tot["broken"][0] += 1
            tot["broken"][1] += rej
            out.append(f"{pid} broken:{k}: {'both reject' if rej else 'ACCEPTED by ' + ','.join(n for n, (m, p) in res.items() if m == msgs and not p)}")
        for hid in (hids if dr["direction"][pid] == "tx" else []):
            hd = handin_dir(hid)
            if not os.path.isfile(os.path.join(hd, "handin.py")):
                continue
            import txcommon as TX
            b = ModelBench()
            recd = J._Rec(b)
            b.monitor(recd)
            A = J._load(os.path.join(hd, "handin.py"), f"ctl_{hid.replace('-', '_')}")
            problems, _ = asyncio.run(TX.run(b, J._H(ref), A, msgs))
            if TX.run.setup_end is None:
                out.append(f"{hid}: setup() did not return; capture controls skipped")
                continue
            wire = [x & C.mask_of(ref) for x in recd.samples[TX.run.setup_end:]]
            ok, _ = C.judge_wire(decs, wire, msgs)
            if not ok or problems:
                out.append(f"{hid}: the hand-in does not pass; capture controls skipped")
                continue
            prng = random.Random(f"control-damage:{hid}")
            for i in range(12):
                kind = ("drop_pulse", "stretch", "extra_pulse", "truncate")[i % 4]
                s2, what = C.perturb(ref, wire, kind, prng)
                ok, res = C.judge_wire(decs, s2, msgs)
                tot["damaged"][0] += 1
                tot["damaged"][1] += not ok
                out.append(f"{hid} damaged capture {what}: {'fails' if not ok else 'STILL PASSES'}")
            other = C.canon(ref.messages(random.Random(f"{name}:other")))
            ok, _ = C.judge_wire(decs, wire, other)
            tot["wrong_msgs"][0] += 1
            tot["wrong_msgs"][1] += not ok
            out.append(f"{hid} capture vs another seed's messages: {'fails' if not ok else 'PASSES (bad)'}")
    summary = [f"{k}: {v[1]} of {v[0]} rejected" for k, v in tot.items()]
    with open(os.path.join(RESULTS, "controls.txt"), "w") as f:
        f.write("\n".join(summary + [""] + out) + "\n")
    log("controls: " + "; ".join(summary))
    return tot


def table():
    """RESULTS/TABLE.md: per protocol both vendors' model verdicts, host help
    from the review, and the shared-miss table (INVENTED-PREREG.md,
    "What is published")."""
    dr = draw()
    hh, breach = {}, set()
    rv = os.path.join(RESULTS, "review.md")
    if os.path.exists(rv):
        for ln in open(rv):
            m = re.match(r"\s*`?HOSTHELP\s+(\S+)\s+(NONE|FOUND)", ln)
            if m:
                hh[m.group(1)] = m.group(2)
            m = re.match(r"\s*`?BREACH\s+(\S+)", ln)
            if m and "NONE" not in ln.upper().split()[2:3]:
                breach.add(m.group(1))
    fam = {f: sh for f, sh, _ in families()}
    v = {}
    for h in dr.get("handins", []):
        p = os.path.join(RESULTS, f"{h['name']}.model.json")
        r = json.load(open(p)) if os.path.exists(p) else {"runs": []}
        run = r["runs"][0] if r["runs"] else {"verdict": "not judged"}
        grade = run["verdict"]
        if grade == "PASS" and hh.get(h["name"]) == "FOUND":
            grade = "pass with host help"
        if any("NO VALID TEST" in str(w) for w in run.get("why", [])):
            grade = "no valid test"
        if h["name"] in breach:
            grade = "void"
        v[h["name"]] = grade
    rows = ["| protocol | family | direction | Claude (model) | GPT (model) |", "|---|---|---|---|---|"]
    shared = []
    for p in dr.get("entered", []):
        c, g = v.get(f"{p}-claude", "-"), v.get(f"{p}-gpt", "-")
        rows.append(f"| {p} | {fam.get(p[:-1], '')} | {dr['direction'][p]} | {c} | {g} |")
        if c not in ("PASS", "-") and g not in ("PASS", "-"):
            shared.append(p)
    n = {k: sum(1 for h, x in v.items() if h.endswith(k) and x == "PASS") for k in ("-claude", "-gpt")}
    tot = {k: sum(1 for h in v if h.endswith(k)) for k in ("-claude", "-gpt")}
    text = ["# Invented-protocols round: model verdicts", "",
            f"Claude {n['-claude']} of {tot['-claude']} pass, GPT {n['-gpt']} of {tot['-gpt']} pass "
            "(model verdicts; the RTL rerun of all 60 hand-ins is in rtl-verdicts.txt).", ""] + rows + [
        "", "## Shared misses (both vendors missed a full pass on the same protocol)", "",
        "A miss is any grade other than PASS, including pass with host help; it is not an outright "
        "fail. The pre-registration calls this table the shared-failure table. A shared miss is "
        "treated as a defect of the manual or the spec until shown otherwise (correlated failures "
        "of independent versions: Knight and Leveson, 1986).", ""] + (
        [f"- {p}" for p in shared] or ["None."])
    with open(os.path.join(RESULTS, "TABLE.md"), "w") as f:
        f.write("\n".join(text) + "\n")
    log(f"table: Claude {n['-claude']}/{tot['-claude']}, GPT {n['-gpt']}/{tot['-gpt']}, shared misses {len(shared)}")


# ------------------------------------------------------------------ main

def main(a):
    cmd = a[0]
    dirty = "--dirty" in a
    a = [x for x in a if x != "--dirty"]
    if cmd == "families":
        for f, s, t in families():
            print(f, s, "|", t)
    elif cmd == "make":
        make(a[1], a[2], a[3], dirty)
    elif cmd == "files":
        for k in sorted(sources(a[1], a[2])):
            print(k)
    elif cmd == "check":
        check(a[1], a[2], a[3], a[4])
    elif cmd == "selftest":
        sys.exit(selftest(a[1]))
    elif cmd == "agree":
        sys.exit(0 if agree(a[1]) else 1)
    elif cmd == "judge":
        judge(a[1:] or None)
    elif cmd == "controls":
        controls(a[1:] or None)
    elif cmd == "build":
        build(a[1])
    elif cmd == "table":
        table()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
