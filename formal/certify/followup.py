#!/usr/bin/env python3
"""Declared follow-up for the ten NOT CERTIFIED programs of the counted
certify run 49759697511 (PRENOTE-FOLLOWUP-2026-12-17.md). The rule of that run
(RULES-2026-12-16.md) and its results are not changed; this is a second,
separate method, run on the same derived jobs.

    cd formal && python3 certify/followup.py JOB --out OUT

Needs build/n2 (python3 niall2/build.py), CERT_BIN, CAKE_LPR, RIC3
(formal/certificates/tools.sh), LRAT_ISA optional. Writes OUT/JOB/result.json.

For the program:
  1. pemu.certify derives the job exactly as in the counted run; the harness
     with the counted run's dropped helpers must hash to the counted run's
     harness_sha256 (the job of record);
  2. the claim harness: the same harness with every helper invariant dropped
     (helpers are asserted, never assumed, so dropping them only removes
     proof obligations); every claim_* assertion stays;
  3. Yosys exports it to AIGER in the half-clock model (proc -norom, the
     passes of formal/certificates/run_N.py);
  4. three rIC3 attempts side by side (each 4 hours at most; the first checked
     result stops the others; rIC3 is not trusted):
       ic3      (IC3/PDR: finds its own inductive invariant) on the claims;
       kind     (k-induction, no depth limit) on the claims;
       kind_rec k-induction on the counted run's own harness (its kept helpers
                asserted as well: they are proved, not assumed);
       UNSAT -> check_cert.sh (Certifaiger, CaDiCaL LRAT, cake_lpr): PROVED;
       SAT   -> the trace must replay in aigsim; a replayed trace on the claims
                alone is a counterexample (a finding); on kind_rec a SAT may
                be a false helper and is not counted;
  5. covers: the counted run's cover harness (every assertion dropped,
     -DNI_COVER: "the program moves a pad", and "data reaches a pad" where the
     program writes data to pins), on the half-clock model, each reached by
     rIC3 bmc and replayed by aigsim. A cover not reached is then given to rIC3
     ic3 to see whether it is unreachable (information);
  6. an output-enable cover, "the program changes an output enable", is also
     run (information; not a criterion).
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
FORMAL = os.path.dirname(HERE)
ROOT = os.path.dirname(FORMAL)
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, os.path.join(FORMAL, "certificates"))
from pemu import certify as C, timing as T                       # noqa: E402

B = os.environ.get("CERT_BIN", "")
RIC3 = os.environ.get("RIC3", "")
PROVE_S = int(os.environ.get("FU_PROVE_S", str(4 * 3600)))       # rIC3, each of the three attempts
COVER_S = int(os.environ.get("FU_COVER_S", str(2 * 3600)))       # rIC3 bmc, each cover
UNREACH_S = int(os.environ.get("FU_UNREACH_S", "3600"))          # rIC3 ic3 on a cover not reached
INFO_S = int(os.environ.get("FU_INFO_S", "1800"))                # the output-enable cover (information)
PASSES = ("flatten; async2sync; chformal -assume -early; chformal -cover -remove; opt_clean; "
          "formalff -clk2ff -ff2anyinit; setundef -undriven -anyseq; memory_map; opt -fast; techmap; opt -fast; "
          "dffunmap; abc -g AND; opt_clean; aigmap; opt_clean; stat")

PROGRAMS = {
    "stranger_em4100_r5_em4100": "stranger/em4100-r5/em4100.pasm",
    "stranger_f07a_inv_claude_tx_wire_p": "stranger/f07a-inv-claude/tx_wire_p.pasm",
    "stranger_f07a_inv_claude_tx_wire_q": "stranger/f07a-inv-claude/tx_wire_q.pasm",
    "stranger_usb_power_delivery_pd_bmc": "stranger/usb_power_delivery/pd_bmc.pasm",
    "stranger_usb_power_delivery_r5_bmc": "stranger/usb_power_delivery-r5/bmc.pasm",
    "stranger_am230x_am230x_ctrl": "stranger/am230x/am230x_ctrl.pasm",
    "stranger_dcf77_dcf77_tx": "stranger/dcf77/dcf77_tx.pasm",
    "stranger_swim_swim_entry": "stranger/swim/swim_entry.pasm",
    "stranger_ps2_r5_ps2_dev_tx": "stranger/ps2-r5/ps2_dev_tx.pasm",
    "stranger_flexray_r5_flexray_hcrc": "stranger/flexray-r5/flexray_hcrc.pasm",
}


def sha(path_or_text, text=False):
    return hashlib.sha256(path_or_text.encode() if text else open(path_or_text, "rb").read()).hexdigest()


def run(cmd, log, timeout=None, env=None, cwd=FORMAL):
    t0 = time.monotonic()
    with open(log, "w") as f:
        try:
            rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, cwd=cwd,
                                env=env).returncode
        except subprocess.TimeoutExpired:
            rc = "TIMEOUT"
    return rc, round(time.monotonic() - t0, 1)


def export(text, d, defines=""):
    os.makedirs(d, exist_ok=True)
    hv = os.path.join(d, "harness.v")
    open(hv, "w").write(text)
    bdir = "build/n2"
    script = (f"read_verilog -formal {bdir}/tt_xh.v; read_verilog -formal -I. -I{bdir} -DNI_HALF -DNI_XH {defines} "
              f"ni_pad_lib.v {hv}; hierarchy -top ni_prog; proc -norom; prep -top ni_prog; {PASSES}; "
              f"write_aiger -zinit {d}/model.aig")
    rc, s = run(["yosys", "-p", script], os.path.join(d, "export.log"))
    if rc != 0 or not os.path.exists(f"{d}/model.aig"):
        raise RuntimeError(f"export failed ({rc}): {d}/export.log")
    subprocess.run([f"{B}/aigtoaig", f"{d}/model.aig", f"{d}/model.aag"], check=True)
    return s


def single(d, only=None, name="model1"):
    args = [sys.executable, os.path.join(FORMAL, "certificates", "merge_bads.py"), f"{d}/model.aag", f"{d}/{name}.aag"]
    if only is not None:
        args += ["--only", str(only)]
    subprocess.run(args, check=True, capture_output=True)
    subprocess.run([f"{B}/aigtoaig", f"{d}/{name}.aag", f"{d}/{name}.aig"], check=True)
    return f"{d}/{name}.aig"


def header(aag):
    return list(map(int, open(aag).readline().split()[1:]))


def ric3(engine, model, cert, log, limit, extra=()):
    rc, s = run([RIC3, "check", "--ui", "false", "--cert", cert, model, engine, *extra, "--time-limit", str(int(limit))],
                log, timeout=limit + 300)
    txt = open(log, errors="replace").read()
    m = re.findall(r"^(SAT|UNSAT|UNKNOWN)\(p0\)", txt, re.M)
    bound = re.findall(r"at bound (\d+)", txt)
    return (m[0] if m else f"no verdict (rc {rc})"), s, (int(bound[-1]) if bound else None)


def replay(model, trace):
    return subprocess.run([f"{B}/aigsim", "-c", model, trace], capture_output=True).returncode == 0


def trace_len(trace):
    lines = [x.strip() for x in open(trace) if x.strip()]
    end = lines.index(".") if "." in lines else len(lines)
    return max(0, end - 3)


def check_cert(model, witness, out):
    rc, s = run(["sh", os.path.join(FORMAL, "certificates", "check_cert.sh"), model, witness, out], out + ".log")
    return rc == 0, s


def clean(d, exts):
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.endswith(exts):
                os.remove(os.path.join(d, f))


def derived(job):
    """(context, harness builder, record) for the counted run's job."""
    path = os.path.join(ROOT, PROGRAMS[job])
    rec = json.load(open(os.path.join(ROOT, "docs", "certify-results", f"{job}.json")))
    prog = T.load_shipped(path)
    cfgs = C.configs(path, prog)
    assert len(cfgs) == 1 and cfgs[0].text() == rec["tool_cfg"], (cfgs, rec["tool_cfg"])
    cfg = cfgs[0]
    ok, _ = C.accepted(prog, cfg)
    job_d, info = C.derive(prog, cfg)
    C.netlists()
    ctx = C._Ctx(job, prog, job_d, cfg, info)
    ctx.runner = None
    return ctx, rec, ok, info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("job", nargs="?", choices=sorted(PROGRAMS))
    ap.add_argument("--out")
    ap.add_argument("--list", action="store_true", help="print the ten jobs")
    ap.add_argument("--prepare", action="store_true", help="build pemu.certify's netlists once (before parallel jobs)")
    a = ap.parse_args()
    if a.prepare:
        print("netlist inputs", C.netlists())
        return 0
    if a.list or not a.job or not a.out:
        print(" ".join(sorted(PROGRAMS)))
        return 0 if a.list else 2
    job = a.job
    out = os.path.join(os.path.abspath(a.out), job)
    os.makedirs(out, exist_ok=True)
    t0 = time.monotonic()
    ctx, rec, ok_tool, info = derived(job)
    res = {"job": job, "program": PROGRAMS[job], "record": {k: rec.get(k) for k in
           ("verdict", "k", "why", "cover", "dropped_helpers", "harness_sha256", "github_run_id")},
           "tool_accepts": ok_tool, "data_out": info["data_out"], "verdict": "UNRESOLVED", "checks": {}}
    # 1. the job of record
    text_rec, meta = ctx.build(job, rec.get("dropped_helpers") or [])
    res["checks"]["job_of_record"] = sha(text_rec, text=True) == rec.get("harness_sha256")
    # 2. the claim harness: every helper dropped
    _, meta0 = ctx.build(job, [])
    helpers = sorted({v for v in meta0["assert_lines"].values() if v.startswith("h_")})
    claims = sorted({v for v in meta0["assert_lines"].values() if not v.startswith("h_")})
    text, meta = ctx.build(job, helpers)
    res["helpers_dropped"] = len(helpers)
    res["claims"] = claims
    res["claim_harness_sha256"] = sha(text, text=True)
    # 3. export: the claim harness, and the counted run's own harness (its helpers kept)
    md = os.path.join(out, "model")
    res["export_seconds"] = export(text, md)
    res["aiger_header"] = header(f"{md}/model.aag")
    m1 = single(md)
    mr = os.path.join(out, "model_rec")
    export(text_rec, mr)
    res["aiger_header_record_harness"] = header(f"{mr}/model.aag")
    mr1 = single(mr)

    # 4. prove (three attempts side by side; the first checked result stops the others)
    attempts = [("ic3", "ic3", md, m1, True), ("kind", "kind", md, m1, True), ("kind_rec", "kind", mr, mr1, False)]
    stop = threading.Event()
    procs = {}
    lock = threading.Lock()

    def attempt(a):
        name, engine, d, m, claims_only = a
        wit_a = os.path.join(out, f"witness_{name}.aig")
        log = os.path.join(out, f"ric3_{name}.log")
        t0 = time.monotonic()
        with open(log, "w") as f:
            p = subprocess.Popen([RIC3, "check", "--ui", "false", "--cert", wit_a, m, engine,
                                  "--time-limit", str(PROVE_S)], stdout=f, stderr=subprocess.STDOUT, cwd=FORMAL)
            with lock:
                procs[name] = p
            while p.poll() is None:
                if stop.wait(5):
                    p.terminate()
                    try:
                        p.wait(30)
                    except subprocess.TimeoutExpired:
                        p.kill()
                    break
                if time.monotonic() - t0 > PROVE_S + 300:
                    p.kill()
        s = round(time.monotonic() - t0, 1)
        txt = open(log, errors="replace").read()
        mm = re.findall(r"^(SAT|UNSAT|UNKNOWN)\(p0\)", txt, re.M)
        bd = re.findall(r"at bound (\d+)", txt)
        v = mm[0] if mm else ("STOPPED (another attempt finished)" if stop.is_set() else f"no verdict (rc {p.returncode})")
        row = {"attempt": name, "engine": engine, "model": os.path.basename(d),
               "properties": "claims" if claims_only else "claims and the counted run's kept helpers",
               "verdict": v, "seconds": s, "bound": int(bd[-1]) if bd else None}
        if v == "UNSAT" and os.path.exists(wit_a):
            valid, cs = check_cert(f"{d}/model.aig", wit_a, os.path.join(out, f"check_{name}"))
            cj = json.load(open(os.path.join(out, f"check_{name}", "cert.json")))
            clean(os.path.join(out, f"check_{name}"), (".lrat", ".cnf"))
            ok = valid and bool(cj["queries"]) and all(q["cake_lpr"] == "VERIFIED UNSAT" for q in cj["queries"])
            row.update(check={"valid": valid, "seconds": cs, "detail": cj}, certified=ok,
                       sha256={"model.aig": sha(f"{d}/model.aig"), "witness.aig": sha(wit_a)})
            if ok:
                stop.set()
        elif v == "SAT" and os.path.exists(wit_a):
            tr = os.path.join(out, f"cex_{name}.txt")
            shutil.move(wit_a, tr)
            rep = replay(m, tr)
            row["counterexample"] = {"replayed": rep, "steps": trace_len(tr) if rep else None,
                                     "counts": claims_only}
            if rep and claims_only:
                stop.set()
        return row

    def prove():
        with ThreadPoolExecutor(len(attempts)) as ex:
            rows = list(ex.map(attempt, attempts))
        r = {"prove": rows}
        if any(x.get("certified") for x in rows):
            proof = "PROVED"
        elif any(x.get("counterexample", {}).get("replayed") and x["counterexample"]["counts"] for x in rows):
            proof = "REFUTED"
        else:
            proof = "UNRESOLVED"
        r["proof"] = proof
        return r

    def covers():
        r = {}
        ctext, _ = ctx.build(job, sorted(meta0["assert_lines"].values()))
        ctext = ctext.replace("  `NI_POSEDGE begin pq_a <= a_pad; st_q <= started; end",
                              "  `NI_POSEDGE begin pq_a <= a_pad; st_q <= started; end\n"
                              "  reg [7:0] oe_q_fu = 8'h0;\n  `NI_POSEDGE oe_q_fu <= a_uoe;\n"
                              "  always @(*) cover (st_q && a_uoe != oe_q_fu);  // FU: output enable changes", 1)
        assert "oe_q_fu <= a_uoe" in ctext and "FU: output enable" in ctext
        head, sep, tail = ctext.partition("`ifdef NI_COVER")
        tail, n = re.subn(r"\bcover \((.*?)\);", lambda m: f"assert (!({m.group(1)}));", tail, flags=re.S)
        cd = os.path.join(out, "covers")
        export(head + sep + tail, cd, "-DNI_COVER")
        nb = header(f"{cd}/model.aag")[5]
        names = ["output enable changes (information)", "the program moves a pad"] + \
            (["data reaches a pad"] if info["data_out"] else [])
        rows = []
        if nb != n or n != len(names):
            r["covers"] = {"error": f"{nb} bads, {n} covers, {len(names)} expected"}
            return r, rows
        order = list(range(1, n)) + [0]               # the criterion covers first, the information one last
        for i in order:
            c = os.path.join(cd, f"c{i}")
            os.makedirs(c, exist_ok=True)
            shutil.copy(f"{cd}/model.aag", f"{c}/model.aag")
            m = single(c, only=i)
            info_only = names[i].endswith("(information)")
            v2, s2, b2 = ric3("bmc", m, f"{c}/trace.txt", f"{c}/ric3.log", INFO_S if info_only else COVER_S)
            okc = v2 == "SAT" and replay(m, f"{c}/trace.txt")
            row = {"cover": names[i], "ric3_bmc": v2, "seconds": s2, "reached": okc,
                   "steps": trace_len(f"{c}/trace.txt") if okc else None, "bound": b2}
            if not okc:
                v3, s3, b3 = ric3("ic3", m, f"{c}/unreach.aig", f"{c}/ric3_ic3.log", INFO_S if info_only else UNREACH_S)
                row["unreachable_ic3"] = {"verdict": v3, "seconds": s3}
                if v3 == "UNSAT" and os.path.exists(f"{c}/unreach.aig"):
                    valid, _ = check_cert(m, f"{c}/unreach.aig", os.path.join(c, "check"))
                    row["unreachable_certificate_valid"] = valid
                    clean(os.path.join(c, "check"), (".lrat", ".cnf", ".aig"))
            clean(c, (".aag",))
            rows.append(row)
        clean(cd, (".aag",))
        r["covers"] = {"rows": rows}
        return r, rows

    with ThreadPoolExecutor(2) as ex:
        fp, fc = ex.submit(prove), ex.submit(covers)
        rp = fp.result()
        rc_, rows = fc.result()
    res.update(rp)
    res.update(rc_)
    proof = rp["proof"]
    steps = rp["prove"]
    crit = [r for r in rows if not r["cover"].endswith("(information)")]
    covers_ok = bool(crit) and all(r["reached"] for r in crit)
    res["covers_reached"] = covers_ok
    if proof == "PROVED":
        res["verdict"] = "PROVED" if (covers_ok and res["checks"]["job_of_record"]) else \
            "PROVED, COVER NOT REACHED" if res["checks"]["job_of_record"] else "ERROR (job differs from record)"
    elif proof == "REFUTED":
        res["verdict"] = "REFUTED"
    else:
        res["verdict"] = "UNRESOLVED"
    clean(md, (".aag",))
    clean(mr, (".aag",))
    res["wall_seconds"] = round(time.monotonic() - t0, 1)
    for k in ("GITHUB_RUN_ID", "GITHUB_SHA", "GITHUB_JOB"):
        if os.environ.get(k):
            res[k.lower()] = os.environ[k]
    json.dump(res, open(os.path.join(out, "result.json"), "w"), indent=1)
    st = "; ".join("%s %s %s s" % (x["attempt"], x["verdict"], x["seconds"]) for x in steps)
    print(f"== {job}: {res['verdict']}; proof {proof} ({st}); "
          f"covers {[(r['cover'], r['reached'], r['steps']) for r in rows]}; job of record "
          f"{res['checks']['job_of_record']}; {res['wall_seconds']} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
