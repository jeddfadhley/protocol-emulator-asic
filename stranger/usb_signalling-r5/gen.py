"""Write test message files: python3 gen.py OUT.json SEED [N]"""
import json
import random
import sys

from check import crc16_usb

assert crc16_usb(b"123456789") == 0xB4C8 and crc16_usb(b"") == 0x0000

out, seed = sys.argv[1], int(sys.argv[2])
n = int(sys.argv[3]) if len(sys.argv) > 3 else 30
rng = random.Random(seed)
fixed = [
    {"pid": 0xB, "data": [0x12, 0xFF, 0x00]},
    {"pid": 0x3, "data": []},
    {"pid": 0xB, "data": []},
    {"pid": 0x2, "data": []},
    {"pid": 0xA, "data": []},
    {"pid": 0xE, "data": []},
    {"pid": 0x3, "data": [0xFF] * 8},
    {"pid": 0xB, "data": [0x7F, 0xFE, 0xFC, 0x3F, 0xFF, 0x01, 0x80, 0xFF]},
    {"pid": 0x3, "data": list(b"12345678")},
    {"pid": 0x3, "data": [0x3F]},     # six 1s then the CRC ...
]
msgs = fixed if seed == 0 else []
while len(msgs) < n:
    pid = rng.choice([0x3, 0xB, 0x2, 0xA, 0xE])
    if pid in (0x3, 0xB):
        k = rng.randint(0, 8)
        data = [rng.choice([0xFF, 0x00, rng.randrange(256)]) for _ in range(k)]
    else:
        data = []
    msgs.append({"pid": pid, "data": data})
json.dump([{"msg": m, "bits": 4 + 8 * len(m["data"])} for m in msgs], open(out, "w"))
