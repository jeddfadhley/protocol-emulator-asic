"""Follow-up run of one program: formal/niall/run.py's Runner and rule (RULES.md),
unchanged, on the follow-up harness (gen2.py: gen.py's harness plus the h_n2_*
helper invariants of inv.py) and the netlist with the extra ports (build.py).

    cd formal && python3 niall2/build.py
    cd formal && python3 niall2/prove.py <job> --out OUT [--budget-min 300] [--cover-min 20]

Same solver flow, ladder, base case, induction step, dropping rule, claim-only
search and cover as run.py. A PASS means: BMC from reset to depth k with every
remaining assertion (claims, original helpers, added helpers) passed and
k-induction at depth k passed. Dropped helpers of either kind are listed in the
result. Results go to OUT/<job>.json; they do not replace docs/ni-all-results/."""
import argparse, json, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
FORMAL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(FORMAL, "niall"))
sys.path.insert(0, HERE)
import run as R                                                 # noqa: E402
import gen2                                                     # noqa: E402

R.gen = gen2          # Runner.harness calls gen.build


class Runner2(R.Runner):
    def smt2(self, tag, path, half, extra=""):
        d = "tt_xh" if half else "tt_x"
        defs = ("-DNI_HALF -DNI_XH " if half else "") + extra
        out = os.path.join(self.dir, f"{tag}.smt2")
        b = gen2.BUILD
        cmd = ["yosys", "-q", "-p",
               f"read_verilog -formal {b}/{d}.v; read_verilog -formal -I. -I{b} {defs} ni_pad_lib.v "
               f"{os.path.abspath(path)}; hierarchy -top ni_prog; proc -norom; prep -top ni_prog; async2sync; dffunmap; "
               f"write_smt2 -wires {os.path.abspath(out)}"]
        rc, dt = R.sh(cmd, os.path.join(self.dir, f"{tag}.yosys.log"), self.left())
        if rc != 0:
            raise RuntimeError(f"yosys failed ({rc}) for {tag}: see {tag}.yosys.log")
        return out


def ver(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True).stdout.strip().split("\n")[0]
    except OSError:
        return "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job"); ap.add_argument("--out", required=True)
    ap.add_argument("--budget-min", type=float, default=300)
    ap.add_argument("--cover-min", type=float, default=R.COVER_MIN)
    a = ap.parse_args()
    R.COVER_MIN = a.cover_min
    out = os.path.abspath(a.out)
    t0 = time.monotonic()
    r = Runner2(a.job, out, a.budget_min)
    try:
        res = r.run()
    except Exception as e:
        res = {"job": a.job, "verdict": "ERROR", "why": str(e), "steps": r.steps, "dropped_helpers": r.drop,
               "solver_seconds": round(r.solver_s, 1)}
    res["wall_seconds"] = round(time.monotonic() - t0, 1)
    _, meta = gen2.build(a.job, r.drop)
    res["method"] = "formal/niall2 follow-up: RULES.md run on the harness with added helper invariants"
    res["added_helpers_kept"] = meta["added_helpers"]
    res["invariant_groups"] = sorted(__import__("inv").GROUPS)
    res["tools"] = {"yosys": ver(["yosys", "-V"]), "yices": ver(["yices", "--version"])}
    res["ladder"] = list(R.LADDER)
    for k in ("GITHUB_RUN_ID", "GITHUB_SHA", "GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_JOB"):
        if os.environ.get(k):
            res[k.lower()] = os.environ[k]
    json.dump(res, open(os.path.join(out, f"{a.job}.json"), "w"), indent=1)
    for f in os.listdir(r.dir):
        if f.endswith(".smt2"):
            os.remove(os.path.join(r.dir, f))
    print(f"== {a.job}: {res['verdict']} ({res.get('why', '')}); k={res.get('k')}; "
          f"solver {res.get('solver_seconds')} s; cover {res.get('cover')}; dropped {res.get('dropped_helpers')}")
    return 0 if res["verdict"] in ("PASS", "FAIL", "UNKNOWN") else 1


if __name__ == "__main__":
    sys.exit(main())
