"""SQUISH round (SQUISH-PREREG.md): the invented round's harness
(invented.py, invcommon.py, invjudge.py) applied to one owner-invented
protocol, both directions. Everything lives in stranger/inv-squish/.

    python3 stranger/squish.py selftest              # -> inv-squish/selftest.txt
    python3 stranger/squish.py agree                 # -> inv-squish/agree.txt (+ 1,000 random messages)
    python3 stranger/squish.py tasks                 # -> inv-squish/tasks/<pid>/TASK.md
    python3 stranger/squish.py make <pid> <dir>      # a programmer sandbox (pid squish-tx | squish-rx)
    python3 stranger/squish.py claude <pid>          # one Claude programmer session
    python3 stranger/squish.py codex <pid>           # one GPT programmer session (codex exec, see DEVIATIONS)
    python3 stranger/squish.py back <hid>            # sandbox -> inv-squish/handins/<hid>/ (+ attempt.py)
    python3 stranger/squish.py judge                 # model verdicts -> inv-squish/results/
    python3 stranger/squish.py controls              # negative controls -> inv-squish/results/controls.txt

Differences from the invented round, all in SQUISH-DEVIATIONS.md:
  - the envelope's RATE_TOL >= 2 % and 40 ns jitter do not apply: SQUISH's
    tolerance is the owner's +-20 ns (+-1 sample) per symbol. RATE_TOL in
    ref.py (1.25 %) is only what the kit's "scaled inside tolerance" signal uses.
  - the wire may rest at either level (only flips count), so the envelope's
    idle check is "no flip in the first and last 1,000 samples", and the
    all-idle capture is checked at both levels.
"""
import asyncio
import glob
import importlib.util
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SQ = os.path.join(HERE, "inv-squish")
INVD = os.path.join(HERE, "invented")
KIT = os.path.join(INVD, "kit")
for p in (os.path.join(ROOT, "sw"), HERE, KIT, INVD, os.path.join(HERE, "receive")):
    if p not in sys.path:
        sys.path.insert(0, p)
import invcommon as C                       # noqa: E402

PIDS = {"squish-tx": "tx", "squish-rx": "rx"}
SEED_KEY = "squish"                         # rng = random.Random("squish:<beacon>"), all four hand-ins
RUN = os.path.expanduser(os.environ.get("SQ_RUN", "~/squish-run"))
RESULTS = os.path.join(SQ, "results")
HANDINS = os.path.join(SQ, "handins")

# ---------------------------------------------------------------- envelope patches

C.MIN_RATE_TOL = 0.0125


def _shape_problems(ref, samples, what="signal"):
    p = []
    if not isinstance(samples, list) or not samples:
        return [f"{what}: not a non-empty list"]
    if any(s not in (0, 1) for s in set(samples)):
        p.append(f"{what}: bits outside wire 0")
    if len(samples) > C.MAX_SAMPLES:
        p.append(f"{what}: {len(samples)} samples, more than {C.MAX_SAMPLES}")
    if len(set(samples[:C.MIN_IDLE_EDGES])) != 1:
        p.append(f"{what}: a flip in the first {C.MIN_IDLE_EDGES} samples")
    if len(set(samples[-C.MIN_IDLE_EDGES:])) != 1:
        p.append(f"{what}: a flip in the last {C.MIN_IDLE_EDGES} samples")
    sr = C.shortest_run(samples, 1)
    if sr is not None and sr < C.MIN_RUN:
        p.append(f"{what}: a wire changes twice within {sr} samples (< {C.MIN_RUN})")
    return p


C.shape_problems = _shape_problems


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def protocol():
    return (load(os.path.join(SQ, "ref.py"), "sq_ref"), load(os.path.join(SQ, "dec2.py"), "sq_dec2"))


# ---------------------------------------------------------------- selftest, agreement

def selftest():
    S = load(os.path.join(KIT, "selftest.py"), "inv_selftest")
    out = os.path.join(SQ, "selftest.txt")
    import io
    import contextlib
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = S.main(SQ)
        ref = load(os.path.join(SQ, "ref.py"), "sq_ref_st")
        one = C.run_decoder(ref, [1] * 200_000)
        print(("ok   " if one == ([], []) else "FAIL ") + f"idle capture at level 1: {one}")
        rc = rc or one != ([], [])
    open(out, "w").write(buf.getvalue())
    print(buf.getvalue().splitlines()[-2:])
    return rc


def agree(n_random=1000):
    ref, dec2 = protocol()
    decs = {"ref": ref, "dec2": dec2}
    ok, lines = C.agreement(ref, decs)
    # the round's own addition (SQUISH-PREREG.md, "Agreement"): 1,000 random
    # messages, 10 per capture, random timing inside the tolerance
    rng = random.Random("squish-agree-random")
    bad = 0
    n = 0
    while n < n_random:
        k = min(10, n_random - n)
        msgs = [[rng.randrange(256) for _ in range(rng.randint(1, 16))] for _ in range(k)]
        if n == 0:
            msgs[0] = [255] * 16
            msgs[1] = [0] * 16
        corner = rng.choice([None, None, "nominal", "short", "long", "alternate"])
        s = ref.encode(msgs, random.Random(f"agree-random:{n}"), corner)
        good, res = C.judge_wire(decs, s, msgs)
        if not good:
            bad += 1
            lines.append(f"BAD random {n}..{n + k - 1} corner {corner}: " + json.dumps(
                {a: (r[0][:2] if r[0] else r[0], r[1][:2]) for a, r in res.items()}))
        n += k
    lines.append(f"{'ok ' if not bad else 'BAD'} random: {n_random} random messages in "
                 f"{n_random // 10} captures, {bad} capture(s) where a decoder differs from the truth")
    # every broken signal, every seed: both must reject (also in C.agreement for the three seeds)
    lines.append(f"{'AGREE' if ok and not bad else 'DISAGREE'}: kit agreement {'ok' if ok else 'FAILED'}; "
                 f"random {'ok' if not bad else 'FAILED'}")
    open(os.path.join(SQ, "agree.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(l for l in lines if l.startswith("BAD"))[:3000])
    print(lines[-1])
    return ok and not bad


# ---------------------------------------------------------------- tasks

def tasks():
    ref = load(os.path.join(SQ, "ref.py"), "sq_ref_t")
    spec = open(os.path.join(SQ, "SPEC.md")).read().strip()
    spec = re.sub(r"^# ", "### ", spec, count=1, flags=re.M)
    for pid, d in PIDS.items():
        if d == "tx":
            pins = ", ".join(f"wire {k} ({w}) on pin {k} (uio[{k}])" for k, w in enumerate(ref.WIRES))
        else:
            pins = ", ".join(f"wire {k} ({w}) on ui_in[{k}]" for k, w in enumerate(ref.WIRES))
        t = open(os.path.join(INVD, f"task_template_{d}.md")).read()
        t = t.replace("{pid}", pid).replace("{name}", ref.NAME).replace("{pins}", pins)
        t = t.replace("{{", "{").replace("}}", "}").replace("{spec}", spec)
        os.makedirs(os.path.join(SQ, "tasks", pid), exist_ok=True)
        open(os.path.join(SQ, "tasks", pid, "TASK.md"), "w").write(t)
        print("wrote", os.path.join(SQ, "tasks", pid, "TASK.md"))


# ---------------------------------------------------------------- sandboxes and sessions

import invented as I                        # noqa: E402  (claude_settings, claude_run, check, periph)

PROGRAMMER_PEMU = I.PROGRAMMER_PEMU
CODEX_MODEL, CODEX_EFFORT = "gpt-6.3-astra", "high"   # as the invented round (and the owner's Codex default)
TIMEOUT = {"decoder2": 3600, "programmer": 10800, "reviewer": 3600}
LIVE = os.path.join(SQ, "HANDINS.json")    # which hand-in names exist: <pid>-claude, <pid>-gpt


def work_dir(role, name):
    return {"decoder2": "squish", "programmer": name.rsplit("-", 1)[0] if name.endswith(("-claude", "-gpt")) else name}.get(role, "all")


def handin_names():
    return [f"{p}-{v}" for p in PIDS for v in ("claude", "gpt")]


def sources(role, name):
    out = {}
    if role == "decoder2":
        for f in ("dec_template.py", "dec_check.py"):
            out[f"kit/{f}"] = os.path.join(KIT, f)
        out["stranger/squish/squish/SPEC.md"] = os.path.join(SQ, "SPEC.md")
    elif role == "programmer":
        pid = work_dir(role, name)
        out["docs/isa.md"] = os.path.join(ROOT, "docs", "isa.md")
        out["docs/programming.md"] = os.path.join(ROOT, "docs", "programming.md")
        for f in PROGRAMMER_PEMU:
            out[f"sw/pemu/{f}"] = os.path.join(ROOT, "sw", "pemu", f)
        out["sw/pemu/periph.py"] = None
        if PIDS[pid] == "tx":
            out["stranger/kit/txcommon.py"] = os.path.join(KIT, "txcommon.py")
            out["stranger/kit/run_tx.py"] = os.path.join(KIT, "run_tx.py")
        else:
            out["stranger/kit/rxcommon.py"] = os.path.join(HERE, "receive", "rxcommon.py")
            out["stranger/kit/run_receive.py"] = os.path.join(HERE, "receive", "run_receive.py")
        out["TASK.md"] = os.path.join(SQ, "tasks", pid, "TASK.md")
    elif role == "reviewer":
        for h in handin_names():
            hd = os.path.join(HANDINS, h)
            if os.path.isdir(hd):
                for k, v in I._walk(hd, f"stranger/all/handins/{h}").items():
                    if not k.endswith("/attempt.py"):
                        out[k] = v
        for pid in PIDS:
            out[f"stranger/all/tasks/{pid}/TASK.md"] = os.path.join(SQ, "tasks", pid, "TASK.md")
        for f in sorted(glob.glob(os.path.join(RESULTS, "audit-programmer-*.txt"))):
            out[f"stranger/all/audits/{os.path.basename(f)}"] = f
        out["stranger/all/SQUISH-PREREG.md"] = os.path.join(HERE, "SQUISH-PREREG.md")
    else:
        raise ValueError(role)
    return out


def prompt(role, name):
    if role == "decoder2":
        return (open(os.path.join(INVD, "prompts", "decoder2.txt")).read()
                .replace("{specs}", "stranger/squish/squish/SPEC.md").replace("{work}", "squish"))
    if role == "programmer":
        pid = work_dir(role, name)
        return open(os.path.join(INVD, "prompts", f"programmer-{PIDS[pid]}.txt")).read().replace("{pid}", pid)
    t = open(os.path.join(INVD, "prompts", "reviewer.txt")).read()
    return (t.replace("the invented-protocols\nround (stranger/all/INVENTED-PREREG.md",
                      "the SQUISH round\n(stranger/all/SQUISH-PREREG.md"))


def make(role, name, dest):
    st = I._git("status", "--porcelain", "--", "docs/isa.md", "docs/programming.md", "sw/pemu",
                "stranger/invented", "stranger/receive", "stranger/inv-squish/SPEC.md",
                "stranger/inv-squish/tasks")
    if st.strip():
        sys.exit("uncommitted changes in what the sandbox copies:\n" + st)
    head = I._git("rev-parse", "HEAD").strip()
    if os.path.exists(dest):
        sys.exit(f"{dest} exists; give a new directory")
    dest = os.path.abspath(dest)
    src = sources(role, name)
    for rel, path in src.items():
        out = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if path is None:
            open(out, "w").write(I.periph_reduced())
        else:
            shutil.copy2(path, out)
    w = work_dir(role, name)
    os.makedirs(os.path.join(dest, "stranger", w), exist_ok=True)
    if role == "decoder2":
        os.makedirs(os.path.join(dest, "stranger", w, "squish"), exist_ok=True)
    for d in (".tmp", ".access", ".harness"):
        os.makedirs(os.path.join(dest, d))
    open(os.path.join(dest, ".harness", "sitecustomize.py"), "w").write(I.R.SITECUSTOMIZE)
    open(os.path.join(dest, "PROMPT.txt"), "w").write(prompt(role, name))
    for rel in src:
        os.chmod(os.path.join(dest, rel), 0o444)
    os.chmod(os.path.join(dest, ".harness", "sitecustomize.py"), 0o444)
    open(os.path.join(dest, "SOURCE.txt"), "w").write(f"SQUISH round {role} {name}\ncommit {head}\n")
    print(f"{role} sandbox for {name}: {dest} ({len(src)} files, {head[:12]})")


def _paths(role, name):
    return os.path.join(RUN, role, name), os.path.join(RUN, role + "-logs", name)


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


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
    ok, sid, to = I.claude_run(me, lg, open(os.path.join(me, "PROMPT.txt")).read(),
                               os.path.join(lg, "transcript.jsonl"), TIMEOUT[role])
    k = 1
    while not ok and not to and k <= 2 and sid:
        ok, s3, to = I.claude_run(me, lg, "Continue.", os.path.join(lg, f"transcript-continue{k}.jsonl"),
                                  TIMEOUT[role], resume=sid)
        sid = s3 or sid
        k += 1
    v = "ok" if ok else "timeout" if to else "fault"
    open(os.path.join(lg, "DONE"), "w").write(f"{v}; {k - 1} resumes; {stamp()}\n")
    print(f"{stamp()} claude {role} {name}: {v} ({k - 1} resumes)", flush=True)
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

    def one(attempt, resume=None):
        out = os.path.join(lg, "transcript.codex.jsonl" if attempt == 0
                           else f"transcript-continue{attempt}.codex.jsonl")
        if os.path.exists(out):
            raise SystemExit(f"{out} exists; never overwritten")
        cmd = codex_cmd(me, resume)
        ver = subprocess.run(["codex", "--version"], capture_output=True, text=True).stdout.strip()
        hdr = {"type": "harness", "round": "squish", "role": role, "name": name, "attempt": attempt,
               "model": CODEX_MODEL, "reasoning_effort": CODEX_EFFORT, "codex": ver,
               "sandbox": "codex exec -s workspace-write (macOS seatbelt; no Docker, see SQUISH-DEVIATIONS.md)",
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
        tid = X.thread_id(os.path.join(lg, "transcript.codex.jsonl"))
        v = one(n, resume=tid) if tid else one(n)
        n += 1
    open(os.path.join(lg, "DONE"), "w").write(f"{v}; {n - 1} resumes; {stamp()}\n")
    print(f"{stamp()} codex {role} {name}: {v} ({n - 1} resumes)", flush=True)
    return v


def audit(role, name):
    me, lg = _paths(role, name)
    os.makedirs(RESULTS, exist_ok=True)
    out = os.path.join(RESULTS, f"audit-{role}-{name}.txt")
    I.sources = sources
    I.work_dir = work_dir
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        I.check(role, name, me, lg)
    open(out, "w").write(buf.getvalue())
    return out


def keep_transcripts(role, name):
    me, lg = _paths(role, name)
    dst = os.path.join(SQ, "transcripts", f"{role}-{name}")
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(lg):
        if f == "codex-home":
            continue
        p = os.path.join(lg, f)
        if os.path.isfile(p):
            shutil.copy2(p, os.path.join(dst, f))
    shutil.copy2(os.path.join(me, "PROMPT.txt"), os.path.join(dst, "PROMPT.txt"))
    # the Codex session's own rollout (its session log), kept with the transcript
    for f in glob.glob(os.path.join(lg, "codex-home", "sessions", "**", "*.jsonl"), recursive=True):
        shutil.copy2(f, os.path.join(dst, "codex-rollout-" + os.path.basename(f)))


SHIM = """\"\"\"SQUISH round hand-in, joined to the protocol by stranger/squish.py.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here;
the protocol is stranger/inv-squish/ (SPEC.md, ref.py, dec2.py).\"\"\"
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SQ = os.path.dirname(os.path.dirname(_HERE))
sys.path.insert(0, os.path.join(os.path.dirname(_SQ), "invented"))
import invjudge as _J                       # noqa: E402

PROTOCOL = ""                               # ref.py and dec2.py are in stranger/inv-squish/ itself
DIRECTION = "{direction}"
SEED_KEY = "squish"   # the judge's rng is random.Random("squish:<beacon>"), the same for all four hand-ins
WIRES = ['DATA']


async def scenario(b, rng, corner=None, out=None):
    \"\"\"Run this hand-in on bench b; returns the report, raises on a FAIL.\"\"\"
    return await _J.scenario(b, rng, PROTOCOL, DIRECTION, _HERE, corner=corner, inv=_SQ, out=out)


def judge_capture(wire, msgs):
    return _J.judge_capture(PROTOCOL, wire, msgs, inv=_SQ)
"""


def back(hid):
    pid = hid.rsplit("-", 1)[0]
    me, lg = _paths("programmer", hid)
    src = os.path.join(me, "stranger", pid)
    out = os.path.join(HANDINS, hid)
    if os.path.exists(out):
        sys.exit(f"{out} exists; not overwriting")
    shutil.copytree(src, out, ignore=I.IGNORE)
    open(os.path.join(out, "attempt.py"), "w").write(SHIM.replace("{direction}", PIDS[pid]))
    print("hand-in", hid, "->", out)


# ---------------------------------------------------------------- judging

def seed_word():
    return open(os.path.join(SQ, "beacon-seed.txt")).read().split()[0]


def _attempt(hid):
    return load(os.path.join(HANDINS, hid, "attempt.py"), f"sq_att_{hid.replace('-', '_')}")


def judge():
    """Model verdicts (SQUISH-PREREG.md, "Judging")."""
    from pemu.bench import ModelBench
    import invjudge as J
    os.makedirs(RESULTS, exist_ok=True)
    ref, _ = protocol()
    seed = f"{SEED_KEY}:{seed_word()}"
    lines = []
    for hid in handin_names():
        pid = hid.rsplit("-", 1)[0]
        d = os.path.join(HANDINS, hid)
        rec = {"name": hid, "direction": PIDS[pid], "seed": seed, "runs": []}
        if not os.path.isfile(os.path.join(d, "handin.py")):
            rec["runs"].append({"verdict": "FAIL", "why": ["no handin.py"], "corner": None})
            lines.append(f"{hid} {PIDS[pid]}: FAIL  no handin.py")
        else:
            att = _attempt(hid)
            for corner in [None] + (list(ref.CORNERS) if PIDS[pid] == "rx" else []):
                b = ModelBench()
                t0 = time.time()
                try:
                    rep = asyncio.run(att.scenario(b, random.Random(seed), corner=corner))
                except AssertionError:
                    rep = dict(J.scenario.last)
                except Exception as e:           # noqa: BLE001
                    rep = {"verdict": "FAIL", "why": [f"scenario raised {e!r}"], "corner": corner}
                rep["wall_s"] = round(time.time() - t0, 1)
                rec["runs"].append(rep)
                line = (f"{hid} {PIDS[pid]} [{corner or 'verdict'}]: {rep['verdict']}"
                        + (f"  {'; '.join(map(str, rep.get('why', [])[:3]))}"[:400] if rep["verdict"] != "PASS" else ""))
                print(stamp(), line, flush=True)
                lines.append(line)
        json.dump(rec, open(os.path.join(RESULTS, f"{hid}.model.json"), "w"), indent=1, default=str)
    open(os.path.join(RESULTS, "model-verdicts.txt"), "w").write(
        f"seed {seed}\n" + "\n".join(lines) + "\n")


def _shift_symbol(wire, prng, delta):
    """One symbol inside a message made delta clocks longer (or shorter):
    the samples after it move; the capture keeps its length."""
    flips = [i for i in range(1, len(wire)) if wire[i] != wire[i - 1]]
    cands = [(a, b) for a, b in zip(flips, flips[1:]) if b - a < 250]
    a, b = prng.choice(cands)
    if delta > 0:
        out = wire[:b] + [wire[b - 1]] * delta + wire[b:]
        out = out[:len(wire)]
    else:
        out = wire[:b + delta] + wire[b:] + [wire[-1]] * (-delta)
    return out, f"symbol at {a} ({b - a} clocks) {'+' if delta > 0 else ''}{delta} clock(s)"


def controls():
    from pemu.bench import ModelBench
    import invjudge as J
    import txcommon as TX
    import rxcommon as RXC
    ref, dec2 = protocol()
    decs = {"ref": ref, "dec2": dec2}
    sw = seed_word()
    msgs = C.canon(ref.messages(random.Random(f"{SEED_KEY}:{sw}")))
    other = C.canon(ref.messages(random.Random(f"{SEED_KEY}:other:{sw}")))
    out, tot, info = [], {"broken": [0, 0], "damaged": [0, 0], "wrong_msgs": [0, 0]}, []
    for k, f in sorted(ref.BROKEN.items()):
        s = f(msgs, random.Random(f"control:squish:{k}"))
        res = {n: C.run_decoder(d, s) for n, d in decs.items()}
        rej = all(not (m == msgs and not p) for m, p in res.values())
        tot["broken"][0] += 1
        tot["broken"][1] += rej
        out.append(f"broken:{k}: {'both reject' if rej else 'ACCEPTED by ' + ','.join(n for n, (m, p) in res.items() if m == msgs and not p)}")
    for hid in handin_names():
        pid = hid.rsplit("-", 1)[0]
        hd = os.path.join(HANDINS, hid)
        mj = os.path.join(RESULTS, f"{hid}.model.json")
        if not os.path.isfile(os.path.join(hd, "handin.py")) or not os.path.exists(mj):
            continue
        run0 = json.load(open(mj))["runs"][0]
        if PIDS[pid] == "rx":
            got = run0.get("got")
            if got is not None:
                bad = got == other
                tot["wrong_msgs"][0] += 1
                tot["wrong_msgs"][1] += not bad
                out.append(f"{hid} returned list vs another seed's messages: {'differs' if not bad else 'EQUAL (bad)'}")
            continue
        b = ModelBench()
        recd = J._Rec(b)
        b.monitor(recd)
        A = J._load(os.path.join(hd, "handin.py"), f"ctl_{hid.replace('-', '_')}")
        problems, _ = asyncio.run(TX.run(b, J._H(ref), A, msgs))
        if TX.run.setup_end is None:
            out.append(f"{hid}: setup() did not return; capture controls skipped")
            continue
        wire = [x & 1 for x in recd.samples[TX.run.setup_end:]]
        ok, _ = C.judge_wire(decs, wire, msgs)
        if not ok or problems:
            out.append(f"{hid}: the hand-in does not pass; capture controls skipped")
            continue
        prng = random.Random(f"control-damage:{hid}")
        for i in range(12):
            if i < 8:
                kind = ("drop_pulse", "stretch", "extra_pulse", "truncate")[i % 4]
                s2, what = C.perturb(ref, wire, kind, prng)
            else:
                s2, what = _shift_symbol(wire, prng, 2 if i < 10 else -2)
            ok, res = C.judge_wire(decs, s2, msgs)
            tot["damaged"][0] += 1
            tot["damaged"][1] += not ok
            out.append(f"{hid} damaged capture {what}: {'fails' if not ok else 'STILL PASSES'}")
        for dl in (1, -1):
            s2, what = _shift_symbol(wire, prng, dl)
            ok, res = C.judge_wire(decs, s2, msgs)
            info.append(f"{hid} (report, inside tolerance) {what}: {'accepted, as the spec says' if ok else 'REJECTED'}")
        ok, _ = C.judge_wire(decs, wire, other)
        tot["wrong_msgs"][0] += 1
        tot["wrong_msgs"][1] += not ok
        out.append(f"{hid} capture vs another seed's messages: {'fails' if not ok else 'PASSES (bad)'}")
    summary = [f"{k}: {v[1]} of {v[0]} rejected" for k, v in tot.items()]
    open(os.path.join(RESULTS, "controls.txt"), "w").write(
        "\n".join(summary + [""] + out + ["", "Outside the controls (one clock, inside the tolerance):"] + info) + "\n")
    print("controls:", "; ".join(summary))
    return tot


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    cmd = a[0]
    if cmd == "selftest":
        sys.exit(selftest())
    if cmd == "agree":
        sys.exit(0 if agree() else 1)
    if cmd == "tasks":
        tasks()
    elif cmd == "make":
        make(a[1], a[2], a[3])
    elif cmd == "session":                  # session <claude|codex> <role> <name>
        (claude_session if a[1] == "claude" else codex_session)(a[2], a[3])
        audit(a[2], a[3])
        keep_transcripts(a[2], a[3])
    elif cmd == "audit":
        print(audit(a[1], a[2]))
    elif cmd == "judge":
        judge()
    elif cmd == "controls":
        controls()
    elif cmd == "back":
        back(a[1])
    else:
        sys.exit(f"unknown command {cmd}")
