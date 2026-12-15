"""Min/max of every PS/2 timing quantity in a run_handin.py trace (us).

    python3 stranger/ps2/stats.py TRACE.txt
"""
import sys

ch = []
for line in open(sys.argv[1]):
    n, v = line.split()
    ch.append((int(n), int(v, 16)))
pc, pd = ch[0][1] & 1, ch[0][1] >> 1 & 1
e = []
for n, v in ch[1:]:
    c, d = v & 1, v >> 1 & 1
    if c != pc:
        e.append((n, "C", c))
    if d != pd:
        e.append((n, "D", d))
    pc, pd = c, d
S = {}


def add(k, v):
    S.setdefault(k, []).append(v / 50)


lr, lf, ld, in_frame, pulses = 0, None, None, False, 0
for n, l, v in e:
    if l == "C" and v == 0:
        if ld is not None:
            add("T1 data->fall", n - ld)
            ld = None
        if pulses > 0:
            add("period", n - lf)
            add("high (T4)", n - lr)
        lf = n
        pulses += 1
    elif l == "C":
        add("low (T3)", n - lf)
        lr = n
        if pulses == 11:
            in_frame, pulses = False, 0
    else:
        ld = n
        if in_frame:
            add("T2 rise->data", n - lr)
        else:
            add("idle high before start", n - lr)
            in_frame = True
for k, v in S.items():
    print(f"{k:24s} min {min(v):8.2f}  max {max(v):10.2f}  n {len(v)}")
