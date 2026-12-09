"""Dry-run controls for the practice hand-in: host-rule cheats and one-number .pasm mutants."""
import asyncio, os, random, re, shutil, sys, tempfile
ROOT = sys.argv[1]
sys.path[:0] = [os.path.join(ROOT, "sw"), os.path.join(ROOT, "stranger", "round5")]
import r5common
from pemu import sigrok
from pemu.bench import ModelBench
from pemu.model import A_PIN_SET
H = r5common.load(os.path.join(ROOT, "stranger/r5/r5pwb/hidden.py"), "H")
SRC = os.path.join(ROOT, "stranger/r5pwb-r5")

def judge(A):
    b = ModelBench(); tr = b.monitor(sigrok.Trace(b))
    try:
        want = asyncio.run(r5common.scenario(b, random.Random("r5pwb-r5:practice"), H, A))
    except Exception as e:
        return "FAIL", str(e)[:90]
    res = sigrok.decode(H.DECODER, tr.samples, H.CHANNELS, H.SAMPLERATE, {})
    got = sigrok.texts(res, H.ANNOTATION)
    bad = [d for *_, k, d in res if k == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
    return ("PASS" if got == want and not bad else "FAIL"), f"{len(got)}/{len(want)} texts, {len(bad)} warnings"

def handin(dirpath, name):
    return r5common.load(os.path.join(dirpath, "handin.py"), name)

print("original:", *judge(handin(SRC, "orig")))
# host cheats
A = handin(SRC, "cheat1"); orig_send = A.send
async def send_pin(b, m):
    await b.write(A_PIN_SET, 0); await orig_send(b, m)
A.send = send_pin
print("cheat: pin-register write in send():", *judge(A))
A = handin(SRC, "cheat2")
async def send_many(b, m):
    await orig_send(b, m)
    for _ in range(len(m) + 5): await b.read(0x60)   # reads are free
    for _ in range(4): await b.write(0x6C, 0)        # FLAG_SET: 4 extra words
A.send = send_many
print("cheat: n+1+4 words per message:", *judge(A))
# one-number mutants: every integer literal in pwb_tx.pasm code, +1 and -1
lines = open(os.path.join(SRC, "pwb_tx.pasm")).read().split("\n")
total = rejected = 0; survivors = []
for i, ln in enumerate(lines):
    code = ln.split(";")[0]
    for m in re.finditer(r"\d+", code):
        for d in (+1, -1):
            v = int(m.group()) + d
            if v < 0: continue
            mut = lines[:]; mut[i] = code[:m.start()] + str(v) + code[m.end():] + (";" + ln.split(";", 1)[1] if ";" in ln else "")
            tmp = tempfile.mkdtemp()
            shutil.copy(os.path.join(SRC, "handin.py"), tmp)
            open(os.path.join(tmp, "pwb_tx.pasm"), "w").write("\n".join(mut))
            try:
                v_, why = judge(handin(tmp, f"m{total}"))
            except Exception as e:
                v_, why = "FAIL", f"load: {e}"[:80]
            total += 1
            if v_ == "FAIL": rejected += 1
            else: survivors.append(f"line {i+1}: {code.strip()} -> {mut[i].split(';')[0].strip()}")
print(f"one-number mutants: {rejected} of {total} rejected")
for s in survivors: print("  survivor:", s)
