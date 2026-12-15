"""Offline test only. Generate model inputs or verify run_tx.py pin traces.

Run from the repository root. See NOTES.md for commands.
"""

import argparse
import json
import random
from pathlib import Path


def cases():
    yield 3, [165]
    rng = random.Random(0xF16A)
    for length in range(15):
        for chan in range(16):
            if chan < 4:
                data = [[0], [255], [0x55], [0xAA]][chan] * length
            else:
                data = [rng.randrange(256) for _ in range(length)]
            yield chan, data
    # Exercise repeated transitions between empty and maximum-length frames.
    for chan in range(8):
        yield chan, []
        yield 15 - chan, [chan * 16 + n for n in range(14)]


def crc12(bits):
    r = 0x5A5
    for b in bits:
        feedback = (r >> 11) ^ int(b)
        r = (r << 1) & 0xFFF
        if feedback:
            r ^= 0x9A7
    return r


SYMBOL = {(1, 1): "00", (1, 2): "01", (2, 1): "10", (2, 2): "110",
          (3, 1): "1110", (3, 2): "1111"}
EXAMPLE = [0, 5, 6, 7, 8, 10, 12, 13, 14, 16, 18, 20, 21, 22, 24, 25,
           27, 29, 30, 32, 33, 34, 35, 37, 39, 41, 42, 43, 44, 48]


def decode(edges):
    # A stronger test than class windows and duration tolerance.
    widths = [b - a for a, b in zip(edges, edges[1:])]
    assert all(w % 50 == 0 for w in widths), widths
    units = [w // 50 for w in widths]
    assert units[:2] == [5, 1] and units[-1] == 4 and len(units) % 2 == 1
    words = [SYMBOL[h, g] for h, g in zip(units[2:-1:2], units[3:-1:2])]
    bits = "".join(words)
    chan, length = int(bits[:4], 2), int(bits[4:8], 2)
    size = 20 + 8 * length
    assert length <= 14 and len(bits) in (size, size + 1)
    assert bits[size:] in ("", "0")
    body = bits[:size - 12]
    assert crc12(body) == int(bits[size - 12:size], 2), bits
    data = [int(body[i:i + 8], 2) for i in range(8, len(body), 8)]
    if (chan, data) == (3, [165]):
        assert [t - edges[0] for t in edges] == [50 * t for t in EXAMPLE]
    return {"chan": chan, "data": data}, words, bits[size:]


def verify(items, changes, start, stop):
    level = None
    edges = []
    for t, pins in changes:
        if t <= start:
            level = pins & 1
        elif t < stop and pins & 1 != level:
            if not edges:
                assert level == 0 and t > start
            edges.append(t)
            level = pins & 1
    assert level == 0 and len(edges) % 2 == 0
    assert stop - (edges[-1] if edges else start) >= 1000

    first = 0
    seen, endings, gaps = set(), set(), set()
    decoded = []
    for i in range(1, len(edges), 2):
        if edges[i] - edges[i - 1] != 200:
            continue
        if first:
            gaps.add(edges[first] - edges[first - 1])
        msg, words, padding = decode(edges[first:i + 1])
        assert msg == items[len(decoded)]["msg"], (len(decoded), msg)
        decoded.append(msg)
        seen.update(words)
        endings.add((words[-1], bool(padding)))
        first = i + 1
    assert first == len(edges) and len(decoded) == len(items)
    assert all(1500 <= g <= 3000 for g in gaps), gaps
    print(len(decoded), "frames,", len(edges), "edges, all exact")
    print("Gaps", sorted(gaps), "symbols", sorted(seen))
    print("Final words (word, padded)", sorted(endings))
    print("Final low", stop - (edges[-1] if edges else start))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("messages", type=Path)
    parser.add_argument("--generate", action="store_true")
    parser.add_argument("--trace", type=Path)
    parser.add_argument("--start", type=int)
    parser.add_argument("--stop", type=int)
    args = parser.parse_args()
    if args.generate:
        items = [{"msg": {"chan": c, "data": d}, "bits": 4 + 8 * len(d)}
                 for c, d in cases()]
        args.messages.write_text(json.dumps(items))
    else:
        assert crc12("00000000") == 0x656 and crc12("0011000110100101") == 0xA34
        entries = (row.split() for row in args.trace.read_text().splitlines())
        changes = ((int(t), int(v, 16)) for t, v in entries)
        verify(json.loads(args.messages.read_text()), changes, args.start, args.stop)
