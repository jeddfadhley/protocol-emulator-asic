"""Edge cases: uo pins strapped high at reset, and messages with gaps.
Run from the repository root: python3 stranger/xy2-100/edge_test.py
Writes .tmp/te.txt and .tmp/me.json for check.py."""
import asyncio
import importlib.util
import json
import os
import sys

sys.path.insert(0, "sw")
from pemu.bench import ModelBench  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("h", os.path.join(HERE, "handin.py"))
A = importlib.util.module_from_spec(spec)
spec.loader.exec_module(A)


class Rec:
    def __init__(s, b):
        s.b, s.ch, s.last, s.n = b, [], None, 0

    def step(s, w):
        if w != s.last:
            s.ch.append((s.n, w))
            s.last = w
        s.n += 1


async def main():
    b = ModelBench()
    b.core.pin_out |= 0x7F00   # as if ui_in[7] strapped high through reset
    r = b.monitor(Rec(b))
    await A.setup(b)
    msgs = [0xA001, 0, 0xFFFF, 0x8000, 0x7FFF, 0x1234, 0x5555]
    gaps = [0, 3, 300, 497, 12, 1000, 0]
    for m, g in zip(msgs, gaps):
        await A.send(b, m)
        await b.run(g)
    await A.finish(b)
    await b.run(100)
    with open(".tmp/te.txt", "w") as f:
        f.write("".join(f"{n} {v:06x}\n" for n, v in r.ch))
    json.dump([{"msg": m, "bits": 16} for m in msgs], open(".tmp/me.json", "w"))
    print("first changes:", [(n, hex(v)) for n, v in r.ch[:4]])

asyncio.run(main())
