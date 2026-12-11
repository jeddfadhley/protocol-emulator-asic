"""Print measured timings from a check.py --trace file (clock level lines)."""
import sys
from collections import Counter

ch = [tuple(map(int, l.split())) for l in open(sys.argv[1])]
lows = [(ch[i][0], ch[i + 1][0]) for i in range(len(ch) - 1) if ch[i][1] == 0]
print(len(lows), "low pulses (12*43=516)")
for k in range(12):
    r = lows[k * 43:(k + 1) * 43]
    print(f"reply {k}: start {r[0][0]}..{r[0][1]} Tgo {(r[1][0] - r[0][1]) / 50} us, "
          f"Trel {(r[1][1] - r[1][0]) / 50}, Treh {(r[2][0] - r[1][1]) / 50}, "
          f"TLOW {dict(Counter((q - p) / 50 for p, q in r[2:42]))}, Ten {(r[42][1] - r[42][0]) / 50}, "
          f"highs {dict(Counter((r[j + 1][0] - r[j][1]) / 50 for j in range(2, 42)))}")
