#!/usr/bin/env python3
"""Independent check of the N17 counted artifacts: re-read the raw logs (not only
result.json), re-hash model/witness, compare with expected-N17.json."""
import hashlib, json, os, re, sys

D, EXPF = sys.argv[1], sys.argv[2]
EXP = json.load(open(EXPF))
N1 = ["dac", "dshot", "i2s", "irda_tx", "irda_tx_min", "sd_cmd", "uart_tx", "uart_tx_min", "ws2812"]
N2 = ["pdm_mic", "prbs_tx", "reflex", "spi_fast", "spi_master", "vga_sync", "vga_pixels", "vga_plasma"]
CTL = {p: ["b_stuck"] for p in N1 + N2}
CTL["pdm_mic"] += ["pc", "idle", "cfg"]; CTL["spi_master"] += ["pop", "annul"]; CTL["uart_tx"] += ["leak_tx"]
QS = {"Reset", "Transition", "Safety", "Base", "Inductive", "Liveness", "Decrease", "Closure", "Stable"}
sha = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()
rows, allok = [], True
for p in N1 + N2:
    b = os.path.join(D, f"n17-{p}", p)
    r = json.load(open(os.path.join(b, "result.json")))
    probs = []
    if r["harness_sha256"] != EXP["harness"][p]: probs.append("harness hash")
    if hashlib.sha256(open(os.path.join(b, "model", "harness.v"), "rb").read()).hexdigest() != EXP["harness"][p]:
        probs.append("harness.v on disk")
    ric = open(os.path.join(b, "ric3.log"), errors="replace").read()
    if not re.search(r"^UNSAT\(p0\)", ric, re.M): probs.append("rIC3 not UNSAT")
    bound = re.findall(r"at bound (\d+)", ric)
    log = open(os.path.join(b, "check.log")).read()
    qs = dict(re.findall(r"^(\w+): (.*)$", log, re.M))
    qs = {k: v for k, v in qs.items() if k in QS}
    if set(qs) != QS: probs.append(f"queries {sorted(qs)}")
    if not all("cake_lpr=VERIFIED" in v and v.endswith("PASS") for v in qs.values()): probs.append("cake_lpr")
    isa = all("lrat_isa_verified=1" in v for v in qs.values())
    trim = all("lrat-trim=20" in v for v in qs.values())
    if "certificate valid" not in log: probs.append("no 'certificate valid'")
    if sha(os.path.join(b, "model", "model.aig")) != r["sha256"]["model.aig"]: probs.append("model sha")
    if sha(os.path.join(b, "witness.aig")) != r["sha256"]["witness.aig"]: probs.append("witness sha")
    cj = r["check"]["detail"]
    ind = [q for q in cj["queries"] if q.get("query", q.get("name")) == "Inductive"]
    cov = r["covers"]
    if not (cov["covers"] > 0 and cov["reached"] == cov["covers"]): probs.append("covers")
    for c in cov["rows"]:
        t = open(os.path.join(b, "covers", f"c{c['cover']}", "ric3.log"), errors="replace").read()
        if not re.search(r"^SAT\(p0\)", t, re.M): probs.append(f"cover {c['cover']} log")
    ctls = []
    names = [c["control"] for c in r["controls"]]
    if names != CTL[p]: probs.append(f"controls {names}")
    for c in r["controls"]:
        n = c["control"]; cd = os.path.join(b, "ctl", n)
        ok = c["verdict"] == "COUNTEREXAMPLE" and c.get("harness_sha256") == EXP["controls"][f"{p}/{n}"]
        t = open(os.path.join(cd, "ric3.log"), errors="replace").read()
        ok &= bool(re.search(r"^SAT\(p0\)", t, re.M)) and c.get("trace_replayed") is True
        tl = open(os.path.join(cd, "transplant.log")).read()
        failed = re.findall(r"^(Reset|Transition|Safety): .*-> FAIL$", tl, re.M)
        ok &= bool(failed) and "certificate valid" not in tl
        ctls.append((n, ok, failed))
        if not ok: probs.append(f"control {n}")
    ok = not probs and r["verdict"] == "PASS"
    allok &= ok
    rows.append(dict(p=p, fam=r["family"], ok=ok, probs=probs, bound=bound[-1] if bound else "?",
                     ric_s=r["ric3"]["seconds"], chk_s=r["check"]["seconds"], wall=r["wall_seconds"],
                     hdr=r["aiger_header"], cov=f"{cov['reached']}/{cov['covers']}",
                     ctl=f"{sum(c[1] for c in ctls)}/{len(ctls)}", ctls=ctls, isa=isa, trim=trim,
                     h=r["harness_sha256"], run=r.get("github_run_id"), sha=r.get("github_sha"),
                     model=r["sha256"]["model.aig"], wit=r["sha256"]["witness.aig"]))
json.dump(rows, open(os.path.join(D, "verify.json"), "w"), indent=1)
for x in rows:
    print(f"{x['p']:12} {'PASS' if x['ok'] else 'FAIL'} k={x['bound']} ric3={x['ric_s']}s check={x['chk_s']}s wall={x['wall']}s "
          f"cov={x['cov']} ctl={x['ctl']} isa={x['isa']} trim={x['trim']} run={x['run']} sha={str(x['sha'])[:8]} {x['probs']}")
print("ALL PASS" if allok else "NOT ALL PASS", sum(x["ok"] for x in rows), "of", len(rows))
