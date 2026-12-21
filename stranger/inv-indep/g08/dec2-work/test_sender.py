"""Run with python3 -B stranger/w4/g08/test_sender.py."""

from itertools import groupby, product
from random import Random

from dec2 import decode


def encode(x):
    codes = ""
    stretches = [[x[0]]]
    for previous, current in zip(x, x[1:]):
        code = {-1: "00", 0: "01", 1: "10"}.get(current - previous, "11")
        codes += code
        if code == "11":
            stretches.append([])
        stretches[-1].append(current)
    anchors = "".join(f"{part[0 if i % 2 == 0 else -1]:04b}"
                      for i, part in enumerate(stretches))
    return finish(codes + anchors)


def finish(payload):
    return payload + str(payload.count("1") % 2) + "1"


def levels(bits):
    return "1110" + "".join("10" if b == "0" else "01" for b in bits)


def wave(halves):
    return [int(h) for h in halves for _ in range(100)]


def send(*messages):
    samples = [0]*2000
    for message in messages:
        samples.extend(wave(levels(encode(message))))
        samples.extend([0]*2000)
    return samples


def check(samples, *messages):
    got, errors = decode(samples)
    assert not errors and got == list(messages), (messages, got, errors)


def reject(samples):
    got, errors = decode(samples)
    assert errors and not got, (len(samples), got, errors)


def run():
    example = [2, 3, 3, 11, 10, 9]
    bits = encode(example)
    assert bits == "10011100000010100111"
    s = send(example)
    assert len(s) == 168 * 50
    edges = [i for i, v in enumerate(s) if v != s[i-1]]
    assert edges[::2] == [50*t for t in (40,50,56,62,66,70,76,80,84,88,92,98,106,112,118,122,126)]
    assert edges[1::2] == [50*t for t in (46,54,58,64,68,74,78,82,86,90,94,102,110,114,120,124,128)]
    check([])
    check([0]*100)
    check(s, example)
    check(send([0]*6, [15]*6, [0,15]*3), [0]*6, [15]*6, [0,15]*3)
    for bad in (-1, 2, 0.5, None, "0"):
        reject(s + [bad])
    reject(None)
    reject(s[2000:])
    reject(s + [1]*300 + [0]*2000)
    reject(s + send([0]*6)[:2800])
    reject(s[:2100] + [0]*10 + s[2110:])
    reject(s[:2400] + s[2600:])
    reject(s[:2400] + [1]*100 + s[2400:])
    body = s[2000:-2000]
    check([0] + body + [0]*1956, example)
    reject([0] + body + [0]*1955)
    check([0] + body + [0]*1956 + body + [0]*8000, example, example)
    reject([0] + body + [0]*1955 + body + [0]*8000)
    for i, bit in enumerate(bits):
        flipped = bits[:i] + str(1 - int(bit)) + bits[i+1:]
        reject(s + wave(levels(flipped)) + [0]*2000)
    invalid = [
        bits[:-1], bits + "1",
        finish("00"*5 + "0000"),       # below range from left
        finish("10"*5 + "1111"),       # above range from left
        finish("11" + "10"*4 + "10100000"),  # below range from right
        finish("11" + "00"*4 + "00101111"),  # above range from right
        finish("11" + "01"*4 + "01000100"),  # cut for zero
        finish("11" + "01"*4 + "01000101"),  # cut for +1
        finish("11" + "01"*4 + "01000011"),  # cut for -1
        finish("11"*5 + "0000"),       # missing anchors
        finish("01"*5 + "00000000"),   # extra anchor
    ]
    for bad in invalid:
        reject(s + wave(levels(bad)) + [0]*2000)
    # Embed forbidden pairs 11 and 00 while preserving legal run lengths.
    bad_pairs = "1110" + "10" + "11" + "00" + "10" + levels(bits)[12:]
    reject([0] + wave(bad_pairs) + [0]*2000)

    bounds = {100: (94, 106), 200: (192, 208), 300: (290, 310)}
    runs = [(v, len(list(g))) for v, g in groupby(body)]
    assert runs[:2] == [(1, 300), (0, 200)]

    def timed(lengths):
        data = [0]
        for (level, _), n in zip(runs, lengths):
            data.extend([level]*n)
        return data + [0]*1956

    for offset in (0, 1):
        check(timed([bounds[n][(i+offset) % 2] for i, (_, n) in enumerate(runs)]), example)
    for i, (_, n) in enumerate(runs):
        lo, hi = bounds[n]
        for size in (lo-1, hi+1):
            lengths = [count for _, count in runs]
            lengths[i] = size
            reject(timed(lengths))

    # Construct a valid path for each possible sequence of difference codes.
    for codes in product(range(4), repeat=5):
        x = [6]
        for code in codes:
            if code == 3:
                x.append(11 if x[-1] <= 7 else 4)
            else:
                x.append(x[-1] + code - 1)
        assert encode(x)[:10] == "".join(f"{c:02b}" for c in codes)
        check(send(x), x)
    rng = Random(123)
    for _ in range(32):
        batch = [[rng.randrange(16) for _ in range(6)] for _ in range(64)]
        check(send(*batch), *batch)
    print("Trailheads OK (all 1024 code sequences, random readings, example, timing and damage)")


if __name__ == "__main__":
    run()
