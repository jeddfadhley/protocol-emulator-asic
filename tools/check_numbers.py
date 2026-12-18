#!/usr/bin/env python3
"""One source for every public headline number: docs/site/sitenums.py. This check fails when a page disagrees with it.

    python3 tools/check_numbers.py           # exit 0 when every check passes; prints each problem otherwise
    python3 tools/check_numbers.py --write   # regenerate the scorecard blocks in README.md and docs/verification.md first

Pages checked: README.md and the sections that moved out of it (sitenums.README_MOVED), docs/writeup.md, docs/judges.md,
and the site's landing and judges pages (rendered from docs/site/front.py, as build_site.py does). tools/selfcheck.py checks named phrases on the README and write-up; this
check covers what a phrase list misses:

1. Scorecard. The block between <!-- scorecard:start --> and <!-- scorecard:end --> in README.md (compact) and in
   docs/verification.md (with each basis) equals sitenums.scorecard_md() (regenerate with --write), and the landing page carries front.scorecard_html().
2. Sources. Every headline number (the scorecard, the openings, the README phrases selfcheck reads, and every key the
   landing and judges pages show) has a sitenums.SOURCES entry: the files or runs it comes from and its basis. Each
   source path exists, and each run is a value of sitenums.N (one run per claim).
3. Ratios. Every "X of Y", "X of the Y" and "X/Y" a page states (code left out) is a value of sitenums.N. A typed or
   stale count fails here until it is a sitenums value.
4. Basis. A count that only means something with its basis must carry it in the same paragraph, table row or card:
   a board round's counts name their round (Round 6, 7c or 7d); 181 of 181 gate-level passes name both 60 and 66 MHz;
   a count of engines is sitenums N["engines"]; a count on the STATED list (accepted controls, the swap's interval
   bound) equals its sitenums value.
5. Protocol coverage. docs/protocol-coverage.md equals what tools/protocol_count.py derives from the verdict files.
"""
import argparse
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docs" / "site"))
sys.path.insert(0, str(ROOT / "tools"))
import sitenums  # noqa: E402
import protocol_count  # noqa: E402
from sitenums import N, SCORECARD, SOURCES, scorecard_md  # noqa: E402

START, END = "<!-- scorecard:start -->", "<!-- scorecard:end -->"
# page -> (link prefix, compact). The README carries the compact cards; docs/verification.md ("Headline results") carries
# the same rows with each basis (the README's table until 18 Dec). docs/judges.md (the submission summary) carries none.
SCORECARD_PAGES = {"README.md": ("", True), "docs/verification.md": ("../", False)}
MD_PAGES = ["README.md", "docs/writeup.md", "docs/judges.md"]

# Basis rules: (keys, label regex). A block stating one of these keys' values must match the label.
ROUND_LABELS = [(("round6", "round6-new", "round6-shipped"), r"Round 6|^\| 6 \|"),
                (("round7c", "round7c-new", "round7c-shipped"), r"7c|one word at a time"),   # the summary names tests by what they were
                (("round7d", "round7d-new"), r"7d"),
                (("round8",), r"Round 8|on-chip memory")]
# Stated counts that are not ratios: (key, pattern). Every page that states the phrase must state sitenums N[key].
STATED = [("round5-controls-accepted", r"\bthe (\d+) accepted\b"),
          ("swap3-interval", r"within (\d+ ns) of its mean")]
NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def scorecard_block(prefix, compact=False):
    return f"{START}\n{scorecard_md(prefix, compact)}\n{END}"


def write_scorecards():
    for rel, (prefix, compact) in SCORECARD_PAGES.items():
        p = ROOT / rel
        text = p.read_text()
        new = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: scorecard_block(prefix, compact), text, count=1, flags=re.S)
        if new != text:
            p.write_text(new)
            print(f"check_numbers: wrote the scorecard in {rel}")


def md_blocks(md):
    """Paragraphs and table rows as a reader sees them: no comments, code, link targets or emphasis."""
    md = re.sub(r"<!--.*?-->", "", md, flags=re.S)
    md = re.sub(r"^```.*?^```", "", md, flags=re.S | re.M)
    md = re.sub(r"`[^`\n]*`", "", md)
    md = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", md)        # picture alt text is read (screen readers, PDF)
    md = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", md)
    md = re.sub(r"[*_]", "", md)
    blocks = []
    for para in re.split(r"\n\s*\n", md):
        rows = [l for l in para.splitlines() if l.startswith("|")]
        rest = " ".join(l for l in para.splitlines() if not l.startswith("|"))
        blocks += rows + ([rest] if rest.strip() else [])
    return blocks


def html_blocks(markup):
    """Cards, stat blocks, table rows and paragraphs of a rendered page as text. Code is left out, as in md_blocks:
    the judges page is docs/judges.md rendered, and its expected command output is not a headline count."""
    markup = re.sub(r"<(script|style|code|pre)\b.*?</\1>", "", markup, flags=re.S)
    markup = re.sub(r"</(li|div|tr|section|header|figure)>", "\n\n", markup)
    text = html.unescape(re.sub(r"<[^>]+>", " ", markup))
    return [re.sub(r"\s+", " ", b).strip() for b in re.split(r"\n\s*\n", text) if b.strip()]


def site_pages():
    import front
    return {"site landing": front.landing(), "site judges": front.judges_page()}


def ratios(block):
    """Every ratio a block states, normalised to "X of Y"."""
    found = [f"{a} of {b}" for a, b in re.findall(r"\b(\d[\d,]*) of (?:the )?(\d[\d,]*)\b", block)]
    found += [f"{a} of {b}" for a, b in re.findall(r"(?<![\w./:-])(\d[\d,]*)/(\d[\d,]*)(?![\w./%-])", block)]
    return found


def headline_keys():
    import selfcheck
    keys = {e["key"] for e in SCORECARD} | set(sitenums.WRITEUP_LEAD_NUMS) | set(sitenums.README_LEAD_NUMS)
    keys |= {key for _, key, _ in selfcheck.README_NUMS}
    src = (ROOT / "docs" / "site" / "front.py").read_text()
    for fn in ("hero", "stats", "protocol_row", "judges_page"):
        body = src.split(f"def {fn}(", 1)[1].split("\ndef ", 1)[0]
        keys |= set(re.findall(r"""(?:\bt\(|\bN\[|\brun\()['"]([a-z0-9-]+)['"]""", body))
    for group, _ in ROUND_LABELS:
        keys |= set(group)
    keys |= {key for key, _ in STATED}
    return keys | {"gl60-count", "gl-timed-66-count", "receive-pass", "receive-drawn", "engines"}


def check(bad):
    # 0. docs/protocol-coverage.md is generated by tools/protocol_count.py from the verdict files; it must be current.
    problem = protocol_count.stale()
    if problem:
        bad.append(problem)
    # 1. Scorecard.
    for rel, (prefix, compact) in SCORECARD_PAGES.items():
        text = (ROOT / rel).read_text()
        m = re.search(re.escape(START) + r".*?" + re.escape(END), text, flags=re.S)
        if not m:
            bad.append(f"{rel}: no scorecard block ({START} ... {END})")
        elif text.count(START) != 1:
            bad.append(f"{rel}: more than one scorecard block")
        elif m[0] != scorecard_block(prefix, compact):
            bad.append(f"{rel}: the scorecard differs from sitenums.SCORECARD; run tools/check_numbers.py --write")
    import front
    pages = site_pages()
    for name, markup in pages.items():
        if name == "site landing" and front.scorecard_html() not in markup and front.scorecard_html(compact=True) not in markup:
            bad.append(f"{name}: does not carry front.scorecard_html()")

    # 2. Sources.
    values = {str(v) for v in N.values()}
    for key in sorted(headline_keys()):
        if key not in N:
            bad.append(f"sources: {key} is shown on a page but is not a sitenums N key")
        if key not in SOURCES:
            bad.append(f"sources: headline key {key} ({N.get(key)!r}) has no sitenums.SOURCES entry")
    for key, (sources, basis) in SOURCES.items():
        if key not in N:
            bad.append(f"sources: {key} is not a sitenums N key")
        if len(basis.split()) < 3:
            bad.append(f"sources: {key} needs a basis (what is counted, over what)")
        for s in sources:
            run = re.fullmatch(r"run (\d+)", s)
            if run:
                if run[1] not in values:
                    bad.append(f"sources: {key} cites run {run[1]}, which is not a sitenums N value")
            elif not (ROOT / s.split("#")[0]).exists():
                bad.append(f"sources: {key} cites {s}, which is not in the repository")

    # 3 and 4. Ratios and basis, page by page.
    known = set()
    for v in values:
        known |= {re.sub(r"\s+", " ", r) for r in ratios(v)}
    blocks = {rel: md_blocks((ROOT / rel).read_text()) for rel in MD_PAGES}
    # The README's detail sections moved into other pages on 18 Dec (sitenums.README_MOVED); they are checked as before.
    try:
        blocks.update({f"README detail ({where})": md_blocks(text) for where, text in sitenums.readme_moved(ROOT).items()})
    except KeyError as e:
        bad.append(e.args[0])
    blocks.update({name: html_blocks(markup) for name, markup in pages.items()})
    gl = N["gl60-count"]
    assert gl == N["gl-timed-66-count"]
    for page, items in blocks.items():
        for block in items:
            stated = ratios(block)
            for r in stated:
                if r not in known:
                    bad.append(f"{page}: states {r!r}, which is not a sitenums N value: {block[:110]}")
            for keys, label in ROUND_LABELS:
                vals = {N[k] for k in keys}
                if vals & set(stated) and not re.search(label, block):
                    bad.append(f"{page}: a board-round count ({', '.join(sorted(vals & set(stated)))}) without its round ({label}): {block[:110]}")
            if gl in stated and not (re.search(r"\b60\b", block) and "66 MHz" in block):
                bad.append(f"{page}: {gl} gate-level passes without both 60 and 66 MHz: {block[:110]}")
            for key, pat in STATED:
                for v in re.findall(pat, block):
                    if v != str(N[key]):
                        bad.append(f"{page}: states {v!r} where sitenums {key} is {N[key]!r}: {block[:110]}")
            for word in re.findall(r"\b(\w+)\s+(?:small\s+|programmable\s+|identical\s+)?engines\b", block, flags=re.I):
                if word.lower() in NUMBER_WORDS and word.lower() != N["engines"]:
                    bad.append(f"{page}: says {word} engines, sitenums engines is {N['engines']}: {block[:110]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true", help="regenerate the scorecard blocks before checking")
    args = ap.parse_args()
    if args.write:
        write_scorecards()
    bad = []
    check(bad)
    for b in bad:
        print(b)
    print(f"check_numbers: {len(bad)} problem(s); {len(SOURCES)} sourced keys, {len(SCORECARD)} scorecard entries")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
