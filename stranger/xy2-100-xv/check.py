"""Generate sampled XY2-100 signals and check them with the supplied runner."""

import json
import math
import random
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
RUNNER = HERE.parent / "kit" / "run_receive.py"


def frames(positions):
    for position in positions:
        bits = "001" + format(position, "016b")
        for bit in bits:
            yield 1, int(bit)
        yield 0, bits.count("1") % 2


def signal(positions, period, duty, rng, lead, tail, delays, observed, extreme):
    """Use fractional chip clocks until quantizing each transition."""
    def jitter():
        return rng.choice((-0.5, 0.5)) if extreme else rng.uniform(-0.5, 0.5)

    n = 20 * len(positions)
    phase = rng.random()
    rises = [phase + i * period + jitter() for i in range(n + 1)]
    ticks = [math.floor(t) for t in rises]

    def fall(i):
        center = phase + (i + duty) * period
        tick = math.floor(center + jitter())
        # At the longest duty extremes jitter can round a phase to 16.
        if tick - ticks[i] > 15 or ticks[i + 1] - tick > 15:
            tick = math.floor(center)
        return tick

    start = math.floor(phase - (1 - duty) * period)
    offset = lead - start
    changes = {0: 1, lead: 0}
    previous = start
    for i, (sync, data) in enumerate(frames(positions)):
        rise, falling = ticks[i], fall(i)
        high, low = falling - rise, rise - previous
        assert 9 <= high <= 15 and 9 <= low <= 15
        assert 22 <= ticks[i + 1] - rise <= 28
        assert 22 <= falling - previous <= 28
        observed["high"].add(high)
        observed["low"].add(low)
        observed["period"].add(ticks[i + 1] - rise)
        changes[offset + rise] = 1 | changes[offset + previous]
        # Apply independent delays, merging changes on the same sample.
        edges = []
        for pin, bit, delay in zip((1, 2), (sync, data), delays):
            skew = rng.uniform(0, 1.5) if delay is None else delay
            at = math.floor(rises[i] + skew)
            observed["sync" if pin == 1 else "data"].add(at - rise)
            edges.append((at, pin, bit))
        value = changes[offset + rise]
        for at, pin, bit in sorted(edges):
            value = (value & ~(1 << pin)) | (bit << pin)
            changes[offset + at] = value
        changes[offset + falling] = value & ~1
        previous = falling

    assert 9 <= ticks[-1] - previous <= 15
    end = offset + ticks[-1]
    changes[end] = 1
    changes[end + tail] = 1
    last = None
    for time, value in sorted(changes.items()):
        if last != value or time == end + tail:
            yield f"{time} {value << 16:x}\n"
        last = value


def check(folder):
    wire = folder / "signal.txt"
    messages = folder / "messages.json"
    rng = random.Random(2100)
    patterns = [0, 65535, 32768, 1, 32767, 65534, 0x5555, 0xAAAA,
                0x1234, 0x1234, 0, 0]
    observed = {name: set() for name in ("high", "low", "period", "sync", "data")}
    cases = [(p, d, False) for p in (23.8, 25, 26.3) for d in (0.45, 0.5, 0.55)]
    cases += [(rng.uniform(23.8, 26.3), rng.uniform(0.45, 0.55), False) for _ in range(6)]
    cases += [(50 / mhz, d, True) for mhz in (1.9, 2.1) for d in (0.45, 0.55)]
    for i, (period, duty, extreme) in enumerate(cases):
        count = 12 + i % 5
        positions = patterns.copy() if i % 2 == 0 else []
        positions.extend(rng.randrange(65536) for _ in range(count - len(positions)))
        lead, tail = (1000, 100) if i % 2 == 0 else (1500, 500)
        delays = [(0, 1.5), (1.5, 0), (None, None), (1.5, 1.5), (0, 0)][i % 5]
        samples = signal(positions, period, duty, rng, lead, tail, delays, observed, extreme)
        wire.write_text("".join(samples))
        messages.write_text(json.dumps([dict(msg=x, bits=16) for x in positions]))
        print(f"Case {i+1}: {count} frames, period {period:.3f}, high {duty:.1%}", flush=True)
        for slow in (0, 220):
            subprocess.run([sys.executable, "-B", RUNNER, "xy2-100", wire, messages,
                            "--slow", str(slow)], check=True)
    print("Observed chip clocks:", observed)


if __name__ == "__main__":
    with TemporaryDirectory(dir=HERE) as folder:
        check(Path(folder))
