"""Generate AUD at picosecond resolution and run the supplied model runner.

From the repository root, use python3 -B stranger/aud/check.py. The last
signal and message files are retained next to this script for a manual run.
"""

import json
from pathlib import Path
import random
import subprocess
import sys


HERE = Path(__file__).resolve().parent
SIGNAL = HERE / "signal.txt"
MESSAGES = HERE / "messages.json"
TICK = 20_000
IDLE = (1, 3)


def encode(addresses, before, gaps, after):
    cycles = [IDLE] * before
    items = []
    previous = None
    for i, address in enumerate(addresses):
        if i:
            cycles.extend([IDLE] * gaps[i - 1])
        for command, width in enumerate((4, 8, 16, 32), start=8):
            if width == 32 or (previous is not None and address >> width == previous >> width):
                break
        items.append({"msg": {"dest": address, "bits": width}, "bits": width})
        cycles.append((1, command))
        cycles.extend((0, address >> shift & 15) for shift in range(0, width, 4))
        previous = address
    return cycles + [IDLE] * after, items


def waveform(cycles, period, phase, mode, rng):
    # Form continuous-time edges before rounding to the chip's sampling grid.
    n = len(cycles)
    nominal = [2 * TICK + phase + i * period for i in range(n + 1)]
    if mode == "sweep":
        jitter = [0] * len(nominal)
    elif mode == "random":
        jitter = [rng.randint(-2000, 2000) for _ in nominal]
    else:
        jitter = [2000 if i % 2 == 0 else -2000 for i in range(n + 1)]
    rises = [t + j for t, j in zip(nominal, jitter)]
    events = []
    for i, (sync, data) in enumerate(cycles):
        if mode == "random":
            duty = rng.randint(400, 600)
            fall_jitter = rng.randint(-2000, 2000)
        else:
            duty = {"early": 400, "late": 600, "sweep": 600, "alternate": (400, 600)[i % 2]}[mode]
            fall_jitter = jitter[i]
        fall = nominal[i] + period * duty // 1000 + fall_jitter
        fall = max(rises[i] + period * 4 // 10, min(fall, rises[i] + period * 6 // 10))
        assert fall - rises[i] >= 76_000
        events.append((rises[i], 23, 1))
        events.append((fall, 23, 0))
        # Permit independent delays on all five lines, including AUDSYNC#.
        latest = min(40_000, rises[i + 1] - fall - 36_000)
        assert latest >= 0
        following = cycles[i + 1] if i + 1 < n else IDLE
        for pin, bit in [(0, following[0])] + [(16 + k, following[1] >> k & 1) for k in range(4)]:
            if mode == "random":
                delay = rng.randint(0, latest)
            elif mode == "alternate":
                delay = latest if (pin + i) % 2 else 0
            else:
                delay = latest if mode in ("late", "sweep") else 0
            events.append((fall + delay, pin, bit))

    value = 3 << 16 | 1
    samples = {0: value}
    for time, pin, bit in sorted(events):
        value = value & ~(1 << pin) | bit << pin
        samples[(time + TICK - 1) // TICK] = value
    assert value == samples[0]
    previous = None
    with SIGNAL.open("w") as f:
        for clock, value in samples.items():
            if value != previous:
                print(clock, f"{value:06x}", file=f)
                previous = value
        print(clock + 2, f"{value:06x}", file=f)


def run_case(addresses, period, phase, mode, rng, *, slow=False, spacing="none"):
    if spacing == "random":
        before, after = rng.randint(1, 16), rng.randint(1, 8)
        gaps = [rng.randint(0, 8) for _ in addresses[1:]]
    else:
        before, gap, after = (16, 8, 8) if spacing == "max" else (1, 0, 1)
        gaps = [gap] * (len(addresses) - 1)
    cycles, items = encode(addresses, before, gaps, after)
    waveform(cycles, period, phase, mode, rng)
    MESSAGES.write_text(json.dumps(items, indent=2) + "\n")
    command = [sys.executable, "-B", "stranger/kit/run_receive.py", "aud", str(SIGNAL), str(MESSAGES)]
    if slow:
        command.extend(["--slow", "220"])
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        print(period, phase, mode, spacing, "slow" if slow else "normal")
        print(result.stdout, result.stderr)
        raise SystemExit(result.returncode)


def phase_sweep():
    # All ordered width pairs except 32 -> 32, which the full-width test covers.
    widths = [32, 4, 32, 8, 32, 16, 4, 4, 8, 4, 16, 8, 8, 16, 16, 32]
    rng = random.Random(196)
    addresses = []
    address = 0
    for width in widths:
        address ^= (1 << (width - 1)) | rng.getrandbits(width - 1)
        addresses.append(address)
    # With no jitter at 196 ns, each interval takes 9 clocks in four
    # of these phases and 10 in the others. Exercise every path at 9.
    for i in range(20):
        run_case(addresses, 196000, i * 1000 + 500, "sweep", rng, slow=(i == 19))
    return 20


def main():
    rng = random.Random(7058)
    mixed = [0x01234567, 0x89ABCDEF, 0x89ABCDE0, 0x89ABCDE0,
             0x89ABCD03, 0x89AB0A3C, 0xFFFF1234, 0xFFFF0A3C,
             0xFFFFFFFF, 0xFFFFFFFF, 0, 1, 0x88, 0x9988, 0xBBBA, 0xBBBB]
    short = [0x76543210 | i for i in range(16)]
    full = [0xFFFFFFFF if i % 2 else 0 for i in range(16)]
    count = 0
    for period in (196000, 200000, 204000):
        for mode in ("early", "late", "alternate"):
            for addresses, spacing in [(mixed, "none"), (short, "none"), (full, "max")]:
                for slow in (False, True):
                    run_case(addresses, period, 17999, mode, rng, slow=slow, spacing=spacing)
                    count += 1
        print(f"{count} traces passed through {period / 1000:g} ns", flush=True)

    for i in range(60):
        addresses = [rng.getrandbits(32)]
        for _ in range(rng.randint(9, 15)):
            addresses.append(addresses[-1] ^ rng.getrandbits(rng.choice((4, 8, 16, 32))))
        run_case(addresses, rng.randint(196000, 204000), rng.randrange(TICK), "random",
                 rng, slow=(i % 6 == 0), spacing="random" if i % 2 else "none")
        count += 1
    count += phase_sweep()
    print(f"All {count} traces passed")


if __name__ == "__main__":
    main()
