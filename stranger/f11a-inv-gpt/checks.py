"""Extra receiver checks. Run with PYTHONPATH=sw:stranger/kit from the root."""

import asyncio
import contextlib
import io

from pemu.bench import ModelBench
import rxcommon

import handin
from sender import runs

HIGH = 1 << 16


def samples(widths):
    return [value for i, n in enumerate(widths)
            for value in [HIGH if i % 2 == 0 else 0] * n]


def limits(s, k):
    return ((4*k-1)*s + 63) // 64, ((4*k+1)*s) // 64


def boundary(msg, s, upper):
    ks = runs(msg)
    # Hold S fixed while exercising opposite edges of staircase windows.
    widths = [limits(s, k)[upper] for k in ks]
    widths[1] = limits(s, 4)[not upper]
    widths[2] = limits(s, 2)[not upper]
    widths[3] = s - sum(widths[:3])
    # For fractional U correct the rounding residue with a middle run.
    lo, hi = limits(s, 2)
    delta = widths[3] - min(hi, max(lo, widths[3]))
    widths[3] -= delta
    widths[1] += delta
    assert sum(widths[:4]) == s
    assert all(abs(64*n - 4*k*s) <= s for n, k in zip(widths, ks))
    return widths


async def check(label, signal, expected, invalid=False):
    bench = ModelBench()
    budget = sum(len(msg)+4 for msg in expected)
    with contextlib.redirect_stdout(io.StringIO()):
        got, rep = await rxcommon.run(bench, signal, HIGH, handin, len(expected),
                                      4*budget+64, budget+16)
    error = bool(await bench.flags() & 1)
    assert got == expected and error == invalid and not rep['problems'], (
        label, got, error, rep)
    print(label, 'OK', flush=True)


async def main():
    msg = [27, 255, 0]
    await check('idle', [0]*5, [])
    for upper in (False, True):
        spans = [600, 601, 602, 603, 640, 2699, 2700]
        frames = [samples(boundary(msg, s, upper)) for s in spans]
        signal = [0]
        for f in frames:
            signal.extend(f)
            signal.extend([0]*1000)
        await check(f'window upper={upper}', signal, [msg]*len(frames))

    ks = runs(msg)
    widths = [40*k for k in ks]
    frame = samples(widths)
    for name, signal in [
        ('initial high', frame + [0]),
        ('extra edge', [0] + frame + [0]*1000 + [HIGH]),
        ('truncated high', [0] + frame),
        ('truncated low', [0] + frame[:-widths[-1]]),
        ('glitch high', [0] + frame[:10] + [0] + frame[11:] + [0]),
        ('glitch low', [0] + frame[:350] + [HIGH] + frame[351:] + [0]),
        ('CRC', [0] + samples([40*k for k in runs(msg, True)]) + [0]),
        ('span 599', [0] + samples(boundary(msg, 599, True)) + [0]),
        ('span 2701', [0] + samples(boundary(msg, 2701, False)) + [0]),
    ]:
        await check(name, signal, [], True)
    for gap in [1, 65, 66, 96, 500, 998, 999, 1000, 65536+100]:
        valid = gap >= 1000
        await check(f'gap {gap}', [0] + frame + [0]*gap + frame + [0],
                    [msg, msg] if valid else [], not valid)

    for i in [0, 1, 2, 3, 6, 7, 8, 9, len(widths)-1]:
        for offset in (-11, 11):
            bad = widths.copy()
            bad[i] += offset
            if i < 4:  # preserve S and keep the other three in range
                for j, correction in zip([j for j in range(4) if j != i], [4, 4, 3]):
                    bad[j] -= correction if offset > 0 else -correction
            await check(f'run {i} k={ks[i]} offset={offset}',
                        [0] + samples(bad) + [0], [], True)


if __name__ == '__main__':
    asyncio.run(main())
