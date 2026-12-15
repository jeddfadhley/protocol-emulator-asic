"""Independent XY2-100 checker for a run_handin.py --trace file (from TASK.md).

    python3 check.py TRACE.txt MSGS.json
Pins: CLOCK bit 8, SYNC bit 9, DATA bit 10 of the trace value.
"""
import json
import sys


def load(path):
    ch = [tuple(int(t, 16) if i else int(t) for i, t in enumerate(l.split())) for l in open(path)]
    end = ch[-1][0] + 1
    s = []
    for (n, v), nxt in zip(ch, ch[1:] + [(end, None)]):
        s += [v] * (nxt[0] - n)
    return s


def main(tr, mp):
    msgs = [m["msg"] for m in json.load(open(mp))]
    s = load(tr)
    clk = [v >> 8 & 1 for v in s]
    syn = [v >> 9 & 1 for v in s]
    dat = [v >> 10 & 1 for v in s]
    rises = [i for i in range(1, len(s)) if clk[i] and not clk[i - 1]]
    falls = [i for i in range(1, len(s)) if not clk[i] and clk[i - 1]]
    errs = []
    if not rises:
        errs.append("no rising edge")
        rises = [len(s)]
    # pin activity before the first rising edge is not judged (TASK.md)
    falls = [f for f in falls if f > rises[0]]
    if falls and falls[0] - rises[0] < 10:
        errs.append("first high phase < 200 ns")
    if len(falls) != 20 * len(msgs):
        errs.append(f"{len(falls)} falls, want {20 * len(msgs)}")
    if clk[-1] != 1:
        errs.append("clock not high at end")
    # DATA/SYNC never change while CLOCK low; stable >= 100 ns (5 samples) before fall
    for i in range(rises[0], len(s)):
        if (dat[i] != dat[i - 1] or syn[i] != syn[i - 1]) and clk[i] == 0:
            errs.append(f"data/sync change while clock low at {i}")
    last_change = 0
    fi = set(falls)
    for i in range(1, len(s)):
        if dat[i] != dat[i - 1] or syn[i] != syn[i - 1]:
            last_change = i
        if i in fi and i - last_change < 5:
            errs.append(f"data/sync only {i - last_change} samples stable before fall {i}")
    got = []
    for k in range(len(falls) // 20):
        fr = falls[20 * k: 20 * k + 20]
        bits = [dat[f - 1] for f in fr]     # value latched at the falling edge
        sy = [syn[f - 1] for f in fr]
        if sy != [1] * 19 + [0]:
            errs.append(f"frame {k}: sync {sy}")
        if bits[:3] != [0, 0, 1]:
            errs.append(f"frame {k}: control {bits[:3]}")
        if sum(bits) % 2:
            errs.append(f"frame {k}: odd parity")
        got.append(int("".join(map(str, bits[3:19])), 2))
        # timing: periods within frame, low phases, high phases of bits 2..20
        for a, b in zip(fr, fr[1:]):
            if not 24 <= b - a <= 26:
                errs.append(f"frame {k}: fall-fall {b - a}")
        rr = [r for r in rises if fr[0] - 60 < r < fr[-1] + 30]
        for f in fr:
            nr = min(r for r in rises if r > f) if any(r > f for r in rises) else None
            if nr is None:
                errs.append(f"frame {k}: no rise after fall {f}")
                continue
            if not 9 <= nr - f <= 16:
                errs.append(f"frame {k}: low phase {nr - f}")
        for j, f in enumerate(fr):
            pr = max(r for r in rises if r < f)
            h = f - pr
            if j == 0 and h < 9:
                errs.append(f"frame {k}: bit1 high {h}")
            if j > 0 and not 9 <= h <= 16:
                errs.append(f"frame {k}: bit{j + 1} high {h}")
        ins = [r for r in rises if fr[0] < r < fr[-1]]
        if len(ins) != 19:
            errs.append(f"frame {k}: {len(ins)} rises inside")
        rin = [r for r in rises if fr[0] < r <= fr[-1] + 30][:20]
        for a, b in zip(rin, rin[1:]):
            if not 24 <= b - a <= 26:
                errs.append(f"frame {k}: rise-rise {b - a}")
    if got != [m & 0xFFFF for m in msgs]:
        errs.append(f"decoded {got[:8]}... != sent {msgs[:8]}...")
    hp = [b - a for a, b in zip(rises, falls[0:]) if b > a]
    print(f"{len(msgs)} msgs, {len(falls)} falls, decoded ok={got == msgs}")
    print("errors:", len(errs))
    for e in errs[:30]:
        print("  ", e)
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
