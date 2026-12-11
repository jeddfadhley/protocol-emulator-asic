"""Write a random MSGS.json for run_handin.py: python3 genmsgs.py OUT SEED"""
import json
import random
import sys


def main(out, seed):
    r = random.Random(int(seed))

    def m(n):
        d = [r.randrange(256) for _ in range((n + 7) // 8)]
        if n % 8:
            d[-1] &= (0xFF << (8 - n % 8)) & 0xFF
        return {"msg": {"bits": n, "data": d}, "bits": n}
    L = [{"msg": {"bits": 10, "data": [0xA5, 0x40]}, "bits": 10}, m(1), m(16), m(17),
         m(4096), m(15), m(2), m(4096)]
    L += [m(r.randint(1, 300)) for _ in range(15)]
    json.dump(L, open(out, "w"))
    print(len(L), "messages,", sum(x["bits"] for x in L), "bits")


if __name__ == "__main__":
    main(*sys.argv[1:3])
