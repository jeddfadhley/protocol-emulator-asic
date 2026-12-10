#!/usr/bin/env python3
"""Input fingerprints of the CI runs the site cites: does a later commit still have the same inputs?

    python3 tools/fingerprint.py check            # offline: each cited run, IDENTICAL or CHANGED (and which files)
    python3 tools/fingerprint.py at <commit> gds  # the fingerprint of one workflow's input set at a commit
    python3 tools/fingerprint.py update           # rescan the citations, ask gh for new runs, rewrite the cache and doc

A run's result depends only on the files it reads. For each workflow, INPUTS below lists those files (generously: a path
is left out only when the workflow provably does not read it). The fingerprint of a set at a commit is the sha256 of the
sorted "path blob-sha" lines from `git ls-tree -r <commit>` for the files in the set, so it is exact and reproducible.
Two files are hashed after normalizing: workflow files without their trigger block (on:, concurrency:) and comment
lines, which decide when a run starts, not what it does; and info.yaml without title, author, discord, description and
comment lines, which only the datasheet reads. If HEAD's fingerprint equals the run commit's, the run would read the same bytes today.

The run ids, their workflows and head commits are cached in docs/evidence-fingerprints.json (from `gh run view`),
so `check` needs no network. tools/selfcheck.py reports CHANGED cited runs as warnings, not failures.
"""
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "docs" / "evidence-fingerprints.json"
DOC = ROOT / "docs" / "evidence-fingerprints.md"
REPO_URL = "https://github.com/jeddfadhley/protocol-emulator-asic"

# Where runs are cited. A run cited only in the history documents (or one that failed or was cancelled) is "history":
# shown, but not evidence for a current claim.
CITING = ["README.md", "info.yaml", "docs/*.md", "docs/site/*.py"]
HISTORY_DOCS = {"docs/verification-details.md", "docs/v5-layout-notes.md"}
SELF = {"docs/evidence-fingerprints.md", "docs/evidence-fingerprints.json"}

# Hand-checked notes (10 Dec), rendered into the doc: runs cited for the lock commit 05ab6850 whose chip files differ.
# Remove an entry once a rerun on the lock commit replaces the citation.
LOCK_NOTES = """## Cited for the lock but ran on other chip files

Compared with `git diff <run commit> 05ab6850 -- src macro macros librelane_plugin_pemu_sram.py`.

Different RTL logic (src/*.v):
- 47550608043 (mutation, `751f6e9b`, 33 chip files differ; the 271 of 300 pre-declared score): README.md:53, docs/verification.md:35, docs/writeup.md:133, docs/site/sitenums.py:223.
- 48221255573 (mutation, `65634bd2`, src/pe_core.v pad-reset logic differs): docs/mutation-survivors.md:1 and :3, docs/ai-usage.md:229.
- 48057762085 (basys3, `93ae4445`, src/pe_core.v pad-reset logic differs): docs/verification.md:44.
- 47826431138 (basys3, `19534390`, 7 chip files differ): docs/site/manuals.py:61.

Same Verilog apart from one comment in src/project.v; src/config.json differs (at `269e657b` the layout clock and timing corners, which no simulation or FPGA build reads; at `f9978367` comments only); macro/README.md differs:
- 48274166148 (basys3, `269e657b`, the FPGA bitstream): docs/site/sitenums.py:195 and :246, docs/site/manuals.py:60, docs/reflex-bench.md:44 and :48.
- 48274160339 (reproduce, `269e657b`): docs/site/sitenums.py:219.
- 48222617918 (gds, `f9978367`, the first sign-off; its GDS equals the lock run's apart from timestamps): docs/site/sitenums.py:68, docs/verification.md:291, docs/bridge.md:179, docs/reflex-bench.md:137.
- 48279906796 (gl-timed, `dc6238aa`, netlist of 48222617918): docs/bridge.md:185.
- 48370602267 (board-capture, `d887a2c8`; this workflow reads no chip files, only committed captures): docs/site/sitenums.py:245, docs/verification.md:44.

Not claims about the lock RTL: the sigrok runs 48287347261, 48389448499 and 48418378555 judge the blind attempts on the reference model (sw/), and 48286645773 is cited as the first real-receive run (docs/realrx.md:281).
"""

# ------------------------------------------------------------------------------------------------- input sets
# Patterns: "dir/**" is everything under dir; otherwise fnmatch on the whole path. "!pattern" removes.
CORE = ["src/**", "macro/**", "macros/**", "info.yaml", "librelane_plugin_pemu_sram.py", ".gitmodules"]
# test/Makefile puts ../sw and ../sw/tests on PYTHONPATH, so every simulation reads sw/.
SIM = CORE + ["test/**", "!test/board/**", "sw/**"]
# Everything a checkout holds, less what no step reads: other tools (reproduce.sh runs tools/reproduce.py only),
# editor settings, other workflows, and this tool's own output.
ALL = ["**", "!tools/**", "tools/reproduce.py", "!.vscode/**", "!.github/**", "!docs/evidence-fingerprints.*"]


def wf(*names):
    return [f".github/workflows/{n}.yaml" for n in names]


# workflow name (as gh reports it) -> {part: patterns}. A run is IDENTICAL only if every part is.
INPUTS = {
    "gds": {
        "layout + precheck": CORE + ["tools/routed_sta.py"] + wf("gds"),
        "gl_test": SIM + wf("gds"),
    },
    "test": {
        "chip tests (cocotb)": SIM + wf("test"),
        "formal": CORE + ["formal/**", "sw/**"] + wf("test"),
        # sw/tests read docs/*.md, docs/playground, docs/midi, README.md (consistency tests), stranger/, sealed/ ...
        "model pytest, sigrok, verilator, mutation": ALL + wf("test", "sigrok", "verilator"),
    },
    "formal-pads": {"all": CORE + ["formal/**", "sw/**"] + wf("formal-pads")},
    "formal-isa": {"all": CORE + ["formal/**", "sw/**"] + wf("formal-isa")},
    "mutation": {"all": SIM + ["formal/**"] + wf("mutation")},
    # The capture folder is an input (dir); the cited run judged docs/board-capture-2026-12-09, now under test/board/.
    "board-capture": {"all": ["sw/**", "test/board/**", "docs/board-capture*", "test/requirements.txt"] + wf("board-capture")},
    "lockstep-long": {"all": SIM + ["art/**"] + wf("lockstep-long")},
    "stranger-rtl": {"all": SIM + ["stranger/**"] + wf("stranger-rtl", "blind-controls")},
    "blind-controls": {"all": SIM + ["stranger/**"] + wf("blind-controls")},
    "sigrok": {"all": SIM + ["stranger/**", "docs/realrx.md"] + wf("sigrok")},
    # The netlist and SDF come from a gds run; that run's inputs are CORE, included here.
    "gl-timed": {"all": SIM + ["art/**"] + wf("gl-timed")},
    "basys3": {"all": SIM + ["fpga/**"] + wf("basys3")},
    # formal/gates_eq.sh reads only its own formal/gates_eq_* helpers; layout-eq runs it on the GDS read back.
    "gates-eq": {"all": CORE + ["formal/gates_eq*"] + wf("gates-eq")},
    "layout-eq": {"all": CORE + ["formal/gates_eq*", "formal/layout_eq*"] + wf("layout-eq")},
    "coverage": {"all": SIM + wf("coverage")},
    "reproduce": {"all": ALL + [".devcontainer/**"] + wf("reproduce")},
    "gds-quick": {"all": CORE + ["tools/**"] + wf("gds-quick")},
    "verilator": {"all": SIM + wf("verilator")},
    "witness": {"all": ["sw/**", "test/board/**", "tools/check_witness.py"] + wf("witness")},
    "spec-audit": {"all": ["sw/**", "test/requirements.txt", "docs/spec-audit.md"] + wf("spec-audit")},
}


def _match(path, pat):
    if pat == "**":
        return True
    if pat.endswith("/**"):
        return path.startswith(pat[:-2])
    return fnmatch.fnmatchcase(path, pat)


def selected(path, patterns):
    keep = False
    for p in patterns:
        if p.startswith("!"):
            if _match(path, p[1:]):
                keep = False
        elif _match(path, p):
            keep = True
    return keep


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


_trees = {}


def tree(commit):
    """{path: blob sha} of a commit (git ls-tree -r)."""
    if commit not in _trees:
        out = git("ls-tree", "-r", "--full-tree", commit)
        files = {}
        for line in out.splitlines():
            meta, path = line.split("\t", 1)
            mode, kind, sha = meta.split()
            if kind == "blob":
                files[path] = sha
        _trees[commit] = files
    return _trees[commit]


def normalize_workflow(text):
    """A workflow file without its trigger and concurrency blocks or comment lines."""
    out, skip = [], False
    for line in text.splitlines():
        if re.match(r"^(on|concurrency):", line):
            skip = True
            continue
        if skip and (line.startswith((" ", "\t")) or not line.strip()):
            continue
        skip = False
        if line.lstrip().startswith("#") or not line.strip():
            continue
        out.append(line.rstrip())
    return "\n".join(out) + "\n"


_wf_cache = {}


def normalize_info(text):
    """info.yaml without its free-text fields and comment lines: the hardening flow reads top_module, source_files,
    tiles and the clock; title, author, discord and description only go into the datasheet."""
    keep = [line.rstrip() for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")
            and not re.match(r"^\s+(title|author|discord|description):", line)]
    return "\n".join(keep) + "\n"


NORMALIZE = {".github/workflows/": ("wf:", normalize_workflow), "info.yaml": ("info:", normalize_info)}


def entry(commit, path, blob):
    for prefix, (tag, fn) in NORMALIZE.items():
        if path == prefix or (prefix.endswith("/") and path.startswith(prefix)):
            if blob not in _wf_cache:
                text = git("cat-file", "blob", blob)
                _wf_cache[blob] = tag + hashlib.sha256(fn(text).encode()).hexdigest()
            return _wf_cache[blob]
    return blob


def inputs(commit, patterns):
    return {p: entry(commit, p, b) for p, b in tree(commit).items() if selected(p, patterns)}


def fingerprint(files):
    h = hashlib.sha256()
    for p in sorted(files):
        h.update(f"{p} {files[p]}\n".encode())
    return h.hexdigest()


def parts_of(workflow):
    return INPUTS.get(workflow, {"all (unknown workflow)": ALL + [".github/**"]})


def has_commit(sha):
    return subprocess.run(["git", "cat-file", "-e", sha + "^{commit}"], cwd=ROOT, capture_output=True).returncode == 0


# ------------------------------------------------------------------------------------------------- citations
def citations():
    """{run id: [files citing it]} over the public pages."""
    files = git("ls-files", *CITING).split()
    found = {}
    pat = re.compile(r"(?:actions/runs/|\brun[s\"':=]*\s*(?:\[)?|-run\":\s*\"?)(4\d{10})\b", re.I)
    for f in files:
        if f in SELF:
            continue
        text = (ROOT / f).read_text(errors="replace")
        for m in pat.finditer(text):
            found.setdefault(m.group(1), set()).add(f)
    return {k: sorted(v) for k, v in found.items()}


def gh_run(run_id):
    r = subprocess.run(["gh", "run", "view", run_id, "--repo", REPO_URL.split("github.com/")[1],
                        "--json", "databaseId,workflowName,headSha,headBranch,conclusion,createdAt"],
                       capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def load_cache():
    return json.loads(CACHE.read_text()) if CACHE.exists() else {"runs": {}}


def role(rec):
    if rec.get("missing") or rec.get("conclusion") != "success":
        return "history"
    return "history" if set(rec["cited_in"]) <= HISTORY_DOCS else "evidence"


def update():
    cache = load_cache()
    runs = cache["runs"]
    cited = citations()
    for rid in sorted(cited):
        rec = runs.get(rid)
        if rec is None or rec.get("missing"):
            meta = gh_run(rid)
            rec = {"missing": True} if meta is None else {
                "workflow": meta["workflowName"], "head_sha": meta["headSha"], "branch": meta["headBranch"],
                "conclusion": meta["conclusion"], "created": meta["createdAt"]}
        rec["cited_in"] = cited[rid]
        if not rec.get("missing"):
            if not has_commit(rec["head_sha"]):
                subprocess.run(["git", "fetch", "-q", "origin", rec["head_sha"]], cwd=ROOT)
            rec["core"] = fingerprint(inputs(rec["head_sha"], CORE))
            rec["fingerprints"] = {part: fingerprint(inputs(rec["head_sha"], pats))
                                   for part, pats in parts_of(rec["workflow"]).items()}
        rec["role"] = role(rec)
        runs[rid] = rec
    for rid in list(runs):
        if rid not in cited:
            del runs[rid]
    cache = {"about": "Cited CI runs, their head commits (gh run view) and input fingerprints. "
                      "Written by tools/fingerprint.py update; read by tools/fingerprint.py check.",
             "runs": dict(sorted(runs.items()))}
    CACHE.write_text(json.dumps(cache, indent=1) + "\n")
    rows = check_rows()
    DOC.write_text(render_doc(rows))
    print_table(rows)


# ------------------------------------------------------------------------------------------------- check
def check_rows(head="HEAD"):
    """One row per cited run: id, workflow, commit, role, status, {part: changed files or None}."""
    rows = []
    for rid, rec in load_cache()["runs"].items():
        row = {"rtl": "", "id": rid, "role": rec["role"], "workflow": rec.get("workflow", "?"),
               "commit": rec.get("head_sha", "")[:8], "branch": rec.get("branch", ""), "parts": {}}
        if rec.get("missing"):
            row["status"] = "NOT FOUND"
            rows.append(row)
            continue
        changed_any = False
        row["rtl"] = "same" if fingerprint(inputs(head, CORE)) == rec.get("core") else "differs"
        for part, pats in parts_of(rec["workflow"]).items():
            now = inputs(head, pats)
            if fingerprint(now) == rec["fingerprints"].get(part):
                row["parts"][part] = None
                continue
            changed_any = True
            if has_commit(rec["head_sha"]):
                then = inputs(rec["head_sha"], pats)
                row["parts"][part] = sorted(p for p in set(now) | set(then) if now.get(p) != then.get(p))
            else:
                row["parts"][part] = ["(run commit not fetched: git fetch origin " + rec["head_sha"] + ")"]
        row["status"] = "CHANGED" if changed_any else "IDENTICAL"
        rows.append(row)
    return rows


def summarize(files, n=6):
    """Changed files, folded by directory when there are many."""
    if len(files) <= n:
        return ", ".join(files)
    dirs = {}
    for f in files:
        d = f.rsplit("/", 1)[0] + "/" if "/" in f else f
        dirs[d] = dirs.get(d, 0) + 1
    top = sorted(dirs.items(), key=lambda kv: -kv[1])
    s = ", ".join(f"{d} ({c})" for d, c in top[:n])
    return f"{len(files)} files: {s}" + (", ..." if len(top) > n else "")


def changed_text(row):
    bits = []
    for part, files in row["parts"].items():
        if files:
            bits.append((f"{part}: " if len(row["parts"]) > 1 else "") + summarize(files))
    return "; ".join(bits)


def print_table(rows, out=sys.stdout):
    head = git("rev-parse", "--short=8", "HEAD").strip()
    print(f"Cited CI runs against HEAD {head}:", file=out)
    print(f"{'run':<12} {'role':<9} {'workflow':<14} {'commit':<9} {'chip':<8} {'status':<10} changed inputs", file=out)
    for r in rows:
        print(f"{r['id']:<12} {r['role']:<9} {r['workflow']:<14} {r['commit']:<9} {r['rtl']:<8} {r['status']:<10} "
              f"{changed_text(r)}", file=out)
    ev = [r for r in rows if r["role"] == "evidence"]
    same = sum(r["status"] == "IDENTICAL" for r in ev)
    print(f"evidence runs: {len(ev)}, IDENTICAL {same}, CHANGED {len(ev) - same}; "
          f"history runs: {len(rows) - len(ev)}", file=out)


def render_doc(rows):
    head = git("rev-parse", "--short=8", "HEAD").strip()
    ev = [r for r in rows if r["role"] == "evidence"]
    same = sum(r["status"] == "IDENTICAL" for r in ev)
    lines = [
        "# Evidence fingerprints",
        "",
        "Generated by `python3 tools/fingerprint.py update`; do not edit by hand.",
        "",
        "Most commits after a CI run change only wording and start no runs. This page shows, for every CI run the "
        "README and docs cite, whether the files that run reads are byte-identical at the checked commit. Each "
        "workflow's input set is `INPUTS` in [tools/fingerprint.py](../tools/fingerprint.py); a path is left out only "
        "when the workflow does not read it. A fingerprint is the sha256 of the sorted `path blob-sha` lines that "
        "`git ls-tree -r <commit>` gives for the set. Workflow files are hashed without their trigger block and "
        "comments, and info.yaml without its title, author and description, which only the datasheet reads.",
        "",
        "To check a commit, with no network: `python3 tools/fingerprint.py check`. By hand, for the chip files of one "
        "run: `diff <(git ls-tree -r <run commit> -- src macro macros) <(git ls-tree -r HEAD -- src macro macros)` "
        "prints nothing when they are identical. \"Chip files\" below compares src/, macro/, macros/, info.yaml and "
        "the LibreLane plugin; \"Status\" compares the run's whole input set.",
        "",
        f"Checked against commit `{head}`. This page and docs/evidence-fingerprints.json are in no input set, so the "
        "results also hold for a later commit that changes only them.",
        "",
        f"**{len(ev)} evidence runs: {same} IDENTICAL, {len(ev) - same} CHANGED.** Evidence runs back a current claim. "
        "History runs are cited only in docs/verification-details.md or docs/v5-layout-notes.md, failed or were "
        "cancelled, or ran outside this repository (NOT FOUND); they are expected to differ.",
        "",
        "| Run | Role | Workflow | Run commit | Chip files | Status | Changed inputs |",
        "|---|---|---|---|---|---|---|",
    ]
    order = sorted(rows, key=lambda r: (r["role"] != "evidence", r["status"] == "IDENTICAL", r["id"]))
    for r in order:
        link = f"[{r['id']}]({REPO_URL}/actions/runs/{r['id']})"
        commit = f"`{r['commit']}`" if r["commit"] else ""
        lines.append(f"| {link} | {r['role']} | {r['workflow']} | {commit} | {r['rtl']} | {r['status']} | {changed_text(r)} |")
    return "\n".join(lines) + "\n\n" + LOCK_NOTES


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "check"
    if cmd == "check":
        print_table(check_rows(argv[2] if len(argv) > 2 else "HEAD"))
        return 0
    if cmd == "update":
        update()
        return 0
    if cmd == "at" and len(argv) == 4:
        for part, pats in parts_of(argv[3]).items():
            files = inputs(argv[2], pats)
            print(f"{fingerprint(files)}  {argv[3]} / {part} ({len(files)} files)")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
