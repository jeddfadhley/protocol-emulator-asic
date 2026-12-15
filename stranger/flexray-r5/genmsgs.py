"""Write a MSGS.json for run_handin.py: python3 genmsgs.py OUT.json SEED [N]"""
import json
import random
import sys


def gen(seed, n):
    r = random.Random(seed)
    slen = r.choice([0, 2, 8, 16, 254, r.randrange(0, 255, 2)])
    out = []
    for _ in range(n):
        dyn = r.random() < 0.5
        if dyn:
            m = dict(id=r.randint(1024, 2047), cycle=r.randint(0, 63), ppi=r.randint(0, 1), nfi=1,
                     sync=0, startup=0, dynamic=1, data=[r.randint(0, 255) for _ in range(r.randrange(0, 255, 2))])
        else:
            nfi = r.randint(0, 1)
            m = dict(id=r.randint(1, 1023), cycle=r.randint(0, 63), ppi=r.randint(0, 1), nfi=nfi,
                     sync=r.randint(0, 1), startup=r.randint(0, 1), dynamic=0,
                     data=[r.randint(0, 255) if nfi else 0 for _ in range(slen)])
        out.append({"msg": m, "bits": 8 * len(m["data"]) + 22})
    return out


if __name__ == "__main__":
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    json.dump(gen(int(sys.argv[2]), n), open(sys.argv[1], "w"))
