"""Write a MSGS.json for run_handin.py: edge cases plus random messages.

    python3 stranger/can/mkmsgs.py OUT.json [N_RANDOM] [SEED]
"""
import json
import random
import sys

sys.path.insert(0, __import__("os").path.dirname(__file__))
from check import frame_bits  # noqa: E402


def bits(m):
    return (29 if m["ext"] else 11) + 2 + 4 + 8 * len(m["data"])


def crc_tail_equal(m):
    b = frame_bits(m)
    return len(set(b[-5:])) == 1


def main():
    out = sys.argv[1]
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    rng = random.Random(int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    msgs = [
        {"ext": 0, "id": 0, "rtr": 0, "data": []},
        {"ext": 0, "id": 0x7EF, "rtr": 0, "data": [0xFF] * 8},
        {"ext": 0, "id": 0x000, "rtr": 0, "data": [0x00] * 8},
        {"ext": 1, "id": 0x1ABCDE5, "rtr": 0, "data": [0x00, 0xFF, 0x5A]},
        {"ext": 1, "id": 0, "rtr": 1, "data": []},
        {"ext": 1, "id": 0x1FBFFFFF, "rtr": 0, "data": [0xFF] * 8},
        {"ext": 0, "id": 0x555, "rtr": 1, "data": []},
        {"ext": 1, "id": 0x0003FFFF, "rtr": 0, "data": [0x0F, 0xF0]},
    ]
    # messages whose CRC ends in 5 equal bits (stuff bit after the CRC)
    found = 0
    while found < 4:
        ext = rng.randint(0, 1)
        m = {"ext": ext, "id": rng.randint(0, 0x1FBFFFFF if ext else 0x7EF), "rtr": 0,
             "data": [rng.randint(0, 255) for _ in range(rng.randint(0, 8))]}
        if crc_tail_equal(m):
            msgs.append(m)
            found += 1
    for _ in range(n):
        ext, rtr = rng.randint(0, 1), rng.randint(0, 1)
        ident = rng.randint(0, 0x1FBFFFFF if ext else 0x7EF)
        if ext and (ident >> 22) == 0x7F:
            ident &= ~(1 << 22)
        data = [] if rtr else [rng.choice([0, 255, rng.randint(0, 255)]) for _ in range(rng.randint(0, 8))]
        msgs.append({"ext": ext, "id": ident, "rtr": rtr, "data": data})
    json.dump([{"msg": m, "bits": bits(m)} for m in msgs], open(out, "w"))
    print(f"{out}: {len(msgs)} messages")


if __name__ == "__main__":
    main()
