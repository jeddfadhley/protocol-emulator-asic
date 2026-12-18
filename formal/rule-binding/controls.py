#!/usr/bin/env python3
"""Step B4 negative controls. Each control is one edit to a COPY of one file;
the check it targets must then FAIL (a control that passes is a failed
control). A control whose edit string is missing, ambiguous or changes
nothing is an ERROR, not a pass. Every control is built in its own folder
with its own copies of every file the check reads, so a control can never
read the unedited original (B1's lesson).

  py_*    a mutated copy of sw/pemu/oblivious.py: enumerate.py --fail-fast
          must report a mismatch against obl_word.v
  rule_*  a mutated copy of formal/oblivious-all/rule.vh: the miter
          (sat.ys and ABC) must find an input where it and obl_word.v disagree
  tr_*    a mutated copy of obl_word.v: the miter must fail AND the
          enumeration must fail (the bridge is held from both sides)

Usage: controls.py [-j N] [--enum-jobs N] [names...]   (default: all)
"""

import argparse
import concurrent.futures as cf
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
OBL = os.path.join(ROOT, "sw", "pemu", "oblivious.py")
RULE = os.path.join(ROOT, "formal", "oblivious-all", "rule.vh")
NI_RULE = os.path.join(ROOT, "formal", "oblivious-chip", "ni_rule.v")
TR = os.path.join(HERE, "obl_word.v")

# name: (file, old, new, what it breaks)
PY = {
    "py_in_src_2_0": ("if IN_SRC[dst] in t:", "if IN_SRC[src] in t:",
                      "the real bug fixed on 16 Dec (21ffbbb6): IN's source read from bits 2:0"),
    "py_in_crc": ("if cfg.crc_in and n == 1:", "if cfg.crc_in and n == 2:", "the CRC feed on `in`"),
    "py_out_crc": ("if cfg.crc_out and n == 1:", "if cfg.crc_out and n == 2:", "the CRC feed on `out`"),
    "py_out_isr": ("{1: {X}, 2: {Y}, 6: {ISR}}", "{1: {X}, 2: {Y}}", "`out isr` taints ISR"),
    "py_mov_dst_crc": ("{1: X, 2: Y, 3: CRC, 6: ISR, 7: OSR}", "{1: X, 2: Y, 6: ISR, 7: OSR}", "`mov crc` taints CRC"),
    "py_mov_swap": ("srcs = {CRC}", "srcs = {MOV_SRC[src]}", "`mov crc` op 3 (swap V and H) reads only CRC"),
    "py_src_time": ("5: DATA, 6: ISR", "5: None, 6: ISR", "TIME counted as data"),
    "py_fixpoint": ("                t |= new\n                changed = True", "                t |= new",
                    "the fixpoint: one pass only"),
    "py_jmp_y": ("3: {Y}, 4: {Y}, 5: {X, Y}, 6: {DATA}}", "3: {Y}, 4: set(), 5: {X, Y}, 6: {DATA}}", "`jmp y--` reads Y"),
    "py_jmp_pin": ("5: {X, Y}, 6: {DATA}}.get(f, set())", "5: {X, Y}}.get(f, set())", "`jmp pin` reads data"),
    "py_skip_sel": ("sel = w & 15", "sel = w & 7", "skip/wake condition bits 3:0"),
    "py_no_wake": ("elif op == OP_SET and f in (5, 6):", "elif op == OP_SET and f == 6:", "`wake` is a decision"),
    "py_out_pc": ("elif op == OP_OUT and f == 5:", "elif op == OP_OUT and f == 7:", "`out pc`"),
    "py_mov_pc": ("elif op == OP_MOV and f == 5 and MOV_SRC[w & 7] in t:",
                  "elif op == OP_MOV and f == 5 and MOV_SRC[w & 7] in t and w & 8:", "`mov pc` from data"),
    "py_wait_edge_4b": ("(idx if src == 1 else idx & 7)", "(idx if src == 1 else idx & 15)", "edge waits use index bits 2:0"),
    "py_wait_pin_abs": ("reads = [(ib + (idx", "reads = [(0 + (idx", "pin waits are relative to IN_BASE"),
    "py_wait_no_edge": ("f & 3 != 2 and fed", "f & 3 not in (2, 3) and fed", "edge waits are checked"),
    "py_fed_diff": ("pins.append((ob + 1) % 16)", "pins.append((ob + 2) % 16)", "DIFF mirrors onto OUT_BASE + 1"),
    "py_fed_n": ("pins = [(ob + i) % 16 for i in range(n)]", "pins = [(ob + i) % 16 for i in range(n - 1)]",
                 "an `out` writes n pins"),
    "py_fed_count": ('n = getattr(cfg, "out_count", None) or 16', 'n = getattr(cfg, "out_count", None) or 15',
                     "unknown OUT_COUNT means 16 pins"),
    "py_fed_mov_taint": ("elif op == OP_MOV and f in (0, 4) and MOV_SRC[w & 7] in t:",
                         "elif op == OP_MOV and f in (0, 4) and MOV_SRC[w & 7] in t - {X}:",
                         "`mov pins, x` with X tainted writes data"),
    "py_ib_unknown": ("            elif ib is None:\n                reads = range(16)",
                      "            elif ib is None:\n                reads = [idx]", "unknown IN_BASE means any pin"),
}
RULE_LINES = ["JMP-X", "JMP-Y", "JMP-XY", "JMP-PIN", "SKIP", "WAKE", "OUT-PC", "MOV-PC", "WAIT-GPIO", "WAIT-PIN",
              "WAIT-EDGE", "FB-OUT", "FB-MOV", "FB-DIFF", "MAC", "IN-ISR", "IN-CRC", "OUT-X", "OUT-Y", "OUT-ISR",
              "OUT-CRC", "MOV-X", "MOV-Y", "MOV-CRC", "MOV-ISR"]
RULE_SEM = {
    "rule_time_not_data": ("      3'd5: tsrc = 1'b1;   // TIME", "      3'd5: tsrc = 1'b0;   // TIME",
                           "TIME counted as data (the rule gets wider than the checker)"),
    "rule_in_src_2_0": ("tsrc(r_f) && !tisr", "tsrc(r_s) && !tisr", "IN's source from bits 2:0 (ISR line)"),
    "rule_env_rot": ("{envmask, envmask} >> r_in_base", "{envmask, envmask} >> r_out_base", "IN_BASE rotation"),
    "rule_mirror": ("r_rotl(16'h0002, r_out_base)", "r_rotl(16'h0004, r_out_base)", "DIFF mirror pin"),
    "rule_crc_swap_op": ("instr[4:3] != 2'd3", "instr[4:3] != 2'd2", "which MOV CRC op is the swap"),
    "rule_out_cnt": ("(r_pcf[3:0] == 4'd0) ? 5'd16", "(r_pcf[3:0] == 4'd0) ? 5'd15", "OUT_COUNT 0 means 16"),
}
TR_MUT = {
    "tr_wait_edge": ("default: rp = ib + {1'b0, w[2:0]};", "default: rp = ib + w[3:0];", "the edge wait's pin"),
    "tr_fed_diff": ("if (diff) fed = fed | (16'h0001 << ((ob + 1) & 15));",
                    "if (diff) fed = fed | (16'h0001 << ((ob + 2) & 15));", "the DIFF mirror"),
}


def edit(src, dst, old, new):
    with open(src) as f:
        s = f.read()
    if s.count(old) != 1:
        raise RuntimeError(f"edit string found {s.count(old)} times in {src}: {old!r}")
    t = s.replace(old, new)
    if t == s:
        raise RuntimeError("edit changes nothing")
    with open(dst, "w") as f:
        f.write(t)


def miter_dir(d, rule_src=RULE, tr_src=TR):
    """A self-contained copy of the miter in d; returns (sat_ok, abc_ok)."""
    for f in (NI_RULE, os.path.join(HERE, "miter.v"), os.path.join(HERE, "abc_top.v")):
        shutil.copy(f, d)
    if rule_src != os.path.join(d, "rule.vh"):
        shutil.copy(rule_src, os.path.join(d, "rule.vh"))
    if tr_src != os.path.join(d, "obl_word.v"):
        shutil.copy(tr_src, os.path.join(d, "obl_word.v"))
    rd = "read_verilog -I. ni_rule.v\nread_verilog obl_word.v miter.v\n"
    sat = subprocess.run(["yosys", "-p", rd.replace("\n", "; ") +
                          "prep -top miter; flatten; sat -prove ok 1 -verify"],
                         cwd=d, capture_output=True, text=True)
    sat_ok = "SUCCESS!" in sat.stdout
    sat_fail = "model found: FAIL!" in sat.stdout
    a = subprocess.run(["yosys", "-p", rd.replace("\n", "; ") + "read_verilog abc_top.v; prep -top abc_top; "
                        "flatten; techmap; setundef -undriven -zero; aigmap; opt_clean -purge; write_aiger m.aig"],
                       cwd=d, capture_output=True, text=True)
    abc = subprocess.run(["yosys-abc", "-c", "read_aiger m.aig; strash; dsat"], cwd=d, capture_output=True, text=True)
    abc_unsat = "UNSATISFIABLE" in abc.stdout
    abc_sat = "SATISFIABLE" in abc.stdout and not abc_unsat
    if not (sat_ok or sat_fail) or not (abc_unsat or abc_sat) or a.returncode:
        raise RuntimeError(f"miter did not run in {d}: {sat.stdout[-400:]} {sat.stderr[-400:]} {abc.stdout[-200:]}")
    return sat_ok, abc_unsat


def enum_fails(d, obl_path, enum_jobs, extra_env=None):
    """Run enumerate.py (from a copy in d when the transcription is mutated) and
    say whether it reported a mismatch; returns (failed, first mismatch, seconds)."""
    script = os.path.join(d, "enumerate.py") if extra_env else os.path.join(HERE, "enumerate.py")
    t0 = time.time()
    r = subprocess.run([sys.executable, script, "--oblivious", obl_path, "--jobs", str(enum_jobs),
                        "--fail-fast", "--chunk", "8", "--json", os.path.join(d, "enum.json")],
                       capture_output=True, text=True)
    first = None
    try:
        with open(os.path.join(d, "enum.json")) as f:
            j = json.load(f)
        first = j["first"][0] if j["first"] else None
        failed = j["verdict"] == "FAIL" and j["mismatches"] > 0
    except (OSError, ValueError, KeyError):
        raise RuntimeError(f"enumerate.py did not run: {r.stdout[-400:]} {r.stderr[-800:]}")
    return failed, first, round(time.time() - t0, 1)


def run_one(name, enum_jobs):
    d = tempfile.mkdtemp(prefix=f"b4ctl-{name}-")
    try:
        if name in PY:
            old, new, what = PY[name]
            dst = os.path.join(d, "oblivious.py")
            edit(OBL, dst, old, new)
            failed, first, sec = enum_fails(d, dst, enum_jobs)
            return dict(name=name, what=what, check="enumerate.py", caught=failed, first=first, seconds=sec)
        if name.startswith("rule_"):
            if name in RULE_SEM:
                old, new, what = RULE_SEM[name]
                edit(RULE, os.path.join(d, "rule.vh"), old, new)
            else:
                tag = name[len("rule_line_"):]
                with open(RULE) as f:
                    lines = f.read().split("\n")
                keep = [ln for ln in lines if f"[R:{tag}]" not in ln]
                if len(lines) - len(keep) != 1:
                    raise RuntimeError(f"tag {tag} on {len(lines) - len(keep)} lines")
                with open(os.path.join(d, "rule.vh"), "w") as f:
                    f.write("\n".join(keep))
                what = f"rule line [R:{tag}] deleted"
            t0 = time.time()
            sat_ok, abc_ok = miter_dir(d, rule_src=os.path.join(d, "rule.vh"))
            return dict(name=name, what=what, check="miter (yosys sat, ABC dsat)",
                        caught=(not sat_ok) and (not abc_ok), sat_proved=sat_ok, abc_proved=abc_ok,
                        seconds=round(time.time() - t0, 1))
        if name in TR_MUT:
            old, new, what = TR_MUT[name]
            edit(TR, os.path.join(d, "obl_word.v"), old, new)
            t0 = time.time()
            sat_ok, abc_ok = miter_dir(d, tr_src=os.path.join(d, "obl_word.v"))
            # the enumeration against the mutated transcription: a private copy of the tools
            for f in ("enumerate.py", "aig.py"):
                shutil.copy(os.path.join(HERE, f), d)
            os.makedirs(os.path.join(d, "build"))
            y = subprocess.run(["yosys", "-p", "read_verilog obl_word.v; synth -flatten -top obl_word; "
                                "setundef -undriven -zero; aigmap; opt_clean; "
                                "write_aiger -ascii -map build/obl_word.map build/obl_word.aag"],
                               cwd=d, capture_output=True, text=True)
            if y.returncode:
                raise RuntimeError(y.stderr[-400:])
            env_sw = os.path.join(ROOT, "sw")
            with open(os.path.join(d, "enumerate.py")) as f:
                s = f.read()
            s = s.replace('SW = os.path.normpath(os.path.join(HERE, "..", "..", "sw"))', f"SW = {env_sw!r}")
            with open(os.path.join(d, "enumerate.py"), "w") as f:
                f.write(s)
            failed, first, sec = enum_fails(d, OBL, enum_jobs, extra_env=True)
            return dict(name=name, what=what, check="miter and enumerate.py", caught=(not sat_ok) and (not abc_ok)
                        and failed, sat_proved=sat_ok, abc_proved=abc_ok, enum_failed=failed, first=first,
                        seconds=round(time.time() - t0, 1))
        raise RuntimeError(f"unknown control {name}")
    except Exception as e:                       # an ERROR, never a pass
        return dict(name=name, caught=False, error=str(e))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("-j", type=int, default=2, help="controls in parallel")
    ap.add_argument("--enum-jobs", type=int, default=1, help="enumerate.py workers per control")
    ap.add_argument("--json")
    ap.add_argument("names", nargs="*")
    a = ap.parse_args()
    allnames = list(PY) + [f"rule_line_{t}" for t in RULE_LINES] + list(RULE_SEM) + list(TR_MUT)
    names = a.names or allnames
    t0 = time.time()
    res = []
    with cf.ThreadPoolExecutor(a.j) as ex:
        for r in ex.map(lambda n: run_one(n, a.enum_jobs), names):
            res.append(r)
            print(f"{'CAUGHT' if r['caught'] else 'NOT CAUGHT' if 'error' not in r else 'ERROR'}  {r['name']}"
                  f"  {r.get('seconds', '')}s  {r.get('error', '') or (r.get('first') or '')}", flush=True)
    n = sum(r["caught"] for r in res)
    out = dict(controls=len(res), caught=n, seconds=round(time.time() - t0, 1),
               verdict="PASS" if n == len(res) else "FAIL", results=res)
    print(f"{n} of {len(res)} controls caught ({out['seconds']} s)")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(out, f, indent=1)
    sys.exit(0 if n == len(res) else 1)


if __name__ == "__main__":
    main()
