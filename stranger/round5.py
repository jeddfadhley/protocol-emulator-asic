"""Round 5 (ROUND5-PREREG.md): the two sandboxes, the audit, and the way home.

    python3 stranger/round5.py make examiner   <decoder> <dir> [--dirty]
    python3 stranger/round5.py make programmer <decoder> <dir> [--dirty]
    python3 stranger/round5.py check examiner|programmer <decoder> <dir> <logdir>
    python3 stranger/round5.py back examiner   <decoder> <dir>   # -> stranger/r5/<decoder>/
    python3 stranger/round5.py back programmer <decoder> <dir>   # -> stranger/<decoder>-r5/
    python3 stranger/round5.py build <decoder>        # (re)write stranger/<decoder>-r5/attempt.py
    python3 stranger/round5.py selftest <decoder>     # -> stranger/r5/<decoder>/selftest.txt
    python3 stranger/round5.py seal                   # -> stranger/r5/SHA256SUMS
    python3 stranger/round5.py files examiner|programmer <decoder>   # the sandbox file list
    python3 stranger/round5.py make reviewer all <dir>      # the hand-in reviewer (added 14 Dec, ROUND5-DEVIATIONS.md)
    python3 stranger/round5.py leakscan               # -> stranger/r5/leakscan.txt (task-sheet review input)
    python3 stranger/round5.py practice-srd           # decoder dir for the practice protocol

R5_ROUND=crossjudge (CROSSJUDGE-PREREG.md) runs the same sandboxes for the
cross-vendor-judged round: hidden tests in stranger/xj/<decoder>/, hand-ins
in stranger/<decoder>-xj/, the drawn list crossjudge.txt, records in
results-crossjudge/, the seal xj/SHA256SUMS (adds control.txt and the
task-sheet review), the review prompts from stranger/crossjudge/, and one
more role, kitreview. Without it every path and file list is Round 5's.

Two roles, each a fresh Claude Code session in its own sandbox (round3.py's
isolation: own tree, own temp folder, access log, macOS sandbox profile from
run_round5.sh):

  examiner    writes the hidden test (hidden.py), the one-page task sheet
              (TASK.md) and NOTES.md from the sigrok decoder and the spec.
              Gets: the manual, the assembler and model, the stand-in that
              runs sigrok decoders, the decoder (pinned commit), the kit
              (template, selftest, r5common.py). No firmware (no
              sw/programs/), no attempts, no judge.py.
  programmer  writes the firmware and handin.py. Gets: TASK.md, the manual,
              the assembler and model (sw/pemu/: only the modules the model
              and the bench need; periph.py reduced to the pin-resolution
              function the bench uses, without its protocol device models),
              the runner (run_handin.py, r5common.py). No decoder, no
              hidden test, no judge, no sigrok, no example programs.

The practice protocol r5pwb (stranger/round5/practice/) is made up and is not
in the pool; it exists to dry-run this pipeline.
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
KIT = os.path.join(HERE, "round5")
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, HERE)
sys.path.insert(0, KIT)
import round3 as R                            # noqa: E402  (isolation, access log, audit)
import r5common                               # noqa: E402

IGNORE = R.IGNORE
PRACTICE = "r5pwb"
PRACTICE_DIR = os.path.join(KIT, "practice")
ROUND = os.environ.get("R5_ROUND", "round5")
if ROUND not in ("round5", "crossjudge"):
    sys.exit(f"R5_ROUND={ROUND!r}: round5 or crossjudge")
XJ = ROUND == "crossjudge"
TESTS = "xj" if XJ else "r5"                 # stranger/<TESTS>/<decoder>/: the hidden tests
SUFFIX = "-xj" if XJ else "-r5"              # stranger/<decoder><SUFFIX>/: the hand-ins
LIST = "crossjudge.txt" if XJ else "round5.txt"
RESULTS = "results-crossjudge" if XJ else "results-round5"
PREREG = "CROSSJUDGE-PREREG.md" if XJ else "ROUND5-PREREG.md"
XJ_DIR = os.path.join(HERE, "crossjudge")    # the crossjudge review prompts
KITREVIEW = {                                 # kitreview: what the kit reviewer reads
    "stranger/round5": ["hidden_template.py", "task_template.md", "selftest.py", "r5common.py",
                        "run_handin.py", "prompt-examiner.txt", "prompt-programmer.txt"],
    "stranger/crossjudge": ["prompt-taskreview.txt", "prompt-reviewer.txt", "prompt-kitreview.txt",
                            "control.py"],
    "stranger": ["CROSSJUDGE-PREREG.md", "ROUND5-PREREG.md", "round5.py", "round3.py",
                 "crossjudge.py", "crossjudge_driver.py", "crossjudge_draw.sh", "run_crossjudge.sh",
                 "run_round5.sh", "continue_round5.sh",
                 "controls.py", "judge.py", "draw.py", "xvendor.py", "fetch_crossjudge_beacon.py"],
    "stranger/xvendor": ["Dockerfile.crossjudge", "codex-config-crossjudge.toml", "entry.sh",
                         "proxy.py"],
    "docs": ["isa.md", "programming.md"],
}

EXAMINER_PEMU = ["__init__.py", "asm.py", "host.py", "model.py", "sigrok.py"]
PROGRAMMER_PEMU = ["__init__.py", "asm.py", "bench.py", "host.py", "hostapi.py", "model.py"]
EXAMINER_KIT = ["r5common.py", "selftest.py", "hidden_template.py", "task_template.md"]
PROGRAMMER_KIT = ["r5common.py", "run_handin.py"]
COPIED = ["docs/isa.md", "docs/programming.md", "sw/pemu", "stranger/round5",
          "stranger/round5.py", "stranger/round3.py"]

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
    return ('"""Pin resolution (sw/pemu/periph.py, reduced for Round 5: only resolve()\n'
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


def _names():
    if XJ and not os.path.exists(os.path.join(HERE, LIST)):
        return []                       # before the draw
    return [ln.strip() for ln in open(os.path.join(HERE, LIST))
            if ln.strip() and not ln.startswith("#")]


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
        base = os.path.join(HERE, TESTS)
        for d in sorted(os.listdir(base)) if os.path.isdir(base) else []:
            if os.path.isfile(os.path.join(base, d, "TASK.md")):
                out[f"tasks/{d}/TASK.md"] = os.path.join(base, d, "TASK.md")
                out.update(_walk(os.path.join(decoders_root(d), d), f"decoders/{d}"))
        out["tasks/leakscan.txt"] = os.path.join(base, "leakscan.txt")
        out["tasks/task_template.md"] = os.path.join(KIT, "task_template.md")
        out[PREREG] = os.path.join(HERE, PREREG)
        del out["docs/isa.md"], out["docs/programming.md"]
    elif role == "reviewer":            # decoder is "all": the hand-in review (ROUND5-PREREG.md, "Roles")
        for d in _names():                  # the hand-ins (not the organiser's attempt.py shim)
            h = os.path.join(HERE, d + SUFFIX)
            if os.path.isdir(h):
                out.update({k: v for k, v in _walk(h, f"stranger/{d}{SUFFIX}").items()
                            if not k.endswith("/attempt.py")})
            t = os.path.join(HERE, TESTS, d, "TASK.md")
            if os.path.isfile(t):
                out[f"stranger/{TESTS}/{d}/TASK.md"] = t
        res = os.path.join(HERE, RESULTS)
        for f in sorted(os.listdir(res)) if os.path.isdir(res) else []:
            if (f.startswith("audit-") and f.endswith(".txt")) or (XJ and f == "proxy.log"):
                out[f"stranger/{RESULTS}/{f}"] = os.path.join(res, f)
        out[f"stranger/{PREREG}"] = os.path.join(HERE, PREREG)
        out["stranger/ROUND3.md"] = os.path.join(HERE, "ROUND3.md")
        del out["docs/isa.md"], out["docs/programming.md"]
    elif role == "kitreview":           # crossjudge only: the kit, the prompts, the prereg, the harness
        if not XJ:
            raise ValueError("kitreview is a crossjudge role (R5_ROUND=crossjudge)")
        out = {}
        for d, names in KITREVIEW.items():
            for f in names:
                out[f"{d}/{f}"] = os.path.join(ROOT, d, f)
    else:
        for f in PROGRAMMER_PEMU:
            out[f"sw/pemu/{f}"] = os.path.join(ROOT, "sw", "pemu", f)
        out["sw/pemu/periph.py"] = None
        for f in PROGRAMMER_KIT:
            out[f"stranger/kit/{f}"] = os.path.join(KIT, f)
        out["TASK.md"] = os.path.join(HERE, TESTS, decoder, "TASK.md")
    return out


def make(role, decoder, dest, dirty=False):
    st = _git("status", "--porcelain", "--", *COPIED,
              *([f"stranger/{TESTS}/{decoder}/TASK.md"] if role == "programmer" else []))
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
    pdir = XJ_DIR if XJ and role in ("taskreview", "reviewer", "kitreview") else KIT
    prompt = open(os.path.join(pdir, f"prompt-{role}.txt")).read()
    prompt = (prompt.replace("{spec_note}", SPEC_NOTE.get(decoder, SPEC_NOTE["default"]))
              .replace("{extra_read}", EXTRA_READ.get(decoder, ""))
              .replace("{proto}", decoder).replace("{decoder}", decoder))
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
        f.write(f"{'round 5' if not XJ else 'crossjudge'} {role}\ncommit {head}{' + uncommitted changes (dry run)' if st.strip() else ''}\n")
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
    print(f"[{'crossjudge' if XJ else 'round 5'} {role}]")
    R.check(decoder, dest, logdir)


def back(role, decoder, dest):
    src = os.path.join(dest, "stranger", decoder)
    if XJ and role in ("taskreview", "reviewer", "kitreview"):
        sys.exit("crossjudge reviewers are read-only Codex sessions: crossjudge.py copies their report")
    if role == "taskreview":
        shutil.copy2(os.path.join(src, "review-tasks.md"), os.path.join(HERE, "r5", "review-tasks.md"))
        print("copied review-tasks.md -> stranger/r5/")
        return
    if role == "reviewer":
        shutil.copy2(os.path.join(dest, "stranger", "results-round5", "review.md"),
                     os.path.join(HERE, "results-round5", "review.md"))
        print("copied review.md -> stranger/results-round5/")
        return
    out = os.path.join(HERE, TESTS, decoder) if role == "examiner" else \
        os.path.join(HERE, decoder + SUFFIX)
    need = ["hidden.py", "TASK.md"] if role == "examiner" else ["handin.py"]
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
    text = r5common.shim(decoder)
    if XJ:                  # r5common.py is the kit and stays Round 5's: point the shim at xj/
        old = f'os.path.join(_STR, "r5", "{decoder}", "hidden.py")'
        assert text.count(old) == 1 and text.count(f"stranger/r5/{decoder}/hidden.py") == 1
        text = (text.replace(old, f'os.path.join(_STR, "xj", "{decoder}", "hidden.py")')
                .replace(f"stranger/r5/{decoder}/hidden.py", f"stranger/xj/{decoder}/hidden.py"))
    with open(out, "w") as f:
        f.write(text)
    print("wrote", out)


def selftest(decoder):
    hidden = os.path.join(HERE, TESTS, decoder, "hidden.py")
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
    base = os.path.join(HERE, TESTS)
    lines = []
    for d in sorted(os.listdir(base)):
        for f in ("hidden.py", "TASK.md", "NOTES.md", "selftest.txt") + (("control.txt",) if XJ else ()):
            p = os.path.join(base, d, f)
            if os.path.isfile(p):
                lines.append(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()}  {d}/{f}")
    for f in (("review-tasks.md", "leakscan.txt") if XJ else ()):
        p = os.path.join(base, f)
        if os.path.isfile(p):
            lines.append(f"{hashlib.sha256(open(p, 'rb').read()).hexdigest()}  {f}")
    out = os.path.join(base, "SHA256SUMS")
    if XJ and os.path.exists(out):
        sys.exit(f"{out} exists; the seal is never rewritten")
    with open(out, "w") as f:
        f.write("\n".join(lines) + "\n")
    print(f"{len(lines)} files -> stranger/{TESTS}/SHA256SUMS")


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
    decides (ROUND5-PREREG.md, "Review of task sheets")."""
    import re
    base = os.path.join(HERE, TESTS)
    out = []
    for d in sorted(os.listdir(base)):
        task = os.path.join(base, d, "TASK.md")
        if not os.path.isfile(task):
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
    path = os.path.join(base, "leakscan.txt")
    with open(path, "w") as f:
        f.write("\n".join(out) + "\n")
    print("\n".join(out))
    print("->", path)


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
        elif cmd == "files":
            files(a[1], a[2])
        elif cmd == "practice-srd":
            print(practice_srd())
        else:
            raise IndexError
    except IndexError:
        sys.exit(__doc__)
