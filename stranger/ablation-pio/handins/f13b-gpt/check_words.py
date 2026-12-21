"""Exhaustive codeword test on the same post-capture engines.

From the repository root use PYTHONPATH=sw python3 stranger/f13b/check_words.py
"""
import asyncio

from pemu.bench import ModelBench

import handin


def reference(w):
    n = w >> 4
    a, b, c, d = (n >> k & 1 for k in (3, 2, 1, 0))
    p = (a ^ b ^ c) << 3 | (a ^ b ^ d) << 2 | (a ^ c ^ d) << 1 | (b ^ c ^ d)
    syndrome = p ^ (w & 15)
    if syndrome in (0, 1, 2, 4, 8):
        return n
    mask = {14: 8, 13: 4, 11: 2, 7: 1}.get(syndrome)
    return None if mask is None else n ^ mask


async def main():
    b = ModelBench()
    await handin.setup(b)
    await b.run(100)
    await handin._start_decoder(b)
    for shift in (8, 0):
        for word in range(256):
            await b.flag_clr(1 << 3)
            expected = reference(word)
            value = await handin._byte(b, word << shift)
            error = bool(await b.flags() & 8)
            assert error == (expected is None), (word, shift, expected, error)
            if not error:
                assert value == expected << (shift // 2), (word, shift, value, expected)
    print("Both nibble positions passed all 256 patterns each")


if __name__ == "__main__":
    asyncio.run(main())
