"""Window-edge test: move one edge of message 1 to the last position the
spec decoder (gen.ref_decode) accepts and to the first it rejects, on each
side, and check that the firmware agrees (all 3 messages vs only message 0).

    python3 stranger/f11a/edgetest.py SEED COUNT
"""
import json
import os
import random
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.join(HERE, "..", "..")
sys.path.insert(0, HERE)
import gen  # noqa: E402

MSGS = [[1, 2, 3], [18, 197, 0, 255], [7]]


def samples_of(edges, end):
    s = [0] * end
    lvl = 0
    for a, b in zip(edges, edges[1:] + [end]):
        lvl ^= 1
        s[a:b] = [lvl] * (b - a)
    return s


def firmware(edges, end, tag):
    d = os.path.join(TOP, ".tmp", "edge" + tag)
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "SIGNAL.txt"), "w") as f:
        f.write("0 0\n")
        lvl = 0
        for e in edges:
            lvl ^= 1
            f.write(f"{e} {lvl << 16:x}\n")
        f.write(f"{end} 0\n")
    with open(os.path.join(d, "MSGS.json"), "w") as f:
        json.dump([{"msg": m, "bits": 8 * len(m)} for m in MSGS], f)
    out = subprocess.run([sys.executable, os.path.join(TOP, "stranger/kit/run_receive.py"), "f11a",
                          os.path.join(d, "SIGNAL.txt"), os.path.join(d, "MSGS.json")],
                         capture_output=True, text=True).stdout
    line = [ln for ln in out.splitlines() if ln.startswith("returned:")][0]
    return json.loads(line[len("returned:"):])


def main():
    seed, count = int(sys.argv[1]), int(sys.argv[2])
    rng = random.Random(seed)
    bad = 0
    for t in range(count):
        unit = rng.uniform(38, 168)
        edges, end = gen.make(MSGS, random.Random(rng.random()), unit=unit, rate=1, jitter=0,
                              gap=1500, lead=100, tail=500)
        n0 = len(gen.runs_units(MSGS[0])) + 1
        n1 = len(gen.runs_units(MSGS[1])) + 1
        j = rng.choice([1, 2, 3, 4, 5, 6, rng.randint(5, n1 - 2), n1 - 2, n1 - 1])
        idx = n0 + j
        for sign in (1, -1):
            last_ok = 0
            for dlt in range(1, 400):
                e2 = list(edges)
                e2[idx] += sign * dlt
                if not (e2[idx - 1] < e2[idx] < (e2[idx + 1] if idx + 1 < len(e2) else end)):
                    break
                got, err = gen.ref_decode(samples_of(e2, end))
                if err is None and got == MSGS:
                    last_ok = dlt
                else:
                    break
            for dlt, want in ((last_ok, MSGS), (last_ok + 1, MSGS[:1])):
                e2 = list(edges)
                e2[idx] += sign * dlt
                got_ref, _ = gen.ref_decode(samples_of(e2, end))
                if got_ref != want:
                    continue                  # e.g. CRC luck; skip
                got = firmware(e2, end, str(seed))
                ok = got == want
                bad += not ok
                S = edges[n0 + 4] - edges[n0]
                print(f"U={unit:7.2f} S={S} edge {j:2d} move {sign * dlt:+4d}: "
                      f"{'valid  ' if want == MSGS else 'invalid'} {'ok' if ok else 'MISMATCH ' + json.dumps(got)}")
    print("mismatches:", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
