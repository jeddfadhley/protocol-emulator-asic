"""My own strict TESSERA-1 receiver, written from TASK.md, to check traces.

    python3 stranger/f16a/check.py MSGS.json TRACE.txt SETUP_END TOTAL_CLOCKS
    python3 stranger/f16a/check.py --random N SEED      (runs the hand-in itself)

Also an encoder (frame -> nominal edges) used to compare edge by edge.
"""
import asyncio
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")

CODE = {"00": (1, 1), "01": (1, 2), "10": (2, 1), "110": (2, 2), "1110": (3, 1), "1111": (3, 2)}
INV = {v: k for k, v in CODE.items()}


def crc12(bits):
    reg = 0x5A5
    for b in bits:
        f = b ^ (reg >> 11 & 1)
        reg = (reg << 1) & 0xFFF
        if f:
            reg ^= 0x9A7
    return reg


def bits_of(v, n):
    return [(v >> (n - 1 - i)) & 1 for i in range(n)]


def frame_bits(msg):
    b = bits_of(msg["chan"], 4) + bits_of(len(msg["data"]), 4)
    for d in msg["data"]:
        b += bits_of(d, 8)
    return b + bits_of(crc12(b), 12)


def symbols(msg):
    bits = frame_bits(msg)
    out, cur, i = [], "", 0
    while i < len(bits) or cur:
        cur += str(bits[i]) if i < len(bits) else "0"
        i += 1
        if cur in CODE:
            out.append(CODE[cur])
            cur = ""
    return out


def klass(n):
    for k in range(1, 6):
        if 50 * k - (8 + 2 * k) <= n <= 50 * k + (8 + 2 * k):
            return k
    return None


def runs_of(samples):
    runs = []
    for s in samples:
        s &= 1
        if runs and runs[-1][0] == s:
            runs[-1][1] += 1
        else:
            runs.append([s, 1])
    return runs


def decode(samples):
    """Strict receiver. Returns (messages, error or None, frame stats)."""
    runs = runs_of(samples)
    msgs, stats = [], []
    if not runs or runs[0][0] != 0:
        return msgs, "first sample not low", stats
    if runs[-1][0] != 0 or runs[-1][1] < 1000:
        return msgs, "capture cut off (last run)", stats
    i = 0
    first = True
    while True:
        # waiting on a low run
        lv, ln = runs[i]
        assert lv == 0
        if i == len(runs) - 1:
            return msgs, None, stats
        if not first and ln < 1000:
            return msgs, f"gap {ln} < 1000 before frame {len(msgs)}", stats
        first = False
        i += 1
        if klass(runs[i][1]) != 5:
            return msgs, f"high run {runs[i][1]} between frames not SYNC", stats
        D = runs[i][1]
        units = 5
        i += 1
        if i >= len(runs) - 1 and False:
            pass
        if klass(runs[i][1]) != 1:
            return msgs, f"low after SYNC {runs[i][1]} not class 1", stats
        D += runs[i][1]
        units += 1
        syms = []
        while True:
            i += 1
            if i >= len(runs):
                return msgs, "cut off in frame", stats
            hk = klass(runs[i][1])
            D += runs[i][1]
            if hk in (1, 2, 3):
                i += 1
                if i >= len(runs) - 1:
                    return msgs, "cut off in frame", stats
                gk = klass(runs[i][1])
                if gk not in (1, 2):
                    return msgs, f"low run {runs[i][1]} in frame not G", stats
                D += runs[i][1]
                syms.append((hk, gk))
                units += hk + gk
            elif hk == 4:
                units += 4
                i += 1
                if i >= len(runs):
                    return msgs, "cut off after END", stats
                break
            else:
                return msgs, f"high run {runs[i][1]} in frame not class 1..4", stats
        N = 50 * units
        stats.append((D, N, D - N))
        if 25 * abs(D - N) > N + 200:
            return msgs, f"frame duration D={D} N={N}", stats
        bits = "".join(INV[s] for s in syms)
        if len(bits) < 8:
            return msgs, "fewer than 8 bits", stats
        C = int(bits[0:4], 2)
        L = int(bits[4:8], 2)
        if L > 14:
            return msgs, "L > 14", stats
        R = 20 + 8 * L
        if len(bits) < R:
            return msgs, "fewer than R bits", stats
        # exactly what a sender produces from the first R bits
        want = []
        cur, k = "", 0
        rb = bits[:R]
        while k < R or cur:
            cur += rb[k] if k < R else "0"
            k += 1
            if cur in CODE:
                want.append(CODE[cur])
                cur = ""
        if want != syms:
            return msgs, "padding / extra symbols", stats
        pb = [int(c) for c in bits[:R - 12]]
        if crc12(pb) != int(bits[R - 12:R], 2):
            return msgs, "CRC mismatch", stats
        data = [int(bits[8 + 8 * j: 16 + 8 * j], 2) for j in range(L)]
        msgs.append({"chan": C, "data": data})


def samples_from_trace(changes, start, total):
    out = []
    cur = None
    j = 0
    for n in range(total):
        while j < len(changes) and changes[j][0] <= n:
            cur = changes[j][1]
            j += 1
        if n >= start:
            out.append(cur)
    return out


def edges_exact(samples, msgs):
    """Every run at its nominal length? Returns list of mismatches."""
    runs = runs_of(samples)
    exp = [0]  # leading low, any length
    for m in msgs:
        r = [250, 50]
        for h, g in symbols(m):
            r += [50 * h, 50 * g]
        r += [200]
        exp.append(r)
    bad = []
    i = 1
    for fi, r in enumerate(exp[1:]):
        got = [ln for _, ln in runs[i:i + len(r)]]
        if got != r:
            bad.append((fi, [(a, b) for a, b in zip(got, r) if a != b][:5]))
        gap = runs[i + len(r)][1] if i + len(r) < len(runs) else None
        bad_gap = gap is None or gap < 1000
        if bad_gap:
            bad.append((fi, f"gap {gap}"))
        i += len(r) + 1
    return bad


def gaps(samples):
    runs = runs_of(samples)
    return [ln for v, ln in runs[1:-1] if v == 0 and ln >= 1000]


def random_msgs(rng, n):
    out = []
    for k in range(n):
        L = rng.choice([0, 14, rng.randint(0, 14)]) if k % 3 else rng.randint(0, 14)
        out.append({"chan": rng.randint(0, 15), "data": [rng.choice([0, 255, rng.randint(0, 255)]) for _ in range(L)]})
    return out


def run_handin(msgs):
    sys.path.insert(0, os.path.join(TOP, "sw"))
    sys.path.insert(0, os.path.join(TOP, "stranger", "kit"))
    import run_tx
    import txcommon
    from pemu.bench import ModelBench
    H = run_tx._Msgs([4 + 8 * len(m["data"]) for m in msgs], 16_000_000, 100_000)
    A = txcommon.load(os.path.join(HERE, "handin.py"), "handin")
    b = ModelBench()
    rec = b.monitor(run_tx.Recorder(b))
    problems, log = asyncio.run(txcommon.run(b, H, A, msgs))
    return problems, log, rec.changes, txcommon.run.setup_end, b.cycles


def check(msgs, verbose=True):
    problems, log, changes, start, total = run_handin(msgs)
    s = samples_from_trace(changes, start, total)
    got, err, stats = decode(s)
    exact = edges_exact(s, msgs)
    ok = not problems and err is None and got == msgs and not exact
    if verbose or not ok:
        print("host problems:", problems)
        print("writes:", [(u, l) for _, u, l in log])
        print("decode error:", err, "| messages equal:", got == msgs, f"({len(got)}/{len(msgs)})")
        print("D-N per frame:", sorted({x[2] for x in stats}), "| gaps:", min(gaps(s) or [0]), max(gaps(s) or [0]))
        print("non-nominal runs:", exact[:5])
        print("clocks:", total, "capture from", start)
    return ok


if __name__ == "__main__":
    if sys.argv[1] == "--random":
        n, seed = int(sys.argv[2]), int(sys.argv[3])
        rng = random.Random(seed)
        allok = True
        for t in range(n):
            msgs = random_msgs(rng, rng.randint(8, 16))
            ok = check(msgs, verbose=False)
            allok &= ok
            print("test", t, "OK" if ok else "FAIL")
        print("ALL OK" if allok else "SOME FAILED")
    else:
        msgs = [it["msg"] if "msg" in it else it for it in json.load(open(sys.argv[1]))]
        check(msgs)
