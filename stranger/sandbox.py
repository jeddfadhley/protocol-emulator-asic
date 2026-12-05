"""Build the directory a stranger works in, and bring its attempt back.

    python3 stranger/sandbox.py make <protocol> <dir>     # <dir> must not exist;
                                                          # refuses uncommitted changes
                                                          # to what it copies (--dirty
                                                          # for a dry run)
    python3 stranger/sandbox.py back <protocol> <dir>     # <dir>/stranger/<protocol>/
                                                          #   -> stranger/<protocol>/
    python3 stranger/sandbox.py check <protocol> <dir>    # what changed outside
                                                          # stranger/<protocol>/, and
                                                          # tool calls to review

The sandbox holds exactly what rule 2 of stranger/README.md lets the agent
read, and nothing else (no git history, no other docs, tests, attempts or
memory of this project):

    docs/isa.md, docs/programming.md      the manual
    sw/programs/                          the example programs
    sw/pemu/                              the assembler and reference model
    stranger/judge.py                     the judge
    stranger/example_uart/attempt.py      the example attempt
    decoder/<protocol>/, decoder/common/  the sigrok decoder for its protocol
                                          (pinned commit) and the helpers
                                          decoders import
    stranger/<protocol>/                  empty: where the agent writes
    PROMPT.txt                            stranger/prompt.txt, filled in
    SOURCE.txt                            the commit it was made from

The judge inside the sandbox finds the pinned decoders through
PEMU_SIGROK_DIR, which `make` prints; run the agent with it set. Nothing
here knows anything about any protocol: the decoder id is the protocol name
(pool.txt lists decoder ids).
"""
import filecmp
import json
import os
import re
import shlex
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "sw"))

IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")


COPIED = ["docs/isa.md", "docs/programming.md", "sw/programs", "sw/pemu", "stranger/judge.py",
          "stranger/example_uart", "stranger/prompt.txt"]


def make(proto, dest, dirty=False):
    import subprocess
    st = subprocess.run(["git", "-C", ROOT, "status", "--porcelain", "--", *COPIED],
                        capture_output=True, text=True, check=True).stdout
    if st.strip() and not dirty:
        sys.exit("uncommitted changes in what the sandbox copies (commit them, so the "
                 "published commit is what the stranger read; --dirty for a dry run):\n" + st)
    head = subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True,
                          text=True, check=True).stdout.strip()
    from pemu import sigrok
    decoders = sigrok.decoders_dir()          # also checks the pinned commit
    if not os.path.isdir(os.path.join(decoders, proto)):
        sys.exit(f"no sigrok decoder named {proto!r} at the pinned commit")
    if os.path.exists(dest):
        sys.exit(f"{dest} exists; give a new directory")
    if os.path.abspath(dest).startswith(ROOT + os.sep):
        sys.exit("the sandbox must be outside the repository")
    os.makedirs(os.path.join(dest, "docs"))
    for f in ("isa.md", "programming.md"):
        shutil.copy2(os.path.join(ROOT, "docs", f), os.path.join(dest, "docs", f))
    for d in ("programs", "pemu"):
        shutil.copytree(os.path.join(ROOT, "sw", d), os.path.join(dest, "sw", d), ignore=IGNORE)
    os.makedirs(os.path.join(dest, "stranger", "example_uart"))
    shutil.copy2(os.path.join(HERE, "judge.py"), os.path.join(dest, "stranger", "judge.py"))
    shutil.copy2(os.path.join(HERE, "example_uart", "attempt.py"),
                 os.path.join(dest, "stranger", "example_uart", "attempt.py"))
    os.makedirs(os.path.join(dest, "stranger", proto))
    for d in (proto, "common"):
        shutil.copytree(os.path.join(decoders, d), os.path.join(dest, "decoder", d), ignore=IGNORE)
    with open(os.path.join(HERE, "prompt.txt")) as f:
        prompt = f.read().replace("{proto}", proto).replace("{decoder}", proto)
    with open(os.path.join(dest, "PROMPT.txt"), "w") as f:
        f.write(prompt)
    # read-only, so a slip cannot change the manual, model, judge or decoder
    for top in ("docs", "sw", "decoder", os.path.join("stranger", "judge.py"),
                os.path.join("stranger", "example_uart")):
        p = os.path.join(dest, top)
        for dirpath, _, files in os.walk(p) if os.path.isdir(p) else [(None, None, [p])]:
            for name in files:
                fp = name if dirpath is None else os.path.join(dirpath, name)
                os.chmod(fp, 0o444)
    with open(os.path.join(dest, "SOURCE.txt"), "w") as f:
        f.write(f"commit {head}{' + uncommitted changes (dry run)' if st.strip() else ''}\n"
                f"decoders {sigrok.COMMIT}\n")
    print(f"sandbox for {proto}: {os.path.abspath(dest)} (from {head[:12]}"
          f"{', DIRTY' if st.strip() else ''})")
    print(f"export PEMU_SIGROK_DIR={shlex.quote(os.path.dirname(decoders))}")


def back(proto, dest):
    src = os.path.join(dest, "stranger", proto)
    if not os.path.isfile(os.path.join(src, "attempt.py")):
        print(f"warning: {src} has no attempt.py", file=sys.stderr)
    out = os.path.join(HERE, proto)
    if os.path.exists(out):
        sys.exit(f"{out} exists; not overwriting an attempt")
    shutil.copytree(src, out, ignore=IGNORE)
    print(f"copied {src} -> {out}")


def sources(proto):
    """sandbox path -> the file it was copied from."""
    from pemu import sigrok
    dec = sigrok.decoders_dir()
    out = {}
    for f in ("isa.md", "programming.md"):
        out[f"docs/{f}"] = os.path.join(ROOT, "docs", f)
    for top, src in ((("sw/programs", os.path.join(ROOT, "sw", "programs")),
                      ("sw/pemu", os.path.join(ROOT, "sw", "pemu")),
                      (f"decoder/{proto}", os.path.join(dec, proto)),
                      ("decoder/common", os.path.join(dec, "common")))):
        for dirpath, dirs, files in os.walk(src):
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for name in files:
                if name.endswith(".pyc") or name == ".DS_Store":
                    continue
                full = os.path.join(dirpath, name)
                out[top + "/" + os.path.relpath(full, src)] = full
    out["stranger/judge.py"] = os.path.join(HERE, "judge.py")
    out["stranger/example_uart/attempt.py"] = os.path.join(HERE, "example_uart", "attempt.py")
    return out


FLAG = re.compile(r"https?://|\bcurl\b|\bwget\b|\bgit\b|\bpip\b|\.\./|(?<![\w.])/(?:Users|home|private|tmp|var|opt|etc|Volumes)/")


def check(proto, dest):
    """Rule 2 audit: files changed or added outside stranger/<proto>/
    (compared with the working tree, so run it before changing anything), and
    the tool calls of the transcript that reach outside the sandbox or the
    network (for a human to review; publish the review)."""
    dest = os.path.abspath(dest)
    src = sources(proto)
    own = f"stranger/{proto}/"
    ours = {"PROMPT.txt", "SOURCE.txt", "transcript.jsonl", "stderr.txt", "times.txt"}
    seen, changed, added = set(), [], []
    for dirpath, dirs, files in os.walk(dest):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for name in files:
            rel = os.path.relpath(os.path.join(dirpath, name), dest).replace(os.sep, "/")
            if rel.startswith(own) or rel in ours or name.endswith(".pyc") or name == ".DS_Store":
                continue
            if rel in src:
                seen.add(rel)
                if not filecmp.cmp(os.path.join(dest, rel), src[rel], shallow=False):
                    changed.append(rel)
            else:
                added.append(rel)
    missing = sorted(set(src) - seen)
    print(f"{proto}: {len(changed)} read-only files changed, {len(missing)} removed, "
          f"{len(added)} files added outside {own}")
    for kind, lst in (("changed", changed), ("removed", missing), ("added", added)):
        for rel in lst:
            print(f"  {kind}: {rel}")
    tpath = os.path.join(dest, "transcript.jsonl")
    if not os.path.exists(tpath):
        print("  no transcript.jsonl to audit")
        return
    roots = {dest, os.path.realpath(dest)}
    calls, flagged = 0, []
    with open(tpath) as f:
        for line in f:
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            content = (ev.get("message") or {}).get("content")
            if ev.get("type") != "assistant" or not isinstance(content, list):
                continue
            for c in content:
                if c.get("type") != "tool_use":
                    continue
                calls += 1
                text = json.dumps(c.get("input", {}))
                for r in roots:
                    text_wo = text.replace(r, "<sandbox>")
                    text = text_wo
                if c.get("name") not in ("Read", "Write", "Edit", "Glob", "Grep", "Bash") \
                        or FLAG.search(text):
                    flagged.append(f"{c.get('name')}: {text[:300]}")
    print(f"  transcript: {calls} tool calls, {len(flagged)} to review "
          "(outside paths, network, git, other tools):")
    for fl in flagged:
        print("   ", fl)


if __name__ == "__main__":
    args = sys.argv[1:]
    dirty = "--dirty" in args
    args = [a for a in args if a != "--dirty"]
    if len(args) != 3 or args[0] not in ("make", "back", "check"):
        sys.exit(__doc__)
    if args[0] == "make":
        make(args[1], args[2], dirty)
    else:
        {"back": back, "check": check}[args[0]](args[1], args[2])
