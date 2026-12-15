"""Print a run_handin.py trace clock by clock: show_trace.py TRACE FROM TO
(clocks relative to the first rising LCLK edge). LAD printed as LAD0..LAD3."""
import sys

rows = [(int(a), int(b, 16)) for a, b in (ln.split() for ln in open(sys.argv[1]))]
end = rows[-1][0] + 10
v, j, cur = [], 0, rows[0][1]
for n in range(end):
    while j < len(rows) and rows[j][0] <= n:
        cur = rows[j][1]
        j += 1
    v.append(cur)
first = next(i for i in range(1, end) if v[i] >> 9 & 1 and not v[i - 1] >> 9 & 1)
lo, hi = int(sys.argv[2]), int(sys.argv[3])
for n in range(max(1, first + lo), min(end, first + hi)):
    w = v[n]
    print(n, "C" if w >> 9 & 1 else "_", "F" if w >> 8 & 1 else "f",
          "".join(str(w >> k & 1) for k in range(4)),
          "<rise" if w >> 9 & 1 and not v[n - 1] >> 9 & 1 else "")
