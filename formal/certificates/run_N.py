#!/usr/bin/env python3
"""Per-program certificates (PRENOTE-N17-2026-12-16.md): one of the 17 programs
of formal/niall (9, harness gen.py) and formal/niall2 (8, harness gen2.py).

    cd formal && python3 certificates/run_N.py JOB --out OUT [--jobs 3]

Needs build/tt_x.v, build/tt_xh.v (NI_PAD_ONLY=none formal/ni_pad.sh) and, for
the niall2 programs, build/n2/ (python3 niall2/build.py); CERT_BIN, CAKE_LPR,
RIC3 (tools.sh), LRAT_ISA optional. Writes OUT/JOB/result.json.

For the program:
  1. the harness of record (gen.build or gen2.build, nothing dropped) must hash
     to the table (expected-N17.json);
  2. Yosys exports it to AIGER in the half-clock model, as niall/run.py builds
     its SMT-LIB2 (proc -norom), then the passes of export_aig.sh;
  3. rIC3 kind writes a witness (rIC3 is not trusted);
  4. check_cert.sh: Certifaiger, CaDiCaL LRAT, cake_lpr (pass criterion);
  5. covers: run.py's reachability covers (harness with -DNI_COVER, one step
     per clock on tt_x, every assertion off), each reached by rIC3 bmc and
     replayed by aigsim;
  6. controls: the program's own broken version `b_stuck` (chip b's engine-0
     program memory reads 0), plus the existing controls of formal/niall2
     assigned to it (mutant.py's five mutants: pdm_mic, spi_master; control.py's
     leak_tx: uart_tx). Each: a rIC3 counterexample that aigsim replays, and
     the program's witness rejected (Reset, Transition or Safety not UNSAT).
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
FORMAL = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(FORMAL, "niall"))
sys.path.insert(0, os.path.join(FORMAL, "niall2"))
os.environ.pop("NIALL_VARIANT", None)          # the harness of record has no variant
import gen, gen2, inv                                            # noqa: E402

N1 = ["dac", "dshot", "i2s", "irda_tx", "irda_tx_min", "sd_cmd", "uart_tx", "uart_tx_min", "ws2812"]
N2 = ["pdm_mic", "prbs_tx", "reflex", "spi_fast", "spi_master", "vga_sync", "vga_pixels", "vga_plasma"]
MUTANTS = {"pdm_mic": ["pc", "idle", "cfg"], "spi_master": ["pop", "annul"]}
LEAK = {"uart_tx": ["leak_tx"]}
B = os.environ.get("CERT_BIN", "")
RIC3 = os.environ.get("RIC3", "")
KIND_S = int(os.environ.get("N17_KIND_S", "3600"))     # rIC3 limit, main proof and each control
COVER_S = int(os.environ.get("N17_COVER_S", "3600"))   # rIC3 bmc limit, each cover

EXP = json.load(open(os.path.join(HERE, "expected-N17.json")))
PASSES = ("flatten; async2sync; chformal -assume -early; chformal -cover -remove; opt_clean; "
          "formalff -clk2ff -ff2anyinit; setundef -undriven -anyseq; memory_map; opt -fast; techmap; opt -fast; "
          "dffunmap; abc -g AND; opt_clean; aigmap; opt_clean; stat")


def sha(path_or_text, text=False):
    h = hashlib.sha256()
    h.update(path_or_text.encode() if text else open(path_or_text, "rb").read())
    return h.hexdigest()


def run(cmd, log, timeout=None, env=None, cwd=FORMAL):
    t0 = time.monotonic()
    with open(log, "w") as f:
        try:
            rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, cwd=cwd,
                                env=env).returncode
        except subprocess.TimeoutExpired:
            rc = "TIMEOUT"
    return rc, round(time.monotonic() - t0, 1)


def harness(job, variant=None):
    """(text, build dir) of the harness of record, or of a control's variant."""
    if variant is None:
        if job in N1:
            return gen.build(job, [])[0], "build"
        return gen2.build(job, [])[0], "build/n2"
    if variant in ("pc", "idle", "cfg", "pop", "annul"):
        import mutant
        mutant._cur = variant
        orig = inv.invariants
        inv.invariants = mutant._invariants
        try:
            return gen2.build(mutant.MUTANTS[variant][0], [])[0], "build/n2"
        finally:
            inv.invariants = orig
    if variant == "leak_tx":
        import control                                           # patches gen.load and jobs.JOBS
        return gen2.build("leak_tx", [])[0], "build/n2"
    raise ValueError(variant)


def export(text, bdir, d, half=True, defines=""):
    """Harness text -> d/model.aig, d/model.aag, d/model1.aig (single bad)."""
    os.makedirs(d, exist_ok=True)
    hv = os.path.join(d, "harness.v")
    open(hv, "w").write(text)
    net = f"{bdir}/tt_xh.v" if half else f"{bdir}/tt_x.v"
    defs = ("-DNI_HALF -DNI_XH " if half else "") + defines
    script = (f"read_verilog -formal {net}; read_verilog -formal -I. -I{bdir} {defs} ni_pad_lib.v {hv}; "
              f"hierarchy -top ni_prog; proc -norom; prep -top ni_prog; {PASSES}; "
              f"write_aiger -zinit {d}/model.aig")
    rc, s = run(["yosys", "-p", script], os.path.join(d, "export.log"))
    if rc != 0 or not os.path.exists(f"{d}/model.aig"):
        raise RuntimeError(f"export failed ({rc}): {d}/export.log")
    subprocess.run([f"{B}/aigtoaig", f"{d}/model.aig", f"{d}/model.aag"], check=True)
    return s


def single(d, only=None, name="model1"):
    args = [sys.executable, os.path.join(HERE, "merge_bads.py"), f"{d}/model.aag", f"{d}/{name}.aag"]
    if only is not None:
        args += ["--only", str(only)]
    subprocess.run(args, check=True, capture_output=True)
    subprocess.run([f"{B}/aigtoaig", f"{d}/{name}.aag", f"{d}/{name}.aig"], check=True)
    return f"{d}/{name}.aig"


def header(aag):
    return list(map(int, open(aag).readline().split()[1:]))


def ric3(engine, model, cert, log, limit):
    rc, s = run([RIC3, "check", "--ui", "false", "--cert", cert, model, engine, "--time-limit", str(limit)], log,
                timeout=limit + 300)
    txt = open(log, errors="replace").read()
    m = re.findall(r"^(SAT|UNSAT|UNKNOWN)\(p0\)", txt, re.M)
    bound = re.findall(r"at bound (\d+)", txt)
    return (m[0] if m else f"no verdict (rc {rc})"), s, (int(bound[-1]) if bound else None)


def replay(model, trace):
    return subprocess.run([f"{B}/aigsim", "-c", model, trace], capture_output=True).returncode == 0


def check_cert(model, witness, out, queries=None):
    env = dict(os.environ)
    if queries:
        env["QUERIES"] = queries
    rc, s = run(["sh", os.path.join(HERE, "check_cert.sh"), model, witness, out], out + ".log", env=env)
    return rc == 0, s


def covers(job, out, tb):
    """run.py's reachability covers, on the half-clock model the certificate uses."""
    text, bdir = tb
    text = re.sub(r"\bassert \(", "if (1'b0) assert (", text)
    head, sep, tail = text.partition("`ifdef NI_COVER")
    tail, n = re.subn(r"\bcover \((.*?)\);", lambda m: f"assert (!({m.group(1)}));", tail, flags=re.S)
    d = os.path.join(out, "covers")
    export(head + sep + tail, bdir, d, half=True, defines="-DNI_COVER")
    nb = header(f"{d}/model.aag")[5]
    rows = []
    if nb != n:
        return {"covers": n, "bads": nb, "reached": 0, "error": "bad count differs from cover count", "rows": rows}

    def one(i):
        c = os.path.join(d, f"c{i}")
        os.makedirs(c, exist_ok=True)
        shutil.copy(f"{d}/model.aag", f"{c}/model.aag")
        m = single(c, only=i)
        v, s, b = ric3("bmc", m, f"{c}/trace.txt", f"{c}/ric3.log", COVER_S)
        ok = v == "SAT" and replay(m, f"{c}/trace.txt")
        return {"cover": i, "ric3": v, "seconds": s, "replayed": ok}
    with ThreadPoolExecutor(2) as ex:
        rows = list(ex.map(one, range(n)))
    return {"covers": n, "bads": nb, "reached": sum(r["replayed"] for r in rows), "rows": rows}


def control_text(job, name):
    """The control's harness (built before any thread starts: the mutants patch inv)."""
    if name == "b_stuck":
        text, bdir = harness(job)
        new = text.replace("rom0(fq0_b)", "16'h0000", 1)
        return (None if new == text else new), bdir
    return harness(job, name)


def control(job, name, out, witness, text, bdir):
    d = os.path.join(out, "ctl", name)
    row = {"control": name, "verdict": "ERROR"}
    try:
        if text is None:
            row["why"] = "edit did not apply"
            return row
        row["harness_sha256"] = sha(text, text=True)
        row["harness_of_record"] = row["harness_sha256"] == EXP["controls"].get(f"{job}/{name}")
        export(text, bdir, d)
        m = single(d)
        v, s, b = ric3("kind", m, f"{d}/trace.txt", f"{d}/ric3.log", KIND_S)
        rep = v == "SAT" and replay(m, f"{d}/trace.txt")
        acc, _ = check_cert(f"{d}/model.aig", witness, os.path.join(d, "transplant"), "Reset Transition Safety")
        failed = re.findall(r"^(\w+): .*-> FAIL$", open(os.path.join(d, "transplant.log")).read(), re.M) \
            if os.path.exists(os.path.join(d, "transplant.log")) else []
        row.update({"ric3": v, "ric3_seconds": s, "trace_replayed": rep, "transplant_accepted": acc,
                    "transplant_failed_queries": failed})
        row["verdict"] = "COUNTEREXAMPLE" if (v == "SAT" and rep and not acc and row["harness_of_record"]) else \
            ("FAILED-CONTROL" if v == "UNSAT" else "NOT CAUGHT")
    except Exception as e:  # reported
        row["why"] = str(e)
    finally:
        for f in ("model.aag", "model1.aag"):
            p = os.path.join(d, f)
            if os.path.exists(p):
                os.remove(p)
        t = os.path.join(d, "transplant")
        if os.path.isdir(t):
            for f in os.listdir(t):
                if f.endswith((".cnf", ".lrat", ".aig")):
                    os.remove(os.path.join(t, f))
    return row


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job")
    ap.add_argument("--out", required=True)
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    job = a.job
    out = os.path.join(os.path.abspath(a.out), job)
    os.makedirs(out, exist_ok=True)
    t0 = time.monotonic()
    exp = EXP
    res = {"job": job, "family": "niall" if job in N1 else "niall2", "verdict": "FAIL", "checks": {}}
    ok = True

    text, bdir = harness(job)
    h = sha(text, text=True)
    res["harness_sha256"] = h
    res["checks"]["harness_of_record"] = h == exp["harness"][job]
    ok &= res["checks"]["harness_of_record"]

    res["export_seconds"] = export(text, bdir, os.path.join(out, "model"))
    md = os.path.join(out, "model")
    res["aiger_header"] = header(f"{md}/model.aag")
    m1 = single(md)
    witness = os.path.join(out, "witness.aig")
    v, s, b = ric3("kind", m1, witness, os.path.join(out, "ric3.log"), KIND_S)
    res["ric3"] = {"verdict": v, "seconds": s, "bound": b}
    ok &= v == "UNSAT"

    if v == "UNSAT":
        valid, s = check_cert(f"{md}/model.aig", witness, os.path.join(out, "check"))
        cj = json.load(open(os.path.join(out, "check", "cert.json")))
        res["check"] = {"valid": valid, "seconds": s, "detail": cj}
        ok &= valid and all(q["cake_lpr"] == "VERIFIED UNSAT" for q in cj["queries"])
        for f in os.listdir(os.path.join(out, "check")):
            if f.endswith((".lrat", ".cnf")):
                os.remove(os.path.join(out, "check", f))
        res["sha256"] = {"model.aig": sha(f"{md}/model.aig"), "witness.aig": sha(witness)}
    else:
        res["check"] = {"valid": False, "why": "no witness"}

    names = ["b_stuck"] + MUTANTS.get(job, []) + LEAK.get(job, [])
    texts = {n: control_text(job, n) for n in names}
    cov_text = harness(job)
    with ThreadPoolExecutor(a.jobs) as ex:
        fc = ex.submit(covers, job, out, cov_text)
        fctl = [ex.submit(control, job, n, out, witness, *texts[n]) for n in names] if os.path.exists(witness) else []
        res["covers"] = fc.result()
        res["controls"] = [f.result() for f in fctl] or [{"control": n, "verdict": "NOT RUN (no witness)"} for n in names]
    ok &= res["covers"]["reached"] == res["covers"]["covers"] and res["covers"]["covers"] > 0
    ok &= all(c["verdict"] == "COUNTEREXAMPLE" for c in res["controls"])
    for f in ("model.aag", "model1.aag"):
        p = os.path.join(md, f)
        if os.path.exists(p):
            os.remove(p)
    res["verdict"] = "PASS" if ok else "FAIL"
    res["wall_seconds"] = round(time.monotonic() - t0, 1)
    for k in ("GITHUB_RUN_ID", "GITHUB_SHA", "GITHUB_JOB"):
        if os.environ.get(k):
            res[k.lower()] = os.environ[k]
    json.dump(res, open(os.path.join(out, "result.json"), "w"), indent=1)
    print(f"== {job}: {res['verdict']}; rIC3 {v} bound {b}; certificate "
          f"{'valid' if res['check'].get('valid') else 'NOT valid'}; covers {res['covers']['reached']}/"
          f"{res['covers']['covers']}; controls "
          f"{sum(c['verdict'] == 'COUNTEREXAMPLE' for c in res['controls'])}/{len(res['controls'])}; "
          f"{res['wall_seconds']} s", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
