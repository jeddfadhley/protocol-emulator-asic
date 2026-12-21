"""Edges of all 256 bytes: where each falls after the start edge, and how long a 1 and a 0 last."""
import collections, json, sys
baud = int(sys.argv[2]); F = float(sys.argv[3]) if len(sys.argv) > 3 else 16e6; bit = F / baud
ev = [tuple(map(int, l.split())) for l in open(sys.argv[1]) if l.split() and all(x.isdigit() for x in l.split()) and len(l.split()) == 2]
fr = []; i = 0
while i < len(ev):
    c, v = ev[i]
    if v == 0 and (i == 0 or c - ev[i - 1][0] > 12 * bit):
        j = i
        while j + 1 < len(ev) and ev[j + 1][0] - c < 11 * bit: j += 1
        fr.append([(t - c, x) for t, x in ev[i:j + 1]]); i = j + 1
    else: i += 1
print("baud", baud, "ideal bit", round(bit, 2), "frames", len(fr)); assert len(fr) == 256
def expect(b):
    L = [0] + [(b >> k) & 1 for k in range(8)] + [1]
    return [k for k in range(10) if k == 0 or L[k] != L[k - 1]]
at = collections.defaultdict(lambda: collections.defaultdict(set)); rows = []
for b, f in enumerate(fr):
    ks = expect(b); assert len(ks) == len(f), (b, ks, f)
    for k, (t, v) in zip(ks, f):
        ones = bin(b & ((1 << max(k - 1, 0)) - 1)).count("1"); at[k][(ones, v)].add(t)
    rows.append([t for t, _ in f])
for k in sorted(at):
    ts = sorted({t for s in at[k].values() for t in s})
    print(f"slot {k}: {len(ts)} places, {ts[0]}..{ts[-1]} spread {ts[-1]-ts[0]}", {f"ones={o},to={v}": sorted(s) for (o, v), s in sorted(at[k].items())} if k in (2, 3, 8, 9) else "")
alls = {t for r in rows for t in r}
print("different edge places, all bytes:", len(alls))
bad = 0
for b, r in enumerate(rows):            # a perfect receiver looking mid-bit, from the start edge
    got = sum((sum(t <= bit * (k + 1.5) for t in r) % 2 == 0) << k for k in range(8)); bad += got != b
print("bytes a mid-bit reader gets wrong:", bad)
json.dump(rows, open(f"edges-{baud}{chr(45)+str(int(F/1e6)) if F != 16e6 else str()}.json", "w"))
