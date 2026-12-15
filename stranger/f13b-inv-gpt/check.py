"""Run with PYTHONPATH=sw:stranger/kit python3 stranger/f13b/check.py."""

import asyncio
import random

import handin
import rxcommon
from pemu.bench import ModelBench
from run_receive import SlowBench
from sender import encode, signal


def check_table():
    for word, result in enumerate(handin.correction_rom()):
        n = word >> 4
        parity = int("".join(map(str, encode(n)[4:])), 2)
        syndrome = parity ^ (word & 15)
        corrections = {0: 0, 1: 0, 2: 0, 4: 0, 8: 0, 14: 8, 13: 4, 11: 2, 7: 1}
        expected = n ^ corrections[syndrome] if syndrome in corrections else 0xFFFF
        assert result == expected, (word, result, expected)


async def run(name, changes, length, expected, pad=0):
    state = 0
    samples = []
    for t in range(length):
        state ^= changes.get(t, 0)
        samples.append(state << 16)
    bench = SlowBench(pad) if pad else ModelBench()
    got, report = await rxcommon.run(bench, samples, 3 << 16, handin,
                                     len(expected or []), 64, 16)
    if expected is None:
        # The task has no JSON format for invalid captures. The runner
        # reports a non-list result as a problem. Check the firmware flag too.
        assert got is None and await bench.flags() & 14, (name, got, report)
    else:
        assert got == expected and not report["problems"], (name, got, report)


async def main():
    check_table()
    rng = random.Random(1)
    msg = [[92]]
    base, length = signal(msg, "example", rng)
    assert sorted(t - 50 for t, change in base.items() if change == 2) == [
        425, 575, 675, 725, 775, 825, 975, 1075, 1125, 1175]
    await run("nominal", base, length, msg)
    await run("idle", {}, 500, [])
    await run("zero", {50 + 50 * i: 1 for i in range(24)}, length, [[0]])
    await run("tail 149", base, length - 1, None)
    await run("not idle at start", {**base, 0: 2, 1: 2}, length, None)
    await run("not idle at end", {**base, length - 1: 2}, length, None)
    await run("truncated header", {50: 1, 100: 1}, 500, None)
    await run("missing byte", {t: v for t, v in base.items() if t <= 400}, length, None)
    await run("too many bits", {**base, 1250: 1, 1300: 1}, length + 200, None)
    await run("two header errors", {**base, 25: 2, 125: 2}, length, None)
    # Flip two bits of W(0), restoring the level between them.
    await run("bad W(0)", {**base, 420: 2, 480: 2, 520: 2, 580: 2}, length, None)
    await run("padded tail 150", base, length, msg, pad=220)
    await run("padded tail 149", base, length - 1, None, pad=220)
    for offset in range(-13, 14):
        # One-clock DAT pulse with two edges at offset and offset+1.
        valid = offset < -11 or offset > 10
        await run(f"DAT {offset}", {**base, 200+offset: 2, 201+offset: 2},
                  length, msg if valid else None)
    for offset in (-11, -10, 10, 11):
        # Move the first DAT transition across the setup or hold boundary.
        modified = base.copy()
        del modified[475]
        modified[500+offset] = 2
        await run(f"DAT step {offset}", modified, length, msg if abs(offset) == 11 else None)
    for d in (1, 2, 36, 37, 38, 39, 61, 62, 63, 64, 149, 150):
        shifted = {t if t < 200 else t + d - 50: v for t, v in base.items()}
        await run(f"spacing {d}", shifted, length + d - 50, msg if 38 <= d <= 62 else None)
    for gap in (1, 37, 38, 62, 63, 100, 148, 149, 150, 151):
        pair = {**base, **{t + 1150 + gap: v for t, v in base.items()}}
        await run(f"gap {gap}", pair, length + 1150 + gap, msg * 2 if gap >= 150 else None)
    print("PASS")


if __name__ == "__main__":
    asyncio.run(main())
