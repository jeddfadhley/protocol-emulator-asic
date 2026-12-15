"""Receive round (RECEIVE-PREREG.md): the sandboxes, the audit, and the way home.
This is Round 5's round5.py (branch stranger-round5) with the receive kit;
the isolation, access log and audit are round3.py's, unchanged.

    python3 stranger/receive.py make examiner   <decoder> <dir> [--dirty]
    python3 stranger/receive.py make programmer <decoder> <dir> [--dirty]
    python3 stranger/receive.py make taskreview|reviewer all <dir>
    python3 stranger/receive.py check <role> <decoder> <dir> <logdir>
    python3 stranger/receive.py back examiner   <decoder> <dir>   # -> stranger/rx/<decoder>/
    python3 stranger/receive.py back programmer <decoder> <dir>   # -> stranger/<decoder>-rx/
    python3 stranger/receive.py build <decoder>        # (re)write stranger/<decoder>-rx/attempt.py
    python3 stranger/receive.py selftest <decoder>     # -> stranger/rx/<decoder>/selftest.txt
    python3 stranger/receive.py seal                   # -> stranger/rx/SHA256SUMS
    python3 stranger/receive.py files <role> <decoder> # the sandbox file list
    python3 stranger/receive.py leakscan               # -> stranger/rx/leakscan.txt
    python3 stranger/receive.py judge <decoder>...     # model: verdict, corners -> stranger/results-receive/
    python3 stranger/receive.py judge-other <suffix> <out> <decoder>...  # another hand-in, this round's seed
    python3 stranger/receive.py export OUT <decoder>...  # the signals alone, for sigrok-cli

  examiner    writes the hidden test (hidden.py: the messages, the sender's
              signal, the decoder texts that prove the signal), the one-page
              task sheet (TASK.md) and NOTES.md from the sigrok decoder and
              the spec. Gets: the manual, the assembler and model, the
              stand-in that runs sigrok decoders, the decoder (pinned
              commit), the kit (template, selftest, rxcommon.py). No
              firmware (no sw/programs/), no attempts, no judge.py.
  programmer  writes the receive firmware and handin.py. Gets: TASK.md, the
              manual, the assembler and model (sw/pemu/: only the modules
              the model and the bench need; periph.py reduced to the
              pin-resolution function the bench uses), the runner
              (run_receive.py, rxcommon.py). No decoder, no hidden test, no
              signal generator, no judge, no sigrok, no example programs.
  taskreview  one session: every task sheet with its decoder and the leak scan.
  reviewer    one session: every hand-in with its task sheet and the audits.
"""
import ast
import filecmp
import hashlib
import os
import shutil
import subprocess
import sys
import sysconfig

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
KIT = os.path.join(HERE, "receive")
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, HERE)
sys.path.insert(0, KIT)
import round3 as R                            # noqa: E402  (isolation, access log, audit)
import rxcommon                               # noqa: E402

IGNORE = R.IGNORE
PRACTICE = None                               # no made-up practice protocol here
PRACTICE_DIR = None
RX = os.path.join(HERE, "rx")                 # hidden tests: stranger/rx/<decoder>/

# The cross-vendor round (XVENDOR-PREREG.md) reuses this file with
# RX_ROUND=xvendor-a or xvendor-b: hand-ins in stranger/<decoder>-xv/, its own
# results folder and output names, its own decoder list (stranger/<round>.txt)
# for the reviewers, the leak scan and the seal. Unset: the receive round,
# exactly as before.
ROUND = os.environ.get("RX_ROUND", "receive")
if ROUND not in ("receive", "xvendor-a", "xvendor-b", "xvendor-rehearsal"):
    sys.exit(f"RX_ROUND={ROUND}: receive, xvendor-a, xvendor-b or xvendor-rehearsal")
XV = ROUND != "receive"
SUFFIX = "-xv" if XV else "-rx"
RESULTS = os.path.join(HERE, f"results-{ROUND}")
PREREG = "XVENDOR-PREREG.md" if XV else "RECEIVE-PREREG.md"
TAG = f"-{ROUND}" if XV else ""               # stranger/rx/ outputs: SHA256SUMS<TAG>, ...


def round_names():
    """The decoders of this round's reviews, leak scan and seal: every folder
    (receive round, as before) or the names in stranger/<round>.txt."""
    if not XV:
        return None
    path = os.path.join(HERE, f"{ROUND}.txt")
    return [ln.split("#")[0].strip() for ln in open(path) if ln.split("#")[0].strip()]


def _in_round(d):
    names = round_names()
    return names is None or d in names

EXAMINER_PEMU = ["__init__.py", "asm.py", "host.py", "model.py", "sigrok.py"]
PROGRAMMER_PEMU = ["__init__.py", "asm.py", "bench.py", "host.py", "hostapi.py", "model.py"]
EXAMINER_KIT = ["rxcommon.py", "selftest.py", "hidden_template.py", "task_template.md"]
PROGRAMMER_KIT = ["rxcommon.py", "run_receive.py"]
COPIED = ["docs/isa.md", "docs/programming.md", "sw/pemu", "stranger/receive",
          "stranger/receive.py", "stranger/round3.py"]

SPEC_NOTE = {
    "default": ("You have no network. The protocol's public spec is what you know of it;\n"
                "name the documents and sections you rely on in TASK.md and NOTES.md.\n"),
    PRACTICE: ("This protocol is made up for a dry run; its public spec is spec/SPEC.md\n"
               "(read-only). In TASK.md give its link as spec/SPEC.md.\n"),
}
EXTRA_READ = {PRACTICE: "  spec/SPEC.md                         the protocol's spec\n"}


def _git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], capture_output=True, text=True,
                          check=True).stdout


def decoders_root(decoder):
    """The directory holding decoder/<decoder> and common/."""
    if decoder == PRACTICE:
        return os.path.join(PRACTICE_DIR, "decoders")
    from pemu import sigrok
    return sigrok.decoders_dir()


def pinned_dir():
    from pemu import sigrok
    return sigrok.decoders_dir()


def periph_reduced():
    """sw/pemu/periph.py with only what bench.py imports (resolve) and its
    helper bit(): no protocol device models."""
    path = os.path.join(ROOT, "sw", "pemu", "periph.py")
    src = open(path).read()
    tree = ast.parse(src)
    keep = [ast.get_source_segment(src, n) for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name in ("resolve", "bit")]
    assert len(keep) == 2, "periph.py no longer has resolve() and bit()"
    return ('"""Pin resolution (sw/pemu/periph.py, reduced for the receive round: only resolve()\n'
            'and bit(); the device models are left out)."""\n\n\n' + "\n\n\n".join(keep) + "\n")


def irmp_src():
    return os.path.join(os.path.dirname(pinned_dir()), "irmp")


def build_libirmp():
    """libirmp.dylib from the pinned IRMP source (as round4.py, ROUND4.md)."""
    out = os.path.join(ROOT, "build", "libirmp", "libirmp.dylib")
    glib = subprocess.run(["pkg-config", "--cflags", "--libs", "glib-2.0"], capture_output=True,
                          text=True, check=True).stdout.split()
    cmd = (["cc", "-shared", "-O2", "-fPIC", "-undefined", "dynamic_lookup",
            "-I" + sysconfig.get_paths()["include"]] + glib
           + ["-o", out, os.path.join(irmp_src(), "irmp-main-sharedlib.c")])
    if not os.path.exists(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
        subprocess.run(cmd, check=True)
    return out, " ".join(cmd)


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


def sources(role, decoder):
    """sandbox path -> the file it is a copy of (None: generated, see GENERATED)."""
    out = {f"docs/{f}": os.path.join(ROOT, "docs", f) for f in ("isa.md", "programming.md")}
    if role == "examiner":
        for f in EXAMINER_PEMU:
            out[f"sw/pemu/{f}"] = os.path.join(ROOT, "sw", "pemu", f)
        for f in EXAMINER_KIT:
            out[f"stranger/kit/{f}"] = os.path.join(KIT, f)
        dec = decoders_root(decoder)
        for d in (decoder, "common"):
            src = os.path.join(dec if d == decoder else pinned_dir(), d)
            out.update(_walk(src, f"decoder/{d}"))
            out.update(_walk(src, f"build/libsigrokdecode/decoders/{d}"))
        if decoder == PRACTICE:
            out["spec/SPEC.md"] = os.path.join(PRACTICE_DIR, "SPEC.md")
        if decoder == "ir_irmp":
            out.update(_walk(irmp_src(), "decoder/irmp"))
            out["libirmp.dylib"] = os.path.join(ROOT, "build", "libirmp", "libirmp.dylib")
    elif role == "taskreview":          # decoder is "all": every task sheet and decoder
        base = RX
        for d in sorted(os.listdir(base)):
            if os.path.isfile(os.path.join(base, d, "TASK.md")) and not d.startswith("example_") \
                    and _in_round(d):
                out[f"tasks/{d}/TASK.md"] = os.path.join(base, d, "TASK.md")
                out.update(_walk(os.path.join(decoders_root(d), d), f"decoders/{d}"))
        out["tasks/leakscan.txt"] = os.path.join(base, f"leakscan{TAG}.txt")
        out["tasks/task_template.md"] = os.path.join(KIT, "task_template.md")
        out[PREREG] = os.path.join(HERE, PREREG)
        if XV:                          # XVENDOR-PREREG.md cites it section by section
            out["RECEIVE-PREREG.md"] = os.path.join(HERE, "RECEIVE-PREREG.md")
        del out["docs/isa.md"], out["docs/programming.md"]
    elif role == "reviewer":            # decoder is "all": every hand-in, task sheet and audit
        for d in sorted(os.listdir(HERE)):
            if d.endswith(SUFFIX) and os.path.isdir(os.path.join(HERE, d)) \
                    and not d.startswith("example_") and _in_round(d[:-len(SUFFIX)]):
                name = d[:-len(SUFFIX)]
                for k, v in _walk(os.path.join(HERE, d), f"handins/{name}").items():
                    if not k.endswith("/attempt.py"):
                        out[k] = v
                if os.path.isfile(os.path.join(RX, name, "TASK.md")):
                    out[f"tasks/{name}/TASK.md"] = os.path.join(RX, name, "TASK.md")
        res = RESULTS
        for f in sorted(os.listdir(res)) if os.path.isdir(res) else []:
            if f.startswith("audit-") and f.endswith(".txt"):
                out[f"audits/{f}"] = os.path.join(res, f)
        out[PREREG] = os.path.join(HERE, PREREG)
        if XV:
            out["RECEIVE-PREREG.md"] = os.path.join(HERE, "RECEIVE-PREREG.md")
    else:
        for f in PROGRAMMER_PEMU:
            out[f"sw/pemu/{f}"] = os.path.join(ROOT, "sw", "pemu", f)
        out["sw/pemu/periph.py"] = None
        for f in PROGRAMMER_KIT:
            out[f"stranger/kit/{f}"] = os.path.join(KIT, f)
        out["TASK.md"] = os.path.join(RX, decoder, "TASK.md")
    return out


def make(role, decoder, dest, dirty=False):
    st = _git("status", "--porcelain", "--", *COPIED,
              *([f"stranger/rx/{decoder}/TASK.md"] if role == "programmer" else []))
    if st.strip() and not dirty:
        sys.exit("uncommitted changes in what the sandbox copies:\n" + st)
    head = _git("rev-parse", "HEAD").strip()
    if os.path.exists(dest):
        sys.exit(f"{dest} exists; give a new directory")
    dest = os.path.abspath(dest)
    if dest.startswith(ROOT + os.sep):
        sys.exit("the sandbox must be outside the repository")
    src = sources(role, decoder)
    if role == "programmer" and not os.path.exists(src["TASK.md"]):
        sys.exit(f"no task sheet: {src['TASK.md']} (the examiner phase comes first)")
    if decoder == "ir_irmp" and role == "examiner":
        build_libirmp()
    for rel, path in src.items():
        out = os.path.join(dest, rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if path is None:
            with open(out, "w") as f:
                f.write(periph_reduced())
        else:
            shutil.copy2(path, out)
    if role == "examiner" and decoder != "all":
        git = os.path.join(dest, "build", "libsigrokdecode", ".git")
        for d in ("objects", "refs"):
            os.makedirs(os.path.join(git, d))
        from pemu import sigrok
        with open(os.path.join(git, "HEAD"), "w") as f:
            f.write(sigrok.COMMIT + "\n")
    os.makedirs(os.path.join(dest, "stranger", decoder), exist_ok=True)
    for d in (".tmp", ".access", ".harness"):
        os.makedirs(os.path.join(dest, d))
    with open(os.path.join(dest, ".harness", "sitecustomize.py"), "w") as f:
        f.write(R.SITECUSTOMIZE)
    prompt = open(os.path.join(KIT, f"prompt-{role}.txt")).read()
    prompt = (prompt.replace("{spec_note}", SPEC_NOTE.get(decoder, SPEC_NOTE["default"]))
              .replace("{extra_read}", EXTRA_READ.get(decoder, ""))
              .replace("{proto}", decoder).replace("{decoder}", decoder))
    if XV and role in ("taskreview", "reviewer"):   # the only change to their prompts
        prompt = prompt.replace("RECEIVE-PREREG.md", PREREG).replace(
            f"{PREREG} in this directory",
            f"{PREREG} in this directory, with RECEIVE-PREREG.md, which it cites").replace(
            "the receive\nround,", "the cross-vendor\nreceive round,").replace(
            "receive round;", "cross-vendor receive round;")
    if decoder == "ir_irmp" and role == "examiner":
        prompt = prompt.replace("WHAT YOU MAY READ, and nothing else:\n",
                                "ir_irmp passes the samples to the IRMP C library; its source is in\n"
                                "decoder/irmp/ and libirmp.dylib (built from it) is in this directory,\n"
                                "where the stand-in finds it: run the selftest from here.\n\n"
                                "WHAT YOU MAY READ, and nothing else:\n"
                                "  decoder/irmp/, libirmp.dylib       the IRMP library\n")
    with open(os.path.join(dest, "PROMPT.txt"), "w") as f:
        f.write(prompt)
    for rel in src:                       # read-only
        os.chmod(os.path.join(dest, rel), 0o555 if rel.endswith(".dylib") else 0o444)
    os.chmod(os.path.join(dest, ".harness", "sitecustomize.py"), 0o444)
    with open(os.path.join(dest, "SOURCE.txt"), "w") as f:
        f.write(f"receive round {role}\ncommit {head}{' + uncommitted changes (dry run)' if st.strip() else ''}\n")
        if role == "examiner":
            from pemu import sigrok
            f.write(f"decoders {sigrok.COMMIT}{' (practice decoder: stranger/round5/practice)' if decoder == PRACTICE else ''}\n")
    print(f"{role} sandbox for {decoder}: {dest} (from {head[:12]}{', DIRTY' if st.strip() else ''}), "
          f"{len(src)} files")


def check(role, decoder, dest, logdir):
    """round3.py's audit (files changed/added/removed, temp folder, Python
    access log, transcript tool calls and results) against this role's files."""
    src = sources(role, decoder)
    if role == "programmer":       # compare the generated periph.py with a fresh copy
        os.makedirs(logdir, exist_ok=True)
        ref = os.path.join(logdir, "periph-reference.py")
        with open(ref, "w") as f:
            f.write(periph_reduced())
        src["sw/pemu/periph.py"] = ref
    R.sources = lambda proto: src
    print(f"[receive round {role}]")
    R.check(decoder, dest, logdir)


def _review_file(src, dest, name):
    """A reviewer's file: stranger/all/<name> as its prompt says, or, in
    the cross-vendor round only, <name> at its sandbox root (the folder is
    also called "all"; the dress rehearsal's reviewer read it that way).
    Which one was used is printed and so logged."""
    for p in [os.path.join(src, name)] + ([os.path.join(dest, name)] if XV else []):
        if os.path.isfile(p):
            if os.path.dirname(p) != src:
                print(f"note: {name} found at the sandbox root, not in stranger/all/")
            return p
    sys.exit(f"no {name} in {src}" + (f" or {dest}" if XV else ""))


def back(role, decoder, dest):
    src = os.path.join(dest, "stranger", decoder)
    if role == "taskreview":
        shutil.copy2(_review_file(src, dest, "review-tasks.md"), os.path.join(RX, f"review-tasks{TAG}.md"))
        print(f"copied review-tasks.md -> stranger/rx/review-tasks{TAG}.md")
        return
    if role == "reviewer":
        os.makedirs(RESULTS, exist_ok=True)
        shutil.copy2(_review_file(src, dest, "review.md"), os.path.join(RESULTS, "review.md"))
        print(f"copied review.md -> {os.path.relpath(RESULTS, ROOT)}/")
        return
    out = os.path.join(RX, decoder) if role == "examiner" else \
        os.path.join(HERE, decoder + SUFFIX)
    need = ["hidden.py", "TASK.md"] if role == "examiner" else ["handin.py"]
    os.makedirs(RX, exist_ok=True)
    for n in need:
        if not os.path.isfile(os.path.join(src, n)):
            print(f"warning: {src} has no {n}", file=sys.stderr)
    if os.path.exists(out):
        sys.exit(f"{out} exists; not overwriting")
    shutil.copytree(src, out, ignore=IGNORE)
    print(f"copied {src} -> {out}")
    if role == "programmer":
        build(decoder)


def build(decoder):
    out = os.path.join(HERE, decoder + SUFFIX, "attempt.py")
    if not os.path.isdir(os.path.dirname(out)):
        sys.exit(f"no hand-in folder {os.path.dirname(out)}")
    with open(out, "w") as f:
        f.write(rxcommon.shim(decoder))
    print("wrote", out)


def selftest(decoder):
    hidden = os.path.join(RX, decoder, "hidden.py")
    env, cwd = dict(os.environ), ROOT
    if decoder == PRACTICE:
        env["PEMU_SIGROK_DIR"] = practice_srd()
    if decoder == "ir_irmp":            # ctypes finds libirmp.dylib in the current folder
        cwd = os.path.dirname(build_libirmp()[0])
        env["DYLD_LIBRARY_PATH"] = cwd
    r = subprocess.run([sys.executable, os.path.join(KIT, "selftest.py"), hidden],
                       capture_output=True, text=True, env=env, cwd=cwd)
    with open(os.path.join(os.path.dirname(hidden), "selftest.txt"), "w") as f:
        f.write(r.stdout + r.stderr)
    print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-500:])
    return r.returncode


def seal():
    """SHA-256 of every hidden test and task sheet (the seal, pushed before
    any programmer runs)."""
    base = RX
    lines = []
    for d in sorted(os.listdir(base)):
        if not _in_round(d):
            continue
        for f in ("hidden.py", "TASK.md", "NOTES.md", "selftest.txt"):
            p = os.path.join(base, d, f)
            if os.path.isfile(p):
                lines.append(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()}  {d}/{f}")
    with open(os.path.join(base, f"SHA256SUMS{TAG}"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"{len(lines)} files -> stranger/rx/SHA256SUMS{TAG}")


def practice_srd():
    """A decoder dir for the practice protocol that the stand-in accepts
    (build/r5practice-srd/: r5pwb, common, and a git stub naming the pinned
    commit). Only for the dry run; never used for a pool decoder."""
    from pemu import sigrok
    d = os.path.join(ROOT, "build", "r5practice-srd")
    if os.path.exists(d):
        shutil.rmtree(d)
    os.makedirs(os.path.join(d, ".git", "objects"))
    os.makedirs(os.path.join(d, ".git", "refs"))
    with open(os.path.join(d, ".git", "HEAD"), "w") as f:
        f.write(sigrok.COMMIT + "\n")
    shutil.copytree(os.path.join(PRACTICE_DIR, "decoders", PRACTICE),
                    os.path.join(d, "decoders", PRACTICE), ignore=IGNORE)
    shutil.copytree(os.path.join(pinned_dir(), "common"), os.path.join(d, "decoders", "common"),
                    ignore=IGNORE)
    return d


def leakscan():
    """Mechanical half of the task-sheet review: every annotation id and
    description, option id and annotation-row id of each decoder (4+
    characters) and every '%'-format string in its pd.py that appears in
    its TASK.md, plus code-like lines. Findings go to the reviewer, who
    decides (RECEIVE-PREREG.md, "Review of task sheets")."""
    import re
    base = RX
    out = []
    for d in sorted(os.listdir(base)):
        task = os.path.join(base, d, "TASK.md")
        if not os.path.isfile(task) or d.startswith("example_") or not _in_round(d):
            continue
        text = open(task).read()
        pd = os.path.join(decoders_root(d), d, "pd.py")
        words = set()
        if os.path.isfile(pd):
            src = open(pd).read()
            for m in re.finditer(r"\(\s*'([^']{4,})'\s*,\s*'([^']{4,})'", src):
                words |= {m.group(1), m.group(2)}
            for m in re.finditer(r"'id'\s*:\s*'([^']{4,})'", src):
                words.add(m.group(1))
            for m in re.finditer(r"'([^'\n]*%[0-9.]*[dxXsc][^'\n]*)'", src):
                if len(m.group(1)) >= 4:
                    words.add(m.group(1))
        hits = sorted(w for w in words if re.search(r"(?<![\w])" + re.escape(w) + r"(?![\w])", text))
        tmpl = open(os.path.join(KIT, "task_template.md")).read()
        code = [ln for ln in text.splitlines() if ln.strip() not in tmpl and re.match(r"\s*(def |import |from \w+ import|async def|\.program|set pins|out pins)", ln)]
        out.append(f"{d}: {len(hits)} decoder strings, {len(code)} code-like lines"
                   + (f"; strings: {hits}" if hits else "") + (f"; code: {code[:3]}" if code else ""))
    path = os.path.join(base, f"leakscan{TAG}.txt")
    with open(path, "w") as f:
        f.write("\n".join(out) + "\n")
    print("\n".join(out))
    print("->", path)


def judge(decoders, handin_suffix=None, out=None):
    """Model verdicts (RECEIVE-PREREG.md, "Judging"): for each hand-in, the
    beacon-seeded run (the verdict's model half, with the stand-in decoder's
    check of the signal on the recorded trace) and one run per tolerance
    corner (reported, not the verdict). Writes
    stranger/results-receive/<decoder>.model.json and prints one line each."""
    import asyncio
    import json
    import random
    import judge as J
    from pemu import sigrok
    from pemu.bench import ModelBench
    out = out or RESULTS
    hs = handin_suffix or SUFFIX              # the seed is always <decoder><SUFFIX>:<beacon>
    os.makedirs(out, exist_ok=True)
    for d in decoders:
        rec = {"decoder": d, "runs": []}
        try:
            H = rxcommon.load(os.path.join(RX, d, "hidden.py"), f"rx_hidden_{d}")
            A = rxcommon.load(os.path.join(HERE, d + hs, "handin.py"), f"rx_handin_{d}" + ("" if hs == "-rx" else hs.replace("-", "_")))
            beacon = J.beacon_for(d + SUFFIX)
            rec["seed"] = f"{d}{SUFFIX}:{beacon}"
            if hs != SUFFIX:
                rec["handin"] = d + hs
            for corner in [None] + list(H.CORNERS):
                b = ModelBench()
                tr = b.monitor(sigrok.Trace(b))
                rng = random.Random(rec["seed"])
                try:
                    want = asyncio.run(rxcommon.scenario(b, rng, H, A, corner))
                    why = None
                except AssertionError as e:
                    want, why = list(H.expected(json.loads(json.dumps(H.messages(random.Random(rec["seed"])))))), str(e)
                rep = dict(rxcommon.scenario.last)
                res = sigrok.decode(H.DECODER, tr.samples, H.CHANNELS, H.SAMPLERATE,
                                    getattr(H, "OPTIONS", {}), tuple(getattr(H, "STACK", ())))
                got = sigrok.texts(res, H.ANNOTATION)
                bad = [x[0] for ss, es, name, kind, x in res
                       if kind == "ann" and ("warn" in x[0].lower() or "error" in x[0].lower())]
                rep["signal_ok"] = got == want and not bad
                rep["why"] = why
                rep["clocks"] = b.cycles
                rec["runs"].append(rep)
                print(f"{d} [{corner or 'verdict'}]: {rep['verdict']}  {rep['matched']}/{rep['messages']} "
                      f"messages, signal {'ok' if rep['signal_ok'] else 'NOT PROVEN'}, reads "
                      f"{rep['reads']}/{rep['read_limit']}" + (f"  [{why}]" if why else ""), flush=True)
        except Exception as e:           # noqa: BLE001 - recorded, the others are still judged
            rec["error"] = repr(e)
            print(f"{d}: not judged: {e!r}")
        with open(os.path.join(out, f"{d}.model.json"), "w") as f:
            json.dump(rec, f, indent=1)


def export(outdir, decoders):
    """The signals alone, for the real sigrok-cli (receive.yaml): for each
    hidden test the beacon-seeded signal the judge plays (plus its tail), as
    a sigrok session file with the expected texts and the stand-in's
    annotations, in OUT/manifest.json. `python -m pemu.sigrok_cli compare`
    then proves each signal with sigrok-cli by judge.py's rule, whatever the
    hand-in did with it."""
    import json
    import random
    import judge as J
    from pemu import sigrok, sigrok_cli
    os.makedirs(outdir, exist_ok=True)
    entries, missing = [], []
    for d in decoders:
        try:
            H = rxcommon.load(os.path.join(RX, d, "hidden.py"), f"rx_hidden_{d}")
            rng = random.Random(f"{d}{SUFFIX}:{J.beacon_for(d + SUFFIX)}")
            msgs = json.loads(json.dumps(H.messages(rng)))
            samples, _ = rxcommon.make_stimulus(H, msgs, rng)
            samples = samples + [samples[-1]] * int(getattr(H, "TAIL_CLOCKS", 0))
            opts, stack = getattr(H, "OPTIONS", {}), tuple(getattr(H, "STACK", ()))
            res = sigrok.decode(H.DECODER, samples, H.CHANNELS, H.SAMPLERATE, opts, stack)
            want = list(H.expected(msgs))
            bad = [x[0] for ss, es, name, kind, x in res
                   if kind == "ann" and ("warn" in x[0].lower() or "error" in x[0].lower())]
            ok = sigrok.texts(res, H.ANNOTATION) == want and not bad
            call = {"pd": H.DECODER, "trace": samples, "channels": H.CHANNELS,
                    "samplerate": H.SAMPLERATE, "options": opts, "stack": list(stack),
                    "_results": res, "used": [f"*={H.ANNOTATION}"]}
            entries.append(sigrok_cli.save_call(outdir, d + "-signal", call, {
                "check": d + "-signal", "want": want, "annotation": H.ANNOTATION,
                "standin_verdict": "PASS" if ok else "FAIL"}))
            print(f"{d}: signal exported, stand-in {'PASS' if ok else 'FAIL'} ({len(samples)} clocks)")
        except Exception as e:           # noqa: BLE001
            missing.append(d)
            print(f"{d}: not exported: {e!r}")
    with open(os.path.join(outdir, "manifest.json"), "w") as f:
        json.dump({"kind": "stranger", **sigrok_cli.standin_version(), "entries": entries}, f, indent=1)
    return 1 if missing else 0


def files(role, decoder):
    for rel in sorted(sources(role, decoder)):
        print(rel)


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if x != "--dirty"]
    dirty = "--dirty" in sys.argv
    try:
        cmd = a[0]
        if cmd == "make":
            make(a[1], a[2], a[3], dirty)
        elif cmd == "check":
            check(a[1], a[2], a[3], a[4])
        elif cmd == "back":
            back(a[1], a[2], a[3])
        elif cmd == "build":
            build(a[1])
        elif cmd == "selftest":
            sys.exit(selftest(a[1]))
        elif cmd == "seal":
            seal()
        elif cmd == "leakscan":
            leakscan()
        elif cmd == "export":
            sys.exit(export(a[1], a[2:]))
        elif cmd == "judge":
            judge(a[1:])
        elif cmd == "judge-other":      # judge-other <hand-in suffix> <out dir> <decoder>...
            judge(a[3:], a[1], a[2])    # (cross-vendor: the other vendor's hand-ins, same signal)
        elif cmd == "files":
            files(a[1], a[2])
        elif cmd == "practice-srd":
            print(practice_srd())
        else:
            raise IndexError
    except IndexError:
        sys.exit(__doc__)
