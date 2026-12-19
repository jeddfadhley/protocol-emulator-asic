#!/usr/bin/env python3
"""The dial figure of the write-up (how/dial.js): what the blind Claude TURNSTILE program holds while it sends one byte.
Recorded from stranger/f04b-inv-claude/turnstile_tx.pasm on the chip's Python model: for each data bit, the shift register
before the five lines and after each rotation, the wires after the write, and the clock of the write.
    python3 make_dial.py [--check]     # writes or checks the DATA line of dial.js"""
import asyncio
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "sw"))
from pemu.bench import ModelBench  # noqa: E402

spec = importlib.util.spec_from_file_location("handin", REPO / "stranger/f04b-inv-claude/handin.py")
H = importlib.util.module_from_spec(spec)
spec.loader.exec_module(H)
BYTE = ord("7")
LINES = ["out x, 1", "in isr, 1", "skip !xodd", "in isr, 2", "mov pins, isr"]
src = (REPO / "stranger/f04b-inv-claude/turnstile_tx.pasm").read_text()
body = [re.sub(r"\s+", " ", ln.split(";")[0]).strip() for ln in src.split("\nbit:", 1)[1].split("\n")[1:6]]
assert body == LINES, body


async def record():
    b = ModelBench()
    log = []

    class Rec:
        def step(self, wires):
            e = b.core.engines[0]
            log.append((e.pc, e.isr, e.x, wires & 3))
    b.monitor(Rec())
    await H.setup(b)
    log.clear()
    await H.send(b, {"addr": 0, "data": [BYTE]})
    await H.finish(b)
    return log


log = asyncio.run(record())
# `bit:` is word 2. The record is taken after each clock, so the sample where pc first shows 3 is the state after line 1,
# and the next four samples are the states after lines 2 to 5. A skipped line still takes its clock.
after = [i for i in range(1, len(log)) if log[i][0] == 3 and log[i - 1][0] == 2]
bits = []
for i in after:
    assert [log[i + k][0] for k in range(5)] == [3, 4, 5, 6, 7], "five lines, one clock each"
    reg = [log[i - 1][1] & 0xF] + [log[i + k][1] & 0xF for k in range(5)]
    bits.append({"bit": log[i][2] & 1, "reg": reg, "before": log[i][3], "wires": log[i + 5][3]})
assert len(bits) == 24, len(bits)                  # the header, the byte and the check byte
data = bits[8:16]
assert sum(d["bit"] << k for k, d in enumerate(data)) == BYTE
for d in data:
    r = lambda v, n: (v >> n | v << 4 - n) & 15    # the pattern repeats every four bits
    assert d["reg"] == [d["reg"][0]] * 2 + [r(d["reg"][0], 1)] * 2 + [r(d["reg"][0], 3 if d["bit"] else 1)] * 2, d
    assert d["before"] == d["reg"][0] & 3 and d["wires"] == d["reg"][5] & 3, d
line = "const DATA = " + json.dumps({"byte": chr(BYTE), "lines": LINES, "bits": [[d["bit"], *d["reg"]] for d in data]}, separators=(",", ":")) + ";"
js = HERE / "dial.js"
text = js.read_text()
new = re.sub(r"^const DATA = .*;$", lambda m: line, text, count=1, flags=re.M)
if "--check" in sys.argv:
    sys.exit(0 if new == text and print("dial.js matches a fresh recording") is None else "dial.js is stale: run make_dial.py")
js.write_text(new)
print(line)
