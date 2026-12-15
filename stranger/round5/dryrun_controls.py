"""Round 5 dry run: controls on the practice hand-in (stranger/r5pwb-r5/).

    PEMU_SIGROK_DIR=build/r5practice-srd python3 stranger/round5/dryrun_controls.py .

Two host-rule cheats must FAIL; every one-number change (+1, -1 of each
integer in the firmware's code) is judged by the same hidden test, 4 at a
time. Not the round's controls (those are blind-controls' controls.py)."""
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

# one-number mutants: every integer literal in pwb_tx.pasm code, +1 and -1
lines = open(os.path.join(SRC, "pwb_tx.pasm")).read().split("\n")
jobs = []
for i, ln in enumerate(lines):
    code = ln.split(";")[0]
    for m in re.finditer(r"\d+", code):
        for d in (+1, -1):
            v = int(m.group()) + d
            if v >= 0:
                jobs.append((i, code[:m.start()] + str(v) + code[m.end():]))


def one(job):
    i, newcode = job
    mut = lines[:]; mut[i] = newcode
    tmp = tempfile.mkdtemp()
    shutil.copy(os.path.join(SRC, "handin.py"), tmp)
    open(os.path.join(tmp, "pwb_tx.pasm"), "w").write("\n".join(mut))
    try:
        v_, why = judge(handin(tmp, f"m{i}"))
    except Exception as e:
        v_, why = "FAIL", f"load: {e}"[:80]
    return f"line {i + 1}: {lines[i].split(';')[0].strip()} -> {newcode.strip()}: {v_} ({why})", v_


if __name__ == "__main__":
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
    import multiprocessing as mp
    with mp.Pool(4) as pool:
        out = pool.map(one, jobs)
    for text, _ in out:
        print("  " + text)
    rej = sum(v == "FAIL" for _, v in out)
    print(f"one-number mutants: {rej} of {len(out)} rejected")
