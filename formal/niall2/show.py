"""Print chosen signals of a CTI VCD over time: python3 niall2/show.py file.vcd regex"""
import re, sys
sys.path.insert(0, __import__("os").path.dirname(__file__))
import cti
vals = cti.parse_vcd(sys.argv[1])
times = sorted({t for s in vals.values() for t, _ in s})
for n in sorted(vals):
    if re.search(sys.argv[2], n):
        row = [cti.at(vals[n], t) for t in times]
        row = [hex(int(v, 2))[2:] if v and set(v) <= set("01") else str(v) for v in row]
        print(f"{n.replace('ni_prog.', ''):50s}", " ".join(row))
