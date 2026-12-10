"""Sender-signal generator for testing the hand-in (TASK.md timing rules).

    python3 gen.py OUTDIR SEED N [corner]
corner: random (default), fast, slow, narrowhi, narrowlo, mixed
Writes OUTDIR/sig.txt and OUTDIR/msgs.json for stranger/kit/run_receive.py.
One clock = 20 ns. Bits: 16 CLK, 17 DATA, 18 LOAD, 19 LDAC (held low).
"""
import json
import os
import random
import sys

CLK, DATA, LOAD = 1 << 16, 1 << 17, 1 << 18


def bits_of(m):
    v = m["dac"] << 9 | m["rng"] << 8 | m["value"]
    return [v >> (10 - i) & 1 for i in range(11)]


def build(msgs, rng, corner):
    ev = []                     # (clock, line, level)
    t = rng.randint(1000, 2000) if corner != "fast" else 1000   # 20-40 us idle
    last_fall = last_rise = -10**9
    for m in msgs:
        pulses = 16 if (corner == "mixed" and rng.random() < .5) or \
            (corner not in ("mixed",) and rng.random() < .5) else 11
        payload = [rng.randint(0, 1) for _ in range(pulses - 11)] + bits_of(m)
        if corner == "fast":
            nom = 50
        elif corner == "slow":
            nom = 500
        else:
            nom = rng.randint(50, 500)
        # first rising edge: 60 ns .. 20 us after LOAD rose (t)
        gap = {"fast": 3, "slow": 1000}.get(corner, rng.randint(3, 1000))
        rise = max(t + gap, last_rise + 50)
        prev_fall = max(last_fall, t)            # data may change after this
        for i, b in enumerate(payload):
            if corner == "fast":
                per = nom
            elif corner == "slow":
                per = min(600, int(nom * 1.2))
            else:
                per = min(600, max(50, int(nom * (1 + rng.uniform(0, .2)))))
            if i == 0:
                hi = {"narrowhi": 3, "fast": rng.choice((3, 4))}.get(corner, rng.randint(3, 40))
                fall = max(rise + hi, last_fall + 50)
            else:
                fall = last_fall + per
                if pulses == 16 and i == 8:
                    fall += {"fast": 0, "slow": 500}.get(corner, rng.randint(0, 500))
                if corner == "narrowhi":
                    hi = 3
                elif corner == "narrowlo":
                    hi = fall - last_fall - 3
                else:
                    hi = rng.randint(3, fall - last_fall - 3)
                rise = max(fall - hi, last_rise + 50)
                assert rise >= last_fall + 3 and fall - rise >= 3
            # data change anywhere in [prev_fall+3, fall-3]
            lo = (prev_fall if i else max(prev_fall, t)) + 3
            dt = rng.choice((lo, fall - 3, rng.randint(lo, fall - 3)))
            ev.append((dt, DATA, b))
            ev.append((rise, CLK, 1))
            ev.append((fall, CLK, 0))
            last_rise, last_fall, prev_fall = rise, fall, fall
        ld = last_fall + {"fast": 3, "slow": 500}.get(corner, rng.randint(3, 500))
        lw = {"fast": 13, "slow": 100}.get(corner, rng.randint(13, 100))
        ev.append((ld, LOAD, 0))
        ev.append((ld + lw, LOAD, 1))
        t = ld + lw
    end = t + rng.randint(3, 1000)
    ev.append((end, DATA, 0))
    total = end + 2000
    ev.sort(key=lambda e: e[0])
    v = LOAD
    out = [(0, v)]
    for c, line, lvl in ev:
        v = v | line if lvl else v & ~line
        if out[-1][0] == c:
            out[-1] = (c, v)
        else:
            out.append((c, v))
    return out, total


def check(changes, total):
    """Independent decode of the samples (falling-edge sampling, LOAD latch)."""
    s = []
    for (c0, v), (c1, _) in zip(changes, changes[1:] + [(total, 0)]):
        s += [v] * (c1 - c0)
    sr, words = 0, []
    for a, b in zip(s, s[1:]):
        if a & CLK and not b & CLK:
            sr = (sr << 1 | (b >> 17 & 1)) & 0x7FF
        if a & LOAD and not b & LOAD:
            words.append(sr)
    return words


def main():
    out, seed, n = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    corner = sys.argv[4] if len(sys.argv) > 4 else "random"
    rng = random.Random(seed)
    msgs = [{"dac": rng.randint(0, 3), "rng": rng.randint(0, 1), "value": rng.randint(0, 255)}
            for _ in range(n)]
    changes, total = build(msgs, rng, corner)
    want = [m["dac"] << 9 | m["rng"] << 8 | m["value"] for m in msgs]
    assert check(changes, total) == want, "generator self-check failed"
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "sig.txt"), "w") as f:
        for c, v in changes:
            f.write(f"{c} {v:06x}\n")
        f.write(f"{total} {changes[-1][1]:06x}\n")
    with open(os.path.join(out, "msgs.json"), "w") as f:
        json.dump([{"msg": m, "bits": 11} for m in msgs], f)


if __name__ == "__main__":
    main()
