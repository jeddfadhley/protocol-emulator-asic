"""The receive round's seed (RECEIVE-PREREG.md): drand quicknet round 34731412 (2026-12-11 14:00:00 UTC).

    python3 stranger/fetch_receive_beacon.py [--late] [OUTDIR]
    python3 stranger/fetch_receive_beacon.py --draw [OUTDIR]   # the draw's round 34706812
                                    # (2026-12-10 17:30:00 UTC) -> beacon-receive-draw.txt

--late: round 34757812 (2026-12-12 12:00:00 UTC) instead, the fallback that
RECEIVE-PREREG.md fixes for the case that a programmer session is still
running at the first round's time.

round = (t - 1692803367) / 3 + 1 (quicknet genesis 1692803367, period 3 s):
(1796997600 - 1692803367) / 3 + 1 = 34731412; (1797076800 - 1692803367) / 3 + 1 = 34757812.

If stranger/beacon-receive.txt exists, does nothing. Otherwise waits until the
round is published (polling api.drand.sh once a minute, up to 5.5 hours),
fetches it from api.drand.sh and the other relays, requires the same round,
randomness and signature from at least two (any that answer must agree), and writes the 64 hex digits to
stranger/beacon-receive.txt and the responses to OUTDIR (for the record).
Fetch (identical to fetch_round5_beacon.py on branch stranger-round5 but for the round and names)."""
import json
import os
import sys
import time
import urllib.request

DRAW = "--draw" in sys.argv         # the draw's round (2026-12-10 17:30:00 UTC), not the seed
ROUND = 34706812 if DRAW else 34757812 if "--late" in sys.argv else 34731412
CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
RELAYS = ["https://api.drand.sh", "https://drand.cloudflare.com", "https://api2.drand.sh",
          "https://api3.drand.sh"]
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "beacon-receive-draw.txt" if DRAW else "beacon-receive.txt")


def get(relay):
    req = urllib.request.Request(f"{relay}/{CHAIN}/public/{ROUND}",
                                 headers={"User-Agent": "curl/8.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode()


def main(outdir):
    if os.path.exists(OUT):
        print(os.path.basename(OUT), "exists:", open(OUT).read().strip())
        return 0
    deadline = time.time() + 5.5 * 3600
    while True:
        try:
            first = get(RELAYS[0])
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
            texts.append(get(relay))
            used.append(relay)
        except Exception as e:
            print(f"{relay}: {e} (not used)")
    beacons = [json.loads(t) for t in texts]
    keys = [(b["round"], b["randomness"], b["signature"]) for b in beacons]
    if len(keys) < 2 or len(set(keys)) != 1 or keys[0][0] != ROUND:
        print("need two relays that agree:", used, keys)
        return 1
    with open(OUT, "w") as f:
        f.write(keys[0][1] + "\n")
    os.makedirs(outdir, exist_ok=True)
    for relay, t in zip(used, texts):
        name = relay.split("//")[1].replace(".", "_")
        with open(os.path.join(outdir, f"{os.path.basename(OUT)[:-4]}-{name}.json"), "w") as f:
            f.write(t)
    print(f"drand round {ROUND}: {keys[0][1]} (same on {', '.join(used)})")
    return 0


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a not in ("--late", "--draw")]
    sys.exit(main(args[0] if args else os.path.join(HERE, "results-receive")))
