"""Generate local run_receive.py inputs. Run in the hand-in directory."""

import argparse
import json
import random
import zlib

CODES = [30, 9, 20, 21, 10, 11, 14, 15, 18, 19, 22, 23, 26, 27, 28, 29]
S1, S2, S3, R1, R2, EOP = 24, 17, 6, 7, 25, 13
SETS = {
    "SOP": (S1, S1, S1, S2),
    "SOP'": (S1, S1, S3, S3),
    "SOP''": (S1, S3, S1, S3),
    "SOP'_Debug": (S1, R2, R2, S3),
    "SOP''_Debug": (S1, R2, S3, S2),
    "Hard_Reset": (R1, R1, R1, R2),
    "Cable_Reset": (R1, S1, R1, S3),
}


def messages(mode, rng):
    if mode == "resets":
        for i in range(12):
            yield ("Hard_Reset" if i % 2 else "Cable_Reset"), None, []
        return
    if mode != "max":
        yield "SOP", 0x1082, [0x608148B5]
        yield "SOP", 0x1A1, []
        yield "Hard_Reset", None, []
        yield "SOP'", 0x0083, []
        yield "SOP'", 0x00A1, []
        yield "SOP''", 0x208F, [0x76543210, 0xFEDCBA98]
        yield "SOP''", 0x00A1, []
        yield "Cable_Reset", None, []
    for i in range(15 if mode == "max" else 7):
        n = 7 if mode == "max" else (i + 1) % 8
        header = (rng.getrandbits(16) & 0x8FFF) | (n << 12)
        data = [rng.getrandbits(32) for _ in range(n)]
        if n == 7:
            data[:4] = [0, 0xFFFFFFFF, 0xAAAAAAAA, 0x55555555]
            if i == 0:
                header = 0xFFFF
        yield ("SOP'_Debug" if i % 2 else "SOP''_Debug"), header, data


def bits(sop, header, data):
    codes = list(SETS[sop])
    if header is not None:
        body = header.to_bytes(2, "little") + b"".join(
            word.to_bytes(4, "little") for word in data)
        body += zlib.crc32(body).to_bytes(4, "little")
        for byte in body:
            codes.extend([CODES[byte & 15], CODES[byte >> 4]])
        codes.append(EOP)
    return [0, 1] * 32 + [(v >> k) & 1 for v in codes for k in range(5)]


def timing(mode, index, rng):
    if mode == "mixed" or mode == "resets":
        mode = ("fast", "slow", "nominal", "random", "up", "down")[index % 6]
    if mode == "random":
        rate = rng.uniform(270000, 330000)
        body = max(270000, min(330000, rate * rng.uniform(0.9975, 1.0025)))
        return rate, body, rng.randint(1250, 9750), "random"
    return {
        "nominal": (300000, 300000, 1250, "none"),
        "fast": (330000, 330000, 1250, "early"),
        "max": (330000, 330000, 1250, "random"),
        "slow": (270000, 270000, 9750, "late"),
        "up": (300000, 300750, 1250, "early"),
        "down": (300000, 299250, 9750, "late"),
    }[mode]


def generate(mode, seed):
    rng = random.Random(seed)
    items = []
    changes = [(0, 0)]
    for index, (sop, header, data) in enumerate(messages(mode, rng)):
        msg = dict(sop=sop, header=header, data=data)
        items.append(dict(msg=msg, bits=3 if header is None else 19 + 32 * len(data)))
        pre, body, gap, jitter = timing(mode, index, rng)
        t = rng.random()
        edges = []

        def edge(instant):
            if jitter == "random":
                delta = rng.uniform(-0.015, 0.015)
            elif jitter == "none":
                delta = 0
            else:
                delta = 0.015 if (len(edges) % 2 == 0) == (jitter == "late") else -0.015
            edges.append(round(instant + delta * ui))

        for k, b in enumerate(bits(sop, header, data)):
            ui = 50_000_000 / (pre if k < 64 else body)
            edge(t)
            if b:
                edge(t + ui / 2)
            t += ui
        # A reset "ends here" in the task. Test both interpretations.
        if header is not None or mode != "resets":
            edge(t)
        if len(edges) % 2:
            edge(t + ui / 2)
        # Translate all rounded edges equally to keep the actual gap exact.
        start = changes[-1][0] + (2250 if index == 0 else gap)
        for j, tick in enumerate(edges):
            changes.append((start + tick - edges[0], 0 if j % 2 else 1 << 16))
    changes.append((changes[-1][0] + 1, 0))
    with open(mode + ".txt", "w") as f:
        for tick, level in changes:
            print(tick, format(level, "x"), file=f)
    with open(mode + ".json", "w") as f:
        json.dump(items, f, indent=2)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["mixed", "fast", "slow", "nominal",
                                        "max", "random", "up", "down", "resets"])
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    generate(args.mode, args.seed)
