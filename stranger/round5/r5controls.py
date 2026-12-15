"""Round 5 controls (stranger/ROUND5-CONTROLS.md): does the Round 5 judge
reject wrong signals, wrong expectations and wrong hand-ins?

    python3 stranger/round5/r5controls.py run --out OUT [--shard K/N] [--cli PATH] [decoder ...]
    python3 stranger/round5/r5controls.py report OUT ... [--notes FILE] [--json FILE]

The judge is not changed. For each hand-in stranger/<decoder>-r5/:

  0. `judge.py --export` (unchanged, its own process) gives the judged trace
     and the expected texts. The hidden test's messages are drawn again from
     the judge's own seed (judge.beacon_for), and must give the same expected
     texts. The unchanged trace is then judged by the Round 5 rule (below)
     and must PASS before any control counts.
  1. Wire faults (3): flip, shift, cut, made by stranger/controls.py's
     `faults()` (taken unchanged from branch main) on the judged trace.
  2. Message faults (2), on the unchanged trace: the judge told a different
     message list than the one sent.
       field  one value in the middle message changed (rule in `field_fault`)
       drop   the middle message removed
  3. Hand-in faults (4): controls.py's `pick_mutants()` (three numbers moved
     by +1 or -1, one pair of adjacent instructions swapped, drawn in an
     order fixed by the hand-in's name), each run through judge.py's
     `judge()` (controls.py judge-one) on a copy of the hand-in.

The Round 5 rule on a trace (judges 1 and 3 of ROUND5-PREREG.md): the
decoder's texts of the judged class equal the expected list exactly, no
annotation named warning or error, and the hidden test's limits(samples,
msgs) report nothing. For hand-in faults the whole pipeline also applies the
host-word rule and MAX_CLOCKS (r5common.scenario). Judges: the stand-in
(sw/pemu/sigrok.py) and, with --cli, sigrok-cli; the limits are Python and
the same for both. A judge counts for a decoder only if it passes the
unchanged trace. A control is rejected if any counting judge says FAIL.
"""
import argparse
import importlib.util
import json
import os
import random
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))       # stranger/round5
STR = os.path.dirname(HERE)                             # stranger
ROOT = os.path.dirname(STR)
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, STR)
sys.path.insert(0, HERE)
import controls as C                        # noqa: E402  (stranger/controls.py, from main)
from pemu import sigrok_cli                 # noqa: E402

LIST = os.path.join(STR, "round5.txt")


def names():
    return [ln.split("#")[0].strip() for ln in open(LIST) if ln.split("#")[0].strip()]


def judge_module():
    spec = importlib.util.spec_from_file_location("stranger_judge_r5c", os.path.join(STR, "judge.py"))
    j = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(j)
    return j


# ----- message faults -----

def _leaves(x, path=()):
    """(path, value) of every int, bool or str leaf of a JSON-able value, in order."""
    if isinstance(x, dict):
        for k in x:
            yield from _leaves(x[k], path + (k,))
    elif isinstance(x, (list, tuple)):
        for i, v in enumerate(x):
            yield from _leaves(v, path + (i,))
    elif isinstance(x, (bool, int, str)):
        yield path, x


def _set(x, path, v):
    if not path:
        return v
    x = json.loads(json.dumps(x)) if isinstance(x, (dict, list, tuple)) else x
    cur = x
    for p in path[:-1]:
        cur = cur[p]
    cur[path[-1]] = v
    return x


def field_fault(decoder, msgs):
    """One value of the middle message changed. The leaves (int, bool, str) of
    msgs[len // 2] are listed in order; random.Random("r5-controls-field:<decoder>")
    picks one. An int v becomes v ^ 1, a bool its negation; in a str one
    character (picked by the same generator) becomes another character that
    occurs in the messages (picked by the same generator), so the text stays in
    the protocol's alphabet. Returns (description, new msgs) or (why, None)."""
    rng = random.Random(f"r5-controls-field:{decoder}")
    k = len(msgs) // 2
    leaves = list(_leaves(msgs[k]))
    if not leaves:
        return f"message {k} has no int, bool or text value", None
    path, v = leaves[rng.randrange(len(leaves))]
    if isinstance(v, bool):
        nv = not v
    elif isinstance(v, int):
        nv = v ^ 1
    else:
        if not v:
            return f"message {k} value {list(path)} is an empty text", None
        i = rng.randrange(len(v))
        alphabet = sorted({ch for m in msgs for _, s in _leaves(m) if isinstance(s, str)
                           for ch in s} - {v[i]})
        if not alphabet:
            return f"message {k} value {list(path)}: no other character in the messages", None
        nv = v[:i] + alphabet[rng.randrange(len(alphabet))] + v[i + 1:]
    new = list(msgs)
    new[k] = _set(msgs[k], path, nv)
    return f"message {k} of {len(msgs)}, value {list(path)}: {v!r} -> {nv!r}", new


def drop_fault(msgs):
    k = len(msgs) // 2
    return f"message {k} of {len(msgs)} removed", msgs[:k] + msgs[k + 1:]


# ----- the Round 5 rule on a trace -----

def limits(H, samples, msgs):
    """The hidden test's limits(); an exception is a FAIL (judge.py: the scenario raised)."""
    try:
        return [str(p) for p in H.limits(samples, msgs)]
    except Exception as e:         # noqa: BLE001
        return [f"limits() raised {e!r}"]


def standin_rule(att, res, want):
    """judge.py's rule on the stand-in's annotations (as controls.standin)."""
    from pemu import sigrok
    got = sigrok.texts(res, att.ANNOTATION)
    bad = [1 for ss, es, name, kind, d in res
           if kind == "ann" and ("warn" in d[0].lower() or "error" in d[0].lower())]
    return {"verdict": "PASS" if got == want and not bad else "FAIL", "texts": len(got),
            "expected": len(want), "same_texts": got == want, "warnings": len(bad)}


def cli_rows(e, path, cli, decoder):
    """sigrok-cli's annotations. ir_irmp: sigrok-cli embeds Ubuntu's Python, so
    setup-python's folders are taken off PATH and LD_LIBRARY_PATH is
    CLI_LD_LIBRARY_PATH (as sigrok.yaml's ir_irmp step)."""
    saved = dict(os.environ)
    try:
        if decoder == "ir_irmp":
            os.environ["PATH"] = ":".join(p for p in os.environ.get("PATH", "").split(":")
                                          if "hostedtoolcache" not in p)
            for k in ("pythonLocation", "PYTHONHOME", "Python_ROOT_DIR", "Python3_ROOT_DIR"):
                os.environ.pop(k, None)
            if os.environ.get("CLI_LD_LIBRARY_PATH"):
                os.environ["LD_LIBRARY_PATH"] = os.environ["CLI_LD_LIBRARY_PATH"]
        rows, info = sigrok_cli.run_cli(e, path, cli)
    finally:
        os.environ.clear()
        os.environ.update(saved)
    return rows, {"rc": info["rc"], "stderr": info["stderr"][:3]}


def cli_rule(rows, info, want, ann):
    ok, got, bad = sigrok_cli.stranger_verdict(rows, want, ann)
    return {"verdict": "PASS" if ok else "FAIL", "texts": len(got), "warnings": len(bad),
            "rc": info["rc"], "stderr": info["stderr"]}


def with_limits(v, probs):
    """A judge's verdict with the limits applied (judge 3)."""
    v = dict(v)
    v["decoder_verdict"] = v["verdict"]
    if probs:
        v["verdict"] = "FAIL"
    return v


# ----- one hand-in -----

def mutant_dir(out, proto, k, m):
    """controls.mutant_dir, plus the folders the Round 5 shim reads
    (stranger/round5, stranger/r5) linked next to the copy."""
    top_str = C.mutant_dir(out, proto, k, m)
    for d in ("round5", "r5"):
        os.symlink(os.path.join(STR, d), os.path.join(top_str, d))
    return top_str


def run_one(decoder, a):
    proto = f"{decoder}-r5"
    t0 = time.time()
    rec = {"decoder": decoder, "protocol": proto, "wire": [], "message": [], "handin": []}
    out = os.path.abspath(a.out)
    base = os.path.join(out, "base", proto)
    e, secs, how = C.export_one(proto, base)
    rec["judge_s"], rec["judge_line"] = round(secs, 1), how
    if e is None:
        rec["error"] = f"judge.py did not export this hand-in: {how}"
        return rec
    att = C.load_attempt(proto)
    H = att._H
    want = e["want"]
    rec["judge_export_verdict"] = e["standin_verdict"]
    rec["expected"] = len(want)
    j = judge_module()
    rng = random.Random(f"{proto}:{j.beacon_for(proto)}")
    msgs = H.messages(rng)
    if list(H.expected(msgs)) != want:
        rec["error"] = "the messages drawn again from the judge's seed do not give the judged texts"
        return rec
    rec["messages"] = len(msgs)

    path0 = os.path.join(base, e["file"])
    s = C.read_sr(path0)
    rec["samples"] = len(s)
    bits = sorted(set(att.CHANNELS.values()))
    mask = sum(1 << b for b in bits)
    ev0 = C.wire_events(s, mask)
    v0, res0 = C.standin(att, s, want)
    lim0 = limits(H, s, msgs)
    rec["clean"] = {"standin": with_limits(v0, lim0), "limits": lim0}
    anns0 = sigrok_cli.ann_rows(res0) if res0 else None
    judged = [r for r in (anns0 or []) if r[3] == att.ANNOTATION]
    span = (judged[0][0], max(r[1] for r in judged)) if judged else None
    rows0 = info0 = None
    if a.cli:
        rows0, info0 = cli_rows(e, path0, a.cli, decoder)
        rec["clean"]["sigrok_cli"] = with_limits(cli_rule(rows0, info0, want, att.ANNOTATION), lim0)
    counting = [jn for jn in ("standin", "sigrok_cli")
                if jn in rec["clean"] and rec["clean"][jn]["verdict"] == "PASS"]
    rec["counting_judges"] = counting

    # 1. wire faults
    for fname, desc, t in C.faults(s, bits):
        c = {"id": f"wire.{fname}", "what": desc}
        if t is None:
            c["not_made"] = True
        else:
            v, res = C.standin(att, t, want)
            lim = limits(H, t, msgs)
            c["limits"] = lim
            c["standin"] = with_limits(v, lim)
            c["decoder_output_changed"] = None if res is None or anns0 is None else \
                sigrok_cli.ann_rows(res) != anns0
            if a.cli:
                p = os.path.join(out, f"{proto}.{fname}.sr")
                sigrok_cli.write_sr(p, t, e["samplerate_given"])
                c["sigrok_cli"] = with_limits(cli_rule(*cli_rows(e, p, a.cli, decoder), want,
                                                       att.ANNOTATION), lim)
                os.remove(p)
            del t, res
        rec["wire"].append(c)

    # 2. message faults on the unchanged trace
    for kind, (desc, m2) in (("field", field_fault(decoder, msgs)), ("drop", drop_fault(msgs))):
        c = {"id": f"message.{kind}", "what": desc}
        if m2 is None:
            c["not_made"] = True
            rec["message"].append(c)
            continue
        try:
            want2 = list(H.expected(m2))
        except Exception as ex:        # noqa: BLE001
            c["not_made"] = True
            c["what"] += f"; expected() raised {ex!r}, so there is no expected list to judge"
            rec["message"].append(c)
            continue
        c["expected_changed"] = want2 != want
        lim = limits(H, s, m2)
        c["limits"] = lim
        c["standin"] = with_limits(standin_rule(att, res0, want2), lim)
        if a.cli:
            c["sigrok_cli"] = with_limits(cli_rule(rows0, info0, want2, att.ANNOTATION), lim)
        rec["message"].append(c)
    del s

    # 3. hand-in faults
    muts, refused = C.pick_mutants(proto)
    rec["handin_refused_by_assembler"] = refused
    rec["pasm_files"] = sorted(f for f in os.listdir(os.path.join(STR, proto)) if f.endswith(".pasm"))
    limit = max(600, 6 * secs)
    for k, m in enumerate(muts):
        d = mutant_dir(out, proto, k, m)
        outd = os.path.join(out, "mutexp", f"{proto}-{k}")
        me, msecs, mhow = C.export_one(proto, outd, attempts=d, timeout=limit)
        c = {"id": f"handin.{m[0]}{k}", "kind": m[0], "what": m[2], "judge": mhow,
             "seconds": round(msecs, 1)}
        if me is None:
            c["standin"] = {"verdict": "FAIL", "why": mhow}
            c["no_verdict"] = True
        else:
            c["standin"] = {"verdict": me["standin_verdict"]}
            c["same_texts_as_published"] = me["want"] == want
            if a.cli:
                mp = os.path.join(outd, me["file"])
                v = cli_rule(*cli_rows(me, mp, a.cli, decoder), me["want"], att.ANNOTATION)
                # judge 3 (limits, host words) is inside the scenario: a FAIL there
                # is already the stand-in's verdict and the expected text says so
                c["sigrok_cli"] = v
            if verdict(c, counting) == "PASS":
                c["wires"] = C.compare_wires(ev0, C.wire_events(
                    C.read_sr(os.path.join(outd, me["file"])), mask), span)
        rec["handin"].append(c)
        shutil.rmtree(os.path.dirname(d), ignore_errors=True)
        shutil.rmtree(outd, ignore_errors=True)
    rec["wall_s"] = round(time.time() - t0, 1)
    return rec


def verdict(c, counting):
    """PASS only if every counting judge that ran said PASS (the control is accepted)."""
    js = [c[jn]["verdict"] for jn in counting if jn in c]
    if not js and "standin" in c:
        js = [c["standin"]["verdict"]]
    return "PASS" if js and all(v == "PASS" for v in js) else "FAIL"


def run(a):
    ns = a.decoders or names()
    if a.shard:
        k, n = map(int, a.shard.split("/"))
        ns = [d for i, d in enumerate(ns) if i % n == k]
    os.makedirs(a.out, exist_ok=True)
    for d in ns:
        rec = run_one(d, a)
        json.dump(rec, open(os.path.join(a.out, f"{d}.r5controls.json"), "w"), indent=1)
        if "error" in rec:
            print(f"{d}: not run: {rec['error']}", flush=True)
            continue
        cnt = rec["counting_judges"]
        cells = [f"{c['id']} " + ("not made" if c.get("not_made") else
                                  "rejected" if verdict(c, cnt) == "FAIL" else "ACCEPTED")
                 for c in rec["wire"] + rec["message"] + rec["handin"]]
        print(f"{d}: clean {'/'.join(rec['clean'][j]['verdict'] for j in ('standin', 'sigrok_cli') if j in rec['clean'])}; "
              + ", ".join(cells), flush=True)


def explain(a):
    """For reading an accepted hand-in fault (added after the seal, for the
    notes; it judges nothing): rebuild the mutant, run the judge on it, and
    print where its decoder wires differ from the clean trace and which
    annotation classes of the decoder changed."""
    proto = f"{a.decoder}-r5"
    out = os.path.abspath(a.out)
    base = os.path.join(a.base or out, "base", proto)
    mp = os.path.join(base, "manifest.json")
    if os.path.exists(mp):
        e = json.load(open(mp))["entries"][0]       # the run's own clean export
    else:
        e, _, _ = C.export_one(proto, base)
    att = C.load_attempt(proto)
    s0 = C.read_sr(os.path.join(base, e["file"]))
    muts, _ = C.pick_mutants(proto)
    m = muts[a.k]
    print("mutant:", m[2])
    d = mutant_dir(out, proto, a.k, m)
    outd = os.path.join(out, "mutexp", f"{proto}-{a.k}")
    me, _, how = C.export_one(proto, outd, attempts=d, timeout=3600)
    print("judge:", how)
    s1 = C.read_sr(os.path.join(outd, me["file"]))
    inv = {b: n for n, b in att.CHANNELS.items()}
    summary = []
    for b in sorted(inv):
        e0 = C.wire_events(s0, 1 << b)
        e1 = C.wire_events(s1, 1 << b)
        if e0 == e1:
            print(f"wire {inv[b]}: identical ({len(e0)} changes)")
            summary.append(f"{inv[b]} same")
            continue
        if [v for _, v in e0] == [v for _, v in e1]:
            mx = max(abs(x[0] - y[0]) for x, y in zip(e0, e1))
            nd = sum(x != y for x, y in zip(e0, e1))
            summary.append(f"{inv[b]} timing ({nd} edges moved, at most {mx} clocks)")
        else:
            summary.append(f"{inv[b]} values ({len(e0)} -> {len(e1)} changes)")
        diffs = [(x, y) for x, y in zip(e0, e1) if x != y]
        k = next(i for i, (x, y) in enumerate(zip(e0 + [None], e1 + [None])) if x != y)
        print(f"wire {inv[b]}: {len(e0)} -> {len(e1)} changes; first differing change #{k}: "
              f"clean {e0[k] if k < len(e0) else None} changed {e1[k] if k < len(e1) else None}")
        for x, y in diffs[:a.n]:
            print(f"   clean {x}  changed {y}")
    for s, tag in ((s0, "clean"), (s1, "changed")):
        res = C.standin(att, s, e["want"])[1]
        rows = sigrok_cli.ann_rows(res) if res else []
        if tag == "clean":
            r0 = rows
        else:
            cls = sorted({r[3] for r in r0 + rows})
            for c in cls:
                a0 = [r for r in r0 if r[3] == c]
                a1 = [r for r in rows if r[3] == c]
                if [r[4] for r in a0] != [r[4] for r in a1]:
                    k = next((i for i, (x, y) in enumerate(zip(a0, a1)) if x[4] != y[4]),
                             min(len(a0), len(a1)))
                    print(f"class {c}{' (judged)' if c == att.ANNOTATION else ''}: texts differ "
                          f"({len(a0)} vs {len(a1)}); first at #{k}: "
                          f"{a0[k] if k < len(a0) else None} / {a1[k] if k < len(a1) else None}")
                elif a0 != a1:
                    print(f"class {c}: same texts, different positions")
    print("SUMMARY", a.decoder, a.k, "; ".join(summary))
    shutil.rmtree(os.path.dirname(d), ignore_errors=True)
    shutil.rmtree(outd, ignore_errors=True)


def pool(a):
    """Local run: one `run` process per decoder, at most --jobs at a time, and a
    new one starts only while the 1-minute load average is under --max-load.
    ir_irmp runs from build/libirmp with DYLD_LIBRARY_PATH set (as
    `round5.py selftest`: ctypes finds libirmp.dylib there). Longest judge-1
    time first (results-round5/judge1/times.txt), so the long ones overlap."""
    import subprocess
    ns = a.decoders or names()
    tf = os.path.join(STR, "results-round5", "judge1", "times.txt")
    secs = {}
    if os.path.exists(tf):
        for ln in open(tf):
            p = ln.split()
            if len(p) >= 3 and p[-1].endswith("s") and p[-1][:-1].isdigit():
                secs[p[0].split("(")[0]] = int(p[-1][:-1])
    ns = sorted(ns, key=lambda d: -secs.get(d, 0))
    done = {f.split(".")[0] for f in os.listdir(a.out) if f.endswith(".r5controls.json")} \
        if os.path.isdir(a.out) else set()
    ns = [d for d in ns if d not in done and d not in a.skip]
    out = os.path.abspath(a.out)
    os.makedirs(os.path.join(out, "logs"), exist_ok=True)
    todo, running = list(ns), {}
    while todo or running:
        for d, p in list(running.items()):
            if p.poll() is not None:
                print(f"{time.strftime('%H:%M:%S')} {d} exit {p.returncode}", flush=True)
                del running[d]
        if todo and len(running) < a.jobs and os.getloadavg()[0] < a.max_load:
            d = todo.pop(0)
            env, cwd = dict(os.environ), ROOT
            if d == "ir_irmp":
                sys.path.insert(0, STR)
                import round5 as R5
                cwd = os.path.dirname(R5.build_libirmp()[0])
                env["DYLD_LIBRARY_PATH"] = cwd
            log = open(os.path.join(out, "logs", f"{d}.log"), "w")
            running[d] = subprocess.Popen([sys.executable, os.path.abspath(__file__), "run",
                                           "--out", out, d], cwd=cwd, env=env,
                                          stdout=log, stderr=subprocess.STDOUT)
            print(f"{time.strftime('%H:%M:%S')} {d} start (load {os.getloadavg()[0]:.1f})", flush=True)
            continue
        time.sleep(5)
    print("ALLDONE", flush=True)


# ----- the report -----

def load(dirs):
    recs = {}
    for d in dirs:
        for root, _, files in os.walk(d):
            for f in files:
                if f.endswith(".r5controls.json"):
                    r = json.load(open(os.path.join(root, f)))
                    recs[r["decoder"]] = r
    order = {n: i for i, n in enumerate(names())}
    return [recs[k] for k in sorted(recs, key=lambda k: order.get(k, 999))]


def read_notes(path):
    """notes file: lines `<decoder> <control id>: <explanation>`."""
    notes = {}
    if path and os.path.exists(path):
        for ln in open(path):
            if ln.strip() and not ln.startswith("#") and ":" in ln:
                key, text = ln.split(":", 1)
                notes[tuple(key.split())] = text.strip()
    return notes


def why_accepted(c):
    """The automatic reading of an accepted control, from the records."""
    if c["id"].startswith("wire."):
        ch = c.get("decoder_output_changed")
        return ("decoder output changed only outside the judged class" if ch else
                "decoder output unchanged: the decoder did not see the fault" if ch is False else
                "decoder output not compared")
    if c["id"].startswith("message."):
        if not c.get("expected_changed", True):
            return "the changed value does not appear in the judged texts (same expected list)"
        return "expected list changed, but the judge passed"
    w = c.get("wires") or {}
    if w:
        return w["note"]
    return "accepted"


def report(a):
    recs = load(a.dirs)
    notes = read_notes(a.notes)
    S = {"decoders": 0, "clean_pass": 0, "kinds": {}, "accepted": [], "not_made": [],
         "missing": [], "judges_disagree": [], "clean_not_pass": [], "no_verdict": 0,
         "caught_only_by_limits": 0, "refused_by_assembler": 0, "cli_not_counting": []}
    rows = ["| decoder | clean | flip | shift | cut | field | drop | hand-in faults rejected |",
            "|---|---|---|---|---|---|---|---|"]
    for r in recs:
        if "error" in r:
            S["missing"].append(f"`{r['decoder']}`: {r['error']}")
            rows.append(f"| `{r['decoder']}` | not run | | | | | | |")
            continue
        S["decoders"] += 1
        cnt = r["counting_judges"]
        clean = "/".join(r["clean"][j]["verdict"] for j in ("standin", "sigrok_cli") if j in r["clean"])
        if "standin" not in cnt:
            S["clean_not_pass"].append(f"`{r['decoder']}`: stand-in {r['clean']['standin']['verdict']}"
                                       f" (limits: {r['clean']['limits'][:2]})")
        else:
            S["clean_pass"] += 1
        if "sigrok_cli" in r["clean"] and "sigrok_cli" not in cnt:
            S["cli_not_counting"].append(f"`{r['decoder']}` (sigrok-cli clean: "
                                         f"{r['clean']['sigrok_cli'].get('decoder_verdict')}, "
                                         f"rc {r['clean']['sigrok_cli'].get('rc')})")
        S["refused_by_assembler"] += r.get("handin_refused_by_assembler", 0)
        cells = []
        for c in r["wire"] + r["message"] + r["handin"]:
            kind = c["id"].split(".")[0]
            K = S["kinds"].setdefault(kind, {"run": 0, "rejected": 0, "not_made": 0})
            if c.get("not_made"):
                K["not_made"] += 1
                S["not_made"].append(f"`{r['decoder']}` {c['id']}: {c['what']}")
                cell = "not made"
            elif not cnt:
                K["not_made"] += 1
                S["not_made"].append(f"`{r['decoder']}` {c['id']}: no judge passes the clean trace")
                cell = "no judge"
            else:
                K["run"] += 1
                js = {jn: c[jn]["verdict"] for jn in cnt if jn in c}
                if len(set(js.values())) > 1:
                    S["judges_disagree"].append(f"`{r['decoder']}` {c['id']}: {js}")
                if c.get("no_verdict"):
                    S["no_verdict"] += 1
                if verdict(c, cnt) == "FAIL":
                    K["rejected"] += 1
                    if all(v == "FAIL" for v in js.values()):
                        K["rejected_by_every_judge"] = K.get("rejected_by_every_judge", 0) + 1
                    dec = [c[jn].get("decoder_verdict") for jn in cnt if jn in c]
                    if dec and all(v == "PASS" for v in dec):
                        S["caught_only_by_limits"] += 1
                    cell = "rejected"
                else:
                    note = notes.get((r["decoder"], c["id"]))
                    S["accepted"].append({"decoder": r["decoder"], "id": c["id"],
                                          "what": c["what"], "auto": why_accepted(c),
                                          "class": (note or "").split(".")[0] if note else "",
                                          "note": note or ""})
                    cell = "**accepted**"
            if kind != "handin":
                cells.append(cell)
        hs = [c for c in r["handin"] if not c.get("not_made")]
        hr = sum(verdict(c, cnt) == "FAIL" for c in hs) if cnt else 0
        while len(cells) < 5:
            cells.append("")
        rows.append(f"| `{r['decoder']}` | {clean} | " + " | ".join(cells[:5])
                    + f" | {hr} of {len(hs)} |")
    tot_run = sum(k["run"] for k in S["kinds"].values())
    tot_rej = sum(k["rejected"] for k in S["kinds"].values())
    S["total_run"], S["total_rejected"] = tot_run, tot_rej
    out = [f"**{tot_rej} of {tot_run} controls rejected** over {S['decoders']} hand-ins "
           f"({S['clean_pass']} of them pass on the unchanged trace first).", "",
           "| kind | run | rejected | of them by every judge | accepted | not made |",
           "|---|---:|---:|---:|---:|---:|"]
    label = {"wire": "wire faults (flip, shift, cut)", "message": "message faults (field, drop)",
             "handin": "hand-in faults (3 numbers, 1 swap)"}
    for kind in ("wire", "message", "handin"):
        K = S["kinds"].get(kind, {"run": 0, "rejected": 0, "not_made": 0})
        out.append(f"| {label[kind]} | {K['run']} | {K['rejected']} | "
                   f"{K.get('rejected_by_every_judge', 0)} | {K['run'] - K['rejected']} "
                   f"| {K['not_made']} |")
    out += ["", f"Rejected only by the spec limits (the decoder's texts were right): "
                f"{S['caught_only_by_limits']}. Hand-in faults with no exported trace "
                f"(judge.py FAIL because the decoder raised, or no verdict in time; counted "
                f"rejected): {S['no_verdict']}. Drawn changes the assembler refused "
                f"(skipped, the next one taken): {S['refused_by_assembler']}.", ""]
    if S["accepted"]:
        cls = {}
        for x in S["accepted"]:
            k = x["note"].split(".")[0] if x["note"] else "not yet read"
            cls[k] = cls.get(k, 0) + 1
        S["accepted_by_reading"] = cls
        out += ["Accepted controls by reading: " + ", ".join(
            f"{k} {cls[k]}" for k in ("weakness", "tolerance", "ignored", "not yet read") if k in cls)
            + ".", ""]
        out += ["## Every accepted control", "",
                "| decoder | control | what was changed | what the records show | reading |",
                "|---|---|---|---|---|"]
        for x in S["accepted"]:
            w = x["what"].replace("|", "\\|")
            out.append(f"| `{x['decoder']}` | {x['id']} | {w} | {x['auto'].replace('|', '/')} | "
                       f"{x['note'].replace('|', '/') or '(not yet read)'} |")
        out.append("")
    for key, title in (("clean_not_pass", "Unchanged traces that did not pass"),
                       ("cli_not_counting", "sigrok-cli not counted (it did not pass the unchanged trace)"),
                       ("judges_disagree", "Judges disagreeing"),
                       ("not_made", "Controls not made"),
                       ("missing", "Not run")):
        if S[key]:
            out += [f"## {title}", ""] + [f"- {x}" for x in S[key]] + [""]
    out += ["## Per hand-in", ""] + rows
    text = "\n".join(out)
    if a.json:
        json.dump(S, open(a.json, "w"), indent=1)
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("decoders", nargs="*")
    r.add_argument("--out", required=True)
    r.add_argument("--shard", default="")
    r.add_argument("--cli", default="")
    q = sub.add_parser("pool")
    q.add_argument("decoders", nargs="*")
    q.add_argument("--out", required=True)
    q.add_argument("--jobs", type=int, default=4)
    q.add_argument("--max-load", type=float, default=10.0)
    q.add_argument("--skip", nargs="*", default=[], help="decoders running elsewhere")
    x = sub.add_parser("explain")
    x.add_argument("decoder")
    x.add_argument("k", type=int)
    x.add_argument("--out", required=True)
    x.add_argument("-n", type=int, default=6)
    x.add_argument("--base", default="", help="a run's --out, to reuse its clean export")
    p = sub.add_parser("report")
    p.add_argument("dirs", nargs="+")
    p.add_argument("--notes", default="")
    p.add_argument("--json", default="")
    a = ap.parse_args()
    if a.cmd == "run":
        run(a)
        return 0
    if a.cmd == "pool":
        pool(a)
        return 0
    if a.cmd == "explain":
        explain(a)
        return 0
    print(report(a))
    return 0


if __name__ == "__main__":
    sys.exit(main())
