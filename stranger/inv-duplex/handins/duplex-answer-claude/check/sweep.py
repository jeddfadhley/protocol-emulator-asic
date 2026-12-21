"""Many tests through the runner's own glue (dxcommon.run_answer), judged by decode.py.
    python3 sweep.py FIRST LAST [mode] [slow] [kind,kind,...]"""
import asyncio
import collections
import json
import multiprocessing as mp
import os
import sys

H = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(H, "..", "..", "..")
sys.path[:0] = [os.path.join(TOP, "stranger", "kit"), os.path.join(TOP, "sw"), H]
import decode as D       # noqa: E402
import dxcommon as DX    # noqa: E402
import peer as P         # noqa: E402
import run_duplex as RD  # noqa: E402


def one(a):
    seed, mode, slow, kinds = a
    t = P.make_test(seed, mode, kinds=kinds)
    pe = P.make_peer(t)
    A = RD.load(os.path.join(H, "..", "handin.py"), "handin")
    b = RD.SlowBench(slow) if slow else RD.ModelBench()
    rec = b.monitor(DX.Recorder())
    info = {"clocks": t["clocks"], "requests": len(t["bits"])}
    got, rep = asyncio.run(DX.run_answer(b, pe, A, info, t["bits"]))
    ex, prob, gaps = D.decode([s & 1 for s in rec.samples[rep["setup_end"]:]])
    err = list(rep["problems"])
    if not pe.done:
        err.append("peer not done")
    want, kinds_ = [], []
    for (_, kind, tag, data, tr) in pe.sent:
        if kind is None:
            want.append({"state": "good", "request": {"tag": tag, "data": data}, "try": tr,
                         "reply": {"kind": "yes", "total": sum(data)}})
        elif kind in P.KINDS_BAD:
            want.append({"state": "bad-check", "request": None, "try": None, "reply": {"kind": "no"}})
        else:
            want.append({"state": "malformed", "request": None, "try": None, "reply": None})
        kinds_.append(kind)
    if ex != want:
        for i, (x, y) in enumerate(zip(ex, want)):
            if x != y:
                err.append(f"exchange {i} ({kinds_[i]}): {x} want {y}")
        if len(ex) != len(want):
            err.append(f"{len(ex)} exchanges, want {len(want)}")
    # allowed: the asker's own malformed requests; the give-up at the end is no problem
    if [p for p in prob if p != "malformed"] or prob.count("malformed") != sum(w["state"] == "malformed" for w in want):
        err.append(f"problems {prob}")
    glist = [{"tag": w["request"]["tag"], "data": w["request"]["data"], "try": w["try"]} for w in want if w["request"]]
    if got != glist:
        err.append(f"receive() {got} want {glist}")
    return seed, err, collections.Counter(str(k) for k in kinds_), gaps, (rep["reads"], rep["read_limit"])


if __name__ == "__main__":
    lo, hi = int(sys.argv[1]), int(sys.argv[2])
    mode = sys.argv[3] if len(sys.argv) > 3 else "random"
    slow = int(sys.argv[4]) if len(sys.argv) > 4 else 0
    kinds = sys.argv[5].split(",") if len(sys.argv) > 5 else None
    tot, gaps, bad = collections.Counter(), [], 0
    with mp.Pool(int(os.environ.get("WORKERS", "2"))) as pool:
        for seed, err, c, g, rd in pool.imap(one, [(s, mode, slow, kinds) for s in range(lo, hi)]):
            tot += c
            gaps += g
            if err:
                bad += 1
                if bad < 6:
                    print("FAIL seed", seed, json.dumps(err)[:1500])
    print(f"{mode} slow={slow}: {hi - lo} tests, {bad} failed; replies {len(gaps)}, "
          f"window {min(gaps, default=0)}..{max(gaps, default=0)}; requests {dict(tot)}")
