"""Checks on parts of the firmware, from the top directory:
python3 stranger/f13b/limits.py
1. every 8-bit received codeword through engines 1 + 2, in both halves;
2. where engine 0 puts the CLK spacing limits (spec: <= 37 error, 38..62
   same frame, 63..149 error, >= 150 new frame), after a rise and a fall;
3. how far from the CLK edge DAT may change and still be sampled right."""
import asyncio
import sys

sys.path[:0] = ["sw", "stranger/kit"]
import rxcommon                              # noqa: E402
from pemu.bench import ModelBench            # noqa: E402

A = rxcommon.load("stranger/f13b/handin.py", "h")


def cw(n):
    a, b, c, d = n >> 3 & 1, n >> 2 & 1, n >> 1 & 1, n & 1
    return int("".join(map(str, [a, b, c, d, a ^ b ^ c, a ^ b ^ d, a ^ c ^ d, b ^ c ^ d])), 2)


async def codewords():
    C = [cw(n) for n in range(16)]
    b, wrong, n = ModelBench(), 0, 0
    await A.setup(b)
    for c in range(256):
        near = [k for k in range(16) if bin(C[k] ^ c).count("1") <= 1]
        for w, sh in ((c << 8 | C[6], 4), (C[9] << 8 | c, 0)):
            await b.flag_clr(255)
            g, f = (await A.correct(b, [w]))[0], await b.flags()
            other = (g & 15) == 6 if sh else (g >> 4) == 9
            wrong += not (other and ((g >> sh & 15) == near[0] and f == 0 if near else f == 128))
            n += 1
    print(f"codewords: {n} checked, {wrong} wrong")


async def play(clk, dat, length):
    """Words engine 0 pushes, and its error flag, for edges at clk / dat."""
    b = ModelBench()
    await A.setup(b)
    s = [(sum(e <= t for e in clk) & 1) << 16 | (sum(e <= t for e in dat) & 1) << 17 for t in range(length)]
    rxcommon.Playback(s, 3 << 16).attach(b).start(10)
    out = []
    for _ in range(length // 50 + 10):
        await b.run(50)
        while (await b.status(0) >> 8) & 7:
            out.append(await b.pop(0))
    return out, await b.flags() & 1


async def spacing(after_fall):
    """d -> E(rror), S(ame frame), N(ew frame). Edge i + 1 comes d after edge i."""
    kinds, i = {}, 5 + after_fall
    for odd in (0, 1):                       # both phases of the 2-clock poll
        for d in list(range(34, 42)) + list(range(59, 67)) + list(range(145, 155)):
            clk = [100 + 50 * k + (odd if k == i - 1 else 0) for k in range(i)]
            clk += [clk[-1] + d + 50 * k for k in range(8 - i)]
            words, err = await play(clk, [], clk[-1] + 400)
            kinds[d] = kinds.get(d, "") + ("E" if err else "S" if words[-1] >> 4 == 0xFFF else "N")
    return kinds


async def main():
    await codewords()
    for name, af in (("low", True), ("high", False)):
        print(f"spacing, CLK {name}:", " ".join(f"{d}:{v}" for d, v in (await spacing(af)).items()))
    bad = []
    for u in range(-24, 25):                 # DAT is 1 from edge 3 + u to edge 4 + u, or its inverse
        for start in (100, 101):
            clk = [start + 50 * k for k in range(8)]
            w, _ = await play(clk, [clk[3] + u, clk[4] + u], clk[-1] + 300)
            if w[0] != (0x10 if u <= 0 else 0x08):
                bad.append(u)
    print("DAT edge offsets sampled differently from the spec:", sorted(set(bad)))


asyncio.run(main())
