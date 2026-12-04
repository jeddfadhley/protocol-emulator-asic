"""Draw the stranger test's protocols from a public random beacon.

    python3 stranger/draw.py            # fetches the committed drand round
    python3 stranger/draw.py <hex>      # or give the randomness by hand

The round was fixed in this file before it existed, so nobody (including us)
could know or choose the draw. Anyone can rerun this and get the same list.
"""
import hashlib
import json
import pathlib
import sys
import urllib.request

# drand "quicknet" (League of Entropy), round 34613812 = 2026-12-07 12:00:00 UTC
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
ROUND = 34613812
COUNT = 10


def pool():
    text = (pathlib.Path(__file__).parent / "pool.txt").read_text()
    return sorted(l.strip() for l in text.splitlines()
                  if l.strip() and not l.startswith("#"))


def draw(randomness, names):
    names, picked = list(names), []
    for i in range(COUNT):
        h = hashlib.sha256(f"{randomness}:{i}".encode()).hexdigest()
        picked.append(names.pop(int(h, 16) % len(names)))
    return picked


if __name__ == "__main__":
    if len(sys.argv) > 1:
        rnd = sys.argv[1]
    else:
        url = f"https://api.drand.sh/{CHAIN}/public/{ROUND}"
        rnd = json.load(urllib.request.urlopen(url))["randomness"]
    print(f"drand round {ROUND}: {rnd}")
    for n, name in enumerate(draw(rnd.lower(), pool()), 1):
        print(f"{n:2}. {name}")
