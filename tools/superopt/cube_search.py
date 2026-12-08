"""Split a k-word search into opcode cubes and run CEGIS on each cube.

    python3 tools/superopt/cube_search.py <spec> <k> [--depth M] [--procs N] [--cap MIN]

The search space of k-word programs is cut into cubes by fixing the
opcode of words 0..M-1 (7 opcodes each for k <= 32). Every cube runs the
same CEGIS as superopt.py (yices for synthesis, z3 for the bounded check,
the long-run check), each starting from the spec's initial tests plus the
counterexamples other cubes found so far (any real environment is a valid
test for every cube). The cubes cover every program, so:
  every cube UNSAT  ->  no k-word program from S x C meets the spec;
  a cube FOUND      ->  a k-word program exists (it passed the checks).
A z3 cube that takes longer than --budget seconds is split into 8
sub-cubes on the next free 3-bit field (bits 7:5, then 4:2, then 12:10 of
each word in turn); the sub-cubes still cover the cube exactly.
Cubes run N at a time (N processes, each with one solver), and the whole
search stops after CAP minutes, reporting unresolved cubes.
"""

import argparse
import itertools
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import superopt as SO      # noqa: E402
import specs as SP         # noqa: E402

OPS = [0, 1, 2, 3, 4, 5, 7]


def env_key(e):
    return (e.T, tuple(e.q), tuple(e.tx), e.line0, e.time0)


def run_cube(name, k, cube, seeds, solver="yices", budget=None):
    """cube = (ops tuple, fields tuple)."""
    SO.BACKEND = solver
    SO.CUBES = 1
    SO.log = lambda *a: None
    spec = SP.SPECS[name]()
    t0 = time.time()
    ops, fields = cube
    try:
        words, cv, gv, st = SO.cegis(spec, k, ops=ops, seed_envs=seeds, fields=fields,
                                     timeout_s=budget)
    except SO.CubeTimeout as e:
        return cube, "SPLIT", None, list(e.args[0]) if e.args else [], time.time() - t0, 0
    if words is None:
        return cube, "UNSAT", None, cv, time.time() - t0, st["iters"]
    return cube, "FOUND", (words, cv, gv), [], time.time() - t0, st["iters"]


def split(cube, k):
    """8 sub-cubes on the [7:5] field of the first word whose field is free,
    then on its [4:2] bits, ...; None if nothing is left to split."""
    ops, fields = cube
    have = {(i, hi) for i, hi, lo, v in fields}
    for hi, lo in ((7, 5), (4, 2), (12, 10)):
        for i in range(k):
            if (i, hi) not in have:
                return [(ops, fields + ((i, hi, lo, v),)) for v in range(8)]
    return None


def show(cube):
    ops, fields = cube
    return f"{ops}" + ("".join(f" w{i}[{hi}:{lo}]={v}" for i, hi, lo, v in fields))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("k", type=int)
    ap.add_argument("--depth", type=int, default=2)
    ap.add_argument("--procs", type=int, default=3)
    ap.add_argument("--cap", type=float, default=90.0, help="minutes")
    ap.add_argument("--budget", type=float, default=120.0,
                    help="seconds per cube before it is split into 8 sub-cubes (z3 only)")
    ap.add_argument("--reverse", action="store_true",
                    help="take the cubes in reverse order (to run a second instance from the other end;"
                         " merge the two logs)")
    ap.add_argument("--only", help="comma-separated opcodes: search just this top-level cube")
    ap.add_argument("--rev-split", action="store_true",
                    help="take a split cube's sub-cubes in reverse order (helper runs)")
    ap.add_argument("--solver", default="yices", choices=["yices", "z3"],
                    help="synthesis solver (z3: an independent second solver)")
    a = ap.parse_args()
    opcodes = range(8) if a.k > 32 else OPS
    cubes = [(ops, ()) for ops in itertools.product(opcodes, repeat=a.depth)]
    if a.only:
        cubes = [(tuple(int(x) for x in a.only.split(",")), ())]
    if a.reverse:
        cubes.reverse()
    pool_envs = {}
    t0 = time.time()
    print(f"{a.spec} k={a.k} [{a.solver}]: {len(cubes)} cubes (opcodes of words 0..{a.depth - 1}), "
          f"{a.procs} at a time, cap {a.cap} min, timing=pipelined", flush=True)
    unsat, found, pending, stuck = [], [], list(cubes), []
    total = [len(cubes)]   # leaves of the cube tree
    with ProcessPoolExecutor(a.procs) as ex:
        running = {}
        while pending or running:
            while pending and len(running) < a.procs:
                ops = pending.pop(0)
                running[ex.submit(run_cube, a.spec, a.k, ops, list(pool_envs.values()), a.solver,
                                   a.budget if a.solver == "z3" else None)] = ops
            done, _ = wait(list(running), timeout=30, return_when=FIRST_COMPLETED)
            for f in done:
                ops = running.pop(f)
                ops_, res, prog, envs, secs, iters = f.result()
                for e in envs:     # test cases found by any cube help every cube
                    pool_envs.setdefault(env_key(e), e)
                if res == "SPLIT":
                    subs = split(ops, a.k)
                    if subs is None:
                        print(f"  cube {show(ops)}: timed out, nothing left to split", flush=True)
                        stuck.append(ops)
                        continue
                    pending[:0] = subs[::-1] if a.rev_split else subs
                    total[0] += len(subs) - 1
                    print(f"  cube {show(ops)}: over budget, split into 8", flush=True)
                elif res == "UNSAT":
                    unsat.append(ops)
                    for e in envs:
                        pool_envs.setdefault(env_key(e), e)
                    print(f"  cube {show(ops)}: UNSAT ({iters} rounds, {secs:.0f} s; "
                          f"{len(unsat)}/{total[0]} done, {(time.time() - t0) / 60:.1f} min)",
                          flush=True)
                else:
                    found.append((ops, prog))
                    from pemu.asm import disassemble
                    w, cv, gv = prog
                    print(f"  cube {show(ops)}: FOUND {[disassemble(x, cv['side_count']) for x in w]}"
                          f" config {cv}", flush=True)
            if found or (time.time() - t0) / 60 > a.cap:
                for f in running:
                    f.cancel()
                break
        if found or (time.time() - t0) / 60 > a.cap:
            # stop the workers and their yices children
            for p in list(getattr(ex, "_processes", {}).values()):
                os.system(f"pkill -P {p.pid} 2>/dev/null")
                p.kill()
            ex.shutdown(wait=False, cancel_futures=True)
    left = total[0] - len(unsat) - len(found)
    if found:
        print(f"RESULT {a.spec} k={a.k}: a {a.k}-word program EXISTS (see FOUND above)")
    elif left == 0:
        print(f"RESULT {a.spec} k={a.k}: all {total[0]} cubes UNSAT -> no {a.k}-word "
              f"program from S x C meets the spec ({(time.time() - t0) / 60:.1f} min)")
    else:
        print(f"RESULT {a.spec} k={a.k}: NOT FINISHED, {len(unsat)}/{total[0]} cubes UNSAT, "
              f"{left} unresolved after {(time.time() - t0) / 60:.1f} min")


if __name__ == "__main__":
    main()
