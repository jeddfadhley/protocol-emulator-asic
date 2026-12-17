#!/usr/bin/env python3
"""Checked certificates for step B2, Theorem T at chip level
(PRENOTE-B2-2026-12-17.md; the proof of record is formal/oblivious-chip/,
counted run 49842609310).

    formal/oblivious-chip/build.sh
    python3 formal/certificates/run_B2.py --out OUT [--jobs 6] [--only clock|half] [--controls a,b]

Needs CERT_BIN, CAKE_LPR, RIC3 (tools.sh), LRAT_ISA optional. Writes
OUT/result.json and one folder per model, cover and control.

For each of the two checks of the record (clock: one step per clock on
build/tt_c.v; half: one step per half clock on build/tt_ch.v with -DNI_HALF):
  1. Yosys exports the harness of record (ni_chip.v, ni_rule.v, rule.vh, all
     unchanged) to AIGER with the passes of run_N.py. Every assertion becomes a
     bad-state property, every assumption an AIGER constraint;
  2. rIC3 kind on the OR of the properties writes a witness (not trusted);
  3. check_cert.sh: Certifaiger, CaDiCaL LRAT, cake_lpr on each query
     (the pass criterion), lrat_isa and lrat-trim for information;
  4. covers: the harness's own covers (-DCOVERS: 5 in the clock check, 7 in the
     half check), every assertion off and each cover turned into a bad state,
     each reached by rIC3 bmc and the trace replayed by aigsim.
Then the 43 controls of formal/oblivious-chip/controls.sh, built from its own
table and sed edits (read from controls.sh, not copied), each in its model:
a rIC3 kind counterexample that aigsim replays, and the witness of its model
rejected (Reset, Transition or Safety not proved UNSAT).
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
FORMAL = os.path.dirname(HERE)
CHIP = os.path.join(FORMAL, "oblivious-chip")
RULE_DIR = os.path.join(FORMAL, "oblivious-all")
B = os.environ.get("CERT_BIN", "")
RIC3 = os.environ.get("RIC3", "")
KIND_S = int(os.environ.get("B2_KIND_S", "3600"))     # rIC3 limit: each check and each control
COVER_S = int(os.environ.get("B2_COVER_S", "3600"))   # rIC3 bmc limit: each cover
MODELS = {"clock": ("tt_c", ""), "half": ("tt_ch", "-DNI_HALF")}
NCOVERS = {"clock": 5, "half": 7}
PASSES = ("flatten; async2sync; chformal -assume -early; chformal -cover -remove; opt_clean; "
          "formalff -clk2ff -ff2anyinit; setundef -undriven -anyseq; memory_map; opt -fast; techmap; opt -fast; "
          "dffunmap; abc -g AND; opt_clean; aigmap; opt_clean; stat")


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def run(cmd, log, timeout=None, env=None, cwd=FORMAL):
    t0 = time.monotonic()
    with open(log, "w") as f:
        try:
            rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, timeout=timeout, cwd=cwd,
                                env=env).returncode
        except subprocess.TimeoutExpired:
            rc = "TIMEOUT"
    return rc, round(time.monotonic() - t0, 1)


def export(src_dir, net, defs, d):
    """Harness in src_dir (ni_chip.v, ni_rule.v, rule.vh) -> d/model.aig, d/model.aag."""
    os.makedirs(d, exist_ok=True)
    nl = os.path.join(CHIP, "build", f"{net}.v")
    script = (f"read_verilog -formal {nl}; read_verilog -formal -I. {defs} ni_rule.v ni_chip.v; "
              f"hierarchy -top ni_chip; proc; prep -top ni_chip; {PASSES}; write_aiger -zinit {d}/model.aig")
    rc, s = run(["yosys", "-p", script], os.path.join(d, "export.log"), cwd=src_dir)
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


def trace_len(trace):
    """Steps in an AIGER witness trace (lines of input values after the initial state)."""
    lines = [x.strip() for x in open(trace) if x.strip()]
    try:
        end = lines.index(".")
    except ValueError:
        end = len(lines)
    body = lines[:end]
    # 1 / b0 / initial latch line / one input line per step
    return max(0, len(body) - 3)


def check_cert(model, witness, out, queries=None):
    env = dict(os.environ)
    if queries:
        env["QUERIES"] = queries
    rc, s = run(["sh", os.path.join(HERE, "check_cert.sh"), model, witness, out], out + ".log", env=env)
    return rc == 0, s


def clean(d, exts=(".aag",)):
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.endswith(exts):
                os.remove(os.path.join(d, f))


def harness_copy(d, chip_text=None, rule_text=None):
    os.makedirs(d, exist_ok=True)
    open(os.path.join(d, "ni_chip.v"), "w").write(chip_text if chip_text is not None
                                                  else open(os.path.join(CHIP, "ni_chip.v")).read())
    shutil.copy(os.path.join(CHIP, "ni_rule.v"), d)
    open(os.path.join(d, "rule.vh"), "w").write(rule_text if rule_text is not None
                                                else open(os.path.join(RULE_DIR, "rule.vh")).read())
    return d


def prove(model, out):
    """One check of the record: export, rIC3 kind witness, certificate check."""
    net, defs = MODELS[model]
    d = os.path.join(out, model)
    src = harness_copy(os.path.join(d, "harness"))
    r = {"model": model, "netlist": f"build/{net}.v", "defines": defs}
    r["export_seconds"] = export(src, net, defs, d)
    r["aiger_header"] = header(f"{d}/model.aag")
    r["properties"] = r["aiger_header"][5]
    r["constraints"] = r["aiger_header"][6]
    m1 = single(d)
    wit = os.path.join(d, "witness.aig")
    v, s, b = ric3("kind", m1, wit, os.path.join(d, "ric3.log"), KIND_S)
    r["ric3"] = {"verdict": v, "seconds": s, "bound": b}
    if v == "UNSAT" and os.path.exists(wit):
        valid, s = check_cert(f"{d}/model.aig", wit, os.path.join(d, "check"))
        cj = json.load(open(os.path.join(d, "check", "cert.json")))
        r["check"] = {"valid": valid, "seconds": s, "detail": cj}
        r["sha256"] = {"model.aig": sha(f"{d}/model.aig"), "witness.aig": sha(wit)}
        clean(os.path.join(d, "check"), (".lrat", ".cnf"))
    else:
        r["check"] = {"valid": False, "why": "no witness"}
    ok = v == "UNSAT" and r["check"]["valid"] and \
        all(q["cake_lpr"] == "VERIFIED UNSAT" for q in r["check"]["detail"]["queries"]) and \
        len(r["check"]["detail"]["queries"]) > 0
    r["certified"] = bool(ok)
    clean(d)
    return r


def covers(model, out, jobs):
    """The harness's covers in this model: assertions off, each cover a bad state."""
    net, defs = MODELS[model]
    text = open(os.path.join(CHIP, "ni_chip.v")).read()
    head, sep, tail = text.partition("`ifdef COVERS")
    head = re.sub(r"\bassert \(", "if (1'b0) assert (", head)
    tail, n = re.subn(r"\bcover \((.*?)\);", lambda m: f"assert (!({m.group(1)}));", tail, flags=re.S)
    d = os.path.join(out, f"covers_{model}")
    src = harness_copy(os.path.join(d, "harness"), chip_text=head + sep + tail)
    export(src, net, defs + " -DCOVERS", d)
    nb = header(f"{d}/model.aag")[5]
    # the clock check compiles the 5 covers outside `ifdef NI_HALF; the half check all 7
    res = {"model": model, "covers_in_text": n, "bads": nb, "expected": NCOVERS[model], "reached": 0, "rows": []}
    if nb != NCOVERS[model]:
        res["error"] = "bad count differs from the expected cover count"
        return res
    n = nb

    def one(i):
        c = os.path.join(d, f"c{i}")
        os.makedirs(c, exist_ok=True)
        shutil.copy(f"{d}/model.aag", f"{c}/model.aag")
        m = single(c, only=i)
        v, s, b = ric3("bmc", m, f"{c}/trace.txt", f"{c}/ric3.log", COVER_S)
        ok = v == "SAT" and replay(m, f"{c}/trace.txt")
        row = {"cover": i, "ric3": v, "seconds": s, "replayed": ok,
               "steps": trace_len(f"{c}/trace.txt") if ok else None}
        clean(c)
        return row
    with ThreadPoolExecutor(min(jobs, n)) as ex:
        res["rows"] = list(ex.map(one, range(n)))
    res["reached"] = sum(r["replayed"] for r in res["rows"])
    clean(d)
    return res


def control_table():
    """controls.sh's CONTROLS table: name, model, defines, file, sed edit."""
    txt = open(os.path.join(CHIP, "controls.sh")).read()
    block = txt.split("CONTROLS='", 1)[1].split("\n'", 1)[0]
    rows = []
    for ln in block.strip("\n").split("\n"):
        if not ln.strip():
            continue
        p = ln.split("|")
        rows.append({"control": p[0].strip(), "model": p[1].strip(), "defines": p[2].strip(),
                     "file": p[3], "edit": "|".join(p[4:])})
    return rows


def control(row, out, witnesses):
    name, model = row["control"], {"clk": "clock", "half": "half"}[row["model"]]
    d = os.path.join(out, "ctl", name)
    r = {"control": name, "model": model, "defines": row["defines"], "file": row["file"], "verdict": "ERROR"}
    try:
        h = harness_copy(os.path.join(d, "harness"))
        src = os.path.join(h, row["file"])
        orig = open(src).read()
        edited = subprocess.run(["sed", row["edit"], src], capture_output=True, text=True, check=True).stdout
        if edited == orig and not row["defines"]:
            r["why"] = "edit did not apply"
            return r
        open(src, "w").write(edited)
        r["edit_lines_changed"] = sum(1 for a, b in zip(orig.split("\n"), edited.split("\n")) if a != b) + \
            abs(len(orig.split("\n")) - len(edited.split("\n")))
        net, defs = MODELS[model]
        if "NC_RDATA" in row["defines"]:
            net = "tt_cr"
        export(h, net, (defs + " " + row["defines"]).strip(), d)
        r["netlist"] = f"build/{net}.v"
        r["aiger_header"] = header(f"{d}/model.aag")
        m = single(d)
        v, s, b = ric3("kind", m, f"{d}/trace.txt", f"{d}/ric3.log", KIND_S)
        rep = v == "SAT" and replay(m, f"{d}/trace.txt")
        r.update({"ric3": v, "ric3_seconds": s, "trace_replayed": rep,
                  "trace_steps": trace_len(f"{d}/trace.txt") if rep else None})
        wit = witnesses.get(model)
        if wit and os.path.exists(wit):
            acc, _ = check_cert(f"{d}/model.aig", wit, os.path.join(d, "transplant"), "Reset Transition Safety")
            tl = os.path.join(d, "transplant.log")
            ttxt = open(tl).read() if os.path.exists(tl) else ""
            r["transplant_accepted"] = acc
            r["transplant_failed_queries"] = re.findall(r"^(\w+): .*-> FAIL$", ttxt, re.M)
            r["transplant_refused"] = "certifaiger refused" in ttxt
        else:
            acc = None
            r["transplant_accepted"] = None
            r["why"] = "no witness for this model"
        r["verdict"] = "COUNTEREXAMPLE" if (v == "SAT" and rep and acc is False) else \
            ("FAILED-CONTROL" if v == "UNSAT" else "NOT CAUGHT")
    except Exception as e:  # reported
        r["why"] = str(e)
    finally:
        clean(d, (".aag",))
        t = os.path.join(d, "transplant")
        clean(t, (".cnf", ".lrat", ".aig"))
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--only", choices=list(MODELS), help="one check only (development)")
    ap.add_argument("--controls", help="comma list of controls (development; default all 43)")
    ap.add_argument("--no-controls", action="store_true")
    a = ap.parse_args()
    out = os.path.abspath(a.out)
    os.makedirs(out, exist_ok=True)
    for n in ("tt_c", "tt_cr", "tt_ch"):
        if not os.path.exists(os.path.join(CHIP, "build", f"{n}.v")):
            sys.exit("run formal/oblivious-chip/build.sh first")
    t0 = time.monotonic()
    res = {"theorem": "T (chip level), B2: checked certificates", "verdict": "FAIL"}
    res["harness_sha256"] = {f: sha(os.path.join(CHIP, f)) for f in ("ni_chip.v", "ni_rule.v", "build.sh", "controls.sh")}
    res["harness_sha256"]["../oblivious-all/rule.vh"] = sha(os.path.join(RULE_DIR, "rule.vh"))
    res["netlist_sha256"] = {n: sha(os.path.join(CHIP, "build", f"{n}.v")) for n in ("tt_c", "tt_cr", "tt_ch")}
    models = [a.only] if a.only else list(MODELS)
    with ThreadPoolExecutor(len(models)) as ex:
        proofs = dict(zip(models, ex.map(lambda m: prove(m, out), models)))
    res["checks"] = proofs
    witnesses = {m: os.path.join(out, m, "witness.aig") for m in models if proofs[m]["ric3"]["verdict"] == "UNSAT"}
    for m in models:
        p = proofs[m]
        print(f"== {m}: rIC3 {p['ric3']['verdict']} bound {p['ric3']['bound']} ({p['ric3']['seconds']} s); "
              f"{p['properties']} properties, {p['constraints']} constraints; certificate "
              f"{'VALID' if p['check'].get('valid') else 'NOT valid'}", flush=True)
    rows = [] if a.no_controls else control_table()
    if a.controls:
        want = a.controls.split(",")
        rows = [r for r in rows if r["control"] in want]
    if a.only:
        rows = [r for r in rows if {"clk": "clock", "half": "half"}[r["model"]] == a.only]
    with ThreadPoolExecutor(a.jobs) as ex:
        fc = [ex.submit(covers, m, out, 2) for m in models]
        fctl = [ex.submit(control, r, out, witnesses) for r in rows]
        res["covers"] = {m: f.result() for m, f in zip(models, fc)}
        res["controls"] = [f.result() for f in fctl]
    for m in models:
        c = res["covers"][m]
        print(f"== covers {m}: {c['reached']} of {c['expected']} reached and replayed", flush=True)
    for c in res["controls"]:
        print(f"   control {c['control']} ({c['model']}): {c['verdict']}; rIC3 {c.get('ric3')} "
              f"{c.get('ric3_seconds')} s, {c.get('trace_steps')} steps; witness rejected by "
              f"{c.get('transplant_failed_queries')}{' (refused)' if c.get('transplant_refused') else ''}"
              f"{'; ' + c['why'] if c.get('why') else ''}", flush=True)
    nctl = sum(c["verdict"] == "COUNTEREXAMPLE" for c in res["controls"])
    res["controls_caught"] = nctl
    res["controls_total"] = len(res["controls"])
    ok = all(proofs[m]["certified"] for m in models) and len(models) == 2
    ok &= all(res["covers"][m]["reached"] == NCOVERS[m] for m in models)
    ok &= nctl == len(res["controls"]) == 43
    res["verdict"] = "PASS" if ok else "FAIL"
    res["wall_seconds"] = round(time.monotonic() - t0, 1)
    res["tools"] = {"yosys": subprocess.run(["yosys", "-V"], capture_output=True, text=True).stdout.strip()}
    for k in ("GITHUB_RUN_ID", "GITHUB_SHA", "GITHUB_JOB"):
        if os.environ.get(k):
            res[k.lower()] = os.environ[k]
    json.dump(res, open(os.path.join(out, "result.json"), "w"), indent=1)
    print(f"== B2 certificates: {res['verdict']}; controls {nctl} of {len(res['controls'])}; "
          f"{res['wall_seconds']} s", flush=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
