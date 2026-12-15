"""Self-test from the repo root with python3 -B stranger/f15a/check.py."""

import json
from pathlib import Path
import random
import subprocess
import sys

HERE = Path(__file__).resolve().parent
RUNNER = HERE.parent / "kit" / "run_receive.py"
LINE = 1 << 16


def edges(message):
    """Return nominal edge times relative to START, including closing fall."""
    c = 0x5A
    for b in message:
        c = ((c << 1 | c >> 7) & 255) ^ b
    times = [0]
    high = True
    for b in message + [c]:
        for shift in (6, 4, 2, 0):
            symbol = (b >> shift) & 3
            rise = symbol >= 2
            if rise == high:
                times.append(times[-1] + 50)
            times.append(times[-1] + (150 if symbol & 1 else 100))
            high = rise
    if high:
        times.append(times[-1] + 50)
    return times


def signal(messages, rng, rate=1, jitter=False, limits=None, gap=None, tail=400):
    changes = [(0, 0)]
    for msg in messages:
        ts = edges(msg)
        if limits:
            # Stress the receiver windows even beyond actual sender jitter.
            widths = {50: (42, 58), 100: (90, 110), 150: (138, 162)}
            actual = [0]
            for a, b in zip(ts, ts[1:]):
                lo, hi = widths[b - a]
                d = {"min": lo, "max": hi, "mixed": rng.randint(lo, hi)}[limits]
                actual.append(actual[-1] + d)
        else:
            offsets = [rng.randint(-2, 2) if jitter else 0 for t in ts]
            actual = [round(rate * t) + off - offsets[0] for t, off in zip(ts, offsets)]
        pause = (gap or round(rng.randint(810, 2000) * rate)) if changes[-1][0] else 1
        base = changes[-1][0] + pause
        changes.extend((base + t, LINE if i % 2 == 0 else 0)
                       for i, t in enumerate(actual))
    changes.append((changes[-1][0] + tail, 0))
    return changes


def run(name, messages, changes, slow=0, error=None):
    sig = HERE / "signal.txt"
    msgs = HERE / "messages.json"
    sig.write_text("".join(f"{t} {v:x}\n" for t, v in changes))
    msgs.write_text(json.dumps([dict(msg=m, bits=len(m) * 8) for m in messages]))
    cmd = [sys.executable, "-B", str(RUNNER), "f15a", str(sig), str(msgs), "--slow", str(slow)]
    test = subprocess.run(cmd, stdout=subprocess.PIPE, text=True)
    if error:
        assert test.returncode and error in test.stdout, (name, test.stdout)
        print(name, "rejected", flush=True)
    else:
        assert test.returncode == 0, (name, test.stdout)
        print(name, *test.stdout.splitlines()[1:], sep=" | ", flush=True)
    sig.unlink()
    msgs.unlink()


def invalid_cases(rng):
    sample = [[165]]
    valid = signal(sample, rng)
    bad = "Invalid TURNSTILE capture"
    run("first high", sample, [(t - 1, v) for t, v in valid[1:]], error=bad)
    for slow in (0, 220):
        run(f"tail 399 slow={slow}", sample, signal(sample, rng, tail=399),
            slow, error="still active")
    run("odd count", sample, valid[:-2] + [(valid[-1][0], LINE)], error=bad)

    def change_width(index, width):
        delta = width - (valid[index][0] - valid[index - 1][0])
        return valid[:index] + [(t + delta, v) for t, v in valid[index:]]

    for width in (1, 41, 59, 89, 111, 137, 163, 399):
        run(f"invalid interval {width}", sample, change_width(2, width), error=bad)
    run("short glitch", sample, valid[:2] + [(5, 0), (6, LINE)] + valid[2:], error=bad)
    run("double T", sample, change_width(3, 50), error=bad)
    run("partial byte", sample, valid[:-3] + [valid[-1]], error=bad)
    run("only K", sample, signal([[]], rng), error=bad)
    run("17 bytes", sample, signal([[0] * 16], rng), error=bad)
    run("wrong K", sample, change_width(len(valid) - 2, 100), error=bad)
    run("gap 399", sample * 2, signal(sample * 2, rng, gap=399), error=bad)


def main():
    rng = random.Random(0xF15A)
    assert edges([165]) == [0, 50, 150, 200, 300, 450, 500, 650, 700, 800,
                            850, 1000, 1050, 1150, 1200, 1350]
    sample = [[165], [1, 2, 3]]
    run("examples", sample, signal(sample, rng))
    run("examples slow", sample, signal(sample, rng), 220)
    # The CLI requires a nonzero bit somewhere even on an idle capture.
    run("idle LINE", [], [(0, 0), (100, LINE << 1), (123, 0), (800, 0)])
    invalid_cases(rng)
    varying = [[rng.randrange(256) for _ in range(n)] for n in range(1, 16)]
    for rate in (0.97, 1.03, rng.uniform(.97, 1.03)):
        run(f"jitter {rate}", varying, signal(varying, rng, rate=rate, jitter=True),
            220 if rate == 0.97 else 0)
    full = [[b] * 15 for b in (0, 0x55, 0xaa, 0xff, 0x22, 0x88, 0x77, 0xdd)] * 2
    run("minimum", full, signal(full, rng, limits="min", gap=776), 220)
    run("maximum", full, signal(full, rng, limits="max", gap=824))
    run("mixed windows and 400 gap", varying, signal(varying, rng, limits="mixed", gap=400))
    run("long gap", sample, signal(sample, rng, gap=70000))
    for base in (0, 128):
        msgs = [list(range(i, i + 8)) for i in range(base, base + 128, 8)]
        run(f"byte sweep {base}", msgs, signal(msgs, rng, jitter=True))


if __name__ == "__main__":
    main()
