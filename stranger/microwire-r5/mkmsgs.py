"""Write a MSGS.json for run_handin.py: python3 mkmsgs.py OUT.json SEED [N]"""
import json
import random
import sys


def bits(m):
    return 8 + (16 if "data" in m else 0) + (2 if m["cmd"] == "READ" else 0)


def gen(rng, n):
    out = [{"cmd": "EWEN"}]
    for _ in range(n - 1):
        c = rng.choice(["EWEN", "EWDS", "ERAL", "WRAL", "ERASE", "WRITE", "READ", "READ", "WRITE"])
        m = {"cmd": c}
        if c in ("ERASE", "WRITE", "READ"):
            m["addr"] = rng.choice([0, 63, rng.randrange(64)])
        if c in ("WRAL", "WRITE"):
            m["data"] = rng.choice([0, 65535, 0xAAAA, 0x5555, rng.randrange(65536)])
        if c == "READ":
            m["words"] = rng.randint(1, 4)
        out.append(m)
    return out


if __name__ == "__main__":
    rng = random.Random(int(sys.argv[2]))
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 12
    json.dump([{"msg": m, "bits": bits(m)} for m in gen(rng, n)], open(sys.argv[1], "w"), indent=0)
