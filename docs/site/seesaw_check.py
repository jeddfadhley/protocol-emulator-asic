"""Play one-byte SEESAW messages through the blind Claude hand-in (stranger/f14b-inv-claude) on the chip model and
compare every edge with the arithmetic the figure draws. Usage: docs/site/seesaw_check.py [FIRST LAST]"""
import asyncio, importlib.util, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "sw"))
from pemu.bench import ModelBench
sp = importlib.util.spec_from_file_location("handin", R / "stranger/f14b-inv-claude/handin.py")
H = importlib.util.module_from_spec(sp); sp.loader.exec_module(H)

class Rec:
    def __init__(self): self.n, self.last, self.ch = 0, 0, []
    def step(self, w):
        v = w & 3
        if v != self.last: self.ch.append((self.n, v)); self.last = v
        self.n += 1

def want(b):
    c = ((1 << 1) | 0) ^ b                      # the spec's check for one byte: rotate 1 left once, XOR the byte
    t, out = 0, []
    sy = [x >> s & 3 for x in (b, c) for s in (6, 4, 2, 0)]
    for i in range(9):
        out += [(t, 1 if i % 2 == 0 else 2), (t + 40, 0)]
        if i < 8: t += 40 + 60 + 75 * sy[i]
    return out

async def main(a, z):
    b = ModelBench(); r = Rec(); b.monitor(r); await H.setup(b); bad = 0
    for m in range(a, z + 1):
        r.ch.clear(); await H.send(b, [m]); await H.finish(b)
        t0 = r.ch[0][0]; got = [(t - t0, v) for t, v in r.ch]
        if got != want(m): bad += 1; print("differs", m, got[:6], want(m)[:6])
    print(f"bytes {a}-{z}: {z - a + 1 - bad} match, {bad} differ"); return bad
a, z = map(int, sys.argv[1:3]) if len(sys.argv) > 2 else (0, 255)
sys.exit(1 if asyncio.run(main(a, z)) else 0)
