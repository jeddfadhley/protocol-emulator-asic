"""Draw the stranger test's protocols from a public random beacon.

    python3 stranger/draw.py            # test 1: fetches the committed drand round
    python3 stranger/draw.py <hex>      # or give the randomness by hand

    # test 2: its own round (ROUND2), and the pool minus test 1's draw
    python3 stranger/draw.py --round 34621612 --exclude-file stranger/drawn1.txt [<hex>]

    # receive round (RECEIVE-PREREG.md): its own round, a named pool file, 8 names
    python3 stranger/draw.py --round <R> --pool stranger/pool.txt --count 8 [<hex>]

The round was fixed in this file (test 1) or in stranger/README.md (test 2)
before it existed, so nobody (including us) could know or choose the draw.
Anyone can rerun this and get the same list. With no options the behaviour
is exactly that of test 1.
"""
import argparse
import hashlib
import json
import pathlib
import urllib.request

# drand "quicknet" (League of Entropy), round 34613812 = 2026-12-07 12:00:00 UTC
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
ROUND = 34613812
# test 2: round 34621612 = 2026-12-07 18:30:00 UTC (pre-registered in README.md)
ROUND2 = 34621612
COUNT = 10


def names_in(path):
    """The names in a file: one per line, '#' starts a comment."""
    text = pathlib.Path(path).read_text()
    return [l.split("#")[0].strip() for l in text.splitlines() if l.split("#")[0].strip()]


def pool(exclude=(), path=None):
    """pool.txt (or the pool file `path`), sorted, minus the names in `exclude`."""
    names = sorted(names_in(path or pathlib.Path(__file__).parent / "pool.txt"))
    if len(set(names)) != len(names):
        raise ValueError("a name is in the pool twice")
    unknown = set(exclude) - set(names)
    if unknown:
        raise ValueError(f"excluded names not in the pool: {sorted(unknown)}")
    return [n for n in names if n not in set(exclude)]


def draw(randomness, names, count=COUNT):
    names, picked = list(names), []
    if not 1 <= count <= len(names):
        raise ValueError(f"cannot draw {count} of {len(names)} names")
    for i in range(count):
        h = hashlib.sha256(f"{randomness}:{i}".encode()).hexdigest()
        picked.append(names.pop(int(h, 16) % len(names)))
    return picked


def fetch(rnd_round):
    url = f"https://api.drand.sh/{CHAIN}/public/{rnd_round}"
    return json.load(urllib.request.urlopen(url))["randomness"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("randomness", nargs="?", help="the round's randomness (hex); fetched if omitted")
    ap.add_argument("--round", type=int, default=ROUND, help=f"drand quicknet round (default {ROUND})")
    ap.add_argument("--exclude-file", help="names to leave out of the pool (one per line)")
    ap.add_argument("--count", type=int, default=COUNT, help=f"how many names to draw (default {COUNT})")
    ap.add_argument("--pool", help="the pool file, one name per line (default stranger/pool.txt)")
    a = ap.parse_args()
    exclude = names_in(a.exclude_file) if a.exclude_file else ()
    rnd = a.randomness or fetch(a.round)
    print(f"drand round {a.round}: {rnd}")
    for n, name in enumerate(draw(rnd.lower(), pool(exclude, a.pool), a.count), 1):
        print(f"{n:2}. {name}")
