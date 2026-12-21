"""Which of the 256 bytes does a mid-bit receiver misread, for a receiver clock off by p per cent? Edges from report.py."""
import json, sys
rows = json.load(open(sys.argv[1])); bit = float(sys.argv[2]) / float(sys.argv[3])
def bad(p):
    T = bit * (1 + p / 100); out = []
    for b, r in enumerate(rows):
        lv = [(sum(t <= T * (k + .5) for t in r) % 2 == 0) for k in range(10)]
        if lv[0] or not lv[9] or sum(lv[k + 1] << k for k in range(8)) != b: out.append(b)
    return out
P = [x / 10 for x in range(-100, 101)]; n = {p: bad(p) for p in P}
print("MARGIN exact receiver misreads", len(n[0.0]), [hex(b) for b in n[0.0]][:20])
ok = [p for p in P if not n[p]]; print("MARGIN receiver offsets with no error:", (ok[0], ok[-1]) if ok else "none")
for p in (-5, -4, -3, -2, -1, 0, 1, 2, 3, 4, 5):
    b = n[float(p)]; z = [8 - bin(x).count("1") for x in b]
    print(f"MARGIN {p:+d}%: {len(b)} wrong" + (f", 0-bits in them {min(z)}..{max(z)}" if b else ""))
