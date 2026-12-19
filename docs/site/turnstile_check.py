"""Play one-byte TURNSTILE messages through the blind Claude hand-in (stranger/f04b-inv-claude) on the chip model and
compare every edge with the steps the figure draws. Usage: docs/site/turnstile_check.py [FIRST LAST]"""
import asyncio, importlib.util, sys
from pathlib import Path
R = Path(__file__).resolve().parents[2]; sys.path.insert(0, str(R / "sw"))
from pemu.bench import ModelBench
sp = importlib.util.spec_from_file_location("handin", R / "stranger/f04b-inv-claude/handin.py")
H = importlib.util.module_from_spec(sp); sp.loader.exec_module(H)

class Rec:
    def __init__(self): self.n, self.last, self.ch = 0, None, []
    def step(self, w):
        v = w & 3
        if v != self.last: self.ch.append((self.n, v)); self.last = v
        self.n += 1

def want(d):  # TURNSTILE: forward = 1, back = 0, one step every 50 samples
    c = 0
    for x in (1, d): c = ((c << 1 | c >> 7) & 255) + x & 255
    st, z = [1] * 4, 0
    for x in (1, d, c):
        for i in range(8):
            b = x >> i & 1; st.append(b); z = 0 if b else z + 1
            if z == 3: st.append(1); z = 0
    st += [0] * 4; st += [1] * (-(2 * sum(st) - len(st)) % 4)
    pos, out = 0, []
    for i, s in enumerate(st): pos = pos + (1 if s else -1) & 3; out.append((50 * i, (3, 2, 0, 1)[pos]))
    return {"addr": 0, "data": [d]}, out

async def main(a, z):
    b = ModelBench(); r = Rec(); b.monitor(r); await H.setup(b); bad = 0
    for d in range(a, z + 1):
        msg, w = want(d); r.ch.clear(); await H.send(b, msg); await H.finish(b)
        while r.n - (r.ch[-1][0] if r.ch else r.n - 3000) < 3000: await b.run(200)
        t0 = r.ch[0][0] if r.ch else 0; got = [(t - t0, v) for t, v in r.ch]
        if got != w: bad += 1; print("differs", d, got[:6], w[:6])
    print(f"bytes {a}-{z}: {z - a + 1 - bad} match, {bad} differ"); return bad
a, z = map(int, sys.argv[1:3]) if len(sys.argv) > 2 else (0, 255)
sys.exit(1 if asyncio.run(main(a, z)) else 0)
