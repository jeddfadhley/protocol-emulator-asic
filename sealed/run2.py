#!/usr/bin/env python3
"""Round 2 (v5) runner: a copy of round 1/1b's sealed/run.py with three
changes: it uses harness2/ (the v5 shim, kit2/API.md), it builds whatever RTL
files the chip has (pe_sram/pe_mac/pe_line when present), and --chip runs
the tests on another checkout (a branch worktree or the merged v5) without
touching it. Everything else (receive, manifest, report, triage) is
unchanged.

    python3 sealed/run2.py <zip> --round round2
    python3 sealed/run2.py sealed/selftest2 --round selftest2 --received-dir sealed/build/received
    python3 sealed/run2.py sealed/selftest2 --round selftest2-a --received-dir sealed/build/received \
        --chip ../pemu-v5-a                      # read-only use of another checkout
    python3 sealed/run2.py <main>/sealed/received/round1/files --round round1 \
        --received-dir <main>/sealed/received --results-as round1-on-v5   # compatibility rerun

Run a returned set of sealed tests, unmodified, on the Python model and on
the RTL (cocotb + Icarus), and write the results table.

    python3 sealed/run.py <folder-or-zip> --round round1
    python3 sealed/run.py sealed/selftest --round selftest
    python3 sealed/run.py sealed/received/round1/files --round round1 --results-as round1-on-v5
    python3 sealed/run.py ~/Downloads/astra_tests_round1b.zip --round round1b --kit kit1b
    python3 sealed/run.py sealed/selftest1b --round selftest1b --kit kit1b --received-dir sealed/build/received
    options: --model-only, --rtl-only, --only <substring>, --results-as <name>,
             --kit <folder>, --received-dir <folder>

Steps:
1. Copy the received files byte for byte into sealed/received/<round>/files/
   (only on the first run of a round) and write
   sealed/received/<round>/MANIFEST.sha256 BEFORE anything runs.
   On every later run of that round the manifest is re-checked; if any file
   changed, was added or removed, nothing runs.
2. Run every test_*.py on the model (one subprocess per file, python -I) and
   on the RTL (one cocotb test per file, one simulator run).
3. Write sealed/results/<round>.md: a table with pass/fail/error/skip and the
   failure messages, and a triage section to fill in for every failure.

The tests are code written outside this project: read them before running
(see sealed/README.md). Nothing here edits them.
"""

import argparse
import ast
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
HARNESS = os.path.join(HERE, "harness2")
# v5: the base list plus the stage files, each only if the chip has it
RTL_SOURCES = ["project.v", "pe_spi.v", "pe_core.v", "pe_engine.v", "pe_fifo.v", "pe_dma.v",
               "pe_sram.v", "pe_mac.v", "pe_line.v"]
CHIP = REPO   # --chip: the checkout whose src/, sw/ and test/ are used
SYMLINK_DEFAULT = ("/private/tmp/claude-504/-Users-jedd-IdeaProjects-tiny-tapeout/"
                   "9471bfbc-2f16-4400-bb36-d2cbdb4bac68/scratchpad/tt")


# ------------------------------------------------------------ receive + manifest

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _list_files(root):
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        for f in sorted(files):
            if f.endswith(".pyc"):
                continue
            out.append(os.path.relpath(os.path.join(d, f), root))
    return out


def receive(src, round_name, received_root=None):
    rdir = os.path.join(os.path.abspath(received_root) if received_root
                        else os.path.join(HERE, "received"), round_name)
    files_dir = os.path.join(rdir, "files")
    manifest = os.path.join(rdir, "MANIFEST.sha256")
    src_abs = os.path.abspath(src)
    if not os.path.exists(manifest):
        os.makedirs(files_dir, exist_ok=True)
        if zipfile.is_zipfile(src_abs):
            shutil.copy2(src_abs, os.path.join(rdir, "received.zip"))
            with zipfile.ZipFile(src_abs) as z:
                for info in z.infolist():
                    name = os.path.normpath(info.filename)
                    if name.startswith("..") or os.path.isabs(name):
                        sys.exit(f"refusing zip entry outside the folder: {info.filename}")
                z.extractall(files_dir)
        elif os.path.abspath(files_dir) != src_abs:
            if os.listdir(files_dir):
                sys.exit(f"{files_dir} is not empty and has no manifest; clean it up first")
            shutil.copytree(src_abs, files_dir, dirs_exist_ok=True,
                            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        entries = _list_files(files_dir)
        with open(manifest, "w") as f:
            for rel in entries:
                f.write(f"{sha256(os.path.join(files_dir, rel))}  {rel}\n")
        if os.path.exists(os.path.join(rdir, "received.zip")):
            with open(manifest, "a") as f:
                f.write(f"{sha256(os.path.join(rdir, 'received.zip'))}  ../received.zip\n")
        print(f"manifest written: {manifest} ({len(entries)} files)")
    else:
        verify(files_dir, manifest)
        print(f"manifest verified: {manifest}")
    return files_dir, manifest


def verify(files_dir, manifest):
    want = {}
    for line in open(manifest):
        digest, rel = line.rstrip("\n").split("  ", 1)
        want[rel] = digest
    have = set(_list_files(files_dir))
    problems = []
    for rel, digest in want.items():
        p = os.path.normpath(os.path.join(files_dir, rel))
        if not os.path.exists(p):
            problems.append(f"missing: {rel}")
        elif sha256(p) != digest:
            problems.append(f"CHANGED: {rel}")
    for rel in sorted(have - set(want)):
        problems.append(f"added after receipt: {rel}")
    if problems:
        sys.exit("manifest check failed, nothing was run:\n  " + "\n  ".join(problems))


def find_tests(files_dir, only=None):
    tests = []
    for rel in _list_files(files_dir):
        b = os.path.basename(rel)
        if b.startswith("test_") and b.endswith(".py") and (not only or only in rel):
            tests.append(os.path.join(files_dir, rel))
    return tests


def metadata(path):
    """Docstring fields, read without executing the file."""
    meta = {"confidence": "?", "spec": "", "doc": ""}
    try:
        doc = ast.get_docstring(ast.parse(open(path).read())) or ""
    except SyntaxError as e:
        meta["doc"] = f"(syntax error: {e})"
        return meta
    meta["doc"] = doc.strip().splitlines()[0] if doc.strip() else ""
    field = None
    for line in doc.splitlines():
        s = line.strip()
        key = s.split(":", 1)[0].upper() if ":" in s else ""
        if key in ("SPEC", "CONFIDENCE", "EXPECT") and line == line.lstrip():
            field = key
            val = s.split(":", 1)[1].strip()
            if key == "SPEC":
                meta["spec"] = val
            elif key == "CONFIDENCE":
                meta["confidence"] = val.split()[0].lower().strip(".,;(") if val else "?"
        elif field == "SPEC" and s and line != line.lstrip():
            meta["spec"] += " " + s       # indented continuation line
        else:
            field = None
    return meta


# ------------------------------------------------------------ backends

def run_model(tests, workdir):
    results = {}
    for path in tests:
        out = os.path.join(workdir, os.path.basename(path) + ".model.json")
        try:
            subprocess.run([sys.executable, "-I", "-B", os.path.join(HARNESS, "model_run.py"),
                            CHIP, path, out], timeout=900, check=False)
            results[path] = json.load(open(out))
        except subprocess.TimeoutExpired:
            results[path] = {"status": "error", "message": "wall-clock timeout (900 s)"}
        except (OSError, ValueError) as e:
            results[path] = {"status": "error", "message": f"runner: {e}"}
        print(f"  model  {results[path]['status']:5s} {os.path.basename(path)}")
    return results


def _nospace_repo():
    if CHIP != REPO:
        return CHIP
    if " " not in REPO:
        return REPO
    cand = os.environ.get("PEMU_NOSPACE", SYMLINK_DEFAULT)
    if os.path.isdir(cand) and os.path.realpath(cand) == os.path.realpath(REPO):
        return cand
    link = os.path.join(tempfile.gettempdir(), f"pemu_sealed_{os.getuid()}")
    if os.path.islink(link) and os.path.realpath(link) != os.path.realpath(REPO):
        os.unlink(link)
    if not os.path.exists(link):
        os.symlink(REPO, link)
    return link


def run_rtl(tests, workdir, src_dir=None, build=None, extra_env=None, quiet=False):
    """src_dir/build: another copy of src/ (e.g. a mutant) and its own build
    directory; extra_env: added to the simulator's environment."""
    root = _nospace_repo()
    sys.dont_write_bytecode = True     # never write into another checkout
    sys.path[:0] = [os.path.join(root, "sw"), os.path.join(root, "test"), HARNESS]
    from cocotb_tools.runner import get_runner

    src_dir = src_dir or os.path.join(root, "src")
    build = build or os.path.join(HERE, "build", "rtl-" + os.path.basename(os.path.realpath(root)))
    runner = get_runner("icarus")
    runner.build(sources=[os.path.join(src_dir, s) for s in RTL_SOURCES
                          if os.path.exists(os.path.join(src_dir, s))]
                 + [os.path.join(root, "test", "tb.v")],
                 includes=[src_dir], defines={"NO_DUMP": 1},
                 hdl_toplevel="tb", build_dir=build, timescale=("1ns", "1ps"), always=True)
    lst = os.path.join(workdir, "tests.json")
    out = os.path.join(workdir, "rtl.jsonl")
    json.dump(tests, open(lst, "w"))
    open(out, "w").close()
    try:
        runner.test(test_module="cocotb_sealed", hdl_toplevel="tb", build_dir=build,
                    test_dir=workdir, timescale=("1ns", "1ps"),
                    extra_env={"SEALED_TESTS": lst, "SEALED_OUT": out, "PYTHONDONTWRITEBYTECODE": "1",
                               **(extra_env or {})},
                    log_file=os.path.join(workdir, "rtl.log"))
    except SystemExit:
        pass
    except Exception as e:  # noqa: BLE001
        print(f"  cocotb run ended with {type(e).__name__}: {e}")
    results = {}
    for line in open(out):
        r = json.loads(line)
        results[r["file"]] = r
    for path in tests:
        results.setdefault(path, {"status": "error",
                                  "message": "no result: simulation timeout or crash (see rtl.log)"})
        if not quiet:
            print(f"  rtl    {results[path]['status']:5s} {os.path.basename(path)}")
    return results


# ------------------------------------------------------------ report

def _cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def chip_revision():
    try:
        return subprocess.run(["git", "-C", CHIP, "describe", "--always", "--dirty"],
                              capture_output=True, text=True, timeout=10).stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def report(round_name, src, files_dir, manifest, tests, backends, model, rtl, kit="kit"):
    os.makedirs(os.path.join(HERE, "results"), exist_ok=True)
    path = os.path.join(HERE, "results", f"{round_name}.md")
    mdig = sha256(manifest)
    counts = {}
    rows, failures = [], []
    for t in tests:
        rel = os.path.relpath(t, files_dir)
        m = metadata(t)
        res = {"model": model.get(t), "rtl": rtl.get(t)}
        for b in backends:
            counts.setdefault(b, {}).setdefault(res[b]["status"], 0)
            counts[b][res[b]["status"]] += 1
        msgs = []
        for b in backends:
            r = res[b]
            if r["status"] != "pass" and r.get("message"):
                msgs.append(f"**{b}**: {r['message']}")
        rows.append(f"| `{_cell(rel)}` | {_cell(m['confidence'])} | {(_cell(m['spec'])[:160] + ' ...') if len(m['spec']) > 160 else _cell(m['spec'])} | "
                    + " | ".join(res[b]["status"].upper() if res[b]["status"] != "pass" else "pass"
                                 for b in backends)
                    + f" | {_cell(' / '.join(msgs))} |")
        if any(res[b]["status"] in ("fail", "error") for b in backends):
            failures.append((rel, m, res))

    L = [f"# Sealed outside tests: {round_name}", "",
         f"- Run: {datetime.datetime.now().isoformat(timespec='seconds')}",
         f"- Chip revision: `{chip_revision()}` at `{os.path.basename(CHIP)}` (v5: VERSION 0x0005; FEATURES as read by the tests)",
         f"- Received from: `{src}`",
         f"- Assembler behind bench.assemble() identical to the kit's tools/pemu_asm.py{'' if kit == 'kit' else f' ({kit}/)'}: "
         + ("(kit not built: no " + os.path.join(kit, "tools", "pemu_asm.py") + ")"
            if not os.path.exists(os.path.join(HERE, kit, "tools", "pemu_asm.py")) else
            "yes" if sha256(os.path.join(CHIP, "sw", "pemu", "asm.py"))
            == sha256(os.path.join(HERE, kit, "tools", "pemu_asm.py")) else
            "NO (the assembler changed since the kit was made; see README)"),
         f"- Manifest: `{os.path.relpath(manifest, REPO)}` (sha256 of the manifest: `{mdig}`)",
         f"- Tests run unmodified: {len(tests)}",
         "- Backends: " + ", ".join(
             f"{b}: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.get(b, {}).items()))
             for b in backends),
         "", "Status: pass, FAIL (an assertion in the test failed), ERROR (the test raised "
         "something else, or ran out of clocks/time), SKIP (the test needs a feature the "
         "backend does not have, e.g. raw SPI on the model).", "",
         "| Test | Conf. | Spec cited | " + " | ".join(backends) + " | Message |",
         "|---|---|---|" + "---|" * len(backends) + "---|"]
    L += rows
    tpath = os.path.join(HERE, "results", f"{round_name}-triage.md")
    L += ["", f"Triage of every FAIL/ERROR: `{os.path.relpath(tpath, REPO)}`."]
    with open(path, "w") as f:
        f.write("\n".join(L) + "\n")

    # The triage file is written by people: create it once, then only append
    # entries for failures it does not mention yet. Never overwritten.
    existing = open(tpath).read() if os.path.exists(tpath) else ""
    L = []
    if not existing:
        L += [f"# Triage: {round_name}", "",
          "One entry per failing or erroring test. Never edit a test; if a test is "
          "wrong, say so here and why. Classes:", "",
          "- **chip bug**: the test reads the spec correctly and the chip disagrees. "
          "Fix in the next chip version (or document as an erratum); keep the test.",
          "- **spec ambiguity**: the spec text admits the test's reading and the chip's "
          "behaviour. Clarify the spec (the chip's behaviour becomes the rule only if it is "
          "the sensible one); count it against the spec, not the test.",
          "- **test misreads spec**: the spec is unambiguous and the test expects something "
          "else. Quote the sentence that settles it.",
          "- **bench/harness**: the failure comes from our runner or shim, not the chip "
          "(fix the harness, rerun the whole round, keep both result files).", ""]
    for rel, m, res in failures:
        if f"### `{rel}`" in existing:
            continue
        L += [f"### `{rel}`", "",
              f"- Claim (docstring): {m['doc']}",
              f"- Spec cited: {m['spec']}",
              f"- Test's confidence: {m['confidence']}"]
        for b in backends:
            L.append(f"- {b}: {res[b]['status']} {res[b].get('message', '')}")
        L += ["- Classification: _chip bug / spec ambiguity / test misreads spec / bench_",
              "- Justification (quote the spec): _",
              "- Model and RTL agree? _ (if not, that alone is a chip/model bug)",
              "- Action: _", ""]
    if L:
        with open(tpath, "a") as f:
            f.write("\n".join(L) + "\n")
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="folder or zip of test files as received")
    ap.add_argument("--round", required=True, help="round name, e.g. round1, round2, selftest")
    ap.add_argument("--model-only", action="store_true")
    ap.add_argument("--rtl-only", action="store_true")
    ap.add_argument("--only", help="run only test files whose path contains this")
    ap.add_argument("--results-as", help="name of the results file (default: the round), "
                    "e.g. round1-on-v5 when rerunning an old round on a new chip")
    ap.add_argument("--chip", help="run on this checkout (src/, sw/, test/) instead of this one; "
                    "read only: nothing is written there")
    ap.add_argument("--kit", default="kit2/build/kit2", help="the kit folder the round was sent with "
                    "(kit, kit1b, ...): its tools/pemu_asm.py is compared with the assembler in use")
    ap.add_argument("--received-dir", help="where the received copy and manifest go "
                    "(default sealed/received; self-tests may use sealed/build/received)")
    a = ap.parse_args()
    if a.chip:
        global CHIP
        CHIP = os.path.abspath(a.chip)

    files_dir, manifest = receive(a.source, a.round, a.received_dir)
    tests = find_tests(files_dir, a.only)
    if not tests:
        sys.exit("no test_*.py files found")
    name = a.results_as or a.round
    workdir = os.path.join(HERE, "build", "work", name)
    shutil.rmtree(workdir, ignore_errors=True)
    os.makedirs(workdir)
    backends = [b for b in ("model", "rtl")
                if not (b == "model" and a.rtl_only) and not (b == "rtl" and a.model_only)]
    model = run_model(tests, workdir) if "model" in backends else {}
    rtl = run_rtl(tests, workdir) if "rtl" in backends else {}
    verify(files_dir, manifest)   # the tests were not changed by running them
    path = report(name, a.source, files_dir, manifest, tests, backends, model, rtl, a.kit)
    print(f"results: {path}")


if __name__ == "__main__":
    main()
