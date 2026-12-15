"""List the a/b signal pairs that differ in a two-chip harness VCD (yosys-smtbmc --dump-vcd).

    python3 formal/niall/vcd_diff.py trace.vcd

For each time step (first, second and last are printed) the top-level a_<x>/b_<x> (and <x>_a/<x>_b)
pairs whose values differ: in an induction counterexample, the state the helpers fail to tie."""
import re
import sys


def main(path):
    ids, scope, vals, steps, cur, t = {}, [], {}, [], None, None
    for line in open(path, errors="replace"):
        s = line.split()
        if not s:
            continue
        if s[0] == "$scope":
            scope.append(s[2])
        elif s[0] == "$upscope":
            scope.pop()
        elif s[0] == "$var" and len(scope) == 1:
            ids.setdefault(s[3], []).append(s[4])
        elif s[0].startswith("#"):
            if t is not None:
                steps.append((t, dict(vals)))
            t = int(s[0][1:])
        elif s[0][0] in "01xz" and len(s) == 1:
            vals[s[0][1:]] = s[0][0]
        elif s[0][0] == "b" and len(s) == 2:
            vals[s[1]] = s[0][1:]
    if t is not None:
        steps.append((t, dict(vals)))
    names = {n: i for i, ns in ids.items() for n in ns}
    pairs = []
    for n in names:
        m = re.match(r"a_(.*)$", n) or re.match(r"(.*)_a$", n)
        if m:
            o = "b_" + m.group(1) if n.startswith("a_") else m.group(1) + "_b"
            if o in names:
                pairs.append((n, o))
    pick = sorted(set([0, 1, len(steps) - 1]) & set(range(len(steps))))
    print(f"{len(steps)} steps, {len(pairs)} a/b pairs")
    for k in pick:
        t, v = steps[k]
        diff = [(a, v.get(names[a]), v.get(names[b])) for a, b in sorted(pairs)
                if v.get(names[a]) != v.get(names[b])]
        print(f"== step {k} (#{t}): {len(diff)} differ")
        for a, x, y in diff:
            print(f"   {a}: a={x} b={y}")


if __name__ == "__main__":
    main(sys.argv[1])
