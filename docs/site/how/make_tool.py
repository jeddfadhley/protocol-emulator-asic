#!/usr/bin/env python3
"""The tool figure of the write-up (how/tool.js): four senders and what `python3 -m pemu.asm --timing` really says about each.
    python3 make_tool.py [--check]     # writes or checks the DATA line of tool.js"""
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
src = (REPO / "docs/site/scrolly_branchy.pasm").read_text()
one = "set pins, 1      [4]"
assert src.count(one) == 1
fixed = src.replace(one, "set pins, 1      [3]")
longer = fixed.replace("    set pins, 1      [3]", "    mov x, x\n    set pins, 1      [3]")
SENDERS = [("The faulty transmitter", src), ("Your fix: 5 to 4", fixed), ("Add one more line", longer),
           ("Chronium’s transmitter", (REPO / "sw/programs/uart_tx.pasm").read_text())]


def listing(text):
    body = text.split(".wrap_target", 1)[1].split(".wrap\n", 1)[0]
    at = text[: text.index(body)].count("\n") + 1
    out = []
    for k, ln in enumerate(body.split("\n")):
        code = ln.split(";")[0].strip()
        if code:
            out.append([at + k, re.sub(r"\s+", " ", code)])
    return out


def verdict(text):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "p.pasm"
        f.write_text(text)
        out = subprocess.run([sys.executable, "-m", "pemu.asm", "--timing", str(f)], cwd=REPO / "sw", capture_output=True, text=True, check=True).stdout
    flagged, clear = "; DATA CAN MOVE A PIN WRITE" in out, "; not flagged" in out
    assert flagged != clear, out
    return int(re.findall(r";   line\s+(\d+) `", out.split("DATA CAN MOVE")[1])[0]) if flagged else 0


data = [{"name": n, "lines": listing(t), "blame": verdict(t)} for n, t in SENDERS]
assert [bool(d["blame"]) for d in data] == [True, False, True, False]
line = "const DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";"
js = HERE / "tool.js"
text = js.read_text()
new = re.sub(r"^const DATA = .*;$", lambda m: line, text, count=1, flags=re.M)
if "--check" in sys.argv:
    sys.exit(0 if new == text and print("tool.js matches the timing tool") is None else "tool.js is stale: run make_tool.py")
js.write_text(new)
print([(d["name"], d["blame"]) for d in data])
