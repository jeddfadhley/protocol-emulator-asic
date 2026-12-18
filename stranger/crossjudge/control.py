"""Cross-vendor-judged round (CROSSJUDGE-PREREG.md, "The control"), part B:
breaks the examiner did not choose.

    python3 stranger/crossjudge/control.py <decoder>            # -> stranger/xj/<decoder>/control.txt
    python3 stranger/crossjudge/control.py --hidden <hidden.py> [--out <control.txt>]
    python3 stranger/crossjudge/control.py --calibrate [--out-dir <dir>] [--jobs 2]
                                                   # Round 5's sealed tests in stranger/r5/

For each of the selftest's three seeds (round5/selftest.py SEEDS) it draws
the hidden test's messages, builds the examiner's known-good waveform
H.synth(msgs), makes the three breaks of controls.faults() (unchanged:
flip, shift, cut, chosen by fixed rules on the wires the decoder reads,
never by looking at the decoder or the test) and judges each broken copy
with selftest.verdict() unchanged: the decoder's texts of ANNOTATION must
equal H.expected(msgs), no warning or error annotation, H.limits() empty.

The gate: at every seed the test rejects at least two of the breaks that
were made. A break faults() cannot make is "not made" and is not counted
(so a seed with fewer than two made breaks cannot meet the gate). The
known-good waveform itself must PASS (it is part A's check too; here it
shows a rejection comes from the break, not from the replay).

Exit status 0 only if the gate holds. The last line is CONTROL OK or
CONTROL FAILED. No model session, no network.
"""
import argparse
import concurrent.futures as cf
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STR = os.path.dirname(HERE)
ROOT = os.path.dirname(STR)
KIT = os.path.join(STR, "round5")
sys.path.insert(0, os.path.join(ROOT, "sw"))
sys.path.insert(0, STR)
sys.path.insert(0, KIT)

NEED_REJECT = 2


def judge(path):
    """Part B for one hidden test. Returns (ok, lines)."""
    import controls
    import r5common
    import selftest
    H = r5common.load(os.path.abspath(path), "hidden_control")
    bits = sorted(set(int(b) for b in H.CHANNELS.values()))
    lines = [f"hidden test: {os.path.relpath(os.path.abspath(path), ROOT)}",
             f"decoder {H.DECODER}, channels {H.CHANNELS}, wires judged {bits}",
             f"gate: at every seed, at least {NEED_REJECT} of the breaks made are rejected"]
    ok = True
    for seed in selftest.SEEDS:
        msgs = H.messages(random.Random(seed))
        want = list(H.expected(msgs))
        good = list(H.synth(msgs))
        v, why = selftest.verdict(H, good, want, msgs)
        lines.append(f"{seed} good (must PASS): {'PASS' if v else 'FAIL'}: {why[:240]}")
        if not v:
            ok = False
        made = rejected = 0
        for name, desc, samples in controls.faults(good, bits):
            if samples is None:
                lines.append(f"{seed} {name}: not made ({desc})")
                continue
            made += 1
            v, why = selftest.verdict(H, samples, want, msgs)
            if not v:
                rejected += 1
            lines.append(f"{seed} {name}: {'rejected' if not v else 'ACCEPTED'}: {desc}: {why[:240]}")
        held = rejected >= NEED_REJECT
        ok &= held
        lines.append(f"{seed}: {rejected} of {made} made breaks rejected: "
                     f"{'gate holds' if held else 'GATE MISSED'}")
    lines.append("CONTROL OK" if ok else "CONTROL FAILED")
    return ok, lines


def env_for(decoder):
    """The environment and folder selftest() in round5.py uses for this decoder."""
    import round5
    env, cwd = dict(os.environ), ROOT
    if decoder == round5.PRACTICE:
        env["PEMU_SIGROK_DIR"] = round5.practice_srd()
    if decoder == "ir_irmp":            # ctypes finds the IRMP library in the current folder
        lib = round5.build_libirmp()[0] if sys.platform == "darwin" else \
            os.path.join(ROOT, "build", "libirmp", "libirmp.so")
        cwd = os.path.dirname(lib)
        env["DYLD_LIBRARY_PATH" if sys.platform == "darwin" else "LD_LIBRARY_PATH"] = cwd
    return env, cwd


def run_one(decoder, hidden, out):
    """control.py --hidden in its own process (own folder and environment)."""
    env, cwd = env_for(decoder)
    t0 = time.time()
    r = subprocess.run([sys.executable, os.path.abspath(__file__), "--hidden", hidden, "--out", out],
                       capture_output=True, text=True, env=env, cwd=cwd)
    if r.returncode not in (0, 1) or not os.path.exists(out):
        with open(out, "w") as f:
            f.write(r.stdout + r.stderr + "\nCONTROL FAILED (the control itself raised)\n")
    return decoder, r.returncode == 0, time.time() - t0


def calibrate(out_dir, jobs):
    base = os.path.join(STR, "r5")
    names = [ln.strip() for ln in open(os.path.join(STR, "round5.txt"))
             if ln.strip() and not ln.startswith("#")]
    os.makedirs(out_dir, exist_ok=True)
    res = {}
    with cf.ThreadPoolExecutor(jobs) as ex:
        futs = [ex.submit(run_one, d, os.path.join(base, d, "hidden.py"),
                          os.path.join(out_dir, f"{d}.control.txt")) for d in names]
        for f in cf.as_completed(futs):
            d, ok, s = f.result()
            res[d] = ok
            print(f"{d}: {'gate holds' if ok else 'GATE MISSED'} ({s:.0f} s)", flush=True)
    miss = [d for d in names if not res[d]]
    lines = [f"Control gate calibration on Round 5's {len(names)} sealed hidden tests "
             f"(stranger/r5/, seal stranger/r5/SHA256SUMS); stranger/crossjudge/control.py, "
             f"no model session.",
             f"{len(names) - len(miss)} of {len(names)} meet the gate; {len(miss)} miss it"
             + (f": {', '.join(miss)}" if miss else "") + "."]
    for d in miss:                       # where each miss comes from
        for ln in open(os.path.join(out_dir, f"{d}.control.txt")):
            if "ACCEPTED" in ln or "not made" in ln or "GATE MISSED" in ln or "good (must PASS): FAIL" in ln:
                lines.append(f"  {d}: {ln.rstrip()[:400]}")
    with open(os.path.join(out_dir, "calibration.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return miss


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("decoder", nargs="?")
    ap.add_argument("--hidden")
    ap.add_argument("--out")
    ap.add_argument("--calibrate", action="store_true")
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "build", "crossjudge-calibration"))
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    if a.calibrate:
        miss = calibrate(a.out_dir, a.jobs)
        return 0 if not miss else 1
    if a.hidden:
        ok, lines = judge(a.hidden)
        text = "\n".join(lines) + "\n"
        if a.out:
            with open(a.out, "w") as f:
                f.write(text)
        print(text, end="")
        return 0 if ok else 1
    if not a.decoder:
        ap.error("give a decoder, --hidden or --calibrate")
    xj = os.path.join(STR, "xj", a.decoder)
    out = os.path.join(xj, "control.txt")
    if os.path.exists(out):
        sys.exit(f"{out} exists; never overwritten")
    d, ok, _ = run_one(a.decoder, os.path.join(xj, "hidden.py"), out)
    print(open(out).read().rstrip().splitlines()[-1])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
