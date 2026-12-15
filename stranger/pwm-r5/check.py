"""My own checker of a pwm trace against TASK.md (not the judge).

    python3 stranger/pwm/check.py MSGS.json TRACE.txt
"""
import json
import sys
from fractions import Fraction


def main(msgs_path, trace_path):
    msgs = [it["msg"] for it in json.load(open(msgs_path))]
    changes = [(int(a), int(b, 16)) for a, b in (l.split() for l in open(trace_path))]
    end = changes[-1][0]
    lvl, edges = None, []
    for t, v in changes:
        b = v >> 8 & 1
        if lvl is None:
            if b:
                return fail("line high at start")
        elif b != lvl:
            edges.append((t, b))
        lvl = b
    if not edges or edges[0][1] != 1:
        return fail("no first rising edge")
    rises = [t for t, b in edges if b]
    falls = [t for t, b in edges if not b]
    if len(rises) != len(falls) + 1:
        return fail(f"{len(rises)} rises, {len(falls)} falls")
    expect = [m for m in msgs for _ in range(m["cycles"])]
    if len(rises) - 1 != len(expect):
        return fail(f"{len(rises)-1} periods, expected {len(expect)}")
    for i, m in enumerate(expect):
        r0, f, r1 = rises[i], falls[i], rises[i + 1]
        if not r0 < f < r1:
            return fail(f"period {i}: edge order")
        p, h = r1 - r0, f - r0
        if not 1786 <= p <= 2380:
            return fail(f"period {i}: {p} clocks")
        if Fraction(h, p) != Fraction(m["duty"], 100):
            return fail(f"period {i}: high {h}/{p}, duty {m['duty']}")
    if lvl != 1:
        return fail("line not high at end")
    print(f"OK: {len(expect)} periods, {len(msgs)} messages, last rise at {rises[-1]}, "
          f"high for {end - rises[-1]}+ clocks after; trace ends at {end}")
    return 0


def fail(why):
    print("FAIL:", why)
    return 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
