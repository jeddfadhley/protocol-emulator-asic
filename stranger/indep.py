"""Independent task-writer round (INDEP-PREREG.md): GPT sessions write the
protocols, the hidden tests, the second decoders and the judge; Claude
sessions program the chip. The harness is the invented round's (invented.py,
invcommon.py, txcommon.py, rxcommon.py) and the SQUISH round's session code
(squish.py), with roles moved to the other vendor. Everything of the round
lives in stranger/inv-indep/; the harness's own files in stranger/indep/.

    python3 stranger/indep.py examples                 # practice records for the judge-writer
    python3 stranger/indep.py session <role> <name>    # one session (+ audit, transcripts kept)
    python3 stranger/indep.py judgecheck               # gptjudge against the glue on practice records
    python3 stranger/indep.py plan                     # parse the plan -> inv-indep/PLAN.json
    python3 stranger/indep.py write                    # 5 writer sessions, selftests
    python3 stranger/indep.py decode                   # 5 second-decoder sessions, agreement, one repair each
    python3 stranger/indep.py novelty                  # the novelty review
    python3 stranger/indep.py tasks                    # task sheets + SHA256SUMS-tasks
    python3 stranger/indep.py program                  # the Claude programmers, then hand-ins copied back
    python3 stranger/indep.py review                   # the GPT reviewer
    python3 stranger/indep.py beacon <unix time of the push>
    python3 stranger/indep.py judge                    # model verdicts -> inv-indep/results/
    python3 stranger/indep.py controls
    python3 stranger/indep.py table

Roles (vendor) and what each sandbox holds, and nothing else:
  judgewriter (GPT)  JUDGE-RECORD.md, the two task templates, practice records
  planner (GPT)      ENVELOPE.md, EXCLUDED.md, kit/spec_template.md
  writer (GPT)       ENVELOPE.md, EXCLUDED.md, PLAN.txt, the invented kit
  decoder2 (GPT)     the two SPEC.md of one writer, dec_template, dec_check
  novelty (GPT)      today's specs, the earlier invented specs, ENVELOPE, EXCLUDED
  programmer (Claude) TASK.md, the manual, the model, the assembler, the runner
  reviewer (GPT)     the hand-ins, task sheets, audits, INDEP-PREREG.md
"""
import asyncio
import contextlib
import glob
import hashlib
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
IND = os.path.join(HERE, "indep")            # the harness's own files
INV = os.path.join(HERE, "inv-indep")        # the round's files
INVD = os.path.join(HERE, "invented")
KIT = os.path.join(INVD, "kit")
for p in (os.path.join(ROOT, "sw"), HERE, KIT, INVD, IND, os.path.join(HERE, "receive")):
    if p not in sys.path:
        sys.path.insert(0, p)
import invcommon as C                        # noqa: E402
import invented as I                         # noqa: E402  (claude_settings, claude_run, check, periph)
import indepjudge as IJ                      # noqa: E402

RUN = os.path.expanduser(os.environ.get("INDEP_RUN", "~/indep-run"))
RESULTS = os.path.join(INV, "results")
HANDINS = os.path.join(INV, "handins")
CODEX_MODEL, CODEX_EFFORT = "gpt-6.3-astra", "high"
VENDOR = {"judgewriter": "gpt", "planner": "gpt", "writer": "gpt", "decoder2": "gpt", "novelty": "gpt",
          "programmer": "gpt", "reviewer": "gpt"}   # programmer: Claude until 21 Dec 13:00 UTC (INDEP-DEVIATIONS.md)
TIMEOUT = {"judgewriter": 3600, "planner": 1800, "writer": 7200, "decoder2": 3600, "novelty": 3600,
           "programmer": 10800, "reviewer": 3600, "repair": 3600}
WRITERS = ["w1", "w2", "w3", "w4", "w5"]
PIDS = [f"g{k:02d}" for k in range(1, 11)]
EARLIER = os.path.join(HERE, "inv")          # the invented round's protocols (for the novelty review)
I.PARALLEL = 2
I.MAXLOAD = 12.0


def stamp():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def log(*a):
    print(stamp(), *a, flush=True)


def load(path, name):
    return IJ.J._load(path, name)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# ---------------------------------------------------------------- plan and status

def plan():
    p = os.path.join(INV, "PLAN.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def parse_plan():
    """inv-indep/plan/PLAN.txt (the planner's file, unchanged) -> PLAN.json."""
    out = {}
    for ln in open(os.path.join(INV, "plan", "PLAN.txt")):
        m = re.match(r"^\s*(g\d\d)\s*\|\s*(send|receive)\s*\|\s*([^|]+?)\s*\|\s*(.+?)\s*$", ln)
        if m:
            out[m.group(1)] = {"direction": "tx" if m.group(2) == "send" else "rx", "name": m.group(3),
                               "concept": m.group(4), "line": ln.strip()}
    ok = sorted(out) == PIDS and sum(v["direction"] == "tx" for v in out.values()) == 5
    for k, pid in enumerate(PIDS):
        if pid in out:
            out[pid]["writer"] = WRITERS[k // 2]
    json.dump(out, open(os.path.join(INV, "PLAN.json"), "w"), indent=1, sort_keys=True)
    log(f"plan: {len(out)} protocols, {sum(v['direction'] == 'tx' for v in out.values())} send; "
        f"{'OK' if ok else 'NOT AS ASKED'}")
    return ok


def writer_pids(w):
    return [p for p in PIDS if plan().get(p, {}).get("writer") == w]


def status():
    p = os.path.join(INV, "STATUS.json")
    return json.load(open(p)) if os.path.exists(p) else {}


def set_status(pid, **kw):
    st = status()
    st.setdefault(pid, {}).update(kw)
    json.dump(st, open(os.path.join(INV, "STATUS.json"), "w"), indent=1, sort_keys=True)


def in_pool(pid):
    return not status().get(pid, {}).get("dropped")


def entered():
    return [p for p in PIDS if p in plan() and in_pool(p)]


def handin_names():
    return [f"{p}-gpt" for p in entered()]


# ---------------------------------------------------------------- sandboxes

def work_dir(role, name):
    if role in ("writer", "decoder2"):
        return name
    if role == "programmer":
        return name.rsplit("-", 1)[0]
    return {"planner": "plan", "judgewriter": "judge"}.get(role, "all")


def decoder2_pids(name):
    """A decoder2 session: <writer> (its pool protocols) or <pid>-r (a repaired one)."""
    if name.endswith("-r"):
        return [name[:-2]]
    return [p for p in writer_pids(name) if in_pool(p) and os.path.isfile(os.path.join(INV, p, "SPEC.md"))]


def sources(role, name):
    out = {}
    env = os.path.join(KIT, "ENVELOPE.md")
    exc = os.path.join(IND, "kit", "EXCLUDED.md")
    if role == "judgewriter":
        out["JUDGE-RECORD.md"] = os.path.join(IND, "JUDGE-RECORD.md")
        out["task_send.md"] = os.path.join(INVD, "task_template_tx.md")
        out["task_receive.md"] = os.path.join(INVD, "task_template_rx.md")
        out["examples/xuart/ref.py"] = os.path.join(INVD, "example", "inv", "xuart", "ref.py")
        out["examples/xuart/dec2.py"] = os.path.join(INVD, "example", "inv", "xuart", "dec2.py")
        out["examples/xuart/SPEC.md"] = os.path.join(INVD, "example", "inv", "xuart", "SPEC.md")
        for f in ("xuart-tx.record.json", "xuart-rx.record.json"):
            out[f"examples/{f}"] = os.path.join(IND, "examples", f)
    elif role == "planner":
        out["ENVELOPE.md"], out["EXCLUDED.md"] = env, exc
        out["kit/spec_template.md"] = os.path.join(KIT, "spec_template.md")
    elif role == "writer":
        out["ENVELOPE.md"], out["EXCLUDED.md"] = env, exc
        out["PLAN.txt"] = os.path.join(INV, "plan", "PLAN.txt")
        for f in ("invcommon.py", "selftest.py", "proto_template.py", "spec_template.md"):
            out[f"kit/{f}"] = os.path.join(KIT, f)
    elif role == "decoder2":
        for f in ("dec_template.py", "dec_check.py"):
            out[f"kit/{f}"] = os.path.join(KIT, f)
        for pid in decoder2_pids(name):
            out[f"stranger/{name}/{pid}/SPEC.md"] = os.path.join(INV, pid, "SPEC.md")
    elif role == "novelty":
        for pid in entered():
            out[f"stranger/all/specs/{pid}/SPEC.md"] = os.path.join(INV, pid, "SPEC.md")
        for d in sorted(glob.glob(os.path.join(EARLIER, "f[0-9][0-9][ab]"))):
            if os.path.isfile(os.path.join(d, "SPEC.md")):
                out[f"stranger/all/earlier/{os.path.basename(d)}/SPEC.md"] = os.path.join(d, "SPEC.md")
        out["stranger/all/earlier/squish/SPEC.md"] = os.path.join(HERE, "inv-squish", "SPEC.md")
        out["stranger/all/earlier/xuart/SPEC.md"] = os.path.join(INVD, "example", "inv", "xuart", "SPEC.md")
        out["stranger/all/ENVELOPE.md"], out["stranger/all/EXCLUDED.md"] = env, exc
    elif role == "programmer":
        pid = work_dir(role, name)
        out["docs/isa.md"] = os.path.join(ROOT, "docs", "isa.md")
        out["docs/programming.md"] = os.path.join(ROOT, "docs", "programming.md")
        for f in I.PROGRAMMER_PEMU:
            out[f"sw/pemu/{f}"] = os.path.join(ROOT, "sw", "pemu", f)
        out["sw/pemu/periph.py"] = None
        if plan()[pid]["direction"] == "tx":
            out["stranger/kit/txcommon.py"] = os.path.join(KIT, "txcommon.py")
            out["stranger/kit/run_tx.py"] = os.path.join(KIT, "run_tx.py")
        else:
            out["stranger/kit/rxcommon.py"] = os.path.join(HERE, "receive", "rxcommon.py")
            out["stranger/kit/run_receive.py"] = os.path.join(HERE, "receive", "run_receive.py")
        out["TASK.md"] = os.path.join(INV, "tasks", pid, "TASK.md")
    elif role == "reviewer":
        for h in handin_names():
            hd = os.path.join(HANDINS, h)
            if os.path.isdir(hd):
                for k, v in I._walk(hd, f"stranger/all/handins/{h}").items():
                    if not k.endswith("/attempt.py"):
                        out[k] = v
            pid = h.rsplit("-", 1)[0]
            out[f"stranger/all/tasks/{h}/TASK.md"] = os.path.join(INV, "tasks", pid, "TASK.md")
        for f in sorted(glob.glob(os.path.join(RESULTS, "audit-programmer-*.txt"))):
            out[f"stranger/all/audits/{os.path.basename(f)}"] = f
        out["stranger/all/INDEP-PREREG.md"] = os.path.join(HERE, "INDEP-PREREG.md")
    else:
        raise ValueError(role)
    return out


def prompt(role, name):
    P = os.path.join(IND, "prompts")
    if role in ("judgewriter", "planner", "novelty", "reviewer"):
        return open(os.path.join(P, f"{role}.txt")).read()
    if role == "writer":
        pl = plan()
        pids = writer_pids(name)
        return (open(os.path.join(P, "writer.txt")).read()
                .replace("{concepts}", "\n".join("  " + " | ".join(
                    [p, pl[p]["name"], pl[p]["concept"]]) for p in pids))
                .replace("{folders}", " and ".join(f"stranger/{name}/{p}/" for p in pids))
                .replace("{work}", name))
    if role == "decoder2":
        pids = decoder2_pids(name)
        return (open(os.path.join(INVD, "prompts", "decoder2.txt")).read()
                .replace("{specs}", ", ".join(f"stranger/{name}/{p}/SPEC.md" for p in pids))
                .replace("{work}", name))
    if role == "programmer":
        pid = work_dir(role, name)
        return (open(os.path.join(INVD, "prompts", f"programmer-{plan()[pid]['direction']}.txt")).read()
                .replace("{pid}", pid))
    raise ValueError(role)


COPIED = ["docs/isa.md", "docs/programming.md", "sw/pemu", "stranger/invented", "stranger/receive",
          "stranger/indep", "stranger/inv-indep"]


def make(role, name, dest):
    st = I._git("status", "--porcelain", "--", *COPIED)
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
        elif rel.endswith(".record.json"):       # practice records: paths made local to the sandbox
            open(out, "w").write(open(path).read().replace("@BASE@", dest))
        else:
            shutil.copy2(path, out)
    w = work_dir(role, name)
    os.makedirs(os.path.join(dest, "stranger", w), exist_ok=True)
    if role == "writer":
        for p in writer_pids(name):
            os.makedirs(os.path.join(dest, "stranger", w, p), exist_ok=True)
    if role == "decoder2":
        for p in decoder2_pids(name):
            os.makedirs(os.path.join(dest, "stranger", w, p), exist_ok=True)
    for d in (".tmp", ".access", ".harness"):
        os.makedirs(os.path.join(dest, d))
    open(os.path.join(dest, ".harness", "sitecustomize.py"), "w").write(I.R.SITECUSTOMIZE)
    open(os.path.join(dest, "PROMPT.txt"), "w").write(prompt(role, name))
    for rel in src:
        os.chmod(os.path.join(dest, rel), 0o444)
    os.chmod(os.path.join(dest, ".harness", "sitecustomize.py"), 0o444)
    open(os.path.join(dest, "SOURCE.txt"), "w").write(f"independent task-writer round {role} {name}\ncommit {head}\n")
    log(f"{role} sandbox for {name}: {dest} ({len(src)} files, {head[:12]})")


def _paths(role, name):
    return os.path.join(RUN, role, name), os.path.join(RUN, role + "-logs", name)


# ---------------------------------------------------------------- sessions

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
    I.load_ok()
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
    log(f"claude {role} {name}: {v} ({k - 1} resumes)")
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


def codex_cmd(me, resume=None, text="Continue."):
    common = ["--json", "--strict-config", "--skip-git-repo-check"]
    for f in CODEX_DISABLE:
        common += ["--disable", f]
    if resume:
        return ["codex", "exec", "resume", resume, *common, text]
    return ["codex", "exec", *common, "-s", "workspace-write", "-C", me, "-"]


def codex_session(role, name, tag="", text=None):
    """One GPT session (as squish.py's). tag "-repair" with text resumes the
    finished session `name` with that text (the writer's one repair)."""
    import xvendor as X
    me, lg = _paths(role, name)
    done = os.path.join(lg, f"DONE{tag}")
    if os.path.exists(done):
        return open(done).read().strip()
    os.makedirs(lg, exist_ok=True)
    if not os.path.exists(me):
        make(role, name, me)
    home = codex_home(lg)
    env = {k: v for k, v in os.environ.items() if not re.match(r"^(CLAUDE|AI_AGENT|CODEX)", k)}
    env.update(CODEX_HOME=home, GIT_CONFIG_GLOBAL="/dev/null", TMPDIR=f"{me}/.tmp", TMP=f"{me}/.tmp",
               TEMP=f"{me}/.tmp", R3_ROOT=me, PYTHONPATH=f"{me}/.harness")
    first = os.path.join(lg, "transcript.codex.jsonl")

    def one(attempt, resume=None, say="Continue."):
        out = os.path.join(lg, f"transcript{tag}.codex.jsonl" if attempt == 0
                           else f"transcript{tag}-continue{attempt}.codex.jsonl")
        if os.path.exists(out):
            raise SystemExit(f"{out} exists; never overwritten")
        cmd = codex_cmd(me, resume, say)
        ver = subprocess.run(["codex", "--version"], capture_output=True, text=True).stdout.strip()
        hdr = {"type": "harness", "round": "indep", "role": role, "name": name, "attempt": attempt, "tag": tag,
               "model": CODEX_MODEL, "reasoning_effort": CODEX_EFFORT, "codex": ver,
               "sandbox": "codex exec -s workspace-write (macOS seatbelt, as the SQUISH round)",
               "time": stamp(), "cmd": cmd}
        open(out, "w").write(json.dumps(hdr) + "\n")
        open(os.path.join(lg, "times.txt"), "a").write(f"start {os.path.basename(out)} {stamp()}\n")
        to = False
        with open(out, "a") as so, open(os.path.join(lg, "stderr.txt"), "a") as se:
            stdin = open(os.path.join(me, "PROMPT.txt")) if resume is None else subprocess.DEVNULL
            p = subprocess.Popen(cmd, cwd=me, env=env, stdin=stdin, stdout=so, stderr=se)
            try:
                rc = p.wait(timeout=TIMEOUT["repair" if tag else role])
            except subprocess.TimeoutExpired:
                to = True
                p.kill()
                rc = p.wait()
        v = X.classify(out, rc, to)
        open(os.path.join(lg, "times.txt"), "a").write(f"exit {rc} {stamp()} {v}\n")
        return v
    I.load_ok()
    if tag:
        v = one(0, resume=X.thread_id(first), say=text)
    else:
        v = one(0)
    n = 1
    while v.startswith("fault") and n <= 2:
        if "usage limit" in v.lower() or "rate limit" in v.lower():
            break
        tid = X.thread_id(first)
        v = one(n, resume=tid) if tid else one(n)
        n += 1
    open(done, "w").write(f"{v}; {n - 1} resumes; {stamp()}\n")
    log(f"codex {role} {name}{tag}: {v} ({n - 1} resumes)")
    return v


def audit(role, name):
    me, lg = _paths(role, name)
    os.makedirs(RESULTS, exist_ok=True)
    out = os.path.join(RESULTS, f"audit-{role}-{name}.txt")
    I.sources, I.work_dir = sources, work_dir
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        try:
            I.check(role, name, me, lg)
        except BaseException as e:           # noqa: BLE001
            print(f"audit raised {e!r}")
    open(out, "w").write(buf.getvalue())
    return out


def keep_transcripts(role, name):
    me, lg = _paths(role, name)
    dst = os.path.join(INV, "transcripts", f"{role}-{name}")
    os.makedirs(dst, exist_ok=True)
    for f in os.listdir(lg):
        p = os.path.join(lg, f)
        if os.path.isfile(p) and f != "settings.json":
            shutil.copy2(p, os.path.join(dst, f))
    shutil.copy2(os.path.join(me, "PROMPT.txt"), os.path.join(dst, "PROMPT.txt"))
    for f in glob.glob(os.path.join(lg, "codex-home", "sessions", "**", "*.jsonl"), recursive=True):
        shutil.copy2(f, os.path.join(dst, "codex-rollout-" + os.path.basename(f)))


def premake(role, names):
    """Every sandbox of a phase is made before its first session starts (the
    tree is clean then; audits and transcripts land in it as sessions end)."""
    for n in names:
        me, lg = _paths(role, n)
        if not os.path.exists(me) and not os.path.exists(os.path.join(lg, "DONE")):
            make(role, n, me)


def session(role, name):
    v = (claude_session if VENDOR[role] == "claude" else codex_session)(role, name)
    audit(role, name)
    keep_transcripts(role, name)
    return v


# ---------------------------------------------------------------- judge-writer, practice records

EX = os.path.join(INVD, "example")


async def _record(bench, rng, pid, direction, hd, inv):
    try:
        await IJ.scenario(bench, rng, pid, direction, hd, inv=inv)
    except AssertionError:
        pass
    return IJ.scenario.last


def practice(seed="practice"):
    """The organiser's practice hand-ins (invented/example) through the bench glue: two records."""
    from pemu.bench import ModelBench
    out = {}
    for name, d in (("xuart-tx", "tx"), ("xuart-rx", "rx")):
        rep = asyncio.run(_record(ModelBench(), random.Random(f"{name}:{seed}"), "xuart", d,
                                  os.path.join(EX, name), os.path.join(EX, "inv")))
        out[name] = rep
    return out


def examples():
    os.makedirs(os.path.join(IND, "examples"), exist_ok=True)
    for name, rep in practice().items():
        rec = rep["record"]
        rec["ref"], rec["dec2"] = "@BASE@/examples/xuart/ref.py", "@BASE@/examples/xuart/dec2.py"
        json.dump(rec, open(os.path.join(IND, "examples", f"{name}.record.json"), "w"))
        log(f"practice record {name}: glue verdict {rep['glue_verdict']}, {rep['clocks']} clocks")


def back_judge():
    me, _ = _paths("judgewriter", "judge")
    src = os.path.join(me, "stranger", "judge")
    dst = os.path.join(INV, "judge")
    if os.path.exists(dst):
        sys.exit(f"{dst} exists; not overwriting")
    shutil.copytree(src, dst, ignore=I.IGNORE)


def mutants(rec, ref):
    """Records the judge must not pass, made mechanically from a passing one: (name, record)."""
    import copy
    out = []
    prng = random.Random(f"mutants:{rec['handin']}")

    def m(name):
        r = copy.deepcopy(rec)
        out.append((name, r))
        return r
    r = m("another message list")
    r["messages"] = list(reversed(r["messages"])) if r["messages"] != list(reversed(r["messages"])) \
        else r["messages"][1:]
    r["payload_bits"] = list(reversed(r["payload_bits"]))[:len(r["messages"])]
    m("bench event: clock limit")["bench_events"].append("receive: receive ran past its clock limit")
    m("bench event: pin register")["bench_events"].append("send #0: host wrote pin register 0x08")
    key = "capture" if rec["direction"] == "tx" else "signal"
    wire = IJ.unrle(rec[key])
    for kind in ("drop_pulse", "stretch", "extra_pulse", "truncate"):
        s2, what = C.perturb(ref, wire, kind, prng)
        m(f"damaged {key}: {what}")[key] = IJ.rle(s2, rec["wires"])
    if rec["direction"] == "tx":
        r = m("one send over its write limit")
        r["host"]["phases"][0]["writes"] = -(-r["payload_bits"][0] // 8) + 5
    else:
        w = sum(-(-b // 8) + 4 for b in rec["payload_bits"])
        m("host reads over the limit")["host"]["reads"] = 4 * w + 65
        m("host writes over the limit")["host"]["writes"] = w + 17
        m("nothing returned")["returned"] = None
        r = m("one message short")
        r["returned"] = r["returned"][:-1]
        r = m("one value changed")
        r["returned"] = json.loads(json.dumps(r["returned"]).replace("1", "2", 1)) \
            if "1" in json.dumps(r["returned"]) else r["returned"][::-1]
    return out


def judgecheck():
    """Before the seal: the GPT judge and the glue on the practice records and their mutants."""
    lines, bad = [], 0
    for seed in ("practice", "practice-2"):
        for name, rep in practice(seed).items():
            rec = rep["record"]
            ref = load(rec["ref"], "jc_ref")
            g = IJ.gpt_verdict(rec)
            ok = g["verdict"] == "PASS" == rep["glue_verdict"]
            bad += not ok
            lines.append(f"{'ok ' if ok else 'BAD'} {seed} {name}: gptjudge {g['verdict']}, glue {rep['glue_verdict']} {g['why'][:2]}")
            for what, r in mutants(rec, ref):
                g = IJ.gpt_verdict(r)
                c = IJ.glue_verdict(r)
                ok = g["verdict"] != "PASS" and g["verdict"] != "JUDGE ERROR"
                bad += not ok
                lines.append(f"{'ok ' if ok else 'BAD'} {seed} {name} [{what}]: gptjudge {g['verdict']}, glue {c['verdict']}")
    lines.append(f"{'JUDGE OK' if not bad else 'JUDGE NOT OK'}: {bad} case(s) wrong of {len(lines)}")
    open(os.path.join(INV, "judge", "judgecheck.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return not bad


# ---------------------------------------------------------------- writers, decoders, agreement

def back_writer(w):
    me = os.path.join(_paths("writer", w)[0], "stranger", w)
    for pid in writer_pids(w):
        src, dst = os.path.join(me, pid), os.path.join(INV, pid)
        if os.path.exists(dst):
            v = 1
            while os.path.exists(dst + f".v{v}"):
                v += 1
            shutil.move(dst, dst + f".v{v}")
        shutil.copytree(src, dst, ignore=I.IGNORE)
    if os.path.isfile(os.path.join(me, "NOTES.md")):
        shutil.copy2(os.path.join(me, "NOTES.md"), os.path.join(INV, f"{w}-writer-NOTES.md"))


def back_decoder2(name):
    me = os.path.join(_paths("decoder2", name)[0], "stranger", name)
    for pid in decoder2_pids(name):
        src, dst = os.path.join(me, pid), os.path.join(INV, pid)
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
        os.makedirs(d, exist_ok=True)
        open(os.path.join(d, "selftest.txt"), "w").write("no ref.py\nSELFTEST FAILED\n")
        return False
    r = subprocess.run([sys.executable, os.path.join(KIT, "selftest.py"), d], capture_output=True,
                       text=True, timeout=3600)
    open(os.path.join(d, "selftest.txt"), "w").write(r.stdout + r.stderr)
    last = (r.stdout.strip().splitlines() or ["(no output)"])[-1]
    log(f"selftest {pid}: {last}")
    return last == "SELFTEST OK"


def agree(pid):
    d = os.path.join(INV, pid)
    IJ.J._cache.clear()
    try:
        ref, dec2 = IJ.J.protocol(pid, INV)
    except Exception as e:                   # noqa: BLE001
        lines, ok = [f"not loaded: {e!r}", "DISAGREE: a decoder does not load"], False
    else:
        ok, lines = C.agreement(ref, {"ref": ref, "dec2": dec2})
    open(os.path.join(d, "agree.txt"), "w").write("\n".join(lines) + "\n")
    log(f"agree {pid}: {lines[-1]}")
    return ok


def phase_write():
    premake("writer", WRITERS)
    I.parallel([lambda w=w: session("writer", w) for w in WRITERS])
    for w in WRITERS:
        back_writer(w)
    for pid in PIDS:
        if not selftest(pid):
            set_status(pid, dropped="selftest failed after the writer's session")


def phase_decode():
    names = [w for w in WRITERS if decoder2_pids(w)]
    premake("decoder2", names)
    I.parallel([lambda w=w: session("decoder2", w) for w in names])
    for w in names:
        back_decoder2(w)
    bad = [p for p in entered() if not agree(p)]
    for pid in bad:                          # one repair each
        set_status(pid, repaired=True)
    by_writer = {}
    for pid in bad:
        by_writer.setdefault(plan()[pid]["writer"], []).append(pid)

    def repair(w, pids):
        for pid in pids:
            rep = "\n".join(l for l in open(os.path.join(INV, pid, "agree.txt")) if l.startswith("BAD"))[:6000]
            text = (open(os.path.join(IND, "prompts", "repair.txt")).read()
                    .replace("{pid}", pid).replace("{report}", rep))
            codex_session("writer", w, tag=f"-repair-{pid}", text=text)
        audit("writer", w)
        keep_transcripts("writer", w)
    I.parallel([lambda w=w, ps=ps: repair(w, ps) for w, ps in by_writer.items()])
    for w, ps in by_writer.items():
        me = os.path.join(_paths("writer", w)[0], "stranger", w)
        for pid in ps:
            dst = os.path.join(INV, pid)
            shutil.move(dst, dst + ".v1")
            shutil.copytree(os.path.join(me, pid), dst, ignore=I.IGNORE)
        if os.path.isfile(os.path.join(me, "NOTES.md")):
            shutil.copy2(os.path.join(me, "NOTES.md"), os.path.join(INV, f"{w}-writer-NOTES.md"))
    still = []
    for pid in bad:
        if not selftest(pid):
            set_status(pid, dropped="selftest failed after its repair")
        else:
            still.append(pid)
    return still                             # these need a fresh decoder2 (after a commit): phase_decode2


def phase_decode2(pids):
    premake("decoder2", [p + "-r" for p in pids])
    I.parallel([lambda p=p: session("decoder2", p + "-r") for p in pids])
    for p in pids:
        back_decoder2(p + "-r")
        if not agree(p):
            set_status(p, dropped="the two decoders still disagree after the one repair")


def phase_novelty():
    session("novelty", "novelty")
    me, _ = _paths("novelty", "novelty")
    src = os.path.join(me, "stranger", "all", "novelty.md")
    if not os.path.isfile(src):
        log("novelty: no novelty.md")
        return
    shutil.copy2(src, os.path.join(INV, "novelty.md"))
    for ln in open(src):
        m = re.match(r"^\s*VERDICT\s+(g\d\d)\s+(NOVEL|NEAR-COPY)\b(.*)$", ln)
        if m:
            set_status(m.group(1), novelty=m.group(2))
            if m.group(2) == "NEAR-COPY":
                set_status(m.group(1), dropped="novelty review: NEAR-COPY" + m.group(3)[:200])
    log("novelty:", {p: status().get(p, {}).get("novelty") for p in PIDS})


def tasks():
    lines = []
    for pid in entered():
        ref = load(os.path.join(INV, pid, "ref.py"), f"t_ref_{pid}")
        d = plan()[pid]["direction"]
        spec = open(os.path.join(INV, pid, "SPEC.md")).read().strip()
        spec = re.sub(r"^# ", "### ", spec, count=1, flags=re.M)
        if d == "tx":
            pins = ", ".join(f"wire {k} ({w}) on pin {k} (uio[{k}])" for k, w in enumerate(ref.WIRES))
        else:
            pins = ", ".join(f"wire {k} ({w}) on ui_in[{k}]" for k, w in enumerate(ref.WIRES))
        t = open(os.path.join(INVD, f"task_template_{d}.md")).read()
        t = t.replace("{pid}", pid).replace("{name}", ref.NAME).replace("{pins}", pins)
        t = t.replace("{{", "{").replace("}}", "}").replace("{spec}", spec)
        os.makedirs(os.path.join(INV, "tasks", pid), exist_ok=True)
        open(os.path.join(INV, "tasks", pid, "TASK.md"), "w").write(t)
        for f in ("SPEC.md", "ref.py", "dec2.py"):
            lines.append(f"{sha(os.path.join(INV, pid, f))}  {pid}/{f}")
        lines.append(f"{sha(os.path.join(INV, 'tasks', pid, 'TASK.md'))}  tasks/{pid}/TASK.md")
    for f in sorted(glob.glob(os.path.join(INV, "judge", "*.py"))) + [
            os.path.join(IND, "indepjudge.py"), os.path.abspath(__file__), os.path.join(KIT, "invcommon.py"),
            os.path.join(KIT, "txcommon.py"), os.path.join(HERE, "receive", "rxcommon.py"),
            os.path.join(INVD, "invjudge.py")]:
        lines.append(f"{sha(f)}  {os.path.relpath(f, HERE)}")
    open(os.path.join(INV, "SHA256SUMS-tasks"), "w").write("\n".join(lines) + "\n")
    log(f"tasks: {len(entered())} task sheets; SHA256SUMS-tasks {len(lines)} files")


# ---------------------------------------------------------------- programmers, review

def back(hid):
    pid = hid.rsplit("-", 1)[0]
    me, _ = _paths("programmer", hid)
    src = os.path.join(me, "stranger", pid)
    out = os.path.join(HANDINS, hid)
    if os.path.exists(out):
        return
    shutil.copytree(src, out, ignore=I.IGNORE)
    open(os.path.join(out, "attempt.py"), "w").write(IJ.shim(pid, plan()[pid]["direction"]))
    log("hand-in", hid, "->", out)


def phase_program():
    premake("programmer", handin_names())
    I.parallel([lambda h=h: session("programmer", h) for h in handin_names()])
    for h in handin_names():
        back(h)


def phase_review():
    session("reviewer", "review")
    me, _ = _paths("reviewer", "review")
    src = os.path.join(me, "stranger", "all", "review.md")
    if os.path.isfile(src):
        shutil.copy2(src, os.path.join(RESULTS, "review.md"))


# ---------------------------------------------------------------- beacon, judging

def beacon(pushed):
    t = I.after(int(pushed), 1800, 900)
    return I.fetch_beacon(t, os.path.join(INV, "beacon-seed.txt"), os.path.join(RESULTS, "beacon"))


def seed_word():
    return open(os.path.join(INV, "beacon-seed.txt")).read().split()[0]


def _attempt(hid):
    return load(os.path.join(HANDINS, hid, "attempt.py"), f"indep_att_{hid.replace('-', '_')}")


def slim(rep):
    """A report without its record's signal (kept apart, in <hand-in>.record.json)."""
    r = dict(rep)
    r.pop("record", None)
    return r


def judge():
    """Model verdicts (INDEP-PREREG.md, "Judging"): the GPT judge on each run's record."""
    from pemu.bench import ModelBench
    os.makedirs(RESULTS, exist_ok=True)
    sw = seed_word()
    lines = []
    for hid in handin_names():
        pid = hid.rsplit("-", 1)[0]
        d = plan()[pid]["direction"]
        seed = f"{pid}-indep:{sw}"
        rec = {"name": hid, "direction": d, "seed": seed, "runs": []}
        if not os.path.isfile(os.path.join(HANDINS, hid, "handin.py")):
            rec["runs"].append({"verdict": "FAIL", "why": ["no handin.py"], "corner": None})
            lines.append(f"{hid} {d} [verdict]: FAIL  no handin.py")
        else:
            ref = load(os.path.join(INV, pid, "ref.py"), f"j_ref_{pid}")
            for corner in [None] + (list(ref.CORNERS) if d == "rx" else []):
                t0 = time.time()
                try:
                    att = _attempt(hid)
                    try:
                        rep = asyncio.run(att.scenario(ModelBench(), random.Random(seed), corner=corner))
                    except AssertionError:
                        rep = dict(IJ.scenario.last)
                    if corner is None and "record" in rep:
                        json.dump(rep["record"], open(os.path.join(RESULTS, f"{hid}.record.json"), "w"))
                    rep = slim(rep)
                except Exception as e:           # noqa: BLE001
                    rep = {"verdict": "FAIL", "why": [f"scenario raised {e!r}"], "corner": corner}
                rep["wall_s"] = round(time.time() - t0, 1)
                rec["runs"].append(rep)
                line = (f"{hid} {d} [{corner or 'verdict'}]: {rep['verdict']}"
                        + (f" (glue: {rep.get('glue_verdict')})" if not rep.get("judges_agree", True) else "")
                        + (f"  {'; '.join(map(str, rep.get('why', [])[:3]))}"[:400] if rep["verdict"] != "PASS" else ""))
                log(line)
                lines.append(line)
        json.dump(rec, open(os.path.join(RESULTS, f"{hid}.model.json"), "w"), indent=1, default=str)
    open(os.path.join(RESULTS, "model-verdicts.txt"), "w").write(f"seed <pid>-indep:{sw}\n" + "\n".join(lines) + "\n")


def controls():
    """INDEP-PREREG.md, "Controls": every one must not PASS. Verdicts by the GPT judge."""
    import copy
    sw = seed_word()
    out, tot = [], {}

    def count(group, rejected, text):
        t = tot.setdefault(group, [0, 0])
        t[0] += 1
        t[1] += bool(rejected)
        out.append(f"{group}: {text}: {'rejected' if rejected else 'ACCEPTED (bad)'}")
    for pid in entered():
        ref = load(os.path.join(INV, pid, "ref.py"), f"c_ref_{pid}")
        msgs = C.canon(ref.messages(random.Random(f"{pid}-indep:{sw}")))
        base = {"format": 1, "handin": f"{pid}-control", "protocol": pid, "direction": "tx",
                "bench": "control", "ref": os.path.join(INV, pid, "ref.py"),
                "dec2": os.path.join(INV, pid, "dec2.py"), "wires": len(ref.WIRES), "messages": msgs,
                "payload_bits": [int(ref.payload_bits(m)) for m in msgs], "bench_events": [], "clocks": 0,
                "host": {"phases": [{"phase": f"send #{k}", "writes": 1} for k in range(len(msgs))]}}

        def as_capture(s):
            """A sender's signal as a send record's capture: 100,000 more clocks at its last value."""
            s = list(s) + [s[-1]] * C.TX_TAIL_CLOCKS
            return {"capture": IJ.rle(s, len(ref.WIRES)), "clocks": len(s) + 1000}
        good = dict(base, **as_capture(ref.encode(msgs, random.Random(f"control:{pid}:good"), None)))
        g = IJ.gpt_verdict(good)
        out.append(f"reference signal as a send capture, {pid}: gptjudge {g['verdict']} (expected PASS; not a control)")
        for k, f in sorted(ref.BROKEN.items()):
            s = f(msgs, random.Random(f"control:{pid}:{k}"))
            g = IJ.gpt_verdict(dict(base, **as_capture(s)))
            count("broken senders", g["verdict"] == "FAIL", f"{pid} {k}")
    for hid in handin_names():
        pid = hid.rsplit("-", 1)[0]
        rj, mj = os.path.join(RESULTS, f"{hid}.record.json"), os.path.join(RESULTS, f"{hid}.model.json")
        if not os.path.exists(rj) or json.load(open(mj))["runs"][0]["verdict"] != "PASS":
            continue
        rec = json.load(open(rj))
        ref = load(os.path.join(INV, pid, "ref.py"), f"c2_ref_{pid}")
        other = C.canon(ref.messages(random.Random(f"{pid}-indep:other:{sw}")))
        key = "capture" if rec["direction"] == "tx" else "signal"
        wire = IJ.unrle(rec[key])
        prng = random.Random(f"control-damage:{hid}")
        n = 12 if rec["direction"] == "tx" else 4
        for i in range(n):
            kind = ("drop_pulse", "stretch", "extra_pulse", "truncate")[i % 4]
            s2, what = C.perturb(ref, wire, kind, prng)
            r = copy.deepcopy(rec)
            r[key] = IJ.rle(s2, rec["wires"])
            g = IJ.gpt_verdict(r)
            count(f"damaged {key}", g["verdict"] in ("FAIL", "NO VALID TEST"), f"{hid} {what}")
        r = copy.deepcopy(rec)
        r["messages"], r["payload_bits"] = other, [int(ref.payload_bits(m)) for m in other]
        if rec["direction"] == "tx":
            r["host"]["phases"] = [{"phase": f"send #{k}", "writes": 1} for k in range(len(other))]
        g = IJ.gpt_verdict(r)
        count("another seed's messages", g["verdict"] in ("FAIL", "NO VALID TEST"), hid)
        for what, r in mutants(rec, ref):
            if what.startswith(("damaged", "another")):
                continue
            g = IJ.gpt_verdict(r)
            count("host rule and bench events", g["verdict"] in ("FAIL", "NO VALID TEST"), f"{hid} {what}")
    summary = [f"{k}: {v[1]} of {v[0]} rejected" for k, v in tot.items()]
    open(os.path.join(RESULTS, "controls.txt"), "w").write("\n".join(summary + [""] + out) + "\n")
    print("controls:", "; ".join(summary))
    return tot


def table():
    rows = ["| protocol | name | task | writer | model (GPT judge) | glue rule | RTL | lockstep |", "|---|---|---|---|---|---|---|---|"]
    for pid in PIDS:
        pl = plan().get(pid, {})
        st = status().get(pid, {})
        hid = f"{pid}-gpt"
        mj = os.path.join(RESULTS, f"{hid}.model.json")
        rj = os.path.join(RESULTS, "rtl", f"{hid}.rtl.json")
        if st.get("dropped"):
            rows.append(f"| {pid} | {pl.get('name', '')} | {pl.get('direction', '')} | {pl.get('writer', '')} | dropped: {st['dropped'][:80]} | | | |")
            continue
        m = json.load(open(mj))["runs"][0] if os.path.exists(mj) else {}
        r = json.load(open(rj)) if os.path.exists(rj) else {}
        ls = r.get("lockstep", {})
        rows.append(f"| {pid} | {pl.get('name', '')} | {pl.get('direction', '')} | {pl.get('writer', '')} | "
                    f"{m.get('verdict', '-')} | {m.get('glue_verdict', '-')} | {r.get('verdict', '-')} | "
                    f"{('same, ' + format(ls['clocks_compared'], ',') + ' clocks') if ls.get('match') else ('DIFFERS' if ls else '-')} |")
    print("\n".join(rows))


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    cmd = a[0]
    os.makedirs(INV, exist_ok=True)
    if cmd == "examples":
        examples()
    elif cmd == "session":
        session(a[1], a[2])
    elif cmd == "backjudge":
        back_judge()
    elif cmd == "judgecheck":
        sys.exit(0 if judgecheck() else 1)
    elif cmd == "backplan":
        me, _ = _paths("planner", "plan")
        shutil.copytree(os.path.join(me, "stranger", "plan"), os.path.join(INV, "plan"), ignore=I.IGNORE)
        sys.exit(0 if parse_plan() else 1)
    elif cmd == "write":
        phase_write()
    elif cmd == "decode":
        print("REPAIRED, need a fresh decoder2:", " ".join(phase_decode()))
    elif cmd == "decode2":
        phase_decode2(a[1:])
    elif cmd == "novelty":
        phase_novelty()
    elif cmd == "tasks":
        tasks()
    elif cmd == "program":
        phase_program()
    elif cmd == "review":
        phase_review()
    elif cmd == "beacon":
        print(beacon(a[1]))
    elif cmd == "judge":
        judge()
    elif cmd == "controls":
        controls()
    elif cmd == "table":
        table()
    elif cmd == "make":
        make(a[1], a[2], a[3])
    else:
        sys.exit(f"unknown command {cmd}")
