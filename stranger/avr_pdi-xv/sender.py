"""Generate SIGNAL.txt and MSGS.json beside this script for run_receive.py."""

import argparse
import json
import math
from pathlib import Path
import random


def messages(rng, case):
    """Cover every opcode, width, register and pointer mode."""
    def values(n, size):
        return [rng.getrandbits(8 * size) for _ in range(n)]

    def direct(op, a, d):
        return dict(op=op, asize=a, dsize=d, addr=rng.getrandbits(8 * a),
                    data=values(1, d))

    def ptr(op, p, d, n=0):
        return dict(op=op, ptr=p, dsize=d, data=values(n + 1, d))

    def repeat(d, n):
        return dict(op="REPEAT", dsize=d, data=[n])

    if case in ("LDS", "STS"):
        return [direct(case, a, d) for a in range(1, 5) for d in range(1, 5)]
    if case == "guards":
        return [msg for g in range(8) for msg in (
            dict(op="STCS", reg=2, data=[g]), ptr("LD", g % 3, 1 + g % 4))]
    if case == "short":
        return [dict(op="LDCS", reg=i % 3, data=[rng.getrandbits(8)])
                for i in range(12)]

    count = 1111 if case == "long" else 5
    return [
        dict(op="LDCS", reg=0, data=[0]),
        dict(op="STCS", reg=1, data=[0x59]),
        dict(op="KEY", data=[0x1289AB45CDD888FF]),
        dict(op="STCS", reg=2, data=[7]),
        direct("LDS", 1, 4),
        direct("STS", 4, 2),
        repeat(1, 0), ptr("ST", 2, 1),
        repeat(4, count), ptr("LD", 1, 1, count),
        direct("STS", 2, 1),
        repeat(3, 2), ptr("ST", 0, 3, 2),
        repeat(2, 1), ptr("LD", 2, 4, 1),
        direct("LDS", 3, 3),
        ptr("LD", 0, 2),
    ]


def encode(msg, guard, gap):
    op = msg["op"]
    cmd = {"LDS": 0x00, "LD": 0x20, "STS": 0x40, "ST": 0x60,
           "LDCS": 0x80, "REPEAT": 0xa0, "STCS": 0xc0, "KEY": 0xe0}[op]
    address = b""
    if "addr" in msg:
        address = msg["addr"].to_bytes(msg["asize"], "little")
        cmd |= (len(address) - 1) << 2
    if "dsize" in msg:
        cmd |= msg["dsize"] - 1
    cmd |= (msg.get("ptr", 0) << 2) | msg.get("reg", 0)
    size = msg.get("dsize", 8 if op == "KEY" else 1)
    data = b"".join(v.to_bytes(size, "little") for v in msg["data"])
    request = bytes([cmd]) + address
    reply = b""
    if op.startswith("LD"):
        reply = data
    else:
        request += data

    def frame(byte):
        bits = [(byte >> bit) & 1 for bit in range(8)]
        return [0] + bits + [sum(bits) % 2, 1, 1]

    wire = []
    for i, byte in enumerate(request):
        if i:
            wire += [1] * gap(0, 2)
        wire += frame(byte)
    if reply:
        wire += [1] * guard
        for byte in reply:
            wire += frame(byte)
    if op == "STCS" and msg["reg"] == 2:
        guard = max(2, 128 >> (data[0] & 7))
    return wire, guard, 8 * (len(request) + len(reply))


def generate(mode, seed, case):
    rng = random.Random(seed)
    msgs = messages(rng, case)

    def gap(lo, hi):
        if mode.startswith("fast"):
            return lo
        if mode.startswith("slow"):
            return hi
        return rng.randint(lo, hi)

    bits = [1] * gap(16, 24)
    guard = 128
    items = []
    for i, msg in enumerate(msgs):
        if i:
            bits += [1] * gap(0, 12)
        wire, guard, payload = encode(msg, guard, gap)
        bits += wire
        items.append({"msg": msg, "bits": payload})
    bits += [1] * gap(2, 12)

    # Build transitions in ns before sampling on the 20 ns grid.
    lines = [(0, 3)]
    ns = gap(20000, 40000)
    old = 1
    for bit in bits:
        if mode == "mixed":
            period = rng.randint(950, 1050)
            low = rng.uniform(0.4, 0.6)
            lag = rng.randint(0, 100)
        else:
            period = 864 if mode.startswith("fast") else 1167
            low = 0.4 if mode.endswith("late") else 0.6
            lag = 100 if mode.endswith("late") else 0
        if bit == old:
            lag = 0
        if math.ceil(ns / 20) < math.ceil((ns + lag) / 20):
            lines.append((ns, old << 1))
        lines.append((ns + lag, bit << 1))
        lines.append((ns + period * low, (bit << 1) | 1))
        ns += period
        old = bit
    lines.append((ns, 3))

    here = Path(__file__).resolve().parent
    with (here / "SIGNAL.txt").open("w") as f:
        for time, value in lines:
            f.write(f"{math.ceil(time / 20)} {value << 16:x}\n")
    (here / "MSGS.json").write_text(json.dumps(items, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("fast-late", "fast-early", "slow-late",
                                         "slow-early", "mixed"))
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--case", default="all",
                        choices=("all", "long", "LDS", "STS", "guards", "short"))
    args = parser.parse_args()
    generate(args.mode, args.seed, args.case)
