"""Independent check of an AUD branch-trace recording against TASK.md.

    python3 stranger/aud/check_aud.py MSGS.json TRACE.txt

TRACE is run_handin.py's --trace output ("<clock> <hex>" per change). Checks:
AUDCK period exactly 4 clocks (2 high, 2 low) from its first rise to the end;
AUDSYNC/AUDATA change only in clocks where AUDCK is low and are stable for the
clock before and the clock of each rise and the clock after it; the decoded
stream (sampled on AUDCK rises) is idle 0011 or a command followed by exactly
the right number of AUDSYNC-low nibbles; the decoded addresses equal the
messages, each with the size TASK.md's rule requires.
"""
import json
import sys


def expand(path):
    ch = [tuple(int(x, 16) if i else int(x) for i, x in enumerate(l.split()))
          for l in open(path) if l.strip()]
    n_end = ch[-1][0] + 1
    vals, k, cur = [], 0, 0
    for n in range(n_end):
        while k < len(ch) and ch[k][0] <= n:
            cur = ch[k][1]
            k += 1
        vals.append(cur)
    return vals


def expected_sizes(addrs):
    out, prev = [], None
    for a in addrs:
        if prev is None or (a >> 16) != (prev >> 16):
            s = 32
        elif (a >> 8) != (prev >> 8):
            s = 16
        elif (a >> 4) != (prev >> 4):
            s = 8
        else:
            s = 4
        out.append(s)
        prev = a
    return out


def main(msgs_path, trace_path, tail_extra=0):
    msgs = [int(it["msg"]) for it in json.load(open(msgs_path))]
    v = expand(trace_path)
    # the trace ends at the last change; the recording continues with the same
    # level only if no edge is due, so judge only up to the last change
    ck = [(x >> 8) & 1 for x in v]
    sync = [(x >> 9) & 1 for x in v]
    dat = [(x >> 10) & 15 for x in v]
    probs = []
    rises = [n for n in range(1, len(v)) if ck[n] and not ck[n - 1]]
    if not rises:
        return ["no AUDCK rise"]
    r0 = rises[0]
    for n in range(r0, len(v)):
        want = 1 if (n - r0) % 4 < 2 else 0
        if ck[n] != want:
            probs.append(f"AUDCK wrong at clock {n}")
            break
    for n in range(r0 - 1, len(v)):
        if (sync[n], dat[n]) != (sync[n - 1], dat[n - 1]) and ck[n]:
            probs.append(f"AUDSYNC/AUDATA change while AUDCK high at {n}")
    for r in rises:
        if r + 1 < len(v):
            s = {(sync[m], dat[m]) for m in (r - 1, r, r + 1)}
            if len(s) != 1:
                probs.append(f"data not stable around rise {r}")
    # decode
    got, need, cur, size, prev = [], 0, 0, 0, None
    idle_cnt = 0
    for r in rises:
        s, d = sync[r], dat[r]
        if need:
            if s != 0:
                probs.append(f"rise {r}: AUDSYNC high inside address ({need} nibbles missing)")
                need = 0
                continue
            k = size // 4 - need
            cur |= d << (4 * k)
            need -= 1
            if need == 0:
                mask = (1 << size) - 1 if size < 32 else 0xFFFFFFFF
                base = 0 if prev is None else prev & ~mask & 0xFFFFFFFF
                a = base | cur
                got.append((a, size))
                prev = a
            continue
        if s == 0:
            probs.append(f"rise {r}: AUDSYNC low with no command")
            continue
        if d == 0b0011:
            idle_cnt += 1
            continue
        if d in (8, 9, 10, 11):
            size = {8: 4, 9: 8, 10: 16, 11: 32}[d]
            need, cur = size // 4, 0
            continue
        probs.append(f"rise {r}: AUDSYNC high with AUDATA {d:04b}")
    if need:
        probs.append("recording ends inside an address")
    exp = list(zip(msgs, expected_sizes(msgs)))
    if got != exp:
        for i, (g, e) in enumerate(zip(got, exp)):
            if g != e:
                probs.append(f"message {i}: got {g[0]:#010x}/{g[1]}, expected {e[0]:#010x}/{e[1]}")
                break
        if len(got) != len(exp):
            probs.append(f"{len(got)} addresses decoded, {len(exp)} expected")
    print(f"{len(rises)} AUDCK rises, first at clock {r0}, trace to clock {len(v)-1}; "
          f"{len(got)} addresses decoded; sizes "
          + ",".join(str(s) for _, s in got[:40]) + ("..." if len(got) > 40 else ""))
    return probs


if __name__ == "__main__":
    p = main(sys.argv[1], sys.argv[2])
    print("OK" if not p else "PROBLEMS:\n  " + "\n  ".join(p[:20]))
    sys.exit(1 if p else 0)
