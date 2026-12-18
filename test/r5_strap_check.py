#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""The reset strap on judge 4, end to end (ROUND5-DEVIATIONS.md section 8;
CROSSJUDGE-PREREG.md, "The reset strap").

    python3 test/r5_strap_check.py <work-dir> [--sim verilator|icarus] [--case patched:spi ...]

Round 5's spi and wiegand hand-ins asked for the reset strap through the
model bench's internals (`bench.core.reset(strap=1)` before clock 0), which
the RTL harness does not have, so they failed judge 4 only for that. Since
15 Dec both benches and the RTL harness take the documented call,
`await bench.reset(strap=1)` (docs/programming.md, "Test bench"), and the
harness resets its lockstep model the same way.

This script shows, on the Round 5 judges, that the call closes the gap:
for each of the two hand-ins it builds, in <work-dir>, a copy whose only
change is that one call in place of the internals block, and runs

  judge 1   stranger/judge.py's judge() on the model (Round 5's seed)
  judge 4   test/stranger_rtl.py on the RTL, lockstep with the model

on both the copy (must PASS on both judges) and the published hand-in
(judge 4 must still FAIL, as published: attempts written before the call
existed keep their result). Nothing under stranger/ is changed; the copies
live in <work-dir> only. No RTL change (src/ is not touched).
--case kind:decoder runs only those (CI runs each in its own job; the
published wiegand-r5 takes 78 minutes on Verilator and its judge 4 FAIL is
already published, run 49386267443, so CI reruns the published spi-r5 only).
Prints one line per run and STRAP CHECK OK or STRAP CHECK FAILED.
"""
import argparse
import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STR = os.path.join(ROOT, "stranger")

PATCH = {
    "spi": ('''    core = getattr(bench, "core", None)
    if core is not None and getattr(bench, "cycles", 1) == 0 and hasattr(core, "reset"):
        core.reset(strap=1)
''', '''    await bench.reset(strap=1)
'''),
    "wiegand": ('''    core = getattr(bench, "core", None)
    strapped = False
    if core is not None and getattr(bench, "cycles", 1) == 0 and hasattr(core, "reset"):
        saved = bench.ui_drive
        bench.ui_drive = saved | 0x80
        core.reset(strap=1)
        strapped = True
''', '''    await bench.reset(strap=1)
    strapped = False
'''),
}


def tree(work, kind):
    """<work>/<kind>/stranger/<d>-r5/ for both decoders, with links to the
    real hidden tests, kit and sw/ so the generated shim loads unchanged."""
    base = os.path.join(work, kind)
    s = os.path.join(base, "stranger")
    os.makedirs(s, exist_ok=True)
    for name, target in (("r5", os.path.join(STR, "r5")), ("round5", os.path.join(STR, "round5"))):
        if not os.path.exists(os.path.join(s, name)):
            os.symlink(target, os.path.join(s, name))
    if not os.path.exists(os.path.join(base, "sw")):
        os.symlink(os.path.join(ROOT, "sw"), os.path.join(base, "sw"))
    for d, (old, new) in PATCH.items():
        src, dst = os.path.join(STR, f"{d}-r5"), os.path.join(s, f"{d}-r5")
        if os.path.exists(dst):
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
        if kind == "patched":
            h = os.path.join(dst, "handin.py")
            text = open(h).read()
            assert text.count(old) == 1, f"{d}: the internals block is not where it was"
            open(h, "w").write(text.replace(old, new))
    return s


def judge1(sdir, proto):
    spec = importlib.util.spec_from_file_location("judge_strap", os.path.join(STR, "judge.py"))
    J = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(J)
    J.HERE = sdir                       # load the attempt from the copy; seeds stay Round 5's
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        ok = J.judge(proto)
    out = buf.getvalue().strip().splitlines()
    return bool(ok), (out[-1] if out else "")


def judge4(sdir, proto, out, sim):
    os.makedirs(out, exist_ok=True)
    build = os.path.join(os.path.dirname(out), f"build-{sim}")
    cmd = [sys.executable, os.path.join(HERE, "stranger_rtl.py"), "--sim", sim, "--dir", sdir,
           "--out", out, "--build", build, proto]
    subprocess.run(cmd, capture_output=True, text=True)
    res = os.path.join(out, f"{proto}.rtl.json")
    if not os.path.exists(res):
        return False, "no result (see " + os.path.join(out, f"{proto}.rtl.log") + ")"
    r = json.load(open(res))
    ls = r.get("lockstep") or {}
    return r["verdict"] == "PASS" and ls.get("match", False), \
        (f"{r['verdict']}, {r['decoded']}/{r['expected']} texts, {r['warnings']} warnings, "
         f"lockstep {'match' if ls.get('match') else 'MISMATCH'} over {ls.get('clocks_compared')} clocks")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work")
    ap.add_argument("--sim", default="verilator")
    ap.add_argument("--case", action="append", default=[],
                    help="kind:decoder, kind patched or published (default: all four)")
    a = ap.parse_args()
    work = os.path.abspath(a.work)
    if " " in work:
        sys.exit("the work dir must have no space in its path (the simulators refuse one)")
    ok = True
    cases = [tuple(c.split(":")) for c in a.case] or [(k, d) for k in ("patched", "published") for d in PATCH]
    for kind, d in cases:
        assert kind in ("patched", "published") and d in PATCH, (kind, d)
        s = tree(work, kind)
        p = f"{d}-r5"
        v1, w1 = judge1(s, p)
        v4, w4 = judge4(s, p, os.path.join(work, kind, "out"), a.sim)
        want4 = kind == "patched"
        good = v1 and (v4 == want4)
        ok &= good
        print(f"{'ok ' if good else 'BAD'} {kind:9} {p:11} judge 1: {'PASS' if v1 else 'FAIL'} ({w1}); "
              f"judge 4: {'PASS' if v4 else 'FAIL'} ({w4}); want judge 4 {'PASS' if want4 else 'FAIL'}",
              flush=True)
    print("STRAP CHECK OK" if ok else "STRAP CHECK FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
