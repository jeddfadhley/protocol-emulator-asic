"""Write a test MSGS.json for run_handin.py: python3 genmsgs.py OUT.json [seed] [n]"""
import json
import random
import sys

r = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 1)
n = int(sys.argv[3]) if len(sys.argv) > 3 else 60
msgs = [
    [["M1", 221], ["M1", 54], ["MR", 254], ["MR", 90], ["MW", 90]],
    [["M1", 219], ["MR", 0x10], ["IR", 0xA5]],
    [["M1", 211], ["MR", 0x20], ["IW", 0x5A]],
    [["M1", 0xED], ["M1", 0xA2], ["IR", 0xFF]],
    [["M1", 0xED], ["M1", 0xB3], ["MR", 0x00], ["IW", 0x80]],
    [["M1", 0xCD], ["MR", 0x34], ["MR", 0x12], ["MW", 0x00], ["MW", 0x10]],
    [["M1", 0xFD], ["M1", 0xCB], ["MR", 0x05], ["M1", 0x06], ["MR", 0x7F], ["MW", 0xFE]],
    [["MW", 0xFF], ["IW", 0x00], ["IR", 0xFF], ["MW", 0x01], ["IW", 0xFF], ["MR", 0x00]],
]
for _ in range(n):
    k = r.randint(1, 6)
    msgs.append([[r.choice(["M1", "MR", "MW", "IR", "IW"]), r.randrange(256)] for _ in range(k)])
msgs.append([["M1", 0]])
json.dump([{"msg": m, "bits": 11 * len(m)} for m in msgs], open(sys.argv[1], "w"))
