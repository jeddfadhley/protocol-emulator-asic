"""Independent-ish checker for maple_tx traces (written from TASK.md).

    python3 stranger/maple_bus/check.py MSGS.json TRACE.txt

Decodes SDCKA (bit 0) / SDCKB (bit 1) from the runner's trace, compares the
frames with the messages and checks the timing limits of TASK.md.
"""
import json
import sys


def load_trace(path):
    ch = []
    for line in open(path):
        c, v = line.split()
        ch.append((int(c), int(v, 16) & 3))
    return ch


def expected_bytes(m):
    n = len(m["words"])
    hdr = n << 24 | m["src"] << 16 | m["dst"] << 8 | m["cmd"]
    bs = []
    for w in [hdr] + list(m["words"]):
        bs += [(w >> s) & 0xFF for s in (24, 16, 8, 0)]
    cs = 0
    for b in bs:
        cs ^= b
    return bs + [cs]


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    ch = load_trace(trace_path)
    problems = []
    # edges: (clock, line, new level)
    edges = []
    prev = ch[0][1]
    if prev != 3:
        problems.append(f"lines not idle high at clock {ch[0][0]}: {prev}")
    for c, v in ch[1:]:
        for ln in (0, 1):
            if (v ^ prev) >> ln & 1:
                edges.append((c, ln, v >> ln & 1))
        prev = v
    # setup/hold/pulse: no edge within 100 ns (5 clocks) of any falling edge
    mind = 10**9
    for i, f in enumerate(edges):
        if f[2] != 0:
            continue
        for e in edges[max(0, i - 4):i] + edges[i + 1:i + 5]:
            d = abs(e[0] - f[0])
            mind = min(mind, d)
            if d <= 5:
                problems.append(f"edge {e} within {d} clocks of fall {f}")
    # decode
    frames = []
    st = "idle"
    lv = 3
    i = 0
    cur = None
    for (c, ln, lev) in edges:
        A, B = lv & 1, lv >> 1 & 1
        newlv = (lv & ~(1 << ln)) | (lev << ln)
        if st == "idle":
            if ln == 0 and lev == 0 and B == 1:
                st, pulses, cur = "start", 0, {"t0": c, "falls": []}
            else:
                problems.append(f"unexpected edge in idle {c, ln, lev}")
        elif st == "start":
            if ln == 1 and lev == 0:
                pulses += 1
            elif ln == 0 and lev == 1:
                if pulses != 4:
                    problems.append(f"start pattern with {pulses} B pulses at {c}")
                st = "bits"
        elif st == "bits":
            expect = len(cur["falls"]) & 1          # clock line of the next bit
            if lev == 0 and ln == expect:
                if ln == 1 and B == 0:
                    problems.append(f"{c}: B clocks but was not high")
                cur["falls"].append((c, ln, (newlv >> (1 - ln)) & 1))
            elif lev == 0 and ln == 0:
                # A falls while B should clock: second A pulse of the end pattern
                if B != 0:
                    problems.append(f"{c}: end pulse with B high")
                cur["falls"].append((c, ln, (newlv >> 1) & 1))
                st = "end"
        elif st == "end":
            if ln == 1 and lev == 1:
                frames.append(cur)
                st = "idle"
            elif ln == 1:
                problems.append(f"{c}: B fell in the end pattern")
        lv = newlv
    if st != "idle":
        problems.append(f"trace ends in state {st}")
    if len(frames) != len(msgs):
        problems.append(f"{len(frames)} frames decoded, {len(msgs)} messages")
    for k, (fr, m) in enumerate(zip(frames, msgs)):
        fl = fr["falls"]
        # the last two falls are SDCKA's end pulses (B low); everything before is data
        if len(fl) < 2 or fl[-1][1] != 0 or fl[-2][1] != 0 or fl[-1][2] != 0 or fl[-2][2] != 0:
            problems.append(f"frame {k}: bad end pattern {fl[-3:]}")
        data = fl[:-2]
        for j, (c, ln, b) in enumerate(data):
            if ln != (j & 1):
                problems.append(f"frame {k}: bit {j} clocked by line {ln}")
                break
        for j in range(1, len(data)):
            d = data[j][0] - data[j - 1][0]
            if not 20 <= d <= 30:
                problems.append(f"frame {k}: bit period {d} clocks at bit {j}")
        bits = [b for _, _, b in data]
        if len(bits) % 8:
            problems.append(f"frame {k}: {len(bits)} bits")
        got = [int("".join(map(str, bits[p:p + 8])), 2) for p in range(0, len(bits) - 7, 8)]
        exp = expected_bytes(m)
        if got != exp:
            problems.append(f"frame {k}: bytes differ: got {got[:12]}... exp {exp[:12]}... "
                            f"(len {len(got)} vs {len(exp)})")
    print(f"{len(frames)} frames, {len(edges)} edges, min distance edge-to-fall {mind} clocks")
    for p in problems[:30]:
        print("PROBLEM:", p)
    print("OK" if not problems else f"{len(problems)} problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
