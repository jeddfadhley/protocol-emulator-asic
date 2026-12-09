#!/usr/bin/env python3
"""Release self-check: nothing unfinished ships, and README numbers match docs/site/sitenums.py.

    python3 tools/selfcheck.py        # exit 0 when clean; prints every problem otherwise

1. No template or to-do text in the public pages: {{NAME}}, TODO, LOCK: comments, "pending",
   "still running", "had not finished when", or wording the release replaced.
2. Every number README.md states for a sitenums key equals that key's value.
3. Every workflow run README.md links is a value in sitenums.py (one run per claim).
4. Superseded numbers do not appear on any public page.
5. No merge-conflict markers (<<<<<<<, =======, >>>>>>> at line start) in any tracked file.
6. Every tracked .js file passes `node --check`.
7. Commit links on public pages point at commits in this branch's history.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docs" / "site"))
from sitenums import LIMITS, N, STORY_SENTENCE  # noqa: E402

# Public pages: what the site, the README and a judge read.
PUBLIC = ["README.md", "docs/writeup.md", "docs/verification.md", "docs/judges.md", "docs/info.md",
          "docs/new-protocols.md", "docs/extras.md", "docs/programming.md", "docs/fpga.md",
          "docs/ai-usage.md", "docs/verification-details.md", "stranger/README.md", "docs/board-probe.md", "docs/tt-demoboard.md", "docs/timing-table.md",
          "test/board/2026-12-09-suite/README.md", "stranger/SWEEP-RESULTS.md", "stranger/ROUND3-RESULTS.md",
          "docs/site/front.py", "docs/site/components.py", "docs/site/manuals.py", "docs/site/build_site.py",
          "docs/site/sitenums.py", "docs/judges.md"]

BANNED = [r"\{\{[A-Z_ ]+\}\}", r"\bTODO\b", r"TODO-LOCK", r"<!--\s*LOCK:", r"^LOCK:", r"todo-lock", r"\bpending\b", r"still running",
          r"had not finished when", r"gate level running", r"given only the manual", r"cannot enumerate",
          r"(agents|programmers)[^.]*from the manual alone"]

# Numbers that were superseded; each must not appear anywhere public.
SUPERSEDED = [r"64 for a CAN receiver", r"`eth_tx` 16, `eth_rx` 15", r"4\.6 hours", r"about 45 min",
              r"635 of 635", r"two timings measured once", r"47858421343", r"48057862405", r"48280309590",
              r"47921036859", r"47897966685", r"47708336149", r"branch board-probe"]

# README phrase -> sitenums key. Each regex captures the number README states.
README_NUMS = [
    (r"Setup (\+[\d.]+) ns slow", "signoff-slack", lambda v: v.replace(" ns", "")),
    (r"(\d+ of \d+) tests pass at the slow, typical and fast", "gl-timed-count", None),
    (r"(\d+) of sigrok's 68 logic decoders pass", "blind-strict", lambda v: v.split(" of ")[0]),
    (r"\((\d+ protocols and \d+ measurement decoders);", "blind-split", None),
    (r"(\d+) of the protocols and all 6 measurement decoders were new", "blind-new", lambda v: v.split()[0]),
    (r"(\d+ of \d+) decode \(\[", "draw-rtl-total", None),
    (r"(written by fresh AI agents; not a hidden test)", "blind-access-short", None),
    (r"`eth_tx_fcs`\]\([^)]*\) (\d+)", "eth-tx-fcs", None),
    (r"`eth_rx_line`\]\([^)]*\) (\d+)", "eth-rx-line", None),
    (r"USB low-speed device \((\d+) instructions\)", "usb-dev", None),
    (r"USB device: (enumerates as .*?hardware) \(", "usb-status", None),
    (r"USB HID keyboard \((\d+)\)", "usb-hid", None),
    (r"(\d+) protocols in all", "protocols", None),
    (r"Lockstep co-simulation every clock: (.*?) in every CI run", "lockstep-ci", None),
    (r"in every CI run, (.*?) random clocks in the long run", "long-clocks", None),
    (r"Sequential equivalence, ([\d,]+) comparison points", "eq-points", None),
    (r"\[(\d+)\]\([^)]*\) \(the `formal-pads` workflow name", "isa-run", None),
    (r"Run Chronium at \*\*(\d+ MHz)\*\*", "run-clock", None),
    (r"signed off at (\d+ MHz) \(", "signoff-clock", None),
]

# Other wordings of the claim. The claim is sitenums.STORY_SENTENCE / STORY_SHORT, verbatim.
# docs/writeup.md is rewritten from sitenums by its own agent and is checked once it lands.
STORY_VARIANTS = [r"but not when", r"\bsuppress(es)? an edge", r"can suppress", r"except through a branch",
                  r"decide the same way for every input", r"decide the same way for any data",
                  r"whose pin timing you can calculate", r"almost any wire protocol",
                  r"data cannot move (its|an) output edge", r"while the program's branches and waits"]
STORY_FIRST = ["README.md", "docs/judges.md", "docs/info.md"]   # must contain STORY_SENTENCE verbatim
LIMITS_PAGES = ["README.md", "docs/judges.md"]                 # must list the four LIMITS verbatim


def main():
    bad = []
    for rel in PUBLIC:
        p = ROOT / rel
        if not p.exists():
            bad.append(f"missing public page {rel}")
            continue
        for i, line in enumerate(p.read_text().splitlines(), 1):
            # stranger/README.md is the dated rules record: its grading commands keep their runs.
            for pat in BANNED + ([] if rel == "stranger/README.md" else SUPERSEDED):
                if re.search(pat, line) and not (rel.endswith("sitenums.py") and pat == r"\bpending\b"):
                    bad.append(f"{rel}:{i}: '{pat}' in: {line.strip()[:120]}")
    # No merge-conflict markers anywhere in the tracked tree.
    import subprocess
    out = subprocess.run(["git", "grep", "-nE", r"^(<<<<<<<|=======|>>>>>>>)( |$)"], cwd=ROOT,
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if not line.split(":", 1)[0].endswith((".rst", ".adoc")):
            bad.append(f"conflict marker: {line[:120]}")
    # Every tracked JavaScript file parses (node --check), if node is installed.
    import shutil
    if shutil.which("node"):
        js = subprocess.run(["git", "ls-files", "*.js", "*.mjs"], cwd=ROOT, capture_output=True, text=True).stdout.split()
        for f in js:
            r = subprocess.run(["node", "--check", f], cwd=ROOT, capture_output=True, text=True)
            if r.returncode:
                bad.append(f"node --check {f}: {(r.stderr.strip().splitlines() or ['?'])[-1][:120]}")
    else:
        print("selfcheck: node not installed, JavaScript syntax not checked")
    # Commit links on public pages must point at commits in this branch's history.
    for rel in PUBLIC:
        p = ROOT / rel
        if not p.exists():
            continue
        for sha in set(re.findall(r"protocol-emulator-asic/(?:blob|tree|commit)/([0-9a-f]{7,40})", p.read_text())):
            r = subprocess.run(["git", "merge-base", "--is-ancestor", sha, "HEAD"], cwd=ROOT, capture_output=True)
            if r.returncode:
                bad.append(f"{rel}: commit {sha} is not in this branch's history")
    for rel in PUBLIC + ["info.yaml", "docs/playground/template.html"]:
        if rel == "docs/writeup.md" or not (ROOT / rel).exists() or rel.endswith("selfcheck.py"):
            continue
        for i, line in enumerate((ROOT / rel).read_text().splitlines(), 1):
            for pat in STORY_VARIANTS:
                if re.search(pat, line):
                    bad.append(f"{rel}:{i}: claim worded differently ('{pat}'): {line.strip()[:100]}")
    for rel in STORY_FIRST + ["info.yaml", "docs/playground/template.html"]:
        if STORY_SENTENCE not in (ROOT / rel).read_text():
            bad.append(f"{rel}: does not contain sitenums.STORY_SENTENCE verbatim")
    for rel in LIMITS_PAGES:
        text = (ROOT / rel).read_text()
        for lim in LIMITS:
            if f"- {lim}" not in text:
                bad.append(f"{rel}: canonical limit missing: {lim[:60]}")
    readme = (ROOT / "README.md").read_text()
    for pat, key, norm in README_NUMS:
        hits = re.findall(pat, readme)
        if not hits:
            bad.append(f"README: no match for {key} ({pat})")
            continue
        want = str(N[key]) if norm is None else norm(str(N[key]))
        for got in hits:
            if got != want:
                bad.append(f"README: {key} says {got!r}, sitenums has {N[key]!r}")
    values = {str(v) for v in N.values()}
    for run in sorted(set(re.findall(r"actions/runs/(\d+)", readme))):
        if run not in values:
            bad.append(f"README cites run {run}, which is not a sitenums value")
    for b in bad:
        print(b)
    print(f"selfcheck: {len(bad)} problem(s); {len(README_NUMS)} README numbers checked against sitenums.py")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
