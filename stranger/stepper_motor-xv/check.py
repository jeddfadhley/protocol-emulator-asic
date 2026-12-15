"""Generate STEP/DIR changes and replay them with the supplied model runner."""

import json
from pathlib import Path
import random
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
RUNNER = HERE.parent / "kit" / "run_receive.py"
CASES = {
    "fast": [-1, 1023, 17, 40, -2, -1023, 1, -1, 2, 3, -16, -2, 1, 1],
    "slow": [1, -2, -1, 3, 2, -3, 1, -1, -2, 2],
    "singles": [-1] * 14,
    "wide": [2, 2, -2, -2, 2, -2, -2, -2, 2, 2],
    "mixed": [2, 45, -79, -1, 1, -2, 67, 33, -20, 5, -3, 13],
}


def pulse_times(case, index, n, rng):
    """Return the fixed high width and the n-1 rise intervals, in clocks."""
    if case != "mixed":
        period = 2500 if case in ("slow", "wide") else 200
        high = period - 95 if case == "wide" or index % 2 else 95
        return high, [period] * (n - 1)

    # Linear period ramps at both ends, with independent +/-5% jitter.
    cruise = rng.randint(220, 1500)
    start = rng.randint(cruise, 2380)
    ramp = max(1, n // 4)
    intervals = []
    for i in range(n - 1):
        depth = min(i, n - 2 - i, ramp)
        nominal = start - (start - cruise) * depth // ramp
        jitter = nominal // 20
        intervals.append(nominal + rng.randint(-jitter, jitter))
    shortest = min(intervals, default=cruise)
    return rng.randint(95, shortest - 95), intervals


def signal(case, messages):
    rng = random.Random(8825)
    first, dwell = (10_000, 50_000) if case == "slow" else (2000, 10_000)
    # Store independent pin toggles so DIR can change before STEP falls.
    changes = {0: 0}

    def toggle(clock, pin):
        changes[clock] = changes.get(clock, 0) ^ (1 << (16 + pin))

    last = None
    direction = False
    for index, move in enumerate(messages):
        high, intervals = pulse_times(case, index, abs(move), rng)
        assert high >= 95 and all(max(200, high + 95) <= t <= 2500 for t in intervals)
        if case == "mixed":
            dwell = rng.randint(10_000, 50_000)
        rise = first if last is None else last + dwell
        if direction != (move > 0):
            # Exercise both setup and hold limits (650 ns rounds up to 33 clocks).
            early = last is not None and index % 2
            toggle(last + 33 if early else rise - 33, 1)
            direction = move > 0
        for interval in [0] + intervals:
            rise += interval
            toggle(rise, 0)
            toggle(rise + high, 0)
        last = rise
    if direction:
        toggle(last + 33, 1)
    changes[last + high + dwell] = 0
    level = 0
    for clock, mask in sorted(changes.items()):
        level ^= mask
        yield f"{clock} {level:06x}\n"
    assert level == 0


def check(case):
    messages = CASES[case]
    with TemporaryDirectory(dir=HERE) as scratch:
        wire = Path(scratch) / "signal.txt"
        expected = Path(scratch) / "messages.json"
        wire.write_text("".join(signal(case, messages)))
        expected.write_text(json.dumps([{"msg": m, "bits": 11} for m in messages]))
        for slow in (0, 220):
            print(case, "host delay", slow, flush=True)
            subprocess.run([sys.executable, "-B", RUNNER, "stepper_motor",
                            wire, expected, "--slow", str(slow)], check=True)


if __name__ == "__main__":
    for name in sys.argv[1:] or CASES:
        check(name)
