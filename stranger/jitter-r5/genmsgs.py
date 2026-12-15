"""Write a MSGS.json for run_handin.py: python3 genmsgs.py OUT.json SEED [kind]
kind: small (P <= 5000), edge (extreme delays), big (includes 50000/500000)."""
import json
import random
import sys

PS = [10, 50, 500, 5000, 50000, 500000]


def msg(rng, P, n=None, edge=False):
    n = n or rng.randint(1, 8)
    hi = P // 2 - 1
    if edge:
        ds = [rng.choice([1, hi, 1, hi, rng.randint(1, hi)]) for _ in range(n)]
    else:
        ds = [rng.randint(1, hi) for _ in range(n)]
    return {"period": P, "delays": ds}


def main():
    out, seed = sys.argv[1], int(sys.argv[2])
    kind = sys.argv[3] if len(sys.argv) > 3 else "small"
    rng = random.Random(seed)
    ms = []
    if kind == "small":
        for _ in range(12):
            ms.append(msg(rng, rng.choice(PS[:4]), edge=rng.random() < 0.5))
    elif kind == "p10":
        for n in range(1, 9):
            ms.append(msg(rng, 10, n, edge=True))
        for n in range(1, 9):
            ms.append(msg(rng, 50, n, edge=True))
    elif kind == "big":
        ms.append(msg(rng, 500000, rng.randint(1, 3), edge=True))
        ms.append(msg(rng, 10, 3, edge=True))
        ms.append(msg(rng, 50000, rng.randint(1, 8), edge=True))
        ms.append(msg(rng, 500000, 2))
        ms.append(msg(rng, 50, 1))
    json.dump([{"msg": m, "bits": 20 * (1 + len(m["delays"]))} for m in ms], open(out, "w"))


if __name__ == "__main__":
    main()
