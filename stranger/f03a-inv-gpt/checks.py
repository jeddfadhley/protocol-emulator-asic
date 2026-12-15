"""Additional tests. Run from the root with PYTHONPATH=sw:stranger/kit."""
import asyncio

from pemu.bench import ModelBench
import rxcommon

import handin
from sender import NOMINAL, WINDOWS, crc8, trits


def frame(data, gap=400):
    return [200, *(NOMINAL[t] for t in trits(data)), gap]


async def check(runs, expected):
    samples = [(i % 2) << 16 for i, width in enumerate(runs) for _ in range(width)]
    w = sum(len(message) + 4 for message in expected)
    got, report = await rxcommon.run(ModelBench(), samples, 1 << 16, handin,
                                     len(expected), 4 * w + 64, w + 16)
    assert not report["problems"], report
    assert got == expected, (runs, got, expected)


async def main():
    await check([1], [])
    await check([65536, *frame([0], 65537), *frame([1, 2]), *frame([3, 4, 5])],
                [[0], [1, 2], [3, 4, 5]])
    longest = [[0] * 15 for _ in range(16)]
    await check([1] + [n for m in longest for n in [180, *([42] * 86), 400]], longest)
    print("idle, long gap, all pad lengths and fastest sustained input passed")

    # A5 has each trit in both polarities. Sweep every legal integer
    # width for each symbol while varying START by one clock per frame.
    symbols = [3, *trits([165])]
    for start in range(0, 41, 14):
        runs = [1]
        messages = []
        for i in range(start, min(start + 14, 41)):
            for symbol in symbols:
                lo, hi = WINDOWS[symbol]
                runs.append(lo + i % (hi - lo + 1))
            runs.append(400)
            messages.append([165])
        await check(runs, messages)
    print("all legal START and trit widths passed")

    for start in range(0, 256, 16):
        messages = [[d] for d in range(start, start + 16)]
        await check([1] + [n for m in messages for n in frame(m)], messages)
    print("all 256 single-byte messages passed")

    # Malformed captures have no prescribed output. Check our own
    # convention of returning no committed messages for these cases.
    good = frame([165])
    bad = []
    for n in (1, 179, 221, 400):
        bad.append([n, *good[1:]])
    for i in (1, 2):
        for n in (1, 30, 32, 33, 41, 59, 69, 91, 97, 123, 200, 395, 396, 399):
            bad.append(good[:i] + [n] + good[i+1:])
    for n in (395, 396, 397, 398, 399):
        bad.append(good[:-1] + [n] + good)
    # A5 B0 + 01 produces zero CRC residue, so rejection here needs
    # the independent pad check. The last six zero bits preserve zero.
    assert crc8([165, 0xb0, 0x40]) == 0
    bits = "10100101" "10110000" "01"
    symbols = [t for i in range(0, len(bits), 3)
               for t in divmod(int(bits[i:i+3], 2), 3)]
    bad.append([200, *(NOMINAL[t] for t in symbols), 400])
    bad.extend([
        good[:-1] + [399],                 # cut off in last low
        good[:-1],                         # cut off high
        [200, 400],                        # empty frame
        frame([]),                         # just CRC
        frame([0] * 16),                   # too long
        [200, 110, 110, *good[3:]],        # forbidden pair
        [200, 50, *good[2:]],              # altered data, original CRC
        good[:-2] + [80, 400],             # nonzero pad
        good[:-1] + [50, 50, 400],         # excessive zero pad
        [200, 4, 1, 75, *good[2:]],        # glitch inside a valid low
        [*good[:2], 4, 1, 105, *good[3:]], # glitch inside a valid high
    ])
    for runs in bad:
        await check([1, *runs], [])
    print(len(bad), "malformed captures rejected")


if __name__ == "__main__":
    asyncio.run(main())
