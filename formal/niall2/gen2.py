"""The follow-up harness: formal/niall/gen.py's harness for the same job, with
extra helper invariants (formal/niall2/PRENOTE.md). Nothing is assumed: every
added line is an assertion, so it is part of what a PASS proves.

    python3 formal/niall2/gen2.py <job> <out.v> [--drop a,b] [--meta out.json]

The claim assertions, the host model, the two chips and the original helpers are
gen.py's text, unchanged; this module only inserts named `h_n2_*` assertions and
includes the chip header with the extra ports (build/n2/ni_pad_chip2.vh)."""
import argparse, hashlib, json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "niall"))
sys.path.insert(0, HERE)
import gen                                                      # noqa: E402
import inv                                                      # noqa: E402

BUILD = "build/n2"


def build(job, drop=()):
    drop = set(drop)
    text, meta = gen.build(job, list(drop))
    extra_decl, extra = inv.invariants(job, meta)
    lines = text.split("\n")
    i = lines.index('`include "ni_pad_chip.vh"')
    lines[i] = '`include "ni_pad_chip2.vh"'
    # the first assertion block of gen.py: "  always @(*) begin / if (rst_n) begin"
    j = next(k for k, l in enumerate(lines) if l == "    if (rst_n) begin" and lines[k - 1] == "  always @(*) begin")
    ins = []
    for name, cond, guard in extra:
        assert name.startswith("h_n2_"), name
        if name in drop:
            continue
        stmt = f"assert ({cond});" if guard is None else f"if ({guard}) assert ({cond});"
        ins.append(f"      {stmt}  // {name}")
    lines[j + 1:j + 1] = ins
    lines[j - 1:j - 1] = extra_decl
    names = {}
    for n, l in enumerate(lines, 1):
        m = re.search(r"assert \(.*\);  // (\w+)$", l)
        if m:
            names[n] = m.group(1)
    old = set(meta["assert_lines"].values())
    assert old <= set(names.values()) and len(names) == len(old) + len(ins), "assertion bookkeeping"
    meta["assert_lines"] = names
    meta["added_helpers"] = [n for n, _, _ in extra if n not in drop]
    meta["dropped"] = sorted(drop)
    return "\n".join(lines), meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job"); ap.add_argument("out"); ap.add_argument("--drop", default=""); ap.add_argument("--meta")
    a = ap.parse_args()
    text, meta = build(a.job, [d for d in a.drop.split(",") if d])
    open(a.out, "w").write(text)
    meta["sha256"] = hashlib.sha256(text.encode()).hexdigest()
    if a.meta:
        json.dump(meta, open(a.meta, "w"), indent=1)
    print(f"{a.job}: {len(meta['assert_lines'])} assertions, {len(meta['added_helpers'])} added -> {a.out} "
          f"(sha256 {meta['sha256'][:12]})")


if __name__ == "__main__":
    main()
