"""Extra recordings for the Why page: the hand-balanced sender with one line added to its 1 path, the same faulty sender
with more room (14 ticks per bit, for a reader whose clock is off), and a 128-pixel picture line sent the faulty way.

    python3 make_extra.py [--check]     # writes or checks uart-extra.json next to this file

Same model, configuration and reader as the toy's uart-all-bytes.json (make_data.py there): the reader looks in the
middle of each bit and expects the balanced sender's 8 ticks per bit. Deterministic. Also re-records the balanced
sender and compares it with uart-all-bytes.json, so the two files are known to agree.
"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_data as M                     # the HOW figures' recorder: uart_run on the reference model
from pemu.asm import assemble_file

src = M.BRANCHY.read_text()
bal = src.replace("set pins, 1      [4]", "set pins, 1      [3]"); assert bal != src
ADDED = "    mov x, x                ; one new line on the 1 path"
plus = bal.replace("    set pins, 1      [3]\n", "    set pins, 1      [3]\n" + ADDED + "\n"); assert plus != bal


def record(text, name, bt=8):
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
# ---- the faulty sender with room to spare: 14 ticks for a 0, 15 for a 1. Every byte arrives right when both clocks agree.
ROOM = 14
def slower(text, pairs):
    for a, b in pairs:
        assert a in text, a
        text = text.replace(a, b)
    return text
room_src = slower(src, [("set pins, 0      [5]    ; start", "set pins, 0      [11]   ; start"), ("set pins, 1      [4]", "set pins, 1      [10]"),
                        ("set pins, 0      [4]", "set pins, 0      [10]"), ("set pins, 1      [5]    ; stop", "set pins, 1      [11]   ; stop")])
one_src = slower((M.REPO / "sw/programs/uart_tx.pasm").read_text(), [("set pins, 0      [7]", "set pins, 0      [13]"), ("bitloop [6]", "bitloop [12]"), ("set pins, 1      [5]", "set pins, 1      [11]")])
M.TICKS = 180


def edges14(text, name):
    path = HERE / f"_{name}.pasm"; path.write_text(text)
    prog = assemble_file(str(path)); path.unlink()
    return [[x for x in M.uart_run(b, prog)["edges"] if x <= 1 + ROOM * 10] for b in range(256)]


def misread(edges, off):
    """Bytes misread by a reader whose clock runs `off` percent fast (minus: slow). It looks in the middle of each bit by its own clock."""
    bad = []
    for b, e in enumerate(edges):
        lv = lambda k: 1 ^ (sum(1 for x in e if x <= 1 + ROOM * (k + .5) / (1 + off / 100)) & 1)
        if sum(lv(k + 1) << k for k in range(8)) != b or lv(9) != 1:
            bad.append(b)
    return len(bad)


OFFS = [x / 2 for x in range(-6, 7)]
roomy, onepath = edges14(room_src, "room"), edges14(one_src, "one")
room = {"ticks_per_bit": ROOM, "offs": OFFS, "edges": roomy, "misread": [misread(roomy, o) for o in OFFS], "one_path": [misread(onepath, o) for o in OFFS]}

# ---- a picture line of 128 pixels with one sync at its start, 10 ticks a pixel, 11 for a bright one
import random
from pemu.model import Core, A_CTRL, R_FIFO, engine_base
from pemu.host import ModelHost, EngineConfig, setup_writes, ctrl
line_prog = assemble_file(str(HERE.parent / "play_line.pasm"))


def line_run(bits, pin=9):
    core = Core(); host = ModelHost(core)
    host.apply(setup_writes(0, line_prog, 0, EngineConfig(clkdiv=1, out_base=pin, set_base=pin, set_count=1, autopull=True, pull_thresh=16, x=127)))
    words = [int("".join(map(str, bits[k:k + 16])), 2) for k in range(0, 128, 16)]
    for w in words[:4]:
        host.write(engine_base(0) + R_FIFO, w)
    host.write(A_CTRL, ctrl(enable=1, restart=1))
    lv = []
    for c in range(2 * 1440):
        if len(words) > 4 and c and c % 340 == 0:      # refill: 16 pixels last at least 320 clocks, and the first four words are in
            host.write(engine_base(0) + R_FIFO, words.pop(4))      # the write is this clock
        else:
            core.clock()
        lv.append(core.outputs()[2] >> (pin - 8) & 1)
    return lv[::2]


def line_rule(bits):
    out = []
    for b in bits:
        out += [b] * (11 if b else 10)
    return out


rng, rows = random.Random(1219), []
for n in range(40):
    bits = [1] + [int(rng.random() < (n % 9 + 1) / 10) for _ in range(127)]
    got = line_run(bits); s = got.index(1)
    want = line_rule(bits)
    want = want[:-2]        # the line ends with `set pins, 0`, two ticks before a further pixel would start
    assert got[s:s + len(want)] == want, f"line {n}: the recording differs from 10 ticks dark, 11 bright"
    rows.append({"bits": "".join(map(str, bits)), "ticks": len(want) + 2})
line = {"dark": 10, "bright": 11, "checked": len(rows), "rows": rows[:6]}

extra["added_line"] = ADDED.strip()
text = json.dumps({"note": "balanced sender plus one line on its 1 path; reader expects 8 ticks per bit", "fixed_plus_line": extra, "room": room, "line": line}, separators=(",", ":")) + "\n"
path = HERE / "uart-extra.json"
if "--check" in sys.argv:
    ok = path.exists() and path.read_text() == text
    print("uart-extra.json", "matches a fresh recording" if ok else "DIFFERS"); sys.exit(0 if ok else 1)
path.write_text(text)
print("balanced re-recorded: same as the toy's file; with the added line:", extra["misread"], "of 256 misread;", "7 ->", hex(extra["bytes"][0x37]["read"]), extra["bytes"][0x37]["edges"])
print("14 ticks a bit, misread by reader clock offset:", dict(zip(OFFS, room["misread"])), "one path:", sorted(set(room["one_path"])))
