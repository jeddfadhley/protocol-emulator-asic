"""One more recording for the toy's last step: the hand-balanced sender with one line added to its 1 path.

    python3 make_extra.py [--check]     # writes or checks uart-extra.json next to this file

Same model, configuration and reader as the toy's uart-all-bytes.json (make_data.py there): the reader looks in the
middle of each bit and expects the balanced sender's 9 ticks per bit. Deterministic. Also re-records the balanced
sender and compares it with uart-all-bytes.json, so the two files are known to agree.
"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_data as M                     # the HOW figures' recorder: uart_run on the reference model
from pemu.asm import assemble_file

src = M.BRANCHY.read_text()
bal = src.replace("zero:\n    set pins, 0      [4]", "zero:\n    set pins, 0      [5]"); assert bal != src
ADDED = "    mov x, x                ; one new line on the 1 path"
plus = bal.replace("    set pins, 1      [4]\n", "    set pins, 1      [4]\n" + ADDED + "\n"); assert plus != bal


def record(text, name, bt=9):
    path = HERE / f"_{name}.pasm"; path.write_text(text)
    prog = assemble_file(str(path)); path.unlink()
    rows, bad = [], 0
    for b in range(256):
        e = M.uart_run(b, prog)["edges"]
        lv = lambda t: 1 ^ (sum(1 for x in e if x <= t) & 1)
        g = lambda k: lv(min(95, int(1 + bt * k + bt / 2)))
        got = sum(g(k + 1) << k for k in range(8))
        bad += not (got == b and g(9) == 1)
        rows.append({"edges": [x for x in e if x <= 1 + bt * 9 + bt], "read": got, "stop": g(9)})
    return {"ticks_per_bit": bt, "misread": bad, "bytes": rows}


M.TICKS = 110
b0, extra = record(bal, "bal"), record(plus, "plus")
toy = json.loads((HERE.parent / "uart-all-bytes.json").read_text())["programs"]["balanced"]
assert b0 == toy, "the balanced sender recorded here differs from uart-all-bytes.json"
extra["added_line"] = ADDED.strip()
text = json.dumps({"note": "balanced sender plus one line on its 1 path; reader expects 9 ticks per bit", "padded_plus_line": extra}, separators=(",", ":")) + "\n"
path = HERE / "uart-extra.json"
if "--check" in sys.argv:
    ok = path.exists() and path.read_text() == text
    print("uart-extra.json", "matches a fresh recording" if ok else "DIFFERS"); sys.exit(0 if ok else 1)
path.write_text(text)
print("balanced re-recorded: same as the toy's file; with the added line:", extra["misread"], "of 256 misread;", "7 ->", hex(extra["bytes"][0x37]["read"]), extra["bytes"][0x37]["edges"])
