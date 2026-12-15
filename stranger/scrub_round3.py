"""Replace local paths and personal details in round-3 records before publishing.

    python3 stranger/scrub_round3.py <file>...      # rewrites each file in place

Replaces, in this order: the home directory (plain and JSON-escaped) with
`~`, Claude Code's per-user temp folder with `<tmp>`, the account name with
`user`, and the names and e-mail addresses given in the SCRUB_WORDS
environment variable (comma separated, kept out of the repository) with
`<name>`. Line numbers do not change. Exits 1 if any word is still present.
"""
import os
import re
import sys

HOME = os.path.expanduser("~")
USER = os.path.basename(HOME)
UID = str(os.getuid())


def rules():
    words = [w.strip() for w in os.environ.get("SCRUB_WORDS", "").split(",") if w.strip()]
    out = []
    for tmp in (f"/private/tmp/claude-{UID}", f"/tmp/claude-{UID}"):
        out.append((re.escape(tmp), "<tmp>"))
        out.append((re.escape(tmp.replace("/", "\\/")), "<tmp>"))
    out.append((re.escape(HOME), "~"))
    out.append((re.escape(HOME.replace("/", "\\/")), "~"))
    out.append((f"claude-{UID}", "claude-<uid>"))
    for w in sorted(words, key=len, reverse=True):
        out.append((re.escape(w), "<name>"))
    out.append((r"\b" + re.escape(USER) + r"\b", "user"))
    out.append((r"Idea" + "Projects", "<projects>"))
    return [(re.compile(p, re.I), r) for p, r in out]


def main(paths):
    rs = rules()
    words = [w.strip() for w in os.environ.get("SCRUB_WORDS", "").split(",") if w.strip()]
    left = 0
    for p in paths:
        with open(p, encoding="utf-8", errors="surrogateescape") as f:
            s = f.read()
        for rx, rep in rs:
            s = rx.sub(rep, s)
        with open(p, "w", encoding="utf-8", errors="surrogateescape") as f:
            f.write(s)
        for w in words + [USER, "Idea" + "Projects", f"claude-{UID}", "/" + "Users/"]:
            if w.lower() in s.lower():
                print(f"{p}: still contains {w!r}")
                left += 1
    return 1 if left else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
