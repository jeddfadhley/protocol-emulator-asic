"""Random sessions against peer.py, judged by a strict decoder written from TASK.md "Errors".
usage (from the repository root): python3 stranger/duplex-ask/check.py SEED... [--slow N] [--rough] [--corner]
--rough adds replies that break the spec; --corner puts rate, jitter and window at their limits.
--example only checks the decoder on TASK.md's two worked captures."""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path[:0] = [HERE, os.path.join(TOP, "stranger", "kit"), os.path.join(TOP, "sw")]
import dxcommon as DX             # noqa: E402
import handin                     # noqa: E402
import peer as P                  # noqa: E402
from run_duplex import SlowBench  # noqa: E402
from pemu.bench import ModelBench  # noqa: E402


def cls(n):
    for k in range(5):
        if abs(n - 100 - 60 * k) <= 20:
            return k
    return None


def digits(runs):
    out, prev = [], 0
    for n in runs:
        k = cls(n)
        if k is None or k == prev and out or k == 0 and not out:
            return None
        out.append((k - prev - 1) % 5)
        prev = k
    return out


def num(ds):
    v = 0
    for d in ds:
        v = 4 * v + d
    return v


def decode(s, timing=None):
    pr, ex = [], []
    if 0 not in s:
        return [], []
    runs, a = [], 0
    for i in range(1, len(s) + 1):
        if i == len(s) or s[i] != s[a]:
            runs.append((s[a], i - a))
            a = i
    if s[0] == 0:
        pr.append("start-low")
    bursts, cur, high, first = [], None, 0, 0       # (g, runs, cut, first)
    for idx, (lv, n) in enumerate(runs):
        if cur is None:
            if lv == 1:
                high = n
            else:
                cur, first = [n], idx
        elif lv == 1 and n >= 600:
            bursts.append((high, cur, False, first))
            cur, high = None, n
        else:
            cur.append(n)
    if cur is not None:
        bursts.append((high, cur, True, first))
    k, V, won, opened, prevask, anyask = 0, None, False, False, None, False
    C = 0
    for g, r, cut, first in bursts:
        if cut:
            pr.append("cut")
            if len(r) == 1:
                return ex, pr
        if abs(r[0] - 500) <= 35 and first != 0:
            if anyask:
                k = 0 if won or k == 2 else k + 1
            won = False
            if prevask is not None:
                if g < (8000 if prevask else 2000):
                    pr.append("gap-short")
                if k > 0 and g > 16000:
                    pr.append("retry-late")
            anyask = prevask = True
            if timing is not None:
                timing.append(g)
            d = None if cut or len(r) - 1 not in range(12, 37, 4) else digits(r[1:])
            state = "malformed"
            req = tr = None
            if d is not None:
                c, C = 1, num(d[-5:])
                for x in d[:-5]:
                    c = (c * 37 + x + 1) % 1021
                state = "bad-check" if c != C else "malformed" if d[0] == 3 else "good"
            if state == "malformed" and not cut:
                pr.append("malformed")
            if state == "good":
                tr = d[0]
                req = {"tag": num(d[1:3]), "data": [num(d[i:i + 4]) for i in range(3, len(d) - 5, 4)]}
                if tr != k:
                    pr.append("try-order")
                    k = tr
                elif k > 0 and V is not None and V != req:
                    pr.append("repeat-differs")
                V = req
            elif k == 0:
                V = None
            ex.append({"state": state, "request": req, "try": tr, "reply": None})
            opened = True
            continue
        prevask = False
        if not opened:
            pr.append("stray")
            continue
        opened, before = False, len(pr)
        e = ex[-1]
        e["reply"] = {"kind": "bad"}
        if e["state"] == "malformed":
            pr.append("unallowed")
            continue
        if g < 1000:
            pr.append("early")
        if g > 5000:
            pr.append("late")
        if cut:
            continue
        d = digits(r[1:])
        if abs(r[0] - 900) <= 35 and d == [3, 1, 2, 0]:
            e["reply"] = {"kind": "no"}
            if e["state"] == "good":
                pr.append("unallowed")
        elif abs(r[0] - 700) <= 35 and d is not None and len(d) == 10:
            q = C
            for x in d[:6]:
                q = (q * 37 + x + 1) % 251
            if q != num(d[6:]):
                pr.append("reply-check")
            else:
                e["reply"] = {"kind": "yes", "total": num(d[:6])}
                if e["state"] == "bad-check":
                    pr.append("unallowed")
                elif num(d[:6]) != sum(e["request"]["data"]):
                    pr.append("wrong-total")
            won = len(pr) == before
        else:
            pr.append("malformed")
    if bursts and not bursts[-1][2]:
        h = runs[-1][1]
        if prevask and h <= 5000:
            pr.append("cut")
        if ex and not won and k < 2 and h > 16000:
            pr.append("retry-late")
    return ex, pr


def example():
    def wave(edges, end):
        s, lv, a = [], 1, 0
        for e in edges + [end]:
            s += [lv] * (e - a)
            lv, a = 1 - lv, e
        return s
    one = wave([int(x) for x in """3000 3500 3660 4000 4160 4260 4420 4760 4860 5020 5240 5580 5860 6020 6360 6460 6800
        6960 9460 10160 10320 10540 10700 10920 11080 11180 11340 11440 11720 11820""".split()], 20000)
    two = wave([int(x) for x in """3000 3500 3660 4000 4160 4260 4480 4580 4740 4960 5240 5340 5680 5900 6000 6160 6260
        6480 8980 9880 10220 10380 10720 10820 13820 14320 14540 14640 14860 15020 15240 15340 15500 15720 16000 16100
        16440 16660 16940 17160 17320 17600 20100 20800 20960 21180 21340 21560 21720 21820 22160 22440 22780
        23060""".split()], 31000)
    q = {"tag": 9, "data": [200, 7]}
    yes = {"kind": "yes", "total": 207}
    assert decode(one) == ([{"state": "good", "request": q, "try": 0, "reply": yes}], [])
    assert decode(two) == ([{"state": "bad-check", "request": None, "try": None, "reply": {"kind": "no"}},
                            {"state": "good", "request": q, "try": 1, "reply": yes}], [])
    print("decoder: both worked examples OK")


ROUGH = ["badR", "badtotal", "early", "late", "badrun", "repeat", "mark", "extra", "short", "babble"]


def make_test(seed, rough, corner):
    rng = random.Random(seed)
    msgs, plan = [], []
    for _ in range(rng.randint(8, 16)):
        n = rng.choice([1, 2, 3, 4, 5, 6, 7, 7, 1])
        style = rng.random()
        data = [255] * n if style < .08 else [0] * n if style < .16 else [rng.randrange(256) for _ in range(n)]
        m = {"tag": rng.randrange(16), "data": data}
        if msgs and rng.random() < .15:
            m = msgs[-1]["msg"]
        msgs.append({"msg": m, "bits": 4 + 8 * len(m["data"])})
        tries = []
        for _ in range(3):
            x = rng.random()
            mode, noise = "auto", 0
            if x < .25:
                noise = rng.randint(1, 80) if rng.random() < .4 else rng.randint(45, 75)
            elif x < .45:
                mode = "silent"
            elif rough and x < .8:
                mode = rng.choice(ROUGH)
            if corner:
                start, rate, jit = rng.choice([1000, 5000]), rng.choice([-.025, .025]), rng.choice("+-")
            else:
                start = rng.choice([1000, 5000, rng.randint(1000, 5000), rng.randint(1000, 5000)])
                rate, jit = rng.uniform(-.025, .025), rng.randrange(1 << 30)
            tries.append({"noise": noise, "mode": mode, "start": start, "rate": rate, "jit": jit})
        plan.append(tries)
    return {"msgs": msgs, "plan": plan}


def run(seed, slow, rough, corner):
    test = make_test(seed, rough, corner)
    pr = P.make_peer(test)
    b = SlowBench(slow) if slow else ModelBench()
    rec = b.monitor(DX.Recorder())
    msgs = [m["msg"] for m in test["msgs"]]
    out, rep = asyncio.run(DX.run_ask(b, pr, handin, msgs, [m["bits"] for m in test["msgs"]]))
    gaps = []
    ex, probs = decode([v & 1 for v in rec.samples[rep["setup_end"]:]], gaps)
    # what the spec requires, from what the peer really sent
    want_out, want_ex, bad = [], [], list(rep["problems"])
    for e in pr.log:
        if e[0] == "unexpected":
            bad.append("peer heard an unexpected burst")
            continue
        i, t, state, sent, valid = e
        rq = msgs[i]
        want_ex.append((state, rq if state == "good" else None, t if state == "good" else None, valid))
        if valid == "yes":
            want_out.append({"result": "ok", "total": sum(rq["data"]), "tries": t + 1})
        elif t == 2:
            want_out.append({"result": "refused" if valid == "no" else "silent", "tries": 3})
    if out != want_out or len(out) != len(msgs):
        bad.append(f"outcomes {out} want {want_out}")
    noisy = [e for e in ex if e["state"] == "malformed"]
    if len(ex) != len(want_ex):
        bad.append(f"{len(ex)} ASKs, want {len(want_ex)}")
    for e, w in zip(ex, want_ex):
        kind = e["reply"] and e["reply"]["kind"]
        if (e["state"], e["request"], e["try"]) != w[:3] or (w[3] and kind != w[3]):
            bad.append(f"exchange {e} want {w}")
    own = {"gap-short", "retry-late", "try-order", "repeat-differs", "cut", "stray", "start-low"}
    left = [p for p in probs if p in own or not (rough or p == "malformed" and noisy)]
    if left:
        bad.append(f"decoder: {left}")
    reads = max(r / rl for _, _, _, r, rl in rep["host_words"])
    kinds = [w[3] or "-" for w in want_ex]
    print(f"seed {seed} slow {slow}: {'FAIL ' + '; '.join(bad) if bad else 'OK'} | {len(msgs)} msgs, {len(ex)} ASKs, "
          f"yes {kinds.count('yes')} no {kinds.count('no')} none/bad {kinds.count('-')}, malformed {len(noisy)}, "
          f"gaps {sorted(gaps)[0]}..{max(gaps)}, reads {reads:.0%}, {b.cycles} clocks", flush=True)
    return not bad


if __name__ == "__main__":
    a = sys.argv[1:]
    example()
    if "--example" not in a:
        slow = 0
        if "--slow" in a:
            i = a.index("--slow")
            slow = int(a[i + 1])
            del a[i:i + 2]
        rough, corner = "--rough" in a, "--corner" in a
        if "--dump" in a:
            print(json.dumps(make_test(int([x for x in a if x[0] != "-"][0]), rough, corner)),
                  file=open(os.path.join(HERE, "test.json"), "w"))
            sys.exit(0)
        ok = [run(int(x), slow, rough, corner) for x in a if x[0] != "-"]
        sys.exit(0 if all(ok) else 1)
