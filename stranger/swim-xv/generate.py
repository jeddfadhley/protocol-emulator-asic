"""Generate a local SWIM runner fixture. Run from the repository root."""

import argparse
import json
import random
from pathlib import Path


def messages(rng, stress):
    # The 255-byte read plus a one-byte read cover every byte value.
    items = [
        ("SRST", 0, []),
        ("WOTF", 0x007F80, [160]),
        ("ROTF", 0xFFFFFF, list(range(255))),
        ("SRST", 0, []),
        ("SRST", 0, []),
        ("ROTF", 0, [255]),
        ("WOTF", 0x010203, [0, 255, 0x55, 0xAA]),
    ]
    for i, n in enumerate([2, 7, 16, 31, 8]):
        if stress:
            n = 255
        data = [rng.randrange(256) for _ in range(n)]
        items.append(("WOTF" if i % 2 == 0 else "ROTF", rng.randrange(1 << 24), data))
    for cmd, addr, data in items:
        msg = {"cmd": cmd}
        if data:
            msg.update(addr=addr, data=data)
        yield {"msg": msg, "bits": 35 + 8 * len(data) if data else 3}


def signal(items, rng, mode):
    # All times in 50 MHz clocks. Quantize only after adding edge jitter.
    def choose(lo, hi):
        if mode == "fast":
            return lo
        if mode == "slow":
            return hi
        return rng.uniform(lo, hi)

    mhz = {"fast": 8.4, "slow": 7.6, "nominal": 8.0}.get(mode, rng.uniform(7.6, 8.4))
    target = 50 / mhz
    t = 100.25
    changes = [(0, 1)]

    def edge(level):
        if mode == "fast":      # stretch low, shrink the short high runs
            jitter = 0.5 if level else -0.5
        elif mode == "slow":    # shrink low
            jitter = -0.5 if level else 0.5
        else:
            jitter = rng.uniform(-0.5, 0.5)
        c = round(t + jitter)
        assert c > changes[-1][0] and level != changes[-1][1]
        changes.append((c, level))

    def pulse(low, total):
        nonlocal t
        edge(0)
        t += low
        edge(1)
        t += total - low

    entry = choose(50, 500) * 50
    pulse(entry, entry)
    for half in [25_000] * 4 + [12_500] * 4:
        t += half
        pulse(half, half)
    t += choose(1, 8) * 50
    pulse(128 * target, 128 * target)

    def bit(value, period):
        pulse((2 if value else 20) * period, 22 * period)

    def frame(value, width, from_target=False):
        nonlocal t
        tx, ack = (target, host) if from_target else (host, target)
        bit(from_target, tx)
        parity = 0
        for i in reversed(range(width)):
            b = (value >> i) & 1
            bit(b, tx)
            parity ^= b
        bit(parity, tx)
        t += choose(0, 2) * tx
        bit(1, ack)

    for item in items:
        msg = item["msg"]
        host = target / {"fast": 1.01, "slow": 0.99}.get(mode, rng.uniform(0.99, 1.01))
        t += choose(2, 10) * 50
        frame({"SRST": 0, "ROTF": 1, "WOTF": 2}[msg["cmd"]], 3)
        if msg["cmd"] != "SRST":
            for value in [len(msg["data"]), *msg["addr"].to_bytes(3, "big")]:
                t += choose(0, 2) * 50
                frame(value, 8)
            for value in msg["data"]:
                t += choose(0, 2) * 50
                frame(value, 8, msg["cmd"] == "ROTF")
    changes.append((round(t), 1))
    print(f"{mhz:.6f} MHz, {round(t)} clocks")
    return changes


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["fast", "slow", "nominal", "random"])
    parser.add_argument("--seed", type=int, default=47)
    parser.add_argument("--stress", action="store_true", help="force DMA ring wrap")
    args = parser.parse_args()
    random_source = random.Random(args.seed)
    expected = list(messages(random_source, args.stress))
    edges = signal(expected, random_source, args.mode)
    folder = Path(__file__).resolve().parent
    (folder / "signal.txt").write_text("".join(f"{c} {v << 16:x}\n" for c, v in edges))
    (folder / "messages.json").write_text(json.dumps(expected))
