#!/usr/bin/env python3
"""Find retired chip branding in the worktree. Run with --inventory to include KEEP hits."""
import argparse
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = re.compile("pemu", re.I)
BINARY = {".png", ".jpg", ".webp", ".gif", ".mp3", ".mp4", ".wav"}
# Match the identifier, never a whole line or a whole Markdown code span.
IDENTIFIERS = re.compile(
    r"https?://[^\s<>\"')\]]+|\]\([^()\s]+\)|"
    r"/pemu[\w./{}-]*|"
    r"\bpemu\.[a-z_]\w*|\b(?:Midi2Pemu|midi2pemu|Pemu(?:Viz|Band|Link))\b|"
    r"\bpemu(?:_\w*|-(?:builds|viz|band-css)|2\b)|(?:-D)?PEMU_[A-Z0-9_]+|"
    r"\b(?:root|window)\.PEMU\b|\.Pemu\b|\btest_\w*pemu\w*|"
    r"(?:\bimport |-m |-t |/work )pemu\b|\bpemu(?= import )|"
    r"\bPemu(?=\.[a-z_]| class\b)|\bpackage `?pemu\b|`pemu`|<code>pemu</code>|"
    r"\b(?:href|src)=[\"'][^\"']+[\"']"
)

# Verbatim facts and byte strings. Keep the four bytes of a reply distinct
# from the public name even when both are printed on the same line.
LITERALS = {
    "docs/extras.md": ["the letters PEMU"],
    "docs/site/extras.py": ["the words PEMU and HELLO"],
    "docs/media/README.md": ["back to PEMU / HELLO"],
    "docs/drafts/video-script.md": ['address 0x50 and "PEMU"', '"PEMU", "HELLO"'],
    "docs/fpga.md": ["`I` | nothing | `PEMU`", "`PEMU` + a counter",
                     "PEMU warning:", "0.0 s  PEMU found: chip ID", "0.2 s  PEMU self-test PASSED",
                     "PEMU on the FPGA: the no-wiring checks",
                     "PEMU lockstep PASSED", "PEMU record/replay self-test PASSED",
                     "PEMU uart_rx at CLKDIV", "ALL 7 PASSED: the board and PEMU work.",
                     "TX = RX = PEMU pin 8", "sending 'ABCDEF...' on PEMU pin 9"],
    "docs/lab-wiring.md": ['("PEMU") and a counter byte'],
    "sw/pemu/lab.py": ['writes of "PEMU"', "writes of 'PEMU'", "writes 'PEMU'",
                       "50 45 4D 55 ('PEMU')"],
}
PAYLOAD_FILES = {
    "docs/drafts/video-script.md", "docs/lab-wiring.md", "docs/fpga.md",
    "docs/media/src/lab-checklist.html", "docs/media/print/lab-checklist.pdf",
    "docs/media/src/pipeline.html", "sw/pemu/lab.py",
}
SNAPSHOTS = {"docs/writeup-v4.md", "sealed/kit/tools/pemu_asm.py",
             "sealed/kit1b/tools/pemu_asm.py"}
# These tools also present wiring instructions, signal menus and status
# messages outside argparse. Scan their string literals for those surfaces.
MESSAGES = {"sw/pemu/fpga.py", "sw/pemu/xray_cli.py", "sw/pemu/lab.py",
            "sw/pemu/instruments.py", "sw/board/pemu_board.py", "tools/reproduce.py"}


def help_lines(path, source):
    """Find CLI text without importing a tool, opening a device or running firmware."""
    tree = ast.parse(source)
    lines = set()

    def include(node):
        lines.update(range(node.lineno, node.end_lineno + 1))

    docs = {node.body[0].value for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and ast.get_docstring(node) is not None}
    cli = ("argparse" in source or "sys.exit(__doc__)" in source or path in MESSAGES
           or ("sys.argv" in source and not Path(path).name.startswith("test_")))
    if cli and ast.get_docstring(tree):
        include(tree.body[0])
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            call = getattr(node.func, "attr", "")
            if call in {"add_argument", "add_parser", "ArgumentParser", "add_subparsers"} or (
                    isinstance(node.func, ast.Name) and node.func.id == "ArgumentParser"):
                include(node)
            elif call == "exit" or (isinstance(node.func, ast.Name) and node.func.id == "SystemExit"):
                include(node)
        if path in MESSAGES and isinstance(node, ast.Constant) and node not in docs:
            if isinstance(node.value, (bytes, str)):
                include(node)
    return lines


def classify(path, line, hit):
    if path in SNAPSHOTS:
        return "archived text"
    for match in IDENTIFIERS.finditer(line):
        if match.start() <= hit.start() and hit.end() <= match.end():
            return "identifier / path"
    # Exempt only the token inside the matched literal.
    phrases = LITERALS.get(path, [])
    if path in PAYLOAD_FILES:
        phrases = [*phrases, "PEMU says hello", "PEMU0001", "PEMU0002", "PEMU eye diagram"]
    for phrase in phrases:
        for match in re.finditer(re.escape(phrase), line):
            if match.start() <= hit.start() and hit.end() <= match.end():
                return "quoted literal"
    if path.endswith((".js", ".html")) and line.lstrip().startswith("//"):
        return "source comment"
    if path.startswith("docs/figures/") and path.endswith(".py"):
        if line.lstrip().startswith("#") or line[:hit.start()].rstrip().endswith("#"):
            return "source comment"
    if path.endswith(".py") and re.search(r'''\bb["'][^"']*$''', line[:hit.start()]):
        return "wire bytes"
    return ""


def candidates(path, source):
    if path.startswith("docs/") or path == "README.md":
        return enumerate(source.splitlines(), 1)
    lines = source.splitlines()
    if path == "info.yaml":
        # Include block-scalar continuation lines as well as one-line values.
        fields = []
        project = field = False
        for n, line in enumerate(lines, 1):
            if re.match(r"^\w", line):
                project = line.startswith("project:")
            if re.match(r"^  \S", line):
                field = bool(re.match(r"^  (title|description):", line))
            if project and field:
                fields.append((n, line.split("  #", 1)[0]))
        return fields
    if path.endswith(".py"):
        return [(n, lines[n - 1]) for n in sorted(help_lines(path, source))]
    result = []
    in_header = path.endswith(".sh")
    for n, line in enumerate(lines, 1):
        in_header = in_header and (not line.strip() or line.startswith("#"))
        if in_header or re.search(r"(?i)\b(usage|help)\b|^\s*(?:echo|printf|puts)\s", line):
            result.append((n, line))
    return result


def occurrences():
    files = subprocess.check_output(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=ROOT)
    for path in sorted(set(os.fsdecode(files).split("\0"))):
        file = ROOT / path
        if (path == "tools/rename_check.py" or not file.is_file()
                or file.suffix.lower() in BINARY):
            continue
        if not (path.startswith("docs/") or path in {"README.md", "info.yaml"}
                or file.suffix in {".py", ".sh", ".tcl"} or file.name == "Makefile"):
            continue
        if file.suffix == ".pdf":
            data = subprocess.check_output(["pdftotext", "-layout", str(file), "-"])
        else:
            data = file.read_bytes()
        if b"pemu" not in data.lower() or b"\0" in data:
            continue
        for number, line in candidates(path, data.decode("utf-8")):
            for hit in NAME.finditer(line):
                yield path, number, line, hit, classify(path, line, hit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", action="store_true", help="also show identifiers and quoted material")
    args = parser.parse_args()
    remaining = 0
    for path, number, line, hit, reason in occurrences():
        if not reason:
            remaining += 1
        if not reason or args.inventory:
            excerpt = line[max(0, hit.start() - 30):hit.end() + 36].strip()
            label = "KEEP" if reason else "RENAME"
            print(f"{path}:{number}:{hit.start() + 1}\t{label}\t{excerpt}")
    return int(remaining > 0)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, UnicodeError, SyntaxError, subprocess.CalledProcessError) as error:
        print(f"Rename audit could not finish: {error}", file=sys.stderr)
        sys.exit(2)
