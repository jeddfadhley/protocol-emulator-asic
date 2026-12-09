"""Re-check board-run witness folders (format: sw/pemu/witness.py).

For each folder: re-hash every file against SHA256SUMS (and no file may be
unlisted), re-render run.txt, ledger.txt and README.md from witness.json,
re-measure every limit from the raw files and recompute its verdict,
re-decode every capture with sigrok-cli and compare the annotations and the
verdict, recompute the run's verdict, and look for private paths.

With --control, each folder is also copied and broken on purpose (an edited
file, a flipped verdict, a changed number, an edited log, a forged capture
with its decode and hashes redone); every broken copy must FAIL the check.

    python3 tools/check_witness.py                       # every test/board/*/
    python3 tools/check_witness.py --control test/board/2026-12-09-capture
    SIGROKDECODE_DIR=build/libsigrokdecode/decoders python3 tools/check_witness.py --require-sigrok

Exit status 0 only if every witness holds and every broken copy fails.
"""

import argparse
import glob
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "sw"))
from pemu import witness  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("dirs", nargs="*", help="witness folders (default: test/board/*/)")
    ap.add_argument("--cli", default="sigrok-cli")
    ap.add_argument("--control", action="store_true", help="also break copies; each must fail")
    ap.add_argument("--require-sigrok", action="store_true",
                    help="fail if sigrok-cli is missing (CI); otherwise captures are judged from "
                         "the recorded decodes and the run says so")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    a = ap.parse_args(argv)
    dirs = a.dirs or sorted(d for d in glob.glob(os.path.join(ROOT, "test", "board", "*"))
                            if os.path.isfile(os.path.join(d, "witness.json")))
    have = shutil.which(a.cli) is not None
    if a.require_sigrok and not have:
        print(f"{a.cli} not found", file=sys.stderr)
        return 2
    ver = witness.sigrok_version(a.cli) if have else None
    out = [f"sigrok-cli: {ver or 'not found: captures judged from the recorded decodes only'}",
           f"SIGROKDECODE_DIR: {os.environ.get('SIGROKDECODE_DIR') or '(default)'} "
           f"at {witness.decoders_commit(os.environ.get('SIGROKDECODE_DIR')) or '?'}", "",
           "| witness | verdict recorded | check | notes |", "|---|---|---|---|"]
    bad = 0
    ctl_lines, ctl_bad, ctl_n = [], 0, 0
    for d in dirs:
        name = os.path.basename(os.path.normpath(d))
        problems, notes = witness.check(d, a.cli, decode=have)
        try:
            import json
            rec = json.load(open(os.path.join(d, "witness.json"))).get("verdict")
        except (OSError, ValueError):
            rec = "?"
        bad += bool(problems)
        out.append(f"| {name} | {rec} | {'HOLDS' if not problems else 'BROKEN'} | "
                   f"{'; '.join(problems[:3] + notes) or '-'} |")
        for p in problems:
            print(f"{name}: {p}", file=sys.stderr)
        if a.control:
            for cname, failed, first in witness.controls(d, a.cli, decode=have):
                ctl_n += 1
                ctl_bad += not failed
                ctl_lines.append(f"| {name} | {cname} | {'FAILED (good)' if failed else 'PASSED (bad)'} "
                                 f"| {first[:160]} |")
    out.append("")
    out.append(f"{len(dirs) - bad} of {len(dirs)} witnesses hold.")
    if a.control:
        out += ["", "Controls: copies broken on purpose; each must fail the check.", "",
                "| witness | broken how | check | first problem found |", "|---|---|---|---|"]
        out += ctl_lines
        out.append(f"\n{ctl_n - ctl_bad} of {ctl_n} broken copies failed the check.")
    text = "\n".join(out)
    print(text)
    if a.summary:
        with open(a.summary, "a") as f:
            f.write("## Board witnesses\n\n" + text + "\n")
    return 1 if bad or ctl_bad or not dirs else 0


if __name__ == "__main__":
    sys.exit(main())
