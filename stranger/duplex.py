"""DUPLEX round (DUPLEX-PREREG.md): a two-way invented protocol with a reply
deadline. The SQUISH round's harness (squish.py, itself the invented round's
invented.py, invcommon.py, invjudge.py) with a reactive peer on the bench.
Everything of the protocol lives in stranger/inv-duplex/; the round's kit,
prompts and task templates in stranger/duplex/.

    python3 stranger/duplex.py session claude inventor dx     # the inventor (SPEC.md, NOTES.md)
    python3 stranger/duplex.py selftest                       # -> inv-duplex/selftest.txt
    python3 stranger/duplex.py session codex decoder2 dx      # the second decoder
    python3 stranger/duplex.py agree                          # -> inv-duplex/agree.txt
    python3 stranger/duplex.py tasks                          # -> inv-duplex/tasks/<pid>/TASK.md
    python3 stranger/duplex.py session claude|codex programmer <pid>-claude|<pid>-gpt
    python3 stranger/duplex.py back <hid>                     # sandbox -> inv-duplex/handins/<hid>/
    python3 stranger/duplex.py session codex reviewer review
    python3 stranger/duplex.py judge                          # model verdicts -> inv-duplex/results/
    python3 stranger/duplex.py controls                       # -> inv-duplex/results/controls.txt

pid: duplex-ask (the chip is the asker) | duplex-answer (the chip is the answerer).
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
SQ = os.path.join(HERE, "inv-duplex")
DXD = os.path.join(HERE, "duplex")
DKIT = os.path.join(DXD, "kit")
INVD = os.path.join(HERE, "invented")
KIT = os.path.join(INVD, "kit")
for p in (os.path.join(ROOT, "sw"), HERE, KIT, INVD, os.path.join(HERE, "receive"), DKIT, DXD):
    if p not in sys.path:
        sys.path.insert(0, p)
import invcommon as C                       # noqa: E402

PIDS = {"duplex-ask": "ask", "duplex-answer": "answer"}
SEED_KEY = "duplex"                         # rng = random.Random("duplex:<beacon>"), all four hand-ins
RUN = os.path.expanduser(os.environ.get("DX_RUN", "~/duplex-run"))
RESULTS = os.path.join(SQ, "results")
HANDINS = os.path.join(SQ, "handins")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def protocol():
    return (load(os.path.join(SQ, "ref.py"), "dx_ref"), load(os.path.join(SQ, "dec2.py"), "dx_dec2"))


# ---------------------------------------------------------------- envelope, selftest, agreement

MIN_GAP_VALID = 5001          # a whole session ends with LINE high for at least this long (SPEC.md, "Errors")


def shape_problems(ref, samples, what="session"):
    """The envelope's mechanical limits (duplex/kit/ENVELOPE.md) on one session."""
    p = []
    if set(samples) - {0, 1}:
        p.append(f"{what}: bits outside wire 0")
    if len(samples) > C.MAX_SAMPLES:
        p.append(f"{what}: {len(samples)} samples, more than {C.MAX_SAMPLES}")
    if any(s != 1 for s in samples[:C.MIN_IDLE_EDGES]) or any(s != 1 for s in samples[-C.MIN_IDLE_EDGES:]):
        p.append(f"{what}: not idle for {C.MIN_IDLE_EDGES} samples at both ends")
    sr = C.shortest_run(samples, 1)
    if sr is not None and sr < C.MIN_RUN:
        p.append(f"{what}: the wire changes twice within {sr} samples (< {C.MIN_RUN})")
    return p


def signals(ref, seed):
    """One seed's sessions: the script, the valid ones (random timing, every
    corner, the nominal one scaled inside tolerance), the broken ones."""
    scr = C.canon(ref.script(random.Random(f"{seed}:messages")))
    valid = [(f"{seed}/random", ref.encode(scr, random.Random(f"{seed}:timing"), None))]
    for c in ref.CORNERS:
        valid.append((f"{seed}/corner:{c}", ref.encode(scr, random.Random(f"{seed}:timing"), c)))
    s, what = C.scaled_nominal(ref, scr, f"{seed}:timing")
    valid.append((f"{seed}/{what}", s))
    broken = [(f"{seed}/broken:{k}", f(scr, random.Random(f"{seed}:broken:{k}")))
              for k, f in sorted(ref.BROKEN.items())]
    return scr, valid, broken


def _show(r):
    m, p = r
    return f"{'ACCEPT' if not p else 'REJECT'} {len(m) if m is not None else None} exchanges {p[:3]}"


def selftest():
    """The reference alone: every valid session decodes to the script's
    exchanges with no problem and fits the envelope; every broken one is
    rejected; both roles' live sessions (noise on the wire, damaged bursts)
    are valid; idle is empty."""
    ref = load(os.path.join(SQ, "ref.py"), "dx_ref_st")
    import dxjudge as J
    lines, bad = [], 0
    for seed in C.AGREE_SEEDS:
        scr, valid, broken = signals(ref, seed)
        want = C.canon(ref.expected(scr))
        for name, s in valid:
            r = C.run_decoder(ref, s)
            pr = shape_problems(ref, s)
            ok = r[0] == want and not r[1] and not pr
            bad += not ok
            lines.append(f"{'ok  ' if ok else 'FAIL'} valid {name}: {len(s)} samples, {_show(r)} {pr}")
        for name, s in broken:
            r = C.run_decoder(ref, s)
            ok = not (r[0] == want and not r[1])
            bad += not ok
            lines.append(f"{'ok  ' if ok else 'FAIL'} broken {name}: {_show(r)}")
        for role in ("ask", "answer"):
            for corner in [None] + list(ref.CORNERS):
                scr2 = C.canon(ref.script(random.Random(f"{seed}:{role}"), role))
                s, asker = J.reference_session(ref, role, scr2, f"{seed}:{role}:{corner}", corner)
                r = C.run_decoder(ref, s)
                ok = (r[0] == C.canon(ref.expected(scr2)) and not r[1] and asker.results == ref.outcomes(scr2)
                      and len(s) <= ref.max_clocks(scr2) + 20_000 + 6000)
                bad += not ok
                lines.append(f"{'ok  ' if ok else 'FAIL'} live {seed}/{role}/{corner or 'random'}: {len(s)} samples, "
                             f"{_show(r)}, asker outcomes {'right' if asker.results == ref.outcomes(scr2) else 'WRONG'}")
    for lvl in (1,):
        r = C.run_decoder(ref, [lvl] * 200_000)
        ok = r == ([], [])
        bad += not ok
        lines.append(f"{'ok  ' if ok else 'FAIL'} idle capture: {r}")
    lines.append("SELFTEST OK" if not bad else f"SELFTEST FAILED: {bad}")
    open(os.path.join(SQ, "selftest.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(l for l in lines if l.startswith("FAIL"))[:3000])
    print(lines[-1])
    return 1 if bad else 0


def agree(n_random=1000):
    """Both decoders on: the kit's cases (3 seeds: valid at random timing and
    every corner, scaled, every broken session, 24 damaged copies on two
    seeds, idle), both roles' live sessions, and 1,000 random messages."""
    ref, dec2 = protocol()
    decs = {"ref": ref, "dec2": dec2}
    import dxjudge as J
    lines, bad = [], 0
    for seed in C.AGREE_SEEDS:
        scr, valid, broken = signals(ref, seed)
        want = C.canon(ref.expected(scr))
        for name, s in valid:
            res = {k: C.run_decoder(d, s) for k, d in decs.items()}
            ok = all(r[0] == want and not r[1] for r in res.values())
            bad += not ok
            lines.append(f"{'ok ' if ok else 'BAD'} valid  {name}: " + "; ".join(f"{k} {_show(r)}" for k, r in res.items()))
        for name, s in broken:
            res = {k: C.run_decoder(d, s) for k, d in decs.items()}
            ok = all(not (r[0] == want and not r[1]) for r in res.values())
            same = res["ref"][0] == res["dec2"][0] and bool(res["ref"][1]) == bool(res["dec2"][1])
            bad += not (ok and same)
            lines.append(f"{'ok ' if ok and same else 'BAD'} broken {name}: " + "; ".join(f"{k} {_show(r)}" for k, r in res.items()))
        if seed in C.PERTURB_SEEDS:
            for name, s in C.perturbations(ref, valid[0][1], seed):
                res = {k: C.run_decoder(d, s) for k, d in decs.items()}
                same = res["ref"][0] == res["dec2"][0] and bool(res["ref"][1]) == bool(res["dec2"][1])
                bad += not same
                lines.append(f"{'ok ' if same else 'BAD'} damage {name}: " + "; ".join(f"{k} {_show(r)}" for k, r in res.items()))
        for role in ("ask", "answer"):
            scr2 = C.canon(ref.script(random.Random(f"{seed}:{role}"), role))
            s, _ = J.reference_session(ref, role, scr2, f"{seed}:{role}", None)
            ok, res = C.judge_wire(decs, s, C.canon(ref.expected(scr2)))
            bad += not ok
            lines.append(f"{'ok ' if ok else 'BAD'} live   {seed}/{role}: " + "; ".join(f"{k} {_show(r)}" for k, r in res.items()))
    res = {k: C.run_decoder(d, [1] * 200_000) for k, d in decs.items()}
    ok = all(r == ([], []) for r in res.values())
    bad += not ok
    lines.append(f"{'ok ' if ok else 'BAD'} idle: " + "; ".join(f"{k} {_show(r)}" for k, r in res.items()))
    kit = len(lines)
    rng = random.Random("duplex-agree-random")
    n, rbad, caps = 0, 0, 0
    while n < n_random:
        scr = C.canon(ref.script(rng))
        corner = rng.choice([None, None] + list(ref.CORNERS))
        s = ref.encode(scr, random.Random(f"agree-random:{n}"), corner)
        ok, res = C.judge_wire(decs, s, C.canon(ref.expected(scr)))
        if not ok:
            rbad += 1
            lines.append(f"BAD random {n} corner {corner}: " + "; ".join(f"{k} {_show(r)}" for k, r in res.items()))
        n += len(scr)
        caps += 1
    # the same damage on both: strings and exchanges must be equal, not only accept / reject
    strict = sum(1 for l in lines if l.startswith("BAD"))
    lines.append(f"{'ok ' if not rbad else 'BAD'} random: {n} random messages in {caps} sessions, "
                 f"{rbad} session(s) where a decoder differs from the script")
    lines.append(f"{'AGREE' if not bad and not rbad else 'DISAGREE'}: {kit} kit cases, {bad} failed; "
                 f"random {'ok' if not rbad else 'FAILED'}")
    open(os.path.join(SQ, "agree.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(l for l in lines if l.startswith("BAD"))[:3000])
    print(lines[-1])
    return not bad and not rbad


# ---------------------------------------------------------------- tasks

OUTCOME_NOTE = ("The judge compares it with the outcome the spec requires, key for key "
                "(`result`, `tries`, and `total` when the result is `ok`).")
RETURNS = ("every good request your firmware answered YES, in the order received, each as "
           '`{{"tag": t, "data": [...], "try": k}}` (the spec\'s request plus its try number). A request it '
           "answered NO, or did not answer, is not in the list.")
NOISE_NOTE = """
## How requests get damaged in this test

The spec lets a request arrive damaged. Here that happens by noise on LINE,
and only so: at the end of the last data run of some of your ASK bursts,
something else holds LINE low for up to 80 samples after you release it. The
answerer then finds a failing check and says NO, with its window measured
from the edge E as it is on the wire. On other tries no reply comes at all.
"""


def tasks():
    ref = load(os.path.join(SQ, "ref.py"), "dx_ref_t")
    spec = open(os.path.join(SQ, "SPEC.md")).read().strip()
    spec = re.sub(r"^# ", "### ", spec, count=1, flags=re.M)
    pins = ", ".join(f"wire {k} ({w}) on pin {k} (uio[{k}])" for k, w in enumerate(ref.WIRES))
    for pid, d in PIDS.items():
        t = open(os.path.join(DXD, f"task_template_{d}.md")).read()
        t = (t.replace("{pid}", pid).replace("{name}", ref.NAME).replace("{pins}", pins)
             .replace("{asker}", "the spec's asker").replace("{answerer}", "the spec's answerer")
             .replace("{outcome_note}", OUTCOME_NOTE).replace("{returns}", RETURNS))
        t = t.replace("{{", "{").replace("}}", "}")
        if d == "ask":
            t = t.replace("## Host\n", NOISE_NOTE.lstrip("\n") + "\n## Host\n", 1)
        t = t.replace("{spec}", spec)
        os.makedirs(os.path.join(SQ, "tasks", pid), exist_ok=True)
        open(os.path.join(SQ, "tasks", pid, "TASK.md"), "w").write(t)
        print("wrote", os.path.join(SQ, "tasks", pid, "TASK.md"))


# ---------------------------------------------------------------- sandboxes and sessions

import invented as I                        # noqa: E402  (claude_settings, claude_run, check, periph)

PROGRAMMER_PEMU = I.PROGRAMMER_PEMU
CODEX_MODEL, CODEX_EFFORT = "gpt-6.3-astra", "high"   # as the invented round (and the owner's Codex default)
TIMEOUT = {"inventor": 7200, "decoder2": 3600, "programmer": 10800, "reviewer": 3600}


def work_dir(role, name):
    if role in ("inventor", "decoder2"):
        return "dx"
    if role == "programmer":
        return name.rsplit("-", 1)[0] if name.endswith(("-claude", "-gpt")) else name
    return "all"


def handin_names():
    return [f"{p}-{v}" for p in PIDS for v in ("claude", "gpt")]


def sources(role, name):
    out = {}
    if role == "inventor":
        out["ENVELOPE.md"] = os.path.join(DKIT, "ENVELOPE.md")
        out["kit/spec_template.md"] = os.path.join(DKIT, "spec_template.md")
    elif role == "decoder2":
        for f in ("dec_template.py", "dec_check.py"):
            out[f"kit/{f}"] = os.path.join(DKIT, f)
        out["stranger/dx/SPEC.md"] = os.path.join(SQ, "SPEC.md")
    elif role == "programmer":
        pid = work_dir(role, name)
        out["docs/isa.md"] = os.path.join(ROOT, "docs", "isa.md")
        out["docs/programming.md"] = os.path.join(ROOT, "docs", "programming.md")
        for f in PROGRAMMER_PEMU:
            out[f"sw/pemu/{f}"] = os.path.join(ROOT, "sw", "pemu", f)
        out["sw/pemu/periph.py"] = None
        out["stranger/kit/rxcommon.py"] = os.path.join(HERE, "receive", "rxcommon.py")
        out["stranger/kit/dxcommon.py"] = os.path.join(DKIT, "dxcommon.py")
        out["stranger/kit/run_duplex.py"] = os.path.join(DKIT, "run_duplex.py")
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
        out["stranger/all/DUPLEX-PREREG.md"] = os.path.join(HERE, "DUPLEX-PREREG.md")
    else:
        raise ValueError(role)
    return out


def prompt(role, name):
    if role == "programmer":
        pid = work_dir(role, name)
        return open(os.path.join(DXD, "prompts", f"programmer-{PIDS[pid]}.txt")).read().replace("{pid}", pid)
    return open(os.path.join(DXD, "prompts", f"{role}.txt")).read()


def make(role, name, dest):
    st = I._git("status", "--porcelain", "--", "docs/isa.md", "docs/programming.md", "sw/pemu",
                "stranger/invented", "stranger/receive", "stranger/duplex", "stranger/inv-duplex/SPEC.md",
                "stranger/inv-duplex/tasks")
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
    for d in (".tmp", ".access", ".harness"):
        os.makedirs(os.path.join(dest, d))
    open(os.path.join(dest, ".harness", "sitecustomize.py"), "w").write(I.R.SITECUSTOMIZE)
    open(os.path.join(dest, "PROMPT.txt"), "w").write(prompt(role, name))
    for rel in src:
        os.chmod(os.path.join(dest, rel), 0o444)
    os.chmod(os.path.join(dest, ".harness", "sitecustomize.py"), 0o444)
    open(os.path.join(dest, "SOURCE.txt"), "w").write(f"DUPLEX round {role} {name}\ncommit {head}\n")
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
        hdr = {"type": "harness", "round": "duplex", "role": role, "name": name, "attempt": attempt,
               "model": CODEX_MODEL, "reasoning_effort": CODEX_EFFORT, "codex": ver,
               "sandbox": "codex exec -s workspace-write (macOS seatbelt; no Docker, see DUPLEX-DEVIATIONS.md)",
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




SHIM = """\"\"\"DUPLEX round hand-in, joined to the protocol by stranger/duplex.py.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here;
the protocol is stranger/inv-duplex/ (SPEC.md, ref.py, dec2.py).\"\"\"
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SQ = os.path.dirname(os.path.dirname(_HERE))
sys.path.insert(0, os.path.join(os.path.dirname(_SQ), "duplex"))
import dxjudge as _J                        # noqa: E402

ROLE = "{role}"
SEED_KEY = "duplex"   # the judge's rng is random.Random("duplex:<beacon>"), the same for both vendors of a role
WIRES = ['LINE']


async def scenario(b, rng, corner=None, out=None):
    \"\"\"Run this hand-in on bench b; returns the report, raises on a FAIL.\"\"\"
    return await _J.scenario(b, rng, ROLE, _HERE, corner=corner, inv=_SQ, out=out)
"""


def back(hid):
    pid = hid.rsplit("-", 1)[0]
    me, lg = _paths("programmer", hid)
    src = os.path.join(me, "stranger", pid)
    out = os.path.join(HANDINS, hid)
    if os.path.exists(out):
        sys.exit(f"{out} exists; not overwriting")
    shutil.copytree(src, out, ignore=I.IGNORE)
    open(os.path.join(out, "attempt.py"), "w").write(SHIM.replace("{role}", PIDS[pid]))
    print("hand-in", hid, "->", out)


# ---------------------------------------------------------------- judging

def seed_word():
    return open(os.path.join(SQ, "beacon-seed.txt")).read().split()[0]


def _attempt(hid):
    return load(os.path.join(HANDINS, hid, "attempt.py"), f"dx_att_{hid.replace('-', '_')}")


def judge():
    """Model verdicts (DUPLEX-PREREG.md, "Judging"). The verdict run draws
    the other device's timing from the seed; the runs at each corner are
    reported outside the verdict. Each verdict run's capture is kept
    (results/<hid>.capture.json: run lengths) for the controls."""
    from pemu.bench import ModelBench
    import dxjudge as J
    os.makedirs(RESULTS, exist_ok=True)
    ref, _ = protocol()
    seed = f"{SEED_KEY}:{seed_word()}"
    lines = []
    for hid in handin_names():
        pid = hid.rsplit("-", 1)[0]
        d = os.path.join(HANDINS, hid)
        rec = {"name": hid, "role": PIDS[pid], "seed": seed, "runs": []}
        if not os.path.isfile(os.path.join(d, "handin.py")):
            rec["runs"].append({"verdict": "FAIL", "why": ["no handin.py"], "corner": None})
            lines.append(f"{hid} {PIDS[pid]}: FAIL  no handin.py")
        else:
            att = _attempt(hid)
            for corner in [None] + list(ref.CORNERS):
                b = ModelBench()
                t0 = time.time()
                J.scenario.last = J.scenario.last_wire = None
                try:
                    rep = asyncio.run(att.scenario(b, random.Random(seed), corner=corner))
                except AssertionError:
                    rep = dict(J.scenario.last)
                except Exception as e:           # noqa: BLE001
                    rep = {"verdict": "FAIL", "why": [f"scenario raised {e!r}"], "corner": corner}
                rep["wall_s"] = round(time.time() - t0, 1)
                rec["runs"].append(rep)
                if corner is None and J.scenario.last_wire is not None:
                    json.dump(C.runs(J.scenario.last_wire, 0),
                              open(os.path.join(RESULTS, f"{hid}.capture.json"), "w"))
                line = (f"{hid} {PIDS[pid]} [{corner or 'verdict'}]: {rep['verdict']}"
                        + (f"  {'; '.join(map(str, rep.get('why', [])[:4]))}"[:500] if rep["verdict"] != "PASS" else ""))
                print(stamp(), line, flush=True)
                lines.append(line)
        json.dump(rec, open(os.path.join(RESULTS, f"{hid}.model.json"), "w"), indent=1, default=str)
    open(os.path.join(RESULTS, "model-verdicts.txt"), "w").write(
        f"seed {seed}\n" + "\n".join(lines) + "\n")


def _replies(wire):
    """(index of the reply's first low sample, g) of every reply burst: a low
    run that starts 600..6000 samples after a rising edge and is 665 or longer."""
    out, i, n = [], 0, len(wire)
    rs = C.runs(wire, 0)
    pos = 0
    for j, (lvl, m) in enumerate(rs):
        if lvl == 0 and j >= 2 and rs[j - 1][0] == 1 and 600 <= rs[j - 1][1] <= 6000 and m >= 665:
            out.append((pos, rs[j - 1][1]))
        pos += m
    return out


def _move_reply(wire, prng, g_new):
    """One reply moved so that it starts g_new samples after E (the high
    run before it becomes g_new); the capture keeps its length."""
    pos, g = prng.choice(_replies(wire))
    d = g_new - g
    if d > 0:
        out = wire[:pos] + [1] * d + wire[pos:]
        out = out[:len(wire)]
    else:
        out = wire[:pos + d] + wire[pos:] + [1] * (-d)
    return out, f"reply at {pos} moved from {g} to {g_new} samples after E"


def controls():
    """Negative controls (DUPLEX-PREREG.md, "Controls")."""
    ref, dec2 = protocol()
    decs = {"ref": ref, "dec2": dec2}
    sw = seed_word()
    scr = C.canon(ref.script(random.Random(f"{SEED_KEY}:{sw}")))
    want = C.canon(ref.expected(scr))
    out, tot, info = [], {"broken": [0, 0], "damaged": [0, 0], "deadline": [0, 0], "wrong_script": [0, 0]}, []
    for k, f in sorted(ref.BROKEN.items()):
        s = f(scr, random.Random(f"control:duplex:{k}"))
        res = {n: C.run_decoder(d, s) for n, d in decs.items()}
        rej = all(not (m == want and not p) for m, p in res.values())
        tot["broken"][0] += 1
        tot["broken"][1] += rej
        out.append(f"broken:{k}: " + ("both reject " + json.dumps({n: sorted(set(p))[:3] for n, (m, p) in res.items()})
                                      if rej else "ACCEPTED by " + ",".join(n for n, (m, p) in res.items() if m == want and not p)))
    for hid in handin_names():
        pid = hid.rsplit("-", 1)[0]
        mj = os.path.join(RESULTS, f"{hid}.model.json")
        cj = os.path.join(RESULTS, f"{hid}.capture.json")
        if not os.path.exists(mj) or not os.path.exists(cj):
            continue
        run0 = json.load(open(mj))["runs"][0]
        if run0.get("verdict") != "PASS":
            out.append(f"{hid}: the hand-in does not pass; capture controls skipped")
            continue
        wire = [lvl for lvl, n in json.load(open(cj)) for _ in range(n)]
        hs = C.canon(ref.script(random.Random(f"{SEED_KEY}:{sw}"), PIDS[pid]))
        hwant = C.canon(ref.expected(hs))
        ok, _ = C.judge_wire(decs, wire, hwant)
        if not ok:
            out.append(f"{hid}: the kept capture does not judge as a pass; capture controls skipped")
            continue
        prng = random.Random(f"control-damage:{hid}")
        for i in range(8):
            kind = ("drop_pulse", "stretch", "extra_pulse", "truncate")[i % 4]
            s2, what = C.perturb(ref, wire, kind, prng)
            ok, res = C.judge_wire(decs, s2, hwant)
            tot["damaged"][0] += 1
            tot["damaged"][1] += not ok
            out.append(f"{hid} damaged capture {what}: {'fails' if not ok else 'STILL PASSES'}")
        for g_new in (5001, 5200, 999, 800):
            s2, what = _move_reply(wire, prng, g_new)
            ok, res = C.judge_wire(decs, s2, hwant)
            tot["deadline"][0] += 1
            tot["deadline"][1] += not ok
            out.append(f"{hid} {what}: {'fails ' + json.dumps({n: sorted(set(p))[:3] for n, (m, p) in res.items()}) if not ok else 'STILL PASSES'}")
        for g_new in (5000, 1000):
            s2, what = _move_reply(wire, prng, g_new)
            ok, res = C.judge_wire(decs, s2, hwant)
            info.append(f"{hid} (report, on the limit) {what}: {'accepted, as the spec says' if ok else 'REJECTED ' + json.dumps({n: sorted(set(p))[:3] for n, (m, p) in res.items()})}")
        other = C.canon(ref.expected(C.canon(ref.script(random.Random(f"{SEED_KEY}:other:{sw}"), PIDS[pid]))))
        ok, _ = C.judge_wire(decs, wire, other)
        tot["wrong_script"][0] += 1
        tot["wrong_script"][1] += not ok
        out.append(f"{hid} capture vs another seed's script: {'fails' if not ok else 'PASSES (bad)'}")
    summary = [f"{k}: {v[1]} of {v[0]} rejected" for k, v in tot.items()]
    open(os.path.join(RESULTS, "controls.txt"), "w").write(
        "\n".join(summary + [""] + out + ["", "Outside the controls (a reply moved onto the window's limits):"] + info) + "\n")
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
