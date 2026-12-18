"""The cross-vendor-judged round's beacons (CROSSJUDGE-PREREG.md, "The draw", "Seed").

    python3 stranger/fetch_crossjudge_beacon.py when draw|seed <unix-time-of-push>   # round and time only
    python3 stranger/fetch_crossjudge_beacon.py draw <unix-time-of-prereg-push>
    python3 stranger/fetch_crossjudge_beacon.py seed <unix-time-of-rulings-push>

draw: the drand quicknet round published at the first 12:00:00 UTC that is
on or after Mon 21 Dec 2026 and at least 60 minutes after the
pre-registration push (round 35017012 for a push before 21 Dec 11:00 UTC).
seed: the round at the first whole UTC hour at least 60 minutes after the
hand-in rulings push. Round = (T - 1692803367) / 3 + 1.

Each waits for its round, fetches it from every relay, and needs the same
round, randomness and signature from at least two (any that answer must
agree). If they do not, it waits and tries again: no other round, time or
source stands in. Writes the 64 hex digits to stranger/beacon-crossjudge-draw.txt
or stranger/beacon-crossjudge.txt and every relay's answer to
stranger/results-crossjudge/. If the file exists, it does nothing.
The relays and the fetching are fetch_xvendor_beacon.py's.
"""
import calendar
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from fetch_xvendor_beacon import RELAYS, get, round_at  # noqa: E402

MARGIN = 3600
FIRST_DRAW = calendar.timegm((2026, 12, 21, 12, 0, 0))
RETRY_S = 300
OUT = {"draw": os.path.join(HERE, "beacon-crossjudge-draw.txt"),
       "seed": os.path.join(HERE, "beacon-crossjudge.txt")}
RESULTS = os.path.join(HERE, "results-crossjudge")


def utc(t):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t))


def draw_time(pushed):
    """The first 12:00:00 UTC on or after FIRST_DRAW and at least MARGIN after `pushed`."""
    t = FIRST_DRAW
    while t < int(pushed) + MARGIN:
        t += 86400
    return t


def seed_time(pushed):
    """The first whole UTC hour at least MARGIN seconds after `pushed`."""
    t = int(pushed) + MARGIN
    return t if t % 3600 == 0 else (t // 3600 + 1) * 3600


def when(kind, pushed):
    t = draw_time(pushed) if kind == "draw" else seed_time(pushed)
    return round_at(t), t


def agree(rnd):
    """[(relay, text)] that answered, and the agreed beacon or None."""
    got = []
    for relay in RELAYS:
        try:
            got.append((relay, get(relay, rnd)))
        except Exception as e:           # noqa: BLE001 - a relay that does not answer is not used
            print(f"{relay}: {e} (not used)", flush=True)
    keys = []
    for _, x in got:
        try:
            b = json.loads(x)
            keys.append((b["round"], b["randomness"], b["signature"]))
        except (ValueError, KeyError):
            keys.append(None)
    ok = len(keys) >= 2 and len(set(keys)) == 1 and keys[0] is not None and keys[0][0] == rnd
    return got, (keys[0] if ok else None)


def fetch(kind, pushed, sleep=time.sleep, now=time.time):
    out = OUT[kind]
    if os.path.exists(out):
        print(os.path.basename(out), "exists:", open(out).read().strip())
        return 0
    rnd, t = when(kind, pushed)
    print(f"{kind}: push {utc(pushed)}; round {rnd} at {utc(t)}", flush=True)
    while now() < t + 15:
        sleep(30)
    while True:
        got, key = agree(rnd)
        if key:
            break
        print(f"{utc(now())} round {rnd}: need two relays that agree "
              f"({len(got)} answered); waiting {RETRY_S} s", flush=True)
        sleep(RETRY_S)
    with open(out, "w") as f:
        f.write(key[1] + "\n")
    os.makedirs(RESULTS, exist_ok=True)
    for relay, x in got:
        name = relay.split("//")[1].replace(".", "_")
        with open(os.path.join(RESULTS, f"beacon-crossjudge-{kind}-{name}.json"), "w") as f:
            f.write(x)
    print(f"drand round {rnd}: {key[1]} (same on {len(got)} relays)")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "when" and a[1] in OUT:
        r, t = when(a[1], int(a[2]))
        print(r, utc(t))
    elif len(a) == 2 and a[0] in OUT:
        sys.exit(fetch(a[0], int(a[1])))
    else:
        sys.exit(__doc__)
