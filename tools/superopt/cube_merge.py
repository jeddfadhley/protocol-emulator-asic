"""Merge cube_search.py logs and check that the cubes cover the whole space.

    python3 tools/superopt/cube_merge.py <k> <depth> LOG [LOG ...]

Several cube_search runs (e.g. one forward, one --reverse) may each cover
part of the space. A top-level cube (opcodes of words 0..depth-1) counts as
covered when its own line says UNSAT, or when it was split and every one
of its 8 sub-cubes is covered (recursively). Prints the covered count and
exits 0 only when all opcode cubes are covered and no log reports FOUND.
Submitted-v5 logs can be combined with each other. A pipelined search
uses a distinct timing contract and requires matching logs.
"""

import itertools
import re
import sys

OPS = [0, 1, 2, 3, 4, 5, 7]
SPLIT_ORDER = ((7, 5), (4, 2), (12, 10))
LINE = re.compile(r"cube (\([0-9, ]+\))((?: w\d+\[\d+:\d+\]=\d+)*): (UNSAT|over budget|FOUND)")
FIELD = re.compile(r" w(\d+)\[(\d+):(\d+)\]=(\d+)")
HEADER = re.compile(r"^(\w+) k=(\d+) \[\w+\]: .*?opcodes of words 0\.\.(\d+)\)([^\n]*)", re.M)


def parse(paths, k, depth):
    unsat, split, found = set(), set(), []
    identities = set()
    for p in paths:
        with open(p, errors="replace") as stream:
            log = stream.read()
        headers = HEADER.findall(log)
        if not headers:
            raise ValueError(f"{p}: missing cube search header")
        for spec, words, last, details in headers:
            if (int(words), int(last) + 1) != (k, depth):
                raise ValueError(f"{p}: search size differs from requested k and depth")
            timing = "pipelined" if "timing=pipelined" in details else "submitted v5"
            identities.add((spec, timing))
        for m in LINE.finditer(log):
            ops = tuple(int(x) for x in m.group(1).strip("()").split(",") if x.strip())
            fields = tuple((int(a), int(b), int(c), int(d)) for a, b, c, d in FIELD.findall(m.group(2)))
            key = (ops, fields)
            if m.group(3) == "UNSAT":
                unsat.add(key)
            elif m.group(3) == "FOUND":
                found.append(key)
            else:
                split.add(key)
    if len(identities) != 1:
        raise ValueError("cube logs must use the same specification and timing contract")
    return unsat, split, found, identities.pop()


def children(cube, k):
    ops, fields = cube
    have = {(i, hi) for i, hi, lo, v in fields}
    for hi, lo in SPLIT_ORDER:
        for i in range(k):
            if (i, hi) not in have:
                return [(ops, fields + ((i, hi, lo, v),)) for v in range(8)]
    return None


def covered(cube, k, unsat, split):
    if cube in unsat:
        return True
    if cube in split:
        ch = children(cube, k)
        return ch is not None and all(covered(c, k, unsat, split) for c in ch)
    return False


def main():
    k, depth, paths = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3:]
    unsat, split, found, (spec, timing) = parse(paths, k, depth)
    opcodes = range(8) if k > 32 else OPS
    tops = [(ops, ()) for ops in itertools.product(opcodes, repeat=depth)]
    cov = [c for c in tops if covered(c, k, unsat, split)]
    missing = [c[0] for c in tops if c not in cov]
    print(f"{spec} ({timing}): {len(cov)}/{len(tops)} top-level cubes covered (UNSAT); {len(found)} FOUND")
    if missing:
        print(f"not covered ({len(missing)}): {missing[:12]}{' ...' if len(missing) > 12 else ''}")
    sys.exit(0 if not missing and not found else 1)


if __name__ == "__main__":
    main()
