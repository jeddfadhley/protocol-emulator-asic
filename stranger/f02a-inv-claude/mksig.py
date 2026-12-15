"""Test-signal generator for HEXPAIR (from TASK.md), with a reference decoder
written from the spec that checks every generated signal.

python3 mksig.py OUTDIR SEED [--rate R] [--jit J] [--gap G] [--n N] [--width W]
  writes OUTDIR/sig_SEED.txt and OUTDIR/msgs_SEED.json
  --rate: fixed rate factor (default random 0.97..1.03)
  --jit: max edge jitter in samples (default 2; -1: every edge exactly +-2)
  --gap: fixed END->LEAD gap in samples (default random 3000..6000)
  --n: number of messages (default random 8..16)
  --width: fixed pulse width (overrides 40*rate; for error tests)
"""
import argparse
import json
import os
import random


def crc5(syms):
    c = 31
    for d in syms:
        for bit in range(4, -1, -1):
            f = ((c >> 4) ^ (d >> bit)) & 1
            c = (c << 1) & 31
            if f:
                c ^= 5
    return c


def positions(msg):
    codes = list(msg) + [crc5(msg), 35]
    pos = []
    for c in codes:
        pos += [c // 6, c % 6]
    return pos


def build(msgs, rng, rate=None, jit=2, gap=None, width=None, lead_idle=None):
    """Edge list [(rise, fall)] in samples, and total length."""
    s = rate if rate is not None else rng.uniform(0.97, 1.03)
    t = float(lead_idle if lead_idle is not None else rng.randint(50, 3000))
    pulses = []
    J = (lambda: rng.choice([-2.0, 2.0])) if jit < 0 else (lambda: rng.uniform(-jit, jit))
    for mi, msg in enumerate(msgs):
        # LEAD at position 0 of the slot before the first slot
        nominal = [0] + [600 * (i + 1) + 100 * p for i, p in enumerate(positions(msg))]
        base = t
        for j, nm in enumerate(nominal):
            r = base + s * nm + (J() if j else 0)
            w = width if width is not None else 40 * s
            f = base + s * nm + w + J()
            pulses.append([round(r), round(f)])
        end_rise = pulses[-1][0]
        # next LEAD rise (no jitter on it, so the gap is exact): drawn or fixed
        t = end_rise + (gap if gap is not None else rng.uniform(3000, 6000))
    total = pulses[-1][1] + rng.randint(100, 2000) if pulses else 1000
    return pulses, total, s


def samples_of(pulses, total):
    out = [0] * total
    for r, f in pulses:
        for i in range(r, min(f, total)):
            out[i] = 1
    return out


def decode(x):
    """Reference decoder (TASK.md). Returns list of messages or raises."""
    if x[0]:
        raise ValueError("error 1")
    if x[-1]:
        raise ValueError("error 2")
    rises, falls = [], []
    for i in range(1, len(x)):
        if x[i] != x[i - 1]:
            (rises if x[i] else falls).append(i)
    for r, f in zip(rises, falls):
        if not 33 <= f - r <= 47:
            raise ValueError(f"error 3 width {f - r} at {r}")
    msgs, open_, last_end = [], False, None
    for r in rises:
        if not open_:
            if last_end is not None and r - last_end < 3000:
                raise ValueError(f"error 8 gap {r - last_end}")
            open_, a, prev, slots, syms = True, 0, r, [], []
            continue
        m = r - prev
        k = [k for k in range(1, 12) if abs(m - 100 * k) <= 4 * k + 6]
        if not k:
            raise ValueError(f"error 4 interval {m}")
        b = a + k[0] - 6
        if not 0 <= b <= 5:
            raise ValueError("error 4 b")
        slots.append(b)
        a, prev = b, r
        if len(slots) % 2 == 0:
            c = 6 * slots[-2] + slots[-1]
            if c in (32, 33, 34):
                raise ValueError("error 5")
            if c == 35:
                if not 2 <= len(syms) <= 26:
                    raise ValueError("error 6")
                if crc5(syms[:-1]) != syms[-1]:
                    raise ValueError("error 7")
                msgs.append(syms[:-1])
                open_, last_end = False, r
            else:
                syms.append(c)
    if open_:
        raise ValueError("error 9")
    return msgs


def write(outdir, tag, pulses, total, msgs):
    os.makedirs(outdir, exist_ok=True)
    sig = os.path.join(outdir, f"sig_{tag}.txt")
    with open(sig, "w") as f:
        f.write("0 0\n")
        for r, fl in pulses:
            f.write(f"{r} 10000\n{fl} 0\n")
        f.write(f"{total} 0\n")
    with open(os.path.join(outdir, f"msgs_{tag}.json"), "w") as f:
        json.dump([{"msg": m, "bits": 5 * len(m)} for m in msgs], f)
    return sig


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("outdir")
    ap.add_argument("seed", type=int)
    ap.add_argument("--rate", type=float)
    ap.add_argument("--jit", type=float, default=2)
    ap.add_argument("--gap", type=float)
    ap.add_argument("--n", type=int)
    ap.add_argument("--width", type=float)
    ap.add_argument("--msgs", help="JSON list of messages")
    ap.add_argument("--invalid-ok", action="store_true")
    a = ap.parse_args()
    rng = random.Random(a.seed)
    if a.msgs:
        msgs = json.loads(a.msgs)
    else:
        n = a.n if a.n is not None else rng.randint(8, 16)
        msgs = []
        for _ in range(n):
            ln = rng.choice([1, 2, 25, rng.randint(1, 25)])
            msgs.append([rng.choice([0, 31, 30, 29, rng.randint(0, 31)]) for _ in range(ln)])
    pulses, total, s = build(msgs, rng, a.rate, a.jit, a.gap, a.width)
    try:
        got = decode(samples_of(pulses, total))
        ok = got == msgs
    except ValueError as e:
        got, ok = str(e), False
    if not ok and not a.invalid_ok:
        raise SystemExit(f"generator made an invalid signal: {got}")
    write(a.outdir, a.seed, pulses, total, msgs)
    print(f"seed {a.seed}: {len(msgs)} msgs, rate {s:.4f}, {total} samples, ref decode: "
          + ("ok" if ok else got))


if __name__ == "__main__":
    main()
