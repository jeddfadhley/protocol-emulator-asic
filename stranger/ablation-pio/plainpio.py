"""Plain-PIO arm (stranger/ABLATION-PIO-PREREG.md): the driver.

STUDY ONLY. A copy of the ablation study's driver (stranger/ablation/ablation.py)
with the plain-PIO rule (piorule.py) in place of the five-feature rule and a
fixed sample (the ablation study's ten tasks). It reuses the invented and
SQUISH rounds' harness by importing it (invented.py, invjudge.py, xvendor.py,
round3.py, the kit); it changes none of those files and writes nothing into
any earlier round's folders. Everything it writes is in stranger/ablation-pio/
and in the run folder (~/plainpio-run, outside the repository).

    python3 stranger/ablation-pio/plainpio.py tasks               # the sample and its task sheets
    python3 stranger/ablation-pio/plainpio.py selftest            # the rule on a clean and a dirty program
    python3 stranger/ablation-pio/plainpio.py session claude|codex <hid>
    python3 stranger/ablation-pio/plainpio.py run                 # every session of the sample, two queues
    python3 stranger/ablation-pio/plainpio.py back                # sandboxes -> handins/<hid>/ (+ attempt.py)
    python3 stranger/ablation-pio/plainpio.py review              # one fresh GPT reviewer
    python3 stranger/ablation-pio/plainpio.py seed <unix time of the hand-in push>
    python3 stranger/ablation-pio/plainpio.py judge               # model verdicts + the rule -> results/
    python3 stranger/ablation-pio/plainpio.py controls            # the 40 earlier hand-ins at the judged seed
    python3 stranger/ablation-pio/plainpio.py rtl                 # RTL in lockstep for the judge's passes

hid is <pid>-claude or <pid>-gpt; pid is an invented protocol (f07b) or
squish-tx / squish-rx.
"""
import asyncio
import glob
import hashlib
import importlib.util
import json
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STR = os.path.dirname(HERE)
ROOT = os.path.dirname(STR)
INVD = os.path.join(STR, "invented")
KIT = os.path.join(INVD, "kit")
SQ = os.path.join(STR, "inv-squish")
for p in (os.path.join(ROOT, "sw"), STR, KIT, INVD, os.path.join(STR, "receive"), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)
import piorule as F                         # noqa: E402
import invented as I                        # noqa: E402  (read only: sandbox settings, claude_run, audit, beacon)

RUN = os.path.expanduser(os.environ.get("PIO_RUN", "~/plainpio-run"))
ABL = os.path.join(STR, "ablation")
RESULTS = os.path.join(HERE, "results")
HANDINS = os.path.join(HERE, "handins")
TASKS = os.path.join(HERE, "tasks")
SAMPLE = os.path.join(HERE, "sample.json")
CODEX_MODEL, CODEX_EFFORT = "gpt-6.3-astra", "high"     # as the invented and SQUISH rounds
TIMEOUT = {"programmer": 5400, "reviewer": 3600}     # ABLATION-PIO-PREREG.md, "Programmers"
SQUISH = {"squish-tx": "tx", "squish-rx": "rx"}
MAXLOAD = 12.0                                          # no launch while the 1-minute load is above it


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log(*a):
    print(stamp(), *a, flush=True)


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def direction(pid):
    if pid in SQUISH:
        return SQUISH[pid]
    return json.load(open(os.path.join(INVD, "draw.json")))["direction"][pid]


def pid_of(hid):
    return hid.rsplit("-", 1)[0]


# ---------------------------------------------------------------- the sample (fixed)

def make_sample():
    """The ablation study's ten tasks, in its order: a paired comparison,
    so no new draw (ABLATION-PIO-PREREG.md, "Sample")."""
    s = json.load(open(os.path.join(ABL, "sample.json")))["sample"]
    json.dump({"from": "stranger/ablation/sample.json (drand quicknet round 35004212)", "sample": s,
               "handins": [f"{p}-{v}" for p in s for v in ("claude", "gpt")]}, open(SAMPLE, "w"), indent=1)
    log("sample:", " ".join(s))


def sample():
    return json.load(open(SAMPLE))


# ---------------------------------------------------------------- tasks, sandboxes

def task_src(pid):
    if pid in SQUISH:
        return os.path.join(SQ, "tasks", pid, "TASK.md")
    return os.path.join(STR, "inv", pid, "TASK.md")


def tasks():
    make_sample()
    for pid in sample()["sample"]:
        os.makedirs(os.path.join(TASKS, pid), exist_ok=True)
        shutil.copy2(task_src(pid), os.path.join(TASKS, pid, "TASK.md"))
    lines = [f"{I.sha(os.path.join(TASKS, p, 'TASK.md'))}  tasks/{p}/TASK.md" for p in sample()["sample"]]
    for f in ("PLAINPIO.md", "piorule.py", "kit_pio_check.py", "prompt_insert.txt", "prompt_reviewer.txt"):
        lines.append(f"{I.sha(os.path.join(HERE, f))}  {f}")
    open(os.path.join(HERE, "SHA256SUMS-tasks"), "w").write("\n".join(lines) + "\n")
    log(f"tasks: {len(sample()['sample'])} sheets (byte copies of the earlier rounds' TASK.md)")


def work_dir(role, name):
    return pid_of(name) if role == "programmer" else "all"


def sources(role, name):
    out = {}
    if role == "programmer":
        pid = pid_of(name)
        out["docs/isa.md"] = os.path.join(ROOT, "docs", "isa.md")
        out["docs/programming.md"] = os.path.join(ROOT, "docs", "programming.md")
        for f in I.PROGRAMMER_PEMU:
            out[f"sw/pemu/{f}"] = os.path.join(ROOT, "sw", "pemu", f)
        out["sw/pemu/periph.py"] = None
        if direction(pid) == "tx":
            out["stranger/kit/txcommon.py"] = os.path.join(KIT, "txcommon.py")
            out["stranger/kit/run_tx.py"] = os.path.join(KIT, "run_tx.py")
        else:
            out["stranger/kit/rxcommon.py"] = os.path.join(STR, "receive", "rxcommon.py")
            out["stranger/kit/run_receive.py"] = os.path.join(STR, "receive", "run_receive.py")
        out["stranger/kit/pio_rule.py"] = os.path.join(HERE, "piorule.py")
        out["stranger/kit/pio_check.py"] = os.path.join(HERE, "kit_pio_check.py")
        out["PLAINPIO.md"] = os.path.join(HERE, "PLAINPIO.md")
        out["TASK.md"] = os.path.join(TASKS, pid, "TASK.md")
    elif role == "reviewer":
        for h in sample()["handins"]:
            hd = os.path.join(HANDINS, h)
            if os.path.isdir(hd):
                for k, v in I._walk(hd, f"stranger/all/handins/{h}").items():
                    if not k.endswith("/attempt.py"):
                        out[k] = v
        for pid in sample()["sample"]:
            out[f"stranger/all/tasks/{pid}/TASK.md"] = os.path.join(TASKS, pid, "TASK.md")
        for f in sorted(glob.glob(os.path.join(RESULTS, "audit-programmer-*.txt"))):
            out[f"stranger/all/audits/{os.path.basename(f)}"] = f
        out["stranger/all/ABLATION-PIO-PREREG.md"] = os.path.join(STR, "ABLATION-PIO-PREREG.md")
        out["stranger/all/PLAINPIO.md"] = os.path.join(HERE, "PLAINPIO.md")
    else:
        raise ValueError(role)
    return out


def prompt(role, name):
    if role == "programmer":
        pid = pid_of(name)
        d = direction(pid)
        t = open(os.path.join(INVD, "prompts", f"programmer-{d}.txt")).read()
        ins = open(os.path.join(HERE, "prompt_insert.txt")).read()
        runner = "run_receive.py" if d == "rx" else "run_tx.py"
        ins = ins.replace("{runner}", runner)
        mark = "WHAT TO WRITE, in stranger/{pid}/:"
        if mark not in t:
            sys.exit("prompt template changed: marker not found")
        t = t.replace(mark, ins + "\n" + mark)
        mark2 = "  stranger/kit/                        the runner and its glue\n"
        if mark2 not in t:
            sys.exit("prompt template changed: read list not found")
        t = t.replace(mark2, mark2 + "  PLAINPIO.md                          what the chip has in this run\n")
        return t.replace("{pid}", pid)
    return open(os.path.join(HERE, "prompt_reviewer.txt")).read()


def make(role, name, dest):
    st = I._git("status", "--porcelain", "--", "docs/isa.md", "docs/programming.md", "sw/pemu",
                "stranger/invented", "stranger/receive", "stranger/ablation-pio/PLAINPIO.md",
                "stranger/ablation-pio/piorule.py", "stranger/ablation-pio/kit_pio_check.py",
                "stranger/ablation-pio/prompt_insert.txt", "stranger/ablation-pio/prompt_reviewer.txt",
                "stranger/ablation-pio/tasks")
    if st.strip():
        sys.exit("uncommitted changes in what the sandbox copies:\n" + st)
    head = I._git("rev-parse", "HEAD").strip()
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
            open(out, "w").write(I.periph_reduced())
        else:
            shutil.copy2(path, out)
    os.makedirs(os.path.join(dest, "stranger", work_dir(role, name)), exist_ok=True)
    for d in (".tmp", ".access", ".harness"):
        os.makedirs(os.path.join(dest, d))
    open(os.path.join(dest, ".harness", "sitecustomize.py"), "w").write(I.R.SITECUSTOMIZE)
    open(os.path.join(dest, "PROMPT.txt"), "w").write(prompt(role, name))
    for rel in src:
        os.chmod(os.path.join(dest, rel), 0o444)
    os.chmod(os.path.join(dest, ".harness", "sitecustomize.py"), 0o444)
    open(os.path.join(dest, "SOURCE.txt"), "w").write(f"test sandbox {role} {name}\ncommit {head}\n")
    log(f"{role} sandbox for {name}: {dest} ({len(src)} files, {head[:12]})")


def _paths(role, name):
    return os.path.join(RUN, role, name), os.path.join(RUN, role + "-logs", name)


def load_ok():
    """No launch while the 1-minute load average is above MAXLOAD (no cap on
    the wait; a wait of 15 minutes or more is logged)."""
    t0 = time.time()
    told = False
    while os.getloadavg()[0] > MAXLOAD:
        if not told and time.time() - t0 >= 900:
            event(f"load {os.getloadavg()[0]:.1f} above {MAXLOAD} for 15 minutes; still waiting")
            told = True
        time.sleep(30)
    if time.time() - t0 >= 60:
        event(f"launch waited {int(time.time() - t0) // 60} min for the load to fall under {MAXLOAD}")


_ev = threading.Lock()


def event(text):
    """The run's own event log (copied into ABLATION-PIO-DEVIATIONS.md by hand)."""
    with _ev:
        os.makedirs(RESULTS, exist_ok=True)
        open(os.path.join(RESULTS, "events.txt"), "a").write(f"{stamp()} {text}\n")
    log(text)


def claude_session(role, name):
    me, lg = _paths(role, name)
    if os.path.exists(os.path.join(lg, "DONE")):
        return open(os.path.join(lg, "DONE")).read().strip()
    os.makedirs(lg, exist_ok=True)
    if not os.path.exists(me):
        make(role, name, me)
    I.claude_settings(me, os.path.join(lg, "settings.json"))
    subprocess.run(["claude", "--version"], stdout=open(os.path.join(lg, "claude-version.txt"), "w"))
    open(os.path.join(lg, "claude-version.txt"), "a").write(f"model {I.MODEL}\n")
    load_ok()
    ok, sid, to = I.claude_run(me, lg, open(os.path.join(me, "PROMPT.txt")).read(),
                               os.path.join(lg, "transcript.jsonl"), TIMEOUT[role])
    k = 1
    while not ok and not to and k <= 2 and sid:
        event(f"claude {role} {name}: harness fault; Continue. ({k} of 2)")
        ok, s3, to = I.claude_run(me, lg, "Continue.", os.path.join(lg, f"transcript-continue{k}.jsonl"),
                                  TIMEOUT[role], resume=sid)
        sid = s3 or sid
        k += 1
    v = "ok" if ok else "timeout" if to else "fault"
    open(os.path.join(lg, "DONE"), "w").write(f"{v}; {k - 1} resumes; {stamp()}\n")
    event(f"claude {role} {name}: {v} ({k - 1} resumes)")
    return v


def codex_home(lg):
    h = os.path.join(lg, "codex-home")
    os.makedirs(h, exist_ok=True)
    shutil.copy2(os.path.expanduser("~/.codex/auth.json"), os.path.join(h, "auth.json"))
    os.chmod(os.path.join(h, "auth.json"), 0o600)
    open(os.path.join(h, "config.toml"), "w").write(
        f'model = "{CODEX_MODEL}"\nmodel_reasoning_effort = "{CODEX_EFFORT}"\napproval_policy = "never"\n'
        'sandbox_mode = "workspace-write"\nweb_search = "disabled"\n\n'
        '[sandbox_workspace_write]\nnetwork_access = false\n')
    return h


CODEX_DISABLE = ["browser_use", "computer_use", "apps", "plugins", "in_app_browser"]


def codex_cmd(me, resume=None):
    common = ["--json", "--strict-config", "--skip-git-repo-check"]
    for f in CODEX_DISABLE:
        common += ["--disable", f]
    if resume:
        return ["codex", "exec", "resume", resume, *common, "Continue."]
    return ["codex", "exec", *common, "-s", "workspace-write", "-C", me, "-"]


def codex_session(role, name):
    """As the SQUISH round's (squish.py codex_session): codex exec in its
    workspace-write sandbox, a fresh CODEX_HOME, no network for commands."""
    import xvendor as X
    me, lg = _paths(role, name)
    if os.path.exists(os.path.join(lg, "DONE")):
        return open(os.path.join(lg, "DONE")).read().strip()
    os.makedirs(lg, exist_ok=True)
    if not os.path.exists(me):
        make(role, name, me)
    home = codex_home(lg)
    env = {k: v for k, v in os.environ.items() if not re.match(r"^(CLAUDE|AI_AGENT|CODEX)", k)}
    env.update(CODEX_HOME=home, GIT_CONFIG_GLOBAL="/dev/null", TMPDIR=f"{me}/.tmp", TMP=f"{me}/.tmp",
               TEMP=f"{me}/.tmp", R3_ROOT=me, PYTHONPATH=f"{me}/.harness")
    load_ok()

    def one(attempt, resume=None):
        out = os.path.join(lg, "transcript.codex.jsonl" if attempt == 0
                           else f"transcript-continue{attempt}.codex.jsonl")
        if os.path.exists(out):
            raise SystemExit(f"{out} exists; never overwritten")
        cmd = codex_cmd(me, resume)
        ver = subprocess.run(["codex", "--version"], capture_output=True, text=True).stdout.strip()
        hdr = {"type": "harness", "round": "plain-pio", "role": role, "name": name, "attempt": attempt,
               "model": CODEX_MODEL, "reasoning_effort": CODEX_EFFORT, "codex": ver,
               "sandbox": "codex exec -s workspace-write (macOS seatbelt; no Docker, see ABLATION-PIO-DEVIATIONS.md)",
               "time": stamp(), "cmd": cmd}
        open(out, "w").write(json.dumps(hdr) + "\n")
        open(os.path.join(lg, "times.txt"), "a").write(f"start {os.path.basename(out)} {stamp()}\n")
        to = False
        with open(out, "a") as so, open(os.path.join(lg, "stderr.txt"), "a") as se:
            stdin = open(os.path.join(me, "PROMPT.txt")) if resume is None else subprocess.DEVNULL
            p = subprocess.Popen(cmd, cwd=me, env=env, stdin=stdin, stdout=so, stderr=se)
            try:
                rc = p.wait(timeout=TIMEOUT[role])
            except subprocess.TimeoutExpired:
                to = True
                p.kill()
                rc = p.wait()
        v = X.classify(out, rc, to)
        open(os.path.join(lg, "times.txt"), "a").write(f"exit {rc} {stamp()} {v}\n")
        return v
    v = one(0)
    n = 1
    while v.startswith("fault") and n <= 2:
        if "usage limit" in v.lower() or "rate limit" in v.lower():
            break
        event(f"codex {role} {name}: harness fault ({v}); resume {n} of 2")
        tid = X.thread_id(os.path.join(lg, "transcript.codex.jsonl"))
        v = one(n, resume=tid) if tid else one(n)
        n += 1
    open(os.path.join(lg, "DONE"), "w").write(f"{v}; {n - 1} resumes; {stamp()}\n")
    event(f"codex {role} {name}: {v} ({n - 1} resumes)")
    return v


def audit(role, name):
    me, lg = _paths(role, name)
    os.makedirs(RESULTS, exist_ok=True)
    out = os.path.join(RESULTS, f"audit-{role}-{name}.txt")
    I.sources = sources                       # in this process only: invented.check reads them
    I.work_dir = work_dir
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            I.check(role, name, me, lg)
        except Exception as e:                # noqa: BLE001
            print(f"  AUDIT RAISED {e!r}")
    open(out, "w").write(buf.getvalue().replace("[invented round", "[plain-PIO arm"))
    return out


def keep_transcripts(role, name):
    """The readable transcripts; Codex's own session logs (encrypted
    reasoning) stay in the run folder, as the SQUISH round decided."""
    me, lg = _paths(role, name)
    dst = os.path.join(HERE, "transcripts", f"{role}-{name}")
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(lg):
        p = os.path.join(lg, f)
        if os.path.isfile(p) and f != "settings.json":
            shutil.copy2(p, os.path.join(dst, f))
    shutil.copy2(os.path.join(me, "PROMPT.txt"), os.path.join(dst, "PROMPT.txt"))


def session(vendor, role, name):
    v = (claude_session if vendor == "claude" else codex_session)(role, name)
    audit(role, name)
    keep_transcripts(role, name)
    return v


def run_all():
    """Two queues, one session each at a time: Claude programmers in one,
    GPT programmers in the other, each in the sample's order."""
    hs = sample()["handins"]
    qs = {"claude": [h for h in hs if h.endswith("-claude")], "gpt": [h for h in hs if h.endswith("-gpt")]}

    def q(vendor):
        for h in qs[vendor]:
            try:
                session("claude" if vendor == "claude" else "codex", "programmer", h)
            except BaseException as e:        # noqa: BLE001
                event(f"session {h}: driver error {e!r}")
    ts = [threading.Thread(target=q, args=(v,)) for v in qs]
    [t.start() for t in ts]
    [t.join() for t in ts]
    log("all sessions done")


# ---------------------------------------------------------------- hand-ins

SHIM = '''"""Plain-PIO arm hand-in, joined to its protocol by stranger/ablation-pio/plainpio.py.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here.
The verdict is the shared judge's (stranger/invented/invjudge.py) AND the
arm's rule (stranger/ablation-pio/piorule.py): nothing a plain PIO state machine lacks."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ABL = os.path.dirname(os.path.dirname(_HERE))
_STR = os.path.dirname(_ABL)
sys.path.insert(0, os.path.join(_STR, "invented"))
sys.path.insert(0, _ABL)
import invjudge as _J                       # noqa: E402
import piorule as _F                        # noqa: E402

PROTOCOL = "{protocol}"
DIRECTION = "{direction}"
SEED_KEY = "{seed_key}"   # the judge's rng is random.Random("<SEED_KEY>:<beacon>"), the same for both vendors
INV = {inv}


async def scenario(b, rng, corner=None, out=None):
    """Run this hand-in on bench b; returns the report, raises on a FAIL."""
    rule = _F.attach(b)
    err = None
    try:
        rep = await _J.scenario(b, rng, PROTOCOL, DIRECTION, _HERE, corner=corner, inv=INV, out=out)
    except AssertionError as e:
        err, rep = e, _J.scenario.last
    rep["judge_verdict"] = rep["verdict"]
    rep["pio_uses"] = rule.uses
    rep["pio_sizes"] = rule.sizes()
    rep["imem_words"] = rule.imem_words
    if rule.uses:
        rep["verdict"] = "FAIL"
        rep["why"] = ["plain-PIO rule: uses " + ", ".join(
            f"{{k}} ({{_F.NAMES[k]}}): {{v[0]}}" for k, v in sorted(rule.uses.items()))] + list(rep.get("why", []))
    _J.scenario.last = rep
    if err is not None:
        raise err
    if rule.uses:
        raise AssertionError(rep["why"][0])
    return rep
'''


def shim(pid):
    if pid in SQUISH:                       # ref.py and dec2.py are in stranger/inv-squish/ itself
        return SHIM.format(protocol="", direction=SQUISH[pid], seed_key=f"{pid}-pio",
                           inv='os.path.join(_STR, "inv-squish")')
    return SHIM.format(protocol=pid, direction=direction(pid), seed_key=f"{pid}-pio", inv="None")


def back():
    for hid in sample()["handins"]:
        pid = pid_of(hid)
        me, lg = _paths("programmer", hid)
        src = os.path.join(me, "stranger", pid)
        out = os.path.join(HANDINS, hid)
        if os.path.exists(out):
            continue
        if not os.path.isdir(src):
            os.makedirs(out)
            open(os.path.join(out, "NO-HANDIN.txt"), "w").write("the session left no folder\n")
        else:
            shutil.copytree(src, out, ignore=I.IGNORE)
        open(os.path.join(out, "attempt.py"), "w").write(shim(pid))
        log("hand-in", hid, "->", out)


def review():
    session("codex", "reviewer", "review")
    me, _ = _paths("reviewer", "review")
    p = os.path.join(me, "stranger", "all", "review.md")
    if os.path.exists(p):
        shutil.copy2(p, os.path.join(RESULTS, "review.md"))
    else:
        event("reviewer: no review.md")


# ---------------------------------------------------------------- judging

def seed(pushed):
    t = I.after(int(pushed), 1800, 900)
    return I.fetch_beacon(t, os.path.join(HERE, "beacon-seed.txt"), os.path.join(RESULTS, "beacon"))


def seed_word():
    return open(os.path.join(HERE, "beacon-seed.txt")).read().split()[0]


def _one_model(d, hid, pid, rng_seed, corner):
    from pemu.bench import ModelBench
    att = load(os.path.join(d, "attempt.py"), f"pio_att_{hid.replace('-', '_')}_{corner}")
    b = ModelBench()
    t0 = time.time()
    try:
        rep = asyncio.run(att.scenario(b, random.Random(rng_seed), corner=corner))
    except AssertionError:
        rep = dict(att._J.scenario.last)
    except Exception as e:                    # noqa: BLE001
        rep = {"verdict": "FAIL", "judge_verdict": "FAIL", "why": [f"scenario raised {e!r}"],
               "corner": corner, "pio_uses": {}}
    rep["wall_s"] = round(time.time() - t0, 1)
    return rep


def judge(only=None):
    """Model verdicts: the seeded run (the verdict) and, for rx, a run per
    corner (reported). Both vendors' hand-ins get "<pid>-pio:<beacon>"."""
    os.makedirs(RESULTS, exist_ok=True)
    lines = []
    for hid in sample()["handins"]:
        if only and hid not in only:
            continue
        pid = pid_of(hid)
        d = os.path.join(HANDINS, hid)
        rs = f"{pid}-pio:{seed_word()}"
        rec = {"name": hid, "pid": pid, "direction": direction(pid), "seed": rs, "runs": [],
               "bypass_text": F.source_problems(d)}
        if not os.path.isfile(os.path.join(d, "handin.py")):
            rec["runs"].append({"verdict": "FAIL", "judge_verdict": "FAIL", "why": ["no handin.py"],
                                "corner": None, "pio_uses": {}})
        else:
            if pid in SQUISH:
                ref = load(os.path.join(SQ, "ref.py"), "pio_sq_ref")
            else:
                import invjudge as J
                ref, _ = J.protocol(pid)
            for corner in [None] + (list(ref.CORNERS) if direction(pid) == "rx" else []):
                rec["runs"].append(_one_model(d, hid, pid, rs, corner))
        for r in rec["runs"]:
            line = (f"{hid} {direction(pid)} [{r.get('corner') or 'verdict'}]: {r['verdict']}"
                    f" (judge {r.get('judge_verdict')}; rule {''.join(sorted(r.get('pio_uses', {}))) or 'clean'})"
                    + (f"  {'; '.join(map(str, r.get('why', [])[:3]))}"[:500] if r["verdict"] != "PASS" else ""))
            log(line)
            lines.append(line)
        json.dump(rec, open(os.path.join(RESULTS, f"{hid}.model.json"), "w"), indent=1, default=str)
    open(os.path.join(RESULTS, "model-verdicts.txt"), "a").write("\n".join(lines) + "\n")


def controls(j=1):
    """At the judged seed, on the same messages as the plain-PIO hand-ins
    ("<pid>-pio:<beacon>"): the 20 full-feature hand-ins and the 20 ablation
    hand-ins of the ten tasks. Each must pass the judge (so the test at this
    seed is one a correct hand-in passes) and must be failed by the rule
    (so the rule rejects what it should)."""
    import concurrent.futures as cf
    import usage_scan as U
    hs = U.handins()
    with cf.ProcessPoolExecutor(j) as ex:
        rows = list(ex.map(_control, hs))
    json.dump(rows, open(os.path.join(RESULTS, "controls.json"), "w"), indent=1)
    out, ok = [], True
    for r in rows:
        good = r["verdict"] == "PASS" and bool(r["uses"])
        ok &= good
        out.append(f"{'ok ' if good else 'BAD'} {r['arm']} {r['id']}: judge {r['verdict']}; rule "
                   f"{''.join(sorted(r['uses'])) or 'clean'} (expected PASS and a use)"
                   + (f"  {r['why']}" if r["why"] else ""))
    for arm in ("full", "ablation"):
        rs = [r for r in rows if r["arm"] == arm]
        out.append(f"{arm}: judge PASS {sum(r['verdict'] == 'PASS' for r in rs)} of {len(rs)}; "
                   f"failed by the rule {sum(bool(r['uses']) for r in rs)} of {len(rs)}")
    out.append(f"controls: {'all as expected' if ok else 'NOT as expected'}")
    open(os.path.join(RESULTS, "controls.txt"), "w").write("\n".join(out) + "\n")
    L = U.table(rows, "Plain-PIO arm: the 40 earlier hand-ins at the judged seed",
                ["Made by `plainpio.py controls`. Seed: `<task>-pio:<beacon>`, the messages the plain-PIO",
                 "hand-ins were judged on."])
    open(os.path.join(RESULTS, "CONTROLS.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(out))


def _control(h):
    import usage_scan as U
    return U.one(h, seed_word=seed_word(), key=f"{h['protocol']}-pio")


def selftest():
    """The rule on two organiser-written programs (no agent): a 3-word
    program inside the subset must come out clean through the standard
    bench.setup / bench.start / push / pop path, and one word of each banned
    kind must be flagged."""
    from pemu.asm import assemble
    from pemu.bench import ModelBench
    from pemu.host import EngineConfig
    out = []

    async def clean():
        b = ModelBench()
        rule = F.attach(b)
        await b.reset()
        prog = assemble("pull block\nout x, 16\nin x, 16\npush block\nset flag, 1\nwait 1 flag 1\njmp 0\n")
        for e in (0, 1, 2):
            await b.setup(e, prog, 0, EngineConfig())
        await b.start(7)
        await b.push(2, 0x1234)
        await b.run(200)
        v = await b.pop(2)
        await b.status(2)
        await b.flags()
        return rule, v
    rule, v = asyncio.run(clean())
    good = not rule.uses and v == 0x1234 and rule.sizes()["engine"] == {0: 7, 1: 7, 2: 7}
    out.append(f"{'ok ' if good else 'BAD'} clean program on three engines: rule "
               f"{''.join(sorted(rule.uses)) or 'clean'}, echo {v:#06x}, sizes {rule.sizes()} {dict(rule.uses) or ''}")
    ok = good
    dirty = {"T": "wait 1 pin 0 timeout", "C": "mov crc, x", "H": "mov pins, x late", "S": "skip x<y",
             "W": "wake pin", "A": "mov x, x + y", "I": "mov x, time", "E": "wait 1 edge 0",
             "M": "mput mac.mula, x", "P": "page 1", "N": "mov pindirs, x"}
    for k, src in dirty.items():
        got = set()
        for w in assemble(src + "\n").code:
            got |= F.word_features(w)
        good = got == {k}
        ok &= good
        out.append(f"{'ok ' if good else 'BAD'} `{src}`: {''.join(sorted(got)) or 'clean'} (expected {k})")
    r = F.Rule()
    for a, v in ((0x00, 0xE021), (0x20, 0xE021), (0x60, 1), (0x00, 0xE021), (0x71, 1), (0x69, 0), (0x7A, 4),
                 (0x41, 0xFC00), (0x60, 0x40), (0x43, 0x400)):
        r.write(a, v)
    for a in (0x49, 0x4E, 0x69, 0x7B, 0x4D, 0x4F, 0x61):
        r.read(a)
    good = set(r.uses) == {"Z", "P", "R", "M", "N", "I"} and len(r.uses["Z"]) == 3
    ok &= good
    out.append(f"{'ok ' if good else 'BAD'} register cases: {''.join(sorted(r.uses))} (expected IMNPRZ), "
               f"Z {len(r.uses.get('Z', []))} (expected 3: address 32, reload after enable, wrap above 31)")
    out.append(f"selftest: {'all as expected' if ok else 'NOT as expected'}")
    os.makedirs(os.path.join(HERE, "static"), exist_ok=True)
    open(os.path.join(HERE, "static", "selftest.txt"), "w").write("\n".join(out) + "\n")
    print("\n".join(out))


def rtl(j=1):
    """RTL in lockstep (test/wire_rtl.py, unchanged; Verilator) for every
    hand-in whose model verdict is PASS."""
    names = []
    for hid in sample()["handins"]:
        p = os.path.join(RESULTS, f"{hid}.model.json")
        if os.path.exists(p) and json.load(open(p))["runs"][0]["verdict"] == "PASS":
            names.append(hid)
    lock = subprocess.run(["git", "-C", ROOT, "diff", "--stat", "05ab6850", "HEAD", "--", "src", "sw/pemu/model.py"],
                          capture_output=True, text=True).stdout.strip()
    os.makedirs(os.path.join(RESULTS, "rtl"), exist_ok=True)
    open(os.path.join(RESULTS, "rtl", "lock.txt"), "w").write(
        f"git diff --stat 05ab6850 HEAD -- src sw/pemu/model.py\n{lock or '(no difference)'}\n")
    if lock:
        sys.exit("src/ or the model differs from the lock commit")
    if not names:
        log("rtl: no model pass to rerun")
        return
    out = os.path.join(RUN, "rtl-out")
    cmd = [sys.executable, os.path.join(ROOT, "test", "wire_rtl.py"), "--dir", HANDINS,
           "--seed", seed_word(), "--sim", "verilator", "-j", str(j), "--out", out,
           "--build", os.path.join(RUN, "build-verilator"), *names]
    log("rtl:", " ".join(names))
    r = subprocess.run(cmd, capture_output=True, text=True)
    open(os.path.join(RESULTS, "rtl", "TABLE.md"), "w").write(r.stdout)
    for f in glob.glob(os.path.join(out, "*.rtl.json")):
        shutil.copy2(f, os.path.join(RESULTS, "rtl", os.path.basename(f)))
    print(r.stdout[-3000:], r.stderr[-1500:])


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    c = a[0]
    if c == "selftest":
        selftest()
    elif c == "tasks":
        tasks()
    elif c == "make":
        make(a[1], a[2], a[3])
    elif c == "prompt":
        print(prompt(a[1], a[2]))
    elif c == "session":
        session(a[1], "programmer", a[2])
    elif c == "run":
        run_all()
    elif c == "back":
        back()
    elif c == "review":
        review()
    elif c == "seed":
        print(seed(a[1]))
    elif c == "judge":
        judge(a[1:] or None)
    elif c == "controls":
        controls()
    elif c == "rtl":
        rtl()
    else:
        sys.exit(f"unknown command {c}")
