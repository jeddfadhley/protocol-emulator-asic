"""Own sender + tests for f04b dec2 (written from SPEC.md)."""
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dec2 import decode, check  # noqa: E402

U = 50
FWD = [3, 2, 0, 1]   # (1,1)->(0,1)->(0,0)->(1,0); A = bit0, B = bit1


def frame_steps(addr, data):
    by = [addr * 16 + len(data)] + list(data)
    by.append(check(by))
    bits = []
    for b in by:
        for j in range(8):
            bits.append((b >> j) & 1)
    out = []
    z = 0
    for x in bits:
        out.append(x)
        if x == 0:
            z += 1
            if z == 3:
                out.append(1)
                z = 0
        else:
            z = 0
    steps = [1] * 4 + out + [0] * 4
    net = sum(1 if s else -1 for s in steps) % 4
    steps += [1] * ((4 - net) % 4)
    return steps


def send(msgs, rng, rate=1.0, jitter=0, idle_us=(30, 50)):
    """Samples of (A,B)."""
    pos_state = 0      # index into FWD
    events = []        # (time, state)
    t = rng.uniform(*idle_us) * U
    for m in msgs:
        for s in frame_steps(m["addr"], m["data"]):
            pos_state = (pos_state + (1 if s else -1)) % 4
            events.append((t, FWD[pos_state]))
            t += U
        t += rng.uniform(*idle_us) * U - U
    end = t + U
    out = []
    pos = 0
    st = 3
    for et, ns in events:
        e = int(round(et * rate)) + (rng.randint(-jitter, jitter) if jitter else 0)
        e = max(e, pos + 1)
        out += [st] * (e - pos)
        pos = e
        st = ns
    out += [st] * max(1, int(round(end * rate)) - pos)
    return out


def main():
    fails = 0

    def chk(name, cond):
        nonlocal fails
        if not cond:
            fails += 1
            print("FAIL", name)

    chk("check1", check([0x51, 0x80]) == 0x22)
    chk("check2", check([1, 2, 3]) == 0x0B)
    st = frame_steps(5, [128])
    # Derived from the example's wire/state lists (the example's bracketed
    # step string disagrees with them; see NOTES.md).
    exp = "FFFF FRRRFFRFR RRFRRRFRRF RFRRRFFRR RRRR".replace(" ", "")
    chk("example steps", "".join("F" if s else "R" for s in st) == exp)
    # example from wire-change list
    wires = "ABAB AABAABBBB ABBBABBBAA AAABAABBA BABA".replace(" ", "")
    s = [3] * (30 * U)
    cur = 3
    for w in wires:
        cur ^= 1 if w == "A" else 2
        s += [cur] * U
    s += [3] * 1000
    m, p = decode(s)
    chk(f"example {m} {p}", m == [{"addr": 5, "data": [128]}] and not p)

    rng = random.Random(2)
    for it in range(3000):
        msgs = [{"addr": rng.randrange(16),
                 "data": [rng.choice([0, 0, 255, rng.randrange(256)]) for _ in range(rng.randint(0, 15))]}
                for _ in range(rng.randint(1, 4))]
        rate = rng.choice([0.97, 1.03, rng.uniform(0.97, 1.03)])
        s = send(msgs, rng, rate=rate, jitter=2)
        m, p = decode(s)
        if m != msgs or p:
            chk(f"valid rt {it} rate {rate} {msgs} {m} {p}", False)
            break
    # spacing boundaries
    base = send([{"addr": 3, "data": [0, 7]}], random.Random(0))
    edges = [i for i in range(1, len(base)) if base[i] != base[i - 1]]

    def with_spacing(k, d):
        # shift edges k.. so that spacing before edge k is d
        sh = d - (edges[k] - edges[k - 1])
        out = base[:edges[k]] + [base[edges[k] - 1]] * sh + base[edges[k]:] if sh >= 0 \
            else base[:edges[k] + sh] + base[edges[k]:]
        return out
    for d, ok in ((43, True), (57, True), (42, False), (58, False), (499, False)):
        m, p = decode(with_spacing(5, d))
        chk(f"spacing {d} {p}", (not p) == ok)
    # both wires change
    s = list(base)
    s[edges[6]:edges[7]] = [x ^ 3 ^ (s[edges[6] - 1] ^ x) for x in s[edges[6]:edges[7]]]
    chk("both", decode(s)[1])
    chk("start not 11", decode([1] * 10 + base)[1])
    chk("end not 11", decode(base + [0] * 10)[1])
    # damage
    nvalid = 0
    for it in range(3000):
        msgs = [{"addr": rng.randrange(16),
                 "data": [rng.randrange(256) for _ in range(rng.randint(0, 15))]}
                for _ in range(rng.randint(1, 3))]
        s = send(msgs, rng, rate=rng.uniform(0.97, 1.03), jitter=2)
        kind = it % 6
        if kind == 0:
            s = s[:rng.randrange(1, len(s))]
        elif kind == 1:
            i = rng.randrange(len(s) - 30)
            w = rng.choice([1, 2])
            for j in range(i, i + rng.randint(1, 30)):
                s[j] ^= w
        elif kind == 2:
            i = rng.randrange(len(s))
            s = s[:i] + [s[i]] * rng.randint(8, 80) + s[i:]
        elif kind == 3:
            sc = rng.choice([0.9, 0.95, 1.06, 1.1])
            s = [s[int(k / sc)] for k in range(int(len(s) * sc))]
        elif kind == 4:
            s = [((x & 1) << 1) | (x >> 1) for x in s]
        else:
            # drop one edge: hold previous state over one step
            ed = [i for i in range(1, len(s)) if s[i] != s[i - 1]]
            k = rng.randrange(len(ed) - 1)
            for j in range(ed[k], ed[k + 1]):
                s[j] = s[ed[k] - 1]
        m, p = decode(s)
        if not p and m != msgs:
            nvalid += 1
            print("damaged but valid with different msgs:", kind, msgs, m)
    print("damaged-valid-different:", nvalid)
    print("FAILS:", fails)


if __name__ == "__main__":
    main()
