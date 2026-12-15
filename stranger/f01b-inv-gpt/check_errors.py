"""Additional model checks. Run with PYTHONPATH=sw:stranger/kit python3 -B stranger/f01b/check_errors.py."""
import asyncio

from pemu.bench import ModelBench
import rxcommon

import handin
from sender import frame


def nominal(groups):
    return [{"L": 60, "S": 40, "G": 160}[s] for s in groups]


async def play(widths, idle=1, expected=None):
    samples = [1 << 16] * idle
    for i, width in enumerate(widths):
        samples.extend([i % 2 << 16] * width)
    got, report = await rxcommon.run(ModelBench(), samples, 1 << 16, handin,
                                     len(expected or []), 64, 16)
    assert not report["problems"], report
    if expected is None:
        assert got and isinstance(got[0], str), (got, widths)
    else:
        assert got == expected, (got, widths)


async def main():
    msg = [0x1234]
    text = frame(msg)
    good = nominal(text)
    await play([], expected=[])
    await play(good, expected=[msg])
    await play(good, idle=0)
    await play(good[:-1])
    await play(good[:6])
    await play(good[:9] + [500])
    for w in (1, 14, 15, 16, 20, 21, 32, 48, 49, 50, 51, 52, 68, 154, 155, 159, 160):
        await play([w] + good[1:])
        await play([60, w] + good[2:])
    # A one-clock high glitch inside a nominal Long low.
    await play([9, 1, 50] + good[1:])
    for gap in (1, 33, 67, 154, 155, 156, 157, 158, 159):
        await play(good[:-1] + [gap])
        await play(good[:-1] + [gap] + good)
    # A one-clock low glitch while the gap timeout is being handled.
    await play(good[:-1] + [156, 1, 300])
    await play(good + good, expected=[msg, msg])
    await play(good[:-1] + [65540] + good, expected=[msg, msg])
    for bad in (
        "LSLS" + text[4:],                # missing START
        text[:4] + "LLSS" + text[8:],    # repeated START
        text[:4] + "LSLL" + text[8:],    # illegal symbol
        text[:-4] + "SSSG",              # malformed END
        text[:-8] + text[-4:],           # partial word
        text[:-8] + "LSSL" + text[-4:],  # wrong CRC
        frame([]),                        # CRC only
        frame([42] * 9),                  # too long
    ):
        await play(good + nominal(bad))    # reject even the preceding good message
    print("All model checks passed")


if __name__ == "__main__":
    asyncio.run(main())
