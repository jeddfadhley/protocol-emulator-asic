"""Write a SQUISH stimulus and its messages for stranger/kit/run_receive.py."""

import json
import random
import sys
from pathlib import Path


def symbols(message):
    n = 12
    yield n
    for byte in message:
        for i in reversed(range(8)):
            n += 1 if byte & (1 << i) else -1
            yield n
            if n in (8, 16):
                n = 12
                yield n


def write(prefix, messages, spacings, idle=0, lead=1, tail=250):
    changes = [f"0 {idle << 16:x}"]
    clock = lead
    for delay in [0, *spacings] if messages else []:
        clock += delay
        idle ^= 1
        changes.append(f"{clock} {idle << 16:x}")
    changes.append(f"{clock + tail} {idle << 16:x}")
    Path(prefix + ".txt").write_text("\n".join(changes) + "\n")
    items = [dict(msg=m, bits=8 * len(m)) for m in messages]
    Path(prefix + ".json").write_text(json.dumps(items))


def generate(prefix, mode, seed):
    rng = random.Random(seed)
    messages = [[240], [180], [0], [255], [0x15] + [0x55] * 15,
                [0xea] + [0xaa] * 15, [0, 255] * 8, list(range(16))]
    messages.extend(rng.randbytes(n) for n in range(2, 16))
    messages = [list(m) for m in messages]
    if mode == "example":
        messages = messages[:2]
    elif mode == "still":
        messages = []
    elif mode == "all":
        messages = [list(range(i, i + 16)) for i in range(0, 256, 16)]
    elif mode == "dense":
        messages = [messages[4]] * 16
    elif mode == "short":
        messages = [[rng.randrange(256)] for _ in range(16)]
    elif mode == "long":
        messages = messages[:8]
    else:
        messages = messages[:2] + messages[8:]
    delays = []
    for i, msg in enumerate(messages):
        if i:
            if mode == "long":
                delays.append([249 + 65536, 65536, 65596, 250, 1600, 1700, 1800][i-1])
            else:
                delays.append(rng.randint(250, 1000) if mode == "random" else 250)
        for n in symbols(msg):
            jitter = {"example": 0, "fast": -1, "dense": -1, "slow": 1,
                      "alternate": 1 if len(delays) % 2 else -1}.get(mode, rng.randint(-1, 1))
            delays.append(5*n + jitter)
    write(prefix, messages, delays, idle=int(mode == "still" or seed % 2))


if __name__ == "__main__":
    generate(sys.argv[1], sys.argv[2], int(sys.argv[3]))
