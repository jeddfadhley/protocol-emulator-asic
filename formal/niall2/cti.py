"""Counterexample-to-induction diagnosis for one formal/niall program.

    cd formal && python3 niall2/cti.py <job> --out OUT [-k 6] [--drop a,b] [--timeout 1200]

Builds the unchanged formal/niall harness (gen.build), runs only the induction
step at depth k with a VCD, and lists every register of chip a that differs
from the same register of chip b in the first step of the trace (the
unreachable start state the solver chose) and which assertions failed.
A diagnosis tool: it gives no verdict."""
import argparse, os, re, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
FORMAL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(FORMAL, "niall"))
sys.path.insert(0, HERE)


def parse_vcd(path):
    """-> {full name: [(time, value)]}"""
    ids, scope, vals, t = {}, [], {}, 0
    with open(path) as f:
        for line in f:
            s = line.split()
            if not s:
                continue
            if s[0] == "$scope":
                scope.append(s[2])
            elif s[0] == "$upscope":
                scope.pop()
            elif s[0] == "$var":
                ids.setdefault(s[3], []).append(".".join(scope + [s[4]]))
            elif s[0][0] == "#":
                t = int(s[0][1:])
            elif s[0][0] == "b" and len(s) == 2:
                for n in ids.get(s[1], ()):
                    vals.setdefault(n, []).append((t, s[0][1:]))
            elif s[0][0] in "01xz" and len(s) == 1:
                for n in ids.get(s[0][1:], ()):
                    vals.setdefault(n, []).append((t, s[0][0]))
    return vals


def at(series, t):
    v = None
    for tt, x in series:
        if tt <= t:
            v = x
    return v


def diff(vcd, show_all=False):
    vals = parse_vcd(vcd)
    times = sorted({t for s in vals.values() for t, _ in s})
    out = []
    for n in sorted(vals):
        m = re.match(r"(.*?)\bchip_a\.(.*)$", n)
        pairs = []
        if m:
            pairs.append((n, m.group(1) + "chip_b." + m.group(2)))
        m = re.match(r"(.*\.)a_(\w+)$", n)
        if m:
            pairs.append((n, m.group(1) + "b_" + m.group(2)))
        for a, b in pairs:
            if b not in vals:
                continue
            row = []
            for t in times:
                va, vb = at(vals[a], t), at(vals[b], t)
                row.append("=" if va == vb else "X")
            if "X" in row:
                va, vb = at(vals[a], times[0]), at(vals[b], times[0])
                out.append(("".join(row), a, va, vb))
    return times, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job"); ap.add_argument("--out", required=True)
    ap.add_argument("-k", type=int, default=6); ap.add_argument("--drop", default="")
    ap.add_argument("--timeout", type=int, default=1200)
    ap.add_argument("--gen", default="gen", help="generator module: gen (formal/niall) or gen2 (formal/niall2)")
    ap.add_argument("--only-state", action="store_true")
    a = ap.parse_args()
    gen = __import__(a.gen)
    d = os.path.join(os.path.abspath(a.out), a.job); os.makedirs(d, exist_ok=True)
    text, meta = gen.build(a.job, [x for x in a.drop.split(",") if x])
    tag = f"cti_k{a.k}"
    hv = os.path.join(d, tag + ".v"); open(hv, "w").write(text)
    smt = os.path.join(d, tag + ".smt2"); vcd = os.path.join(d, tag + ".vcd"); log = os.path.join(d, tag + ".log")
    tt = "tt_xh"; bd = getattr(gen, "BUILD", "build")
    subprocess.run(["yosys", "-q", "-p",
                    f"read_verilog -formal {bd}/{tt}.v; read_verilog -formal -I. -I{bd} -DNI_HALF -DNI_XH ni_pad_lib.v {hv}; "
                    f"hierarchy -top ni_prog; proc -norom; prep -top ni_prog; async2sync; dffunmap; write_smt2 -wires {smt}"],
                   cwd=FORMAL, check=True)
    t0 = time.monotonic()
    try:
        subprocess.run(["yosys-smtbmc", "--noprogress", "-s", "yices", "--presat", "-i", "-t", str(a.k), "--dump-vcd", vcd, smt],
                       cwd=FORMAL, stdout=open(log, "w"), stderr=subprocess.STDOUT, timeout=a.timeout)
    except subprocess.TimeoutExpired:
        print("TIMEOUT"); return
    txt = open(log).read()
    st = re.findall(r"Status: (\w+)", txt)
    print(f"{a.job} k={a.k}: {st[-1] if st else '?'} ({time.monotonic()-t0:.0f} s)")
    lines = sorted({int(x) for x in re.findall(r"Assert failed in \S+: \S*?\.v:(\d+)\.", txt)})
    al = meta["assert_lines"]
    print("failed:", [al.get(n) or al.get(str(n)) or n for n in lines])
    os.remove(smt)
    if os.path.exists(vcd):
        times, rows = diff(vcd)
        print(f"registers/wires that differ between chips (one column per VCD time, {len(times)} times):")
        for row, n, va, vb in rows:
            short = n.replace("ni_prog.", "")
            if a.only_state and not row.startswith("X"):
                continue
            print(f"  {row}  {short}  a={va} b={vb}")


if __name__ == "__main__":
    main()
