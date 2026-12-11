"""My own checker: decode a run_handin.py trace of pin 8 as Morse (TASK.md limits).

    python3 check.py MSGS.json TRACE.txt
"""
import json
import sys

from gen_pasm import MORSE

DOT, DASH, GAP_E, GAP_L, GAP_W = 600, 1800, 600, 1800, 4200


def within(v, nom):
    return abs(v - nom) <= nom * 0.05


def main(msgs_file, trace_file):
    msgs = [it["msg"] for it in json.load(open(msgs_file))]
    expect = " ".join(msgs)
    ch = []
    for line in open(trace_file):
        n, v = line.split()
        ch.append((int(n), int(v, 16) >> 8 & 1))
    errs = []
    if ch[0][1] != 0:
        errs.append("line not low at clock 0")
    edges = [(n, b) for i, (n, b) in enumerate(ch) if i == 0 or b != ch[i - 1][1]][1:]
    if edges and edges[-1][1] != 0:
        errs.append("line ends high")
    rev = {v: k for k, v in MORSE.items()}
    text, sym = [], ""
    widths = {}
    for (n0, b0), (n1, _) in zip(edges, edges[1:]):
        w = n1 - n0
        if b0 == 1:
            if within(w, DOT):
                sym += "."; widths.setdefault("dot", set()).add(w)
            elif within(w, DASH):
                sym += "-"; widths.setdefault("dash", set()).add(w)
            else:
                errs.append(f"bad key-down {w} at {n0}")
        else:
            if within(w, GAP_E):
                widths.setdefault("elem", set()).add(w); continue
            text.append(rev.get(sym, "#"))
            sym = ""
            if within(w, GAP_L):
                widths.setdefault("letter", set()).add(w)
            elif within(w, GAP_W):
                widths.setdefault("word", set()).add(w); text.append(" ")
            else:
                errs.append(f"bad key-up {w} at {n0}")
    if sym:
        text.append(rev.get(sym, "#"))
    got = "".join(text)
    print("widths:", {k: sorted(v) for k, v in widths.items()})
    print("first key-down at clock", edges[0][0] if edges else None,
          "last key-up at", edges[-1][0] if edges else None)
    if got != expect:
        errs.append(f"text mismatch:\n  got    {got!r}\n  expect {expect!r}")
    print("decoded:", repr(got))
    print("OK" if not errs else "FAIL:\n" + "\n".join(errs))
    return 0 if not errs else 1


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
