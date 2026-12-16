#!/usr/bin/env python3
"""Turn the `sh -x` logs of run.sh and spi_readback.sh into one JSON record per
yosys-smtbmc call (formal/deep/SPI-PREREG-2026-12-16.md).

    python3 formal/deep/spi_results.py OUT.json LOG [LOG ...]

Run from the repository root after the scripts, so the solver models under
formal/build/ can be hashed. Exit 0 only if every call reports PASSED and at
least one call was found in every log.
"""

import hashlib
import json
import os
import re
import shlex
import subprocess
import sys

STAMP = re.compile(r"^##\s+(\d+):(\d\d):(\d\d)\s+(.*)$")


def calls(path):
    out, cur = [], None
    for line in open(path, errors="replace"):
        line = line.rstrip("\n")
        if line.startswith("+ yosys-smtbmc ") or line.startswith("+ yosys-smtbmc\t"):
            args = shlex.split(line[2:])[1:]
            mode = "cover" if "-c" in args else "induction" if "-i" in args else "bmc"
            depth = args[args.index("-t") + 1] if "-t" in args else None
            cur = dict(log=os.path.basename(path), model=args[-1], mode=mode, depth=depth,
                       args=" ".join(args), status=None, seconds=None)
            out.append(cur)
            continue
        m = STAMP.match(line)
        if cur is not None and m:
            h, mi, s, msg = m.groups()
            cur["seconds"] = int(h) * 3600 + int(mi) * 60 + int(s)
            if msg.startswith("Status:"):
                cur["status"] = msg.split(":", 1)[1].strip().upper()
    return out


def sha(path):
    try:
        return hashlib.sha256(open(path, "rb").read()).hexdigest()
    except OSError:
        return None


def version(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30).stdout.strip().splitlines()[0]
    except (OSError, IndexError, subprocess.SubprocessError):
        return None


def main(argv):
    out_path, logs = argv[0], argv[1:]
    rows, ok = [], True
    for log in logs:
        found = calls(log) if os.path.exists(log) else []
        if not found:
            print(f"{log}: no yosys-smtbmc call found", file=sys.stderr)
            ok = False
        rows += found
    for r in rows:
        r["model_sha256"] = sha(os.path.join("formal", r["model"]))
        ok &= r["status"] == "PASSED"
    rec = dict(
        prereg="formal/deep/SPI-PREREG-2026-12-16.md",
        commit=os.environ.get("GITHUB_SHA") or version(["git", "rev-parse", "HEAD"]),
        run_id=os.environ.get("GITHUB_RUN_ID"),
        lock_commit="05ab6850",
        pe_spi_blob=version(["git", "hash-object", "src/pe_spi.v"]),
        tools=dict(yosys=version(["yosys", "-V"]), yices=version(["yices", "--version"])),
        calls=rows,
        verdict="PASS" if ok else "FAIL",
    )
    with open(out_path, "w") as f:
        json.dump(rec, f, indent=1)
        f.write("\n")
    print("| log | model | mode | depth | status | s |\n|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['log']} | {r['model']} | {r['mode']} | {r['depth']} | {r['status']} | {r['seconds']} |")
    print(f"\nverdict: {rec['verdict']} ({sum(r['status'] == 'PASSED' for r in rows)} of {len(rows)} calls PASSED)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
