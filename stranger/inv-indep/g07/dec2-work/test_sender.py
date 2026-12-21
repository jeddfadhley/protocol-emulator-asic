"""Run with python3 -B stranger/w4/g07/test_sender.py."""

from itertools import groupby, product

from dec2 import decode


def encode(tile):
    pixels = [f"{row:04b}" for row in tile]
    rows = [r for r in range(4) if tile[r]]
    cols = [c for c in range(4) if any(line[c] == "1" for line in pixels)]
    bits = "".join("1" if i in flags else "0"
                   for flags in (rows, cols) for i in range(4))
    for r in rows:
        for c in cols:
            # Consult the original image's prefixes for implied pixels.
            if c == cols[-1] and "1" not in pixels[r][:c]:
                continue
            if r == rows[-1] and all(line[c] == "0" for line in pixels[:r]):
                continue
            bits += pixels[r][c]
    return bits + str(bits.count("1") % 2)


CELLS = {"0": [0]*50 + [1]*100 + [0]*50,
         "1": [2]*50 + [3]*100 + [2]*50}


def cells(bits):
    samples = []
    for b in bits:
        samples.extend(CELLS[b])
    return samples


def send(*tiles):
    samples = [0]*2000
    for tile in tiles:
        samples.extend(cells(encode(tile)))
        samples.extend([0]*2000)
    return samples


def check(samples, *tiles):
    got, errors = decode(samples)
    assert not errors and got == list(tiles), (tiles, got, errors)


def reject(samples):
    got, errors = decode(samples)
    assert errors and not got, (len(samples), got, errors)


def edges(samples, mask):
    return [i for i, v in enumerate(samples) if (v ^ samples[i-1]) & mask]


def run():
    empty = [0]*4
    example = [2, 0, 12, 0]
    full = [15]*4
    assert encode(example) == "101011100001"
    s = send(example)
    assert len(s) == 128 * 50
    assert edges(s, 1) == [50*t for t in range(41, 88, 2)]
    assert edges(s, 2) == [50*t for t in (40, 44, 48, 52, 56, 68, 84, 88)]
    check([])
    check([0]*100)
    check(s, example)
    check(send(empty, example, full), empty, example, full)
    for bad in (-1, 4, 257, 1.5, None, "1"):
        reject(s + [bad])
    reject(None)
    reject([0]*5 + [2]*50 + [0]*2000)
    reject([((v & 1) << 1) | (v >> 1) for v in s])
    reject(s[:2100] + [2] + s[2101:])
    reject(s[:2050] + [2]*100 + s[2150:])
    reject(s[:2050] + [1]*100 + s[2150:])
    reject(s + send(full)[:3000])
    reject(s + [1]*100 + [0]*2000)
    stream = encode(example)
    for i, bit in enumerate(stream):
        flipped = stream[:i] + str(1 - int(bit)) + stream[i+1:]
        reject(s + cells(flipped) + [0]*2000)
    for bits in ("0"*8, "0"*10, "100000001", "000010001",
                 encode(full)[:-2], encode(full) + "00"):
        reject([0] + cells(bits) + [0]*2000)

    # Trim the outer zero margins and set the *combined* gaps explicitly.
    cases = [empty, [0, 2, 12, 0], [8, 0, 0, 0], example]
    for tile in cases:
        bits = encode(tile)
        body = list(bytes(cells(bits)).strip(b"\0"))
        gap = 1956 + 49 * (bits[-1] == "0")
        check([0] + body + [0]*gap, tile)
        reject(body + [0]*gap)
        reject([0] + body + [0]*(gap-1))
        for other in cases:
            following = encode(other)
            n = gap + 49 * (following[0] == "0")
            tail = list(bytes(cells(following)).strip(b"\0")) + [0]*5000
            check([0] + body + [0]*n + tail, tile, other)
            reject([0] + body + [0]*(n-1) + tail)

    bounds = {50: (45, 55), 100: (94, 106)}
    runs = [(v, len(list(g))) for v, g in groupby(cells(encode(example)))]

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

    # Exercise every possible tile through the wire interface in batches.
    batch = []
    for tile in product(range(16), repeat=4):
        batch.append(list(tile))
        if len(batch) == 128:
            check(send(*batch), *batch)
            batch.clear()
    assert not batch
    print("Crosshatch OK (all 65536 tiles, example, timing and damage)")


if __name__ == "__main__":
    run()
