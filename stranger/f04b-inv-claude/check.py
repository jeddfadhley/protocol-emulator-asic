"""Strict TURNSTILE decoder from TASK.md ("Receiver (normative)"), for checking
a run_tx.py trace. Usage:
    python3 check.py MSGS.json TRACE.txt SETUP_END [TAIL]
Decodes the capture from SETUP_END (the clock setup() returned) to the end of
the trace + TAIL, compares with the messages, and checks the sender limits
(spacing 44..56, gaps >= 1500 samples, first edge >= 1500 after capture start).
"""
import json
import sys


def check_byte(bs):
    c = 0
    for x in bs:
        c = ((c << 1) | (c >> 7)) & 0xFF
        c = (c + x) & 0xFF
    return c


def decode(edges, start_state, end_state):
    """edges: list of (sample, (A,B)). Returns messages or raises ValueError."""
    if start_state != (1, 1):
        raise ValueError("capture does not start at (1,1)")
    frames, cur, prev_t = [], None, None
    state = start_state
    for t, s in edges:
        if s[0] != state[0] and s[1] != state[1]:
            raise ValueError(f"both wires change at {t}")
        if s == state:
            raise ValueError("not an edge")
        a_changes = s[0] != state[0]
        eq = state[0] == state[1]
        step = "F" if (a_changes and eq) or (not a_changes and not eq) else "R"
        if prev_t is None or t - prev_t >= 500:
            if state != (1, 1):
                raise ValueError(f"frame at {t} does not start at (1,1)")
            cur = {"steps": [], "start": t}
            frames.append(cur)
        elif not 43 <= t - prev_t <= 57:
            raise ValueError(f"timing: spacing {t - prev_t} at {t}")
        cur["steps"].append(step)
        cur["end_state"] = s
        prev_t, state = t, s
    if state != (1, 1) or end_state != (1, 1):
        raise ValueError("capture ends away from (1,1)")
    out = []
    for f in frames:
        st = f["steps"]
        if st[:4] != list("FFFF"):
            raise ValueError("opening not FFFF")
        rest = st[4:]
        i, run = None, None
        k = 0
        while k < len(rest):
            if rest[k] == "R":
                j = k
                while j < len(rest) and rest[j] == "R":
                    j += 1
                if j - k >= 4:
                    i, run = k, j
                    break
                k = j
            else:
                k += 1
        if i is None:
            raise ValueError("no closing turn")
        body = rest[:run - 4]
        after = rest[run:]
        if any(x != "F" for x in after) or len(after) > 3:
            raise ValueError("bad parking")
        if f["end_state"] != (1, 1):
            raise ValueError("frame ends away from (1,1)")
        bits, zeros, k = [], 0, 0
        while k < len(body):
            b = 1 if body[k] == "F" else 0
            bits.append(b)
            k += 1
            zeros = zeros + 1 if b == 0 else 0
            if zeros == 3:
                if k >= len(body) or body[k] != "F":
                    raise ValueError("missing stuffed F")
                k += 1
                zeros = 0
        if len(bits) % 8 or len(bits) < 16:
            raise ValueError(f"bit count {len(bits)}")
        bs = [sum(bits[8 * n + i] << i for i in range(8)) for n in range(len(bits) // 8)]
        if (bs[0] & 15) != len(bs) - 2:
            raise ValueError("length nibble")
        if bs[-1] != check_byte(bs[:-1]):
            raise ValueError("check byte")
        out.append({"addr": bs[0] >> 4, "data": bs[1:-1]})
    return out, frames


def main():
    msgs = [it["msg"] for it in json.load(open(sys.argv[1]))]
    start = int(sys.argv[3])
    tail = int(sys.argv[4]) if len(sys.argv) > 4 else 100_000
    rows = [(int(a), int(b, 16)) for a, b in (l.split() for l in open(sys.argv[2]))]
    level = None
    edges = []
    for t, v in rows:
        s = (v & 1, (v >> 1) & 1)
        if t <= start:
            level = s
            continue
        if s != level:
            edges.append((t - start, s))
            level = s
    start_level = next(((v & 1, (v >> 1) & 1) for t, v in reversed(rows) if t <= start), None)
    got, frames = decode(edges, start_level, level)
    ok = got == msgs
    # sender limits
    probs = []
    if edges and edges[0][0] < 1500:
        probs.append(f"first edge {edges[0][0]} samples after capture start")
    for (t0, _), (t1, _) in zip(edges, edges[1:]):
        d = t1 - t0
        if not (44 <= d <= 56 or d >= 1500):
            probs.append(f"spacing {d} at {t1}")
    spacings = sorted({t1 - t0 for (t0, _), (t1, _) in zip(edges, edges[1:]) if t1 - t0 < 500})
    print(f"{len(edges)} edges, {len(frames)} frames, in-frame spacings {spacings}")
    print("decoded == sent:", ok)
    if not ok:
        for a, b in zip(got, msgs):
            if a != b:
                print("  got", a, "want", b)
        print(len(got), len(msgs))
    print("sender limits:", "OK" if not probs else probs[:5])
    return 0 if ok and not probs else 1


if __name__ == "__main__":
    sys.exit(main())
