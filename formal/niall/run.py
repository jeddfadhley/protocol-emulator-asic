"""Run one program's certificate, by the rule in formal/niall/RULES.md.

    cd formal && python3 niall/run.py <job> --out OUT [--budget-min 300]

Needs build/tt_x.v and build/tt_xh.v (NI_PAD_ONLY=none formal/ni_pad.sh).
Writes OUT/<job>.json (the verdict and every solver step) and keeps the
harnesses, logs and any counterexample VCD in OUT/<job>/."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FORMAL = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import gen  # noqa: E402

LADDER = tuple(int(x) for x in os.environ.get("NIALL_LADDER", "6,12,24,48,96").split(","))  # half clocks
MAX_DROPS = 80                     # helper invariants dropped before giving up
COVER_MIN = 20                     # reachability cover, minutes (reported only)
FAILSEARCH_MIN = 40                # claim-only BMC when induction does not close, minutes
SOLVER = "yices"
IND_MIN = 30                       # one induction step, minutes at most
IND_DROP_FROM = 12                 # from this k, non-inductive helpers are dropped


def sh(cmd, log, timeout):
    t0 = time.monotonic()
    with open(log, "w") as f:
        try:
            p = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=max(1, timeout), cwd=FORMAL)
            rc = p.returncode
        except subprocess.TimeoutExpired:
            rc = "TIMEOUT"
    return rc, time.monotonic() - t0


def status(log):
    txt = open(log, errors="replace").read()
    m = re.findall(r"Status: (\w+)", txt)
    return (m[-1] if m else None), txt


class Runner:
    def __init__(self, job, out, budget_min):
        self.job, self.out = job, out
        self.dir = os.path.join(out, job)
        os.makedirs(self.dir, exist_ok=True)
        self.deadline = time.monotonic() + budget_min * 60
        self.steps = []
        self.drop = []
        self.ind_drops = []
        self.solver_s = 0.0

    def left(self, reserve_min=0):
        return self.deadline - reserve_min * 60 - time.monotonic()

    def harness(self, tag, drop):
        text, meta = gen.build(self.job, drop)
        path = os.path.join(self.dir, f"{tag}.v")
        with open(path, "w") as f:
            f.write(text)
        import hashlib
        meta["sha256"] = hashlib.sha256(text.encode()).hexdigest()
        return path, meta

    def smt2(self, tag, path, half, extra=""):
        # proc -norom: Yosys's proc_rom would turn the case tables (host script, program
        # words) into ROM memories, whose contents write_smt2 leaves free in the induction
        # step; the script's data flag then let the two chips take different config writes
        # (RULES.md, amendment 3). As logic, the tables are constants in every step.
        d = "tt_xh" if half else "tt_x"
        defs = ("-DNI_HALF -DNI_XH " if half else "") + extra
        out = os.path.join(self.dir, f"{tag}.smt2")
        cmd = ["yosys", "-q", "-p",
               f"read_verilog -formal build/{d}.v; read_verilog -formal -I. -Ibuild {defs} ni_pad_lib.v "
               f"{os.path.abspath(path)}; hierarchy -top ni_prog; proc -norom; prep -top ni_prog; async2sync; dffunmap; write_smt2 -wires {os.path.abspath(out)}"]
        rc, dt = sh(cmd, os.path.join(self.dir, f"{tag}.yosys.log"), self.left())
        if rc != 0:
            raise RuntimeError(f"yosys failed ({rc}) for {tag}: see {tag}.yosys.log")
        return out

    def smtbmc(self, tag, smt2, depth, mode, timeout):
        log = os.path.join(self.dir, f"{tag}.log")
        cmd = ["yosys-smtbmc", "--noprogress", "-s", SOLVER, "--presat", "-t", str(depth)]
        if mode == "ind":
            cmd.append("-i")
        elif mode == "cover":
            cmd.append("-c")
        if mode != "ind":
            cmd += ["--dump-vcd", os.path.join(self.dir, f"{tag}.vcd")]
        cmd.append(os.path.abspath(smt2))
        rc, dt = sh(cmd, log, timeout)
        self.solver_s += dt
        st, txt = status(log) if rc != "TIMEOUT" else ("TIMEOUT", open(log, errors="replace").read())
        lines = [int(x) for x in re.findall(r"Assert failed in \S+: \S*?\.v:(\d+)\.", txt)]
        files = re.findall(r"Assert failed in \S+: (\S*?\.v):\d+\.", txt)
        step = {"tag": tag, "mode": mode, "depth": depth, "status": st, "rc": rc, "seconds": round(dt, 1),
                "failed_lines": lines, "failed_files": sorted(set(os.path.basename(f) for f in files))}
        self.steps.append(step)
        print(f"  {tag}: {mode} depth {depth}: {st} ({dt:.0f} s)" + (f" failed lines {lines}" if lines else ""),
              flush=True)
        return step

    def run(self):
        res = {"job": self.job, "verdict": None, "k": None, "why": ""}
        path, meta = self.harness("h0", self.drop)
        res["engines"] = meta["engines"]
        res["script_writes"] = len(meta["script"])
        res["env_mask"] = meta["env_mask"]
        verdict = None
        if meta.get("witness"):
            return self.witness(res, meta)
        for k in LADDER:
            # base case: every assertion, BMC from reset to depth k
            while True:
                if self.left(COVER_MIN) <= 0:
                    break
                tag = f"k{k}_d{len(self.drop)}"
                path, meta = self.harness(tag, self.drop)
                smt = self.smt2(tag, path, half=True)
                st = self.smtbmc(f"{tag}.bmc", smt, k, "bmc", self.left(COVER_MIN))
                if st["status"] == "PASSED":
                    break
                if st["status"] == "TIMEOUT":
                    verdict = ("UNKNOWN", f"base case at depth {k} did not finish in the time limit")
                    break
                names = [meta["assert_lines"].get(str(n)) or meta["assert_lines"].get(n) for n in st["failed_lines"]]
                if st["status"] != "FAILED" or not names:
                    raise RuntimeError(f"unexpected solver result {st}")
                in_harness = all(os.path.basename(f) == os.path.basename(path) for f in st["failed_files"])
                claims = [n for n in names if not (in_harness and n and n.startswith("h_"))]
                if claims:
                    verdict = ("FAIL", f"counterexample from reset at depth {k}: {claims}")
                    res["cex_vcd"] = f"{self.job}/{tag}.bmc.vcd"
                    break
                self.drop += sorted(set(names))
                if len(self.drop) > MAX_DROPS:
                    verdict = ("UNKNOWN", f"over {MAX_DROPS} helper invariants false from reset")
                    break
            if verdict or self.left(COVER_MIN) <= 0:
                break
            # induction step; from k = 12 on, a helper that is not inductive (fails
            # the step while every claim assertion holds) is dropped and the step
            # retried at the same k. Base cases of a subset of assertions are implied
            # by the base case just proved, so they are not rerun.
            while True:
                st = self.smtbmc(f"{tag}.ind", smt, k, "ind", min(IND_MIN * 60, self.left(COVER_MIN)))
                if st["status"] != "FAILED" or k < IND_DROP_FROM:
                    break
                names = [meta["assert_lines"].get(str(n)) or meta["assert_lines"].get(n) for n in st["failed_lines"]]
                in_harness = all(os.path.basename(f) == os.path.basename(path) for f in st["failed_files"])
                if not names or not in_harness or not all(n and n.startswith("h_") for n in names):
                    break
                self.drop += sorted(set(names))
                self.ind_drops += sorted(set(names))
                if len(self.drop) > MAX_DROPS or self.left(COVER_MIN) <= 0:
                    break
                tag = f"k{k}_d{len(self.drop)}"
                path, meta = self.harness(tag, self.drop)
                smt = self.smt2(tag, path, half=True)
            if st["status"] == "PASSED":
                verdict = ("PASS", f"k-induction closed at depth {k} half clocks")
                res["k"] = k
                res["harness_sha256"] = meta["sha256"]
                res["harness"] = f"{self.job}/{tag}.v"
                break
            if len(self.drop) > MAX_DROPS:
                break
        if verdict is None:
            # induction did not close: look for a counterexample to the claim alone
            # (one step per clock, opportunities equal), within the declared time
            tag = "failsearch"
            helpers = [v for v in meta["assert_lines"].values() if v.startswith("h_")]
            path2, meta2 = self.harness(tag, self.drop + helpers)
            smt = self.smt2(tag, path2, half=False)
            depth = res["script_writes"] + 2 + 64
            st = self.smtbmc(f"{tag}.bmc", smt, depth, "bmc", min(FAILSEARCH_MIN * 60, self.left(COVER_MIN)))
            if st["status"] == "FAILED":
                verdict = ("FAIL", f"counterexample to the claim from reset (one step per clock, depth <= {depth})")
                res["cex_vcd"] = f"{self.job}/{tag}.bmc.vcd"
            else:
                verdict = ("UNKNOWN", "k-induction did not close within the ladder or the time limit; claim-only BMC "
                                      f"found no counterexample ({st['status']}, depth {depth} clocks)")
            res["harness_sha256"] = meta["sha256"]
            res["harness"] = f"{self.job}/{os.path.basename(path)}"
        res["verdict"], res["why"] = verdict
        res["dropped_helpers"] = self.drop
        res["dropped_not_inductive"] = self.ind_drops
        # reachability cover: the program runs and (where it can) data reaches a pad
        try:
            tag = "cover"
            allnames = [v for v in meta["assert_lines"].values()]
            pc, mc = self.harness(tag, allnames)
            smt = self.smt2(tag, pc, half=False, extra="-DNI_COVER")
            depth = res["script_writes"] + 2 + 200
            st = self.smtbmc(f"{tag}", smt, depth, "cover", min(COVER_MIN * 60, max(60, self.left())))
            res["cover"] = st["status"]
        except Exception as e:  # reported, not part of the verdict
            res["cover"] = f"error: {e}"
        res["solver_seconds"] = round(self.solver_s, 1)
        res["steps"] = self.steps
        return res


def _witness(self, res, meta):
    """Stretch (RULES.md): a flagged program. Claim-only BMC from reset, one
    step per clock: a counterexample is data that moves a pin opportunity."""
    helpers = [v for v in meta["assert_lines"].values() if v.startswith("h_")]
    path, m2 = self.harness("witness", helpers)
    smt = self.smt2("witness", path, half=False)
    depth = res["script_writes"] + 2 + WITNESS_CLOCKS
    st = self.smtbmc("witness.bmc", smt, depth, "bmc", min(WITNESS_MIN * 60, self.left()))
    if st["status"] == "FAILED":
        res["verdict"], res["why"] = "WITNESS", f"data moved a pin opportunity (claim-only BMC, depth <= {depth} clocks)"
        res["cex_vcd"] = f"{self.job}/witness.bmc.vcd"
    else:
        res["verdict"] = "NO WITNESS"
        res["why"] = f"no witness to depth {depth} clocks ({st['status']}): flagged with caution"
    res["harness_sha256"] = m2["sha256"]
    res["harness"] = f"{self.job}/witness.v"
    res["dropped_helpers"] = []
    res["solver_seconds"] = round(self.solver_s, 1)
    res["steps"] = self.steps
    return res


Runner.witness = _witness
WITNESS_CLOCKS = 120
WITNESS_MIN = 45


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--out", required=True)
    ap.add_argument("--budget-min", type=float, default=300)
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    t0 = time.monotonic()
    r = Runner(a.job, out, a.budget_min)
    try:
        res = r.run()
    except Exception as e:
        res = {"job": a.job, "verdict": "ERROR", "why": str(e), "steps": r.steps, "dropped_helpers": r.drop,
               "solver_seconds": round(r.solver_s, 1)}
    res["wall_seconds"] = round(time.monotonic() - t0, 1)
    for k in ("GITHUB_RUN_ID", "GITHUB_SHA", "GITHUB_SERVER_URL", "GITHUB_REPOSITORY", "GITHUB_JOB"):
        if os.environ.get(k):
            res[k.lower()] = os.environ[k]
    with open(os.path.join(out, f"{a.job}.json"), "w") as f:
        json.dump(res, f, indent=1)
    for f in os.listdir(r.dir):
        if f.endswith(".smt2"):
            os.remove(os.path.join(r.dir, f))
    print(f"== {a.job}: {res['verdict']} ({res.get('why', '')}); k={res.get('k')}; "
          f"solver {res.get('solver_seconds')} s; cover {res.get('cover')}")
    return 0 if res["verdict"] in ("PASS", "FAIL", "UNKNOWN", "WITNESS", "NO WITNESS") else 1


if __name__ == "__main__":
    sys.exit(main())
