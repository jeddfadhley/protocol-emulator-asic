#!/usr/bin/env python3
"""Build the round-2 kit that leaves the repo: sealed/kit2/build/kit2/ and
sealed/kit2.zip, from the sources in sealed/kit2/ (see sealed/kit2/README.md).

    python3 sealed/kit2_build.py --stages S1,S1b,S2,S3,S4,S5            # final: refuses OPEN markers
    python3 sealed/kit2_build.py --stages S1,S1b,S2,S4 --draft          # a draft build, for reading

What it does, in order:
1. Takes ONLY the whitelisted files below (never kit2/README.md, never
   anything else in kit2/).
2. In every Markdown file, keeps the blocks of the stages given and drops
   the others: a block is `<!-- stage:SX -->` ... `<!-- /stage:SX -->`; a
   single line ending in `<!-- stage:SX line -->` is kept or dropped as a
   whole. The markers themselves are removed.
3. Refuses (unless --draft) if any `<!-- OPEN:... -->` marker is left: every
   open spec question must be settled and its marker deleted first. With
   --draft the markers are removed silently and the zip is named
   kit2-DRAFT.zip.
4. Copies the chip's sw/pemu/asm.py as tools/pemu_asm.py (--chip, default
   this checkout) and checks it is byte-identical to sealed/kit2/tools/
   pemu_asm.py (the reviewed copy); refuses if not (unless --draft).
5. Zips build/kit2/ (no __pycache__) and prints the sha256 of the zip and
   of every file, for the results page.
"""

import argparse
import hashlib
import os
import re
import shutil
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
SRC = os.path.join(HERE, "kit2")
OUT = os.path.join(SRC, "build", "kit2")
STAGES = ("S1", "S1b", "S2", "S3", "S4", "S5")

# The files that leave the repo (relative to sealed/kit2/), and nothing else.
WHITELIST = [
    "BRIEF.md",
    "API.md",
    "spec/v5.md",
    "spec/isa-v4.md",
    "spec/programming-v4.md",
    "examples/test_example_uart_tx_bit_time.py",
    "examples/test_example_aligned_enable_time.py",
    "examples/test_example_far_jump.py",
    "examples/test_example_imem_write_costs_a_clock.py",
]

BLOCK = re.compile(r"<!-- stage:(S\w+) -->\n?(.*?)<!-- /stage:\1 -->\n?", re.S)
LINE = re.compile(r"^(.*?)\s*<!-- stage:(S\w+) line -->$", re.M)
OPEN = re.compile(r"\s*<!-- OPEN:[^>]*-->")


def filter_stages(text, keep):
    text = BLOCK.sub(lambda m: m.group(2) if m.group(1) in keep else "", text)
    out = []
    for line in text.split("\n"):
        m = LINE.match(line)
        if m:
            if m.group(2) in keep:
                out.append(m.group(1))
        else:
            out.append(line)
    text = "\n".join(out)
    if "<!-- stage:" in text or "<!-- /stage:" in text:
        raise SystemExit("unbalanced stage markers left after filtering")
    return re.sub(r"\n{3,}", "\n\n", text)


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stages", required=True, help="comma list of the stages the merged chip has, e.g. S1,S1b,S2,S4")
    ap.add_argument("--draft", action="store_true")
    ap.add_argument("--chip", default=REPO)
    a = ap.parse_args()
    keep = {s.strip() for s in a.stages.split(",") if s.strip()}
    bad = keep - set(STAGES)
    if bad or not {"S1", "S1b"} <= keep:
        sys.exit(f"stages must include S1 and S1b and be among {STAGES}; got {sorted(keep)}")

    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    problems = []
    for rel in WHITELIST:
        src, dst = os.path.join(SRC, rel), os.path.join(OUT, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if rel.endswith(".md"):
            text = filter_stages(open(src).read(), keep)
            opens = OPEN.findall(text)
            if opens:
                if a.draft:
                    text = OPEN.sub("", text)
                else:
                    problems.append(f"{rel}: {len(opens)} OPEN marker(s): " + ", ".join(o.strip() for o in opens))
            open(dst, "w").write(text)
        else:
            shutil.copy2(src, dst)
    # references to the section of a dropped stage (warning only: read them)
    sect = {"S2": "6", "S3": "7", "S4": "8", "S5": "9"}
    gone = [n for st, n in sect.items() if st not in keep]
    for rel in WHITELIST:
        if rel.endswith(".md") and gone:
            for i, line in enumerate(open(os.path.join(OUT, rel)).read().split("\n"), 1):
                if re.search(r"(section\s+|v5\.md\s+|\()(" + "|".join(gone) + r")(\.\d+)?(?=[\s).,;:]|$)", line):
                    print(f"WARNING {rel}:{i}: mentions a dropped section: {line.strip()[:100]}")
    asm = os.path.join(a.chip, "sw", "pemu", "asm.py")
    os.makedirs(os.path.join(OUT, "tools"), exist_ok=True)
    shutil.copy2(asm, os.path.join(OUT, "tools", "pemu_asm.py"))
    if sha(asm) != sha(os.path.join(SRC, "tools", "pemu_asm.py")):
        problems.append("the chip's sw/pemu/asm.py differs from sealed/kit2/tools/pemu_asm.py "
                        "(review the diff, then copy it there)")
    if problems and not a.draft:
        shutil.rmtree(OUT, ignore_errors=True)
        sys.exit("not built:\n  " + "\n  ".join(problems))

    name = "kit2-DRAFT.zip" if a.draft else "kit2.zip"
    zpath = os.path.join(HERE, name)
    if os.path.exists(zpath):
        os.remove(zpath)
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for d, dirs, files in os.walk(OUT):
            dirs[:] = sorted(x for x in dirs if x != "__pycache__")
            for f in sorted(files):
                if f.endswith(".pyc"):
                    continue
                p = os.path.join(d, f)
                z.write(p, os.path.relpath(p, os.path.dirname(OUT)))
    for d, _, files in os.walk(OUT):
        for f in sorted(files):
            p = os.path.join(d, f)
            print(f"{sha(p)}  {os.path.relpath(p, os.path.dirname(OUT))}")
    print(f"{sha(zpath)}  {name}  (stages {','.join(s for s in STAGES if s in keep)}"
          f"{', DRAFT' if a.draft else ''})")
    for p in problems:
        print(f"DRAFT ONLY: {p}")


if __name__ == "__main__":
    main()
