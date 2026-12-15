"""The cross-vendor round's seeds (XVENDOR-PREREG.md, "Seed").

    python3 stranger/fetch_xvendor_beacon.py round <unix-time>   # the seed round for a review push
    python3 stranger/fetch_xvendor_beacon.py fetch <a|b> <unix-time-of-review-push>

Each phase's seed is the drand quicknet round published at the first whole
UTC hour that is at least 60 minutes after that phase's hand-in review is
pushed: round = (T - 1692803367) / 3 + 1 (genesis 1692803367, period 3 s).
`fetch` waits for it, fetches it from api.drand.sh and the other relays,
requires the same round, randomness and signature from at least two (any
that answer must agree), and writes the 64 hex digits to
stranger/beacon-xvendor-<phase>.txt and the answers to
stranger/results-xvendor-<phase>/. If the file exists, it does nothing.
The fetching is fetch_receive_beacon.py's, unchanged but for the round.
"""
import json
import os
import sys
import time
import urllib.request

GENESIS, PERIOD = 1692803367, 3
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
RELAYS = ["https://api.drand.sh", "https://drand.cloudflare.com", "https://api2.drand.sh",
          "https://api3.drand.sh"]
HERE = os.path.dirname(os.path.abspath(__file__))
MARGIN = 3600


def seed_time(pushed):
    """The first whole UTC hour at least MARGIN seconds after `pushed`."""
    t = int(pushed) + MARGIN
    return t if t % 3600 == 0 else (t // 3600 + 1) * 3600


def round_at(t):
    assert (t - GENESIS) % PERIOD == 0, "not a round boundary"
    return (t - GENESIS) // PERIOD + 1


def get(relay, rnd):
    req = urllib.request.Request(f"{relay}/{CHAIN}/public/{rnd}", headers={"User-Agent": "curl/8.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode()


def fetch(phase, pushed):
    out = os.path.join(HERE, f"beacon-xvendor-{phase}.txt")
    outdir = os.path.join(HERE, f"results-xvendor-{phase}")
    if os.path.exists(out):
        print(os.path.basename(out), "exists:", open(out).read().strip())
        return 0
    t = seed_time(pushed)
    rnd = round_at(t)
    print(f"phase {phase}: review pushed {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(pushed))}; "
          f"seed round {rnd} at {time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))}", flush=True)
    while time.time() < t + 15:
        time.sleep(30)
    deadline = time.time() + 5.5 * 3600
    while True:
        try:
            first = get(RELAYS[0], rnd)
            break
        except Exception as e:
            if time.time() > deadline:
                print("round not published in time:", e)
                return 1
            print(time.strftime("%H:%M:%S"), "not yet:", e, flush=True)
            time.sleep(60)
    texts, used = [first], [RELAYS[0]]
    for relay in RELAYS[1:]:
        try:
            texts.append(get(relay, rnd))
            used.append(relay)
        except Exception as e:
            print(f"{relay}: {e} (not used)")
    beacons = [json.loads(x) for x in texts]
    keys = [(b["round"], b["randomness"], b["signature"]) for b in beacons]
    if len(keys) < 2 or len(set(keys)) != 1 or keys[0][0] != rnd:
        print("need two relays that agree:", used, keys)
        return 1
    with open(out, "w") as f:
        f.write(keys[0][1] + "\n")
    os.makedirs(outdir, exist_ok=True)
    for relay, x in zip(used, texts):
        name = relay.split("//")[1].replace(".", "_")
        with open(os.path.join(outdir, f"beacon-xvendor-{phase}-{name}.json"), "w") as f:
            f.write(x)
    print(f"drand round {rnd}: {keys[0][1]} (same on {', '.join(used)})")
    return 0


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 2 and a[0] == "round":
        t = seed_time(int(a[1]))
        print(round_at(t), time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t)))
    elif len(a) == 3 and a[0] == "fetch" and a[1] in ("a", "b"):
        sys.exit(fetch(a[1], int(a[2])))
    else:
        sys.exit(__doc__)
