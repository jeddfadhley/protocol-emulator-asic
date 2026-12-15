#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Automated mutation campaign: bugs chosen by a tool, not by us.

test/mutate.py plants 59 bugs that we wrote by hand, after writing the tests,
so its score says little about bugs nobody thought of. Here Yosys's built-in
`mutate` command picks the bugs. It looks at the synthesised design (every
comparator, adder, multiplexer, flip-flop...) and samples cells and bits
evenly across the source, then applies one of five standard netlist
mutations to one bit:

    inv      invert a bit at a cell's input or output
    const0   tie it to 0
    const1   tie it to 1
    cnot0    invert it whenever another bit of the same cell is 0,
    cnot1    ... or is 1: a bit that now depends on its neighbour

The seed and the sample size are fixed below and were chosen before the
first run. Mutations of the formal-only code (`ifdef FORMAL`) are left out,
and so is pe_ram (the latch storage), because its netlist renames the
signals the co-simulation reads.

Each mutant is the original source with one module replaced by its mutated
netlist. It is checked in stages:

    build     iverilog for both benches, and the hardening flow's structural
              check. A mutant that fails here is a BUILD ERROR, not a kill.
    cosim     lockstep co-simulation, 12 seeds x 1500 clocks (as mutate.py)
    subset    a representative subset of the chip tests through the SPI pins
    full      survivors of cosim and subset: every chip test
    formal    survivors: the formal/run.sh proofs, if the mutated module has
              any (pe_engine, pe_fifo, pe_dma)

A mutant is killed if any of cosim, subset, full or formal fails.

    python3 test/mutate_auto.py              # the campaign (hours; use -j)
    python3 test/mutate_auto.py --quick      # 20 mutants, cosim + subset only
    python3 test/mutate_auto.py --list       # show the sampled mutations
    python3 test/mutate_auto.py --shard 3/20 --json s3.json
                    # mutants 3, 23, 43, ... only (CI shards; mutation.yaml)
    python3 test/mutate_auto.py --merge s*.json --out all.json
                    # the shards' rows as one campaign's report
    python3 test/mutate_auto.py --classify results.json   # survivors: is the
                    # mutant's module observably different? (bounded miter)
"""

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import mutkit

# Fixed before the first run (2026-12-05). Do not tune these to the results.
SEED = 20261205
N = 300
MODULES = ["pe_engine", "pe_core", "pe_dma", "pe_fifo", "pe_spi", mutkit.TOP]
FILE_OF = {"pe_engine": "pe_engine.v", "pe_core": "pe_core.v", "pe_dma": "pe_dma.v",
           "pe_fifo": "pe_fifo.v", "pe_spi": "pe_spi.v", mutkit.TOP: "project.v"}

# Chip tests for the quick stage: SPI register and burst paths, FIFOs, both
# engines, DMA and the packet RAM, edges, CRC, traps, timing-exact outputs.
SUBSET = ["test_reset_state", "test_reset_strap", "test_spi_registers", "test_fifo_port_burst",
          "test_uart_tx_timing", "test_uart_rx", "test_uart_loopback", "test_spi", "test_sd_cmd",
          "test_i2c_timeout", "test_ws2812", "test_edge_stamp", "test_single_step",
          "test_program_memory", "test_eth_loopback", "test_usb_ls_rx", "test_music_box",
          "test_check_id", "test_uart_tx", "test_i2c", "test_usb_ls_tx", "test_usb_loopback",
          "test_eth_tx", "test_eth_rx"]

READ = ("read_verilog -formal -DFORMAL " + " ".join(f"src/{f}" for f in mutkit.SOURCES) +
        f"; hierarchy -top {mutkit.TOP}; prep -top {mutkit.TOP}")


def formal_ranges(work):
    """{file: [(first line, last line)]} of `ifdef FORMAL blocks."""
    out = {}
    for f in mutkit.SOURCES:
        depth, start, spans = 0, None, []
        for n, line in enumerate(open(os.path.join(work, "src", f)), 1):
            s = line.strip()
            if s.startswith("`ifdef") or s.startswith("`ifndef"):
                depth += 1
                if s.startswith("`ifdef FORMAL") and start is None:
                    start, sdepth = n, depth
            elif s.startswith("`endif"):
                if start is not None and depth == sdepth:
                    spans.append((start, n))
                    start = None
                depth -= 1
        out[f] = spans
    return out


def formal_only(line, ranges):
    """True if every source location of this mutation is formal-only code."""
    tags = re.findall(r"-src (\S+?):(\d+)\.", line)
    if not tags:
        return False
    for path, ln in tags:
        f = os.path.basename(path)
        if not any(a <= int(ln) <= b for a, b in ranges.get(f, [])):
            return False
    return True


def sample(work, n=N, seed=SEED):
    """The campaign's mutations: Yosys's even sample, minus formal-only code."""
    lst = os.path.join(work, "mutations.ys")
    rc, out, _ = mutkit.run(["yosys", "-q", "-p", f"{READ}; mutate -list {4 * n} -seed {seed} -o {lst} "
                             + " ".join(MODULES)], work, timeout=600)
    if rc != 0:
        sys.exit("yosys mutate -list failed:\n" + out[-2000:])
    ranges = formal_ranges(work)
    lines = [l.strip() for l in open(lst) if l.startswith("mutate ")]
    keep = [l for l in lines if not formal_only(l, ranges)]
    if len(keep) < n:
        sys.exit(f"only {len(keep)} usable mutations")
    return keep[:n]


def field(line, name):
    m = re.search(rf"-{name} (\S+)", line)
    return m.group(1) if m else None


def short(line):
    """A readable one-line description of a mutation."""
    src = sorted({f"{os.path.basename(p)}:{l}" for p, l in re.findall(r"-src (\S+?):(\d+)\.", line)})
    what = field(line, "wire") or field(line, "port")
    bit = field(line, "wirebit") or field(line, "portbit")
    return (f"{field(line, 'mode')} {field(line, 'module')}.{field(line, 'cell')}.{field(line, 'port')}"
            f"[{field(line, 'portbit')}] ({what}[{bit}]) at {', '.join(src)}")


def unparam(m):
    """`\\$paramod\\mod\\P=s32'bits...` -> `mod #(.P(value), ...) `."""
    ps = re.findall(r"\\(\w+)=s32'([01]+)", m.group(2))
    return f"{m.group(1)} #(" + ", ".join(f".{p}({int(v, 2)})" for p, v in ps) + ") "


def make_mutant(work, line):
    """Apply one mutation in `work`: rewrite the module's source as the mutated
    netlist, and write SMT2 models for the formal checks. Returns the module."""
    mod = field(line, "module")
    smt = ""
    for top, defs, files in mutkit.FORMAL_CHECKS:
        if FILE_OF[mod] in files and not defs:
            smt += (f"; design -load mut; hierarchy -top {top}; async2sync; dffunmap; "
                    f"write_smt2 -wires {top}.smt2")
    # Module names starting with '$' or containing '\' must be escaped for Yosys
    script = (f"{READ}; {line}; design -save mut; chformal -remove; delete t:$anyconst t:$anyseq; setundef -zero -undriven; opt_clean; "
              f"select {mod}; write_verilog -noattr -selected mutant.v; select -clear{smt}")
    rc, out, _ = mutkit.run(["yosys", "-q", "-p", script], work, timeout=600)
    if rc != 0:
        raise RuntimeError("yosys failed to apply mutation: " + out[-1000:])
    net = open(os.path.join(work, "mutant.v")).read()
    # Instances of parameterised modules (pe_sram, pe_dma, pe_hostdec) come
    # out under Yosys's derived names, e.g. `\$paramod\pe_sram\AW=s32'...1001`;
    # point them back at the source module with its parameters. Without this
    # every pe_core and top-level mutant failed to build.
    net = re.sub(r"\\\$paramod\\(\w+)((?:\\\w+=s32'[01]+)+)\s", unparam, net)
    # The design is read with -DFORMAL, so pe_core's netlist connects
    # pe_sram's formal-only ports (f_addr_o, f_word_o); keep those
    # connections formal-only again. (Ports are written in alphabetical
    # order, so an f_* connection is never the last and keeps its comma.)
    net = re.sub(r"^(\s*\.f_\w+_o\(.*\),\n)", r"`ifdef FORMAL\n\1`endif\n", net, flags=re.M)
    path = os.path.join(work, "src", FILE_OF[mod])
    text = open(path).read()
    span = mutkit.module_span(text, mod)
    open(path, "w").write(text[:span[0]] + net + text[span[1]:])
    return mod


def run_one(args):
    idx, line, quick, keep_full = args
    work = mutkit.workdir()
    row = {"id": idx, "mutation": line, "desc": short(line) if "-cell" in line else "none"}
    t0 = time.time()
    try:
        mod = make_mutant(work, line) if "-module" in line else None
        row["module"] = mod
        row["build"], log = mutkit.build(work)
        if row["build"] != "ok":
            row["build_log"] = log[-500:]
            return row
        row["cosim"], f, _ = mutkit.cosim(work)
        row["subset"], f2, _ = mutkit.protocol(work, SUBSET, timeout=300)
        row["subset_failed"] = f2
        if quick or (mutkit.caught(row["cosim"]) or mutkit.caught(row["subset"])) and not keep_full:
            return row
        row["full"], f3, _ = mutkit.protocol(work)
        row["full_failed"] = f3
        row["formal"] = "n/a"
        if mod:
            verdicts = [mutkit.smt_proofs(work, f"{top}.smt2", 16, 1800)
                        for top, defs, files in mutkit.FORMAL_CHECKS
                        if FILE_OF[mod] in files and not defs]
            if verdicts:
                row["formal"] = ("killed" if "killed" in verdicts else
                                 "hang" if "hang" in verdicts else "survived")
        return row
    except Exception as e:  # noqa: BLE001 -- report, do not stop the campaign
        row["build"] = "tool-error"
        row["build_log"] = str(e)[-500:]
        return row
    finally:
        row["seconds"] = round(time.time() - t0)
        shutil.rmtree(work, ignore_errors=True)


def killed(r):
    return any(mutkit.caught(r.get(k, "")) for k in ("cosim", "subset", "full", "formal"))


def report(rows):
    c = mutkit.caught
    built = [r for r in rows if r["build"] == "ok"]
    k = [r for r in built if killed(r)]
    lines = [f"{len(rows)} mutants sampled (seed {SEED}); {len(built)} build "
             f"({len(rows) - len(built)} build errors: not counted)",
             f"KILLED {len(k)}/{len(built)} = {100 * len(k) / max(1, len(built)):.1f}%",
             f"  by co-simulation:          {sum(c(r['cosim']) for r in built)}",
             f"  by the chip-test subset:   {sum(c(r['subset']) for r in built)}",
             f"  only by co-simulation:     {sum(c(r['cosim']) and not c(r['subset']) for r in built)}",
             f"  only by the chip subset:   {sum(c(r['subset']) and not c(r['cosim']) for r in built)}",
             f"  first by the full suite:   {sum(c(r.get('full', '')) for r in built)}",
             f"  first by formal:           {sum(c(r.get('formal', '')) and not c(r.get('full', '')) for r in built)}",
             f"  hangs (counted as killed): {sum(any(r.get(x) == 'hang' for x in ('cosim', 'subset', 'full', 'formal')) for r in built)}",
             f"  crashes (not counted):     {sum(any(r.get(x) == 'crash' for x in ('cosim', 'subset', 'full')) for r in built)}",
             f"SURVIVED {len(built) - len(k)}"]
    by_mod = {}
    for r in built:
        m = by_mod.setdefault(r.get("module"), [0, 0])
        m[0] += killed(r)
        m[1] += 1
    lines.append("per module: " + ", ".join(f"{m} {a}/{b}" for m, (a, b) in sorted(by_mod.items(), key=str)))
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Survivor classification: is the mutated module observably different?

def classify(work, line, timeout=900):
    """Is a surviving mutant equivalent to the original? Yosys's equivalence
    checker compares the original module with the mutated one, signal by
    signal (equiv_make, equiv_simple -seq 8, equiv_induct). 'equivalent'
    means proven: no input sequence can tell them apart at the module's
    outputs, so no test could ever kill it. 'unproven' means the checker could
    not show that; such a mutant may be a real gap and is inspected by hand."""
    mod = field(line, "module")
    if mod == mutkit.TOP:
        # The top is only wiring: compare its pins (uo_out, uio_out, uio_oe)
        # with pe_core and pe_spi as the same black boxes in both, internal
        # wire names hidden so only the ports are matched.
        T = mutkit.TOP
        script = (f"{READ}; chformal -remove; design -save gold; {line}; rename {T} gate; "
                  f"design -stash g; design -load gold; design -copy-from g -as gate gate; "
                  f"blackbox pe_core pe_spi; rename -hide {T}/w:* {T}/x:* %d; "
                  f"rename -hide gate/w:* gate/x:* %d; equiv_make {T} gate equiv; "
                  f"hierarchy -top equiv; equiv_simple; equiv_status -assert")
        rc, out, _ = mutkit.run(["yosys", "-q", "-p", script], work, timeout=timeout)
        if rc == 0:
            return "equivalent", "pins proven equal (submodules as black boxes)"
        return "unproven", "pins differ or unproven"
    # The mutation names cells of the design as READ leaves it (as make_mutant
    # applies it), so apply it before any clean-up renames or removes cells;
    # then clean both copies the same way.
    clean = "chformal -remove; delete t:$anyconst t:$anyseq; setundef -zero -undriven; opt_clean"
    script = (f"{READ}; design -save raw; {line}; {clean}; "
              f"rename {mod} gate_m; design -stash gate; design -load raw; {clean}; "
              f"design -copy-from gate -as gate_m gate_m; "
              f"flatten {mod} gate_m; memory_map; opt_clean; async2sync; "
              f"equiv_make {mod} gate_m equiv; hierarchy -top equiv; "
              f"equiv_simple -seq 8; equiv_induct -seq 8; equiv_status -assert")
    rc, out, _ = mutkit.run(["yosys", "-q", "-p", script], work, timeout=timeout)
    if rc is None:
        return "unproven", "equivalence check timed out"
    if rc == 0:
        return "equivalent", "proven by equiv_simple/equiv_induct"
    m = re.search(r"Found (\d+) unproven \$equiv cells", out)
    return "unproven", (f"{m.group(1)} signals unproven" if m else out.strip().splitlines()[-1][:200])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--quick", action="store_true", help="20 mutants, co-simulation and subset only")
    ap.add_argument("--list", action="store_true", help="print the sampled mutations and stop")
    ap.add_argument("--only", type=str, help="comma-separated mutant indices to run")
    ap.add_argument("--baseline", action="store_true",
                    help="run the unmutated netlist of each module through every stage")
    ap.add_argument("--classify", metavar="JSON", help="classify the survivors in a results file")
    ap.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--json", default="mutate_auto.json", help="results file")
    ap.add_argument("--shard", metavar="I/N", help="only mutants I, I+N, I+2N, ... (0 <= I < N)")
    ap.add_argument("--merge", nargs="+", metavar="JSON", help="combine shard results and report")
    ap.add_argument("--out", help="with --merge: write the combined rows here")
    a = ap.parse_args()
    if a.merge:
        rows = mutkit.merge_rows(a.merge, N)
        samples = {r.get("sample") for r in rows}
        if len(samples) > 1:
            sys.exit(f"shards sampled different mutations (Yosys versions differ?): {samples}")
        for r in rows:
            print(row_line(r))
        if a.out:
            json.dump(rows, open(a.out, "w"), indent=1)
        print("\n" + report(rows))
        surv = [r for r in rows if r["build"] == "ok" and not killed(r)]
        print("survivors:" + "".join(f"\n  [{r['id']:3}] {r['desc']}" for r in surv) if surv else "survivors: none")
        bad = [r for r in rows if r["build"] != "ok"]
        if bad:
            print("build errors:" + "".join(f"\n  [{r['id']:3}] {r['build']}: {r['desc']}" for r in bad))
        return 0
    mutkit.snapshot()

    work = mutkit.workdir()
    try:
        muts = sample(work)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    if a.list:
        for i, l in enumerate(muts):
            print(f"[{i:3}] {short(l)}")
        return 0

    if a.classify:
        rows = json.load(open(a.classify))
        surv = [r for r in rows if r["build"] == "ok" and not killed(r)]

        def one(r):
            w = mutkit.workdir()
            try:
                return r, classify(w, r["mutation"])
            finally:
                shutil.rmtree(w, ignore_errors=True)
        with ThreadPoolExecutor(a.jobs) as ex:
            for r, (v, why) in ex.map(one, surv):
                r["class"], r["class_why"] = v, why
                print(f"[{r['id']:3}] {v:10} {r['desc']}  ({why})", flush=True)
        json.dump(rows, open(a.classify, "w"), indent=1)
        return 0

    if a.baseline:
        bad = 0
        with ThreadPoolExecutor(a.jobs) as ex:
            for r in ex.map(run_baseline, MODULES):
                print(r, flush=True)
                bad += killed(r) or r["build"] != "ok" or "crash" in r.values()
        return 1 if bad else 0

    ids = list(range(len(muts)))
    if a.only:
        ids = [int(x) for x in a.only.split(",")]
    elif a.quick:
        ids = ids[:20]
    ids = mutkit.shard(ids, a.shard)
    fingerprint = hashlib.sha256("\n".join(muts).encode()).hexdigest()[:16]
    t0 = time.time()
    rows = []
    with ThreadPoolExecutor(a.jobs) as ex:
        for r in ex.map(run_one, [(i, muts[i], a.quick, False) for i in ids]):
            r["sample"] = fingerprint
            rows.append(r)
            print(row_line(r), flush=True)
            json.dump(rows, open(a.json, "w"), indent=1)   # a run cut short keeps what it did
    json.dump(rows, open(a.json, "w"), indent=1)
    print("\n" + report(rows))
    print(f"wall time {time.time() - t0:.0f}s with {a.jobs} jobs")
    return 0


def row_line(r):
    stages = " ".join(f"{k}={r[k]}" for k in ("build", "cosim", "subset", "full", "formal") if k in r)
    return (f"[{r['id']:3}] {'KILLED  ' if killed(r) else 'SURVIVED' if r['build'] == 'ok' else 'BUILD-ER'} "
            f"{stages}  {r['desc']}  ({r['seconds']}s)")


def run_baseline(mod):
    """The unmutated design with `mod` written through the same netlist path:
    every stage must pass, or the campaign's verdicts for `mod` mean nothing."""
    work = mutkit.workdir()
    row = {"module": mod}
    try:
        make_mutant(work, f"mutate -mode none -module {mod}")
        row["build"], log = mutkit.build(work)
        if row["build"] != "ok":
            row["log"] = log[-800:]
            return row
        row["cosim"], row["cosim_failed"], _ = mutkit.cosim(work)
        row["subset"], row["subset_failed"], _ = mutkit.protocol(work, SUBSET, timeout=600)
        row["full"], row["full_failed"], _ = mutkit.protocol(work, keep_going=True)
        return row
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
