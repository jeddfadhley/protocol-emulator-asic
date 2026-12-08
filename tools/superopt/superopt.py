"""PEMU superoptimiser: let a solver write the shortest program for a spec.

    python3 tools/superopt/superopt.py <spec> --kmin K --kmax K --yices [--out F.pasm]
    python3 tools/superopt/superopt.py <spec> --check F.pasm --cfg field=value ...
    python3 tools/superopt/superopt.py --list

Specs (specs.py): uart_tx, irda_tx, irda_tx_L16, ws2812, edge_stamp,
edge_stamp_any, sent_rx. Needs python z3 (formula building, proofs) and,
with --yices, yices-smt2 on the PATH (the synthesis queries: much faster).

How it works
------------
engine.py turns one PEMU engine into a z3 formula, tick by tick, with every
instruction word of a k-word program and every configuration field (pin
bases and counts, shift directions, autopush/autopull and thresholds, wrap
points, initial X / Y / CRC) left unknown. A spec (specs.py) says what the
pin waveform or the RX words must be, as a formula over that trace.
check_encoding.py checks engine.py against sw/pemu/model.py on random
programs.

For a given k the search runs CEGIS (counterexample-guided inductive
synthesis):
  1. SYNTHESISE: ask the solver for k words + a configuration that meet the
     spec on a few concrete test environments (bytes, push times, input
     waveforms), cut to short prefixes.
  2. VERIFY (bounded check): fix that program and ask z3 for ANY
     environment in the spec's symbolic families (every pair of 16-bit TX
     words at every listed push timing, every input waveform of the
     bounded length that respects the spec's edge spacing, TIME starting
     anywhere) on which it fails. A failure is cut to its shortest failing
     prefix, added to the tests, and we go back to 1.
  3. LONG RUN: a candidate that passes 2 is also run for 1.1M ticks on
     sw/pemu/model.py beside the shipped program (longrun.py), to catch
     the one thing a short window cannot see: a 16-bit counter that runs
     out much later. A candidate that fails is excluded and we go back to 1.
  If step 1 is UNSAT, no k-word program from S with any configuration from
  C meets the spec even on those few test prefixes, so none meets the full
  spec: this is the minimality proof. It holds for every smaller k too (a
  shorter program padded with an unreachable word would be a k-word one).
S and C are stated in engine.py's docstring. Results are specific to CLKDIV
0, where a general zero-delay redirect reserves one refill tick. Programs may only
write the signal pin (input specs: no pin at all) and must keep the PC
inside their own k words.

--check checks a given .pasm (bounded check + model.py replay + long run);
--hand also checks the shipped program against the same spec (a sanity
check of the spec). Results, commands and run times: RESULTS.txt.
"""

import argparse
import os
import random
import sys
import time

import z3

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))

from engine import Config, Env, Trace, run, word_in_S   # noqa: E402
from modelrun import run_model                           # noqa: E402
from longrun import long_check                           # noqa: E402
import specs as SP                                       # noqa: E402
from pemu.asm import assemble_file, disassemble          # noqa: E402

PROGRAMS = os.path.join(HERE, "..", "..", "sw", "programs")

# The shipped programs' documented configurations (their header comments),
# in engine.py's configuration terms. Pin P = Q = 8.
HAND_CFG = {
    "uart_tx": dict(out_base=8, set_base=8, set_count=1, out_right=True, x=7),
    "irda_tx": dict(out_base=8, set_base=8, set_count=1, out_right=True),
    "ws2812": dict(side_base=8, autopull=True, pull_thresh=8),
    "edge_stamp": dict(in_base=8, autopush=True),
    "sent_rx": dict(in_base=8, autopush=True),
}
CFG_DEFAULT = dict(out_base=0, set_base=0, side_base=0, in_base=0, jmp_pin=0, out_count=1,
                   set_count=0, side_count=0, in_right=False, out_right=False,
                   autopush=False, autopull=False, push_thresh=16, pull_thresh=16,
                   x=0, y=0, crc=0, trap=0)


def log(*a):
    print(*a, flush=True)


def const_words(words):
    return [z3.BitVecVal(w, 16) for w in words]


def concretize(env, m):
    q = [z3.is_true(m.eval(v, model_completion=True)) if z3.is_expr(v) else v for v in env.q]
    tx = [(a, m.eval(w, model_completion=True).as_long() if z3.is_expr(w) else w)
          for a, w in env.tx]
    t0 = m.eval(env.time0, model_completion=True).as_long() if z3.is_expr(env.time0) \
        else env.time0
    return Env(env.T, q=[int(v) for v in q], tx=tx, line0=env.line0, time0=t0)


def verify(spec, words, cfgv, gv, envs=None):
    """Bounded proof over the spec's symbolic environment families.
    Returns None (proved) or a concrete counterexample Env."""
    k = len(words)
    cfg = Config(k, fixed=cfgv)
    if not z3.is_true(z3.simplify(z3.And(*cfg.cons))):
        raise ValueError("configuration outside the superoptimizer's search space")
    if not all(z3.is_true(z3.simplify(word_in_S(w, k))) for w in const_words(words)):
        raise ValueError("program uses an instruction outside the superoptimizer's search subset")
    gc = {n: z3.BitVecVal(v, spec.globals_[n]) for n, v in gv.items()}
    for env in envs or spec.symbolic_envs():
        tr = run(const_words(words), cfg, env, SP.P, SP.Q)
        s = z3.Solver()
        s.add(*getattr(env, "assume", []))
        s.add(z3.Not(spec.constraint(tr, env, gc)))
        r = s.check()
        if r == z3.sat:
            return concretize(env, s.model())
        assert r == z3.unsat, r
    return None


def check_on_model(spec, words, cfgv, gv, env):
    """Replay on sw/pemu/model.py and evaluate the spec on that trace."""
    line, rx, ok = run_model(words, cfgv, env, SP.P, SP.Q)
    tr = Trace()
    tr.line = [z3.BoolVal(bool(v)) for v in line]
    rxd = dict(rx)
    tr.push = [(z3.BoolVal(t in rxd), z3.BitVecVal(rxd.get(t, 0), 16)) for t in range(len(line))]
    tr.valid = [z3.BoolVal(ok)]
    if len(line) < env.T:
        return False
    gc = {n: z3.BitVecVal(v, spec.globals_[n]) for n, v in gv.items()}
    return z3.is_true(z3.simplify(spec.constraint(tr, env, gc)))


def truncate(env, T):
    e = Env(T, q=env.q[:T], tx=[(a, w) for a, w in env.tx if a < T], line0=env.line0,
            time0=env.time0)
    return e


def meets(spec, words, cv, gv, env):
    """Concrete check, on the z3 encoding, of one concrete environment."""
    gc = {n: z3.BitVecVal(v, spec.globals_[n]) for n, v in gv.items()}
    tr = run(const_words(words), Config(len(words), fixed=cv), env, SP.P, SP.Q)
    return z3.is_true(z3.simplify(spec.constraint(tr, env, gc)))


def shortest_failing_prefix(spec, words, cv, gv, env):
    """Specs are prefix-closed, so the failing prefixes of env are exactly
    those at least as long as the shortest one: binary search for it."""
    lo, hi = 1, env.T          # meets(prefix lo-1) may hold, meets(prefix hi) fails
    assert not meets(spec, words, cv, gv, env)
    while lo < hi:
        mid = (lo + hi) // 2
        if meets(spec, words, cv, gv, truncate(env, mid)):
            lo = mid + 1
        else:
            hi = mid
    return truncate(env, hi)


PREFIX0 = 40   # initial test environments are cut to this many ticks
LONG = True      # long-run differential check of every candidate (longrun.py)
BACKEND = "z3"   # or "yices": solve the synthesis queries with yices-smt2


class YicesModel:
    """Just enough of a z3 model for cegis(): eval() of declared constants."""

    def __init__(self, vals):
        self.vals = vals

    def eval(self, e, model_completion=True):
        if z3.is_true(e) or z3.is_false(e) or z3.is_bv_value(e):
            return e
        v = self.vals[str(e)]
        return z3.BoolVal(v) if isinstance(v, bool) else z3.BitVecVal(v, e.size())


class SmtText:
    """The assertions of a query as SMT-LIB text, each serialised once
    (re-serialising the whole growing query every round is very slow)."""

    def __init__(self):
        self.decls = {}
        self.parts = []

    def add(self, *fs):
        for f in fs:
            tmp = z3.Solver()
            tmp.add(f)
            body = []
            for line in tmp.to_smt2().splitlines():
                if line.startswith("(declare-fun"):
                    self.decls[line] = None
                elif line.startswith(("(set-info", "(check-sat", ";")):
                    continue
                else:
                    body.append(line)
            self.parts.append("\n".join(body))

    def text(self):
        return "(set-logic QF_BV)\n" + "\n".join(self.decls) + "\n" + "\n".join(self.parts) + "\n"


CUBES = 1   # >1: split each query on word 0's opcode, solve the cubes in parallel


def yices_check(smt, decls, words):
    """Solve the query with yices-smt2. Returns (z3.sat, YicesModel) or
    (z3.unsat, None). With CUBES > 1 the query is split on the opcode of
    word 0 (every opcode of S is a cube, so UNSAT of all cubes is UNSAT)."""
    import re
    import subprocess
    import tempfile
    names = [str(d) for d in decls]
    tail = "(check-sat)\n" + "".join(f"(get-value ({n}))\n" for n in names)
    base = smt.text()
    if CUBES > 1:
        k = len(words)
        ops = [0, 1, 2, 3, 4, 5, 7] + ([6] if k > 32 else [])
        cubes = [f"(assert (= ((_ extract 15 13) {words[0]}) #b{op:03b}))\n" for op in ops]
    else:
        cubes = [""]
    paths, procs = [], []
    for c in cubes:
        with tempfile.NamedTemporaryFile("w", suffix=".smt2", delete=False) as f:
            f.write(base + c + tail)
            paths.append(f.name)
    pending = list(range(len(cubes)))
    running = {}
    out = None
    try:
        while pending or running:
            while pending and len(running) < CUBES:
                i = pending.pop(0)
                running[i] = subprocess.Popen(["yices-smt2", paths[i]], stdout=subprocess.PIPE,
                                              stderr=subprocess.PIPE, text=True)
            time.sleep(0.2)
            for i, p in list(running.items()):
                if p.poll() is None:
                    continue
                o = p.stdout.read()
                del running[i]
                first = o.split("\n", 1)[0].strip()
                assert first in ("sat", "unsat"), o[:200] + p.stderr.read()[:300]
                if first == "sat":
                    out = o
                    break
            if out is not None:
                break
    finally:
        for p in running.values():
            p.kill()
        for pth in paths:
            os.unlink(pth)
    if out is None:
        return z3.unsat, None
    vals = {}
    for n, v in re.findall(r"\(\(\s*(\S+)\s+(#b[01]+|true|false)\s*\)\)", out):
        vals[n] = (v == "true") if v in ("true", "false") else int(v[2:], 2)
    return z3.sat, YicesModel(vals)


class CubeTimeout(Exception):
    pass


def cegis(spec, k, max_iter=80, ops=None, seed_envs=(), fields=(), timeout_s=None):
    """Returns (words, cfg, globals, stats) or (None, examples, None, stats) if UNSAT.
    ops: optional opcodes for words 0.. (a cube of the search space).
    seed_envs: extra test environments to start from (e.g. counterexamples
    found by other cubes; any real environment is a valid test)."""
    t0 = time.time()
    words = [z3.BitVec(f"w{i}", 16) for i in range(k)]
    cfg = Config(k, fixed=spec.fixed)
    s = z3.Solver()
    smt = SmtText()
    base = list(cfg.cons) + [word_in_S(w, k) for w in words]
    base += [z3.Extract(15, 13, words[i]) == op for i, op in enumerate(ops or ())]
    # fields: extra cube constraints (word index, hi bit, lo bit, value)
    base += [z3.Extract(hi, lo, words[i]) == v for i, hi, lo, v in fields]
    s.add(*base)
    if BACKEND == "yices":
        smt.add(*base)
    examples = []

    def add(env):
        examples.append(env)
        tr = run(words, cfg, env, SP.P, SP.Q)
        f = spec.constraint(tr, env, spec.g)
        if BACKEND == "yices":
            smt.add(f)
        else:
            s.add(f)

    # Start from short prefixes: a prefix of a test is a necessary condition,
    # so UNSAT on prefixes still proves that no k-word program exists.
    for env in spec.initial_envs():
        add(truncate(env, min(env.T, PREFIX0)))
    for env in seed_envs:
        add(env)
    decls = [v for v in list(words) + list(cfg.v.values()) + list(spec.g.values())
             if z3.is_const(v) and v.decl().kind() == z3.Z3_OP_UNINTERPRETED]
    for it in range(max_iter):
        if BACKEND == "yices":
            r, m = yices_check(smt, decls, words)
        elif CUBES > 1:
            # z3, one opcode cube of word 0 at a time (sequential, one process)
            ops = [0, 1, 2, 3, 4, 5, 7] + ([6] if k > 32 else [])
            r, m = z3.unsat, None
            for op in ops:
                rc = s.check(z3.Extract(15, 13, words[0]) == op)
                log(f"    z3 cube op0={op}: {rc} ({time.time() - t0:.0f} s)")
                assert rc in (z3.sat, z3.unsat), rc
                if rc == z3.sat:
                    r, m = z3.sat, s.model()
                    break
        else:
            if timeout_s is not None:
                left = timeout_s - (time.time() - t0)
                if left <= 0:
                    raise CubeTimeout(examples)
                s.set("timeout", int(left * 1000))
            r = s.check()
            if r == z3.unknown and timeout_s is not None:
                raise CubeTimeout(examples)
            m = s.model() if r == z3.sat else None
        if r == z3.unsat:
            return None, examples, None, dict(iters=it + 1, secs=time.time() - t0)
        assert r == z3.sat, r
        wv = [m.eval(w, model_completion=True).as_long() for w in words]
        cv = cfg.value(m)
        gv = {n: m.eval(v, model_completion=True).as_long() for n, v in spec.g.items()}
        log(f"  k={k} iter {it}: candidate {[disassemble(w, cv['side_count']) for w in wv]}")
        cex = verify(spec, wv, cv, gv)
        if cex is None:
            why = long_check(spec, wv, cv, gv, HAND_CFG, CFG_DEFAULT) if LONG else None
            if why is None:
                return wv, cv, gv, dict(iters=it + 1, secs=time.time() - t0,
                                        examples=len(examples))
            # correct in the proof window but not over a long run (a 16-bit
            # counter running out, typically): exclude only this assignment.
            # The same words with another TRAP or wrap can have different timing.
            log(f"    passes the bounded check but fails the long run ({why}): excluded")
            block = z3.Or(*[w != v for w, v in zip(words, wv)],
                          *[cfg[n] != v for n, v in cv.items()], *[spec.g[n] != v for n, v in gv.items()])
            s.add(block)
            if BACKEND == "yices":
                smt.add(block)
            continue
        cex = shortest_failing_prefix(spec, wv, cv, gv, cex)
        log(f"    counterexample ({cex.T} ticks): tx={cex.tx} "
            f"q={''.join(map(str, cex.q)) if any(cex.q) else '-'} time0={cex.time0}")
        add(cex)
    raise RuntimeError("CEGIS did not converge")


def simplify_cfg(spec, words, cv, gv):
    """Reset every configuration field the program does not need to its
    reset/EngineConfig default, keeping the bounded check valid."""
    cv = dict(cv)
    for name, dflt in CFG_DEFAULT.items():
        if cv.get(name) == dflt:
            continue
        trial = dict(cv, **{name: dflt})
        if verify(spec, words, trial, gv) is None:
            cv = trial
    return cv


def to_pasm(name, words, cfg, spec, comment):
    sc = cfg["side_count"]
    k = len(words)
    lines = [f".program {name}"]
    lines += ["; " + c for c in comment]
    cfg_txt = ", ".join(f"{n}={v}" for n, v in cfg.items()
                        if n not in ("wrap_bottom", "wrap_top", "side_count", "trap")
                        and CFG_DEFAULT.get(n) != v)
    lines.append(f"; Config (engine.py terms; pins: the signal is pin {SP.P}): {cfg_txt}")
    if cfg.get("trap", 0):
        lines.append(f".trap {cfg['trap']}")
    if sc:
        lines.append(f".side_set {sc}")
    for i, w in enumerate(words):
        if i == cfg["wrap_bottom"]:
            lines.append(".wrap_target")
        txt = disassemble(w, sc)
        # jump targets as labels
        lines.append(f"L{i}:")
        lines.append(f"    {txt}")
        if i == cfg["wrap_top"]:
            lines.append(".wrap")
    return "\n".join(lines) + "\n"


def hand_check(spec):
    prog = assemble_file(os.path.join(PROGRAMS, spec.hand + ".pasm"))
    cfgv = dict(CFG_DEFAULT, **HAND_CFG[spec.hand])
    cfgv.update(side_count=prog.side_count, wrap_bottom=prog.wrap_bottom, wrap_top=prog.wrap_top, trap=prog.trap)
    gv = {"c": 1} if "c" in spec.globals_ else {}
    t0 = time.time()
    cex = verify(spec, prog.code, cfgv, gv)
    ok = cex is None
    log(f"hand-written {spec.hand}.pasm ({len(prog.code)} words) meets spec {spec.name}: "
        f"{'PASSED (bounded check)' if ok else 'NO'} ({time.time() - t0:.1f} s)")
    if not ok:
        log(f"  counterexample: tx={cex.tx} q={''.join(map(str, cex.q))}")
    return len(prog.code), ok


def check_file(spec, path, kv):
    """Check a given program against the spec: bounded check (z3, symbolic
    environments), replay on model.py, long-run differential check."""
    prog = assemble_file(path)
    if prog.side_pindir:
        raise ValueError("side-set pindirs is outside the superoptimizer's search subset")
    cfgv = dict(CFG_DEFAULT)
    for item in kv:
        k, v = item.split("=")
        cfgv[k] = (v.lower() in ("1", "true")) if isinstance(CFG_DEFAULT[k], bool) else int(v, 0)
    cfgv.update(side_count=prog.side_count, wrap_bottom=prog.wrap_bottom, wrap_top=prog.wrap_top, trap=prog.trap)
    gv = {"c": 1} if "c" in spec.globals_ else {}
    log(f"checking {os.path.relpath(path)} ({len(prog.code)} words) against spec {spec.name}")
    t0 = time.time()
    cex = verify(spec, prog.code, cfgv, gv)
    log(f"  bounded check, all symbolic environments: {'PASSED' if cex is None else 'FAILED'}"
        f" ({time.time() - t0:.1f} s)")
    if cex is not None:
        log(f"  counterexample: tx={cex.tx} q={''.join(map(str, cex.q))} time0={cex.time0}")
        return 1
    rng = random.Random(1)
    envs = spec.initial_envs() + [spec.random_env(rng) for _ in range(40)]
    bad = [e for e in envs if not check_on_model(spec, prog.code, cfgv, gv, e)]
    log(f"  model.py replay: {len(envs) - len(bad)}/{len(envs)} environments meet the spec")
    t0 = time.time()
    why = long_check(spec, prog.code, cfgv, gv, HAND_CFG, CFG_DEFAULT)
    log(f"  long run (1.1M ticks x 2-3 patterns) vs shipped {spec.hand}: "
        f"{'identical up to latency' if why is None else why} ({time.time() - t0:.1f} s)")
    return 0 if not bad and why is None else 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("spec", nargs="?")
    ap.add_argument("--kmin", type=int, default=1)
    ap.add_argument("--kmax", type=int, default=12)
    ap.add_argument("--hand", action="store_true", help="also check the shipped program")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--out", help="write the program found to this .pasm")
    ap.add_argument("--random", type=int, default=40, help="random model.py replays")
    ap.add_argument("--yices", action="store_true", help="synthesis queries with yices-smt2")
    ap.add_argument("--cubes", type=int, default=1, metavar="N",
                    help="split queries on word 0's opcode: with --yices, N solvers at once; "
                         "with z3, the cubes one after another in this process")
    ap.add_argument("--check", metavar="PASM",
                    help="only prove this program (with --cfg) against the spec")
    ap.add_argument("--cfg", nargs="*", default=[], metavar="FIELD=VALUE",
                    help="configuration for --check (engine.py field names)")
    a = ap.parse_args()
    global BACKEND, CUBES
    if a.yices:
        BACKEND = "yices"
    CUBES = a.cubes
    if a.list or not a.spec:
        print("\n".join(SP.SPECS))
        return 0
    spec = SP.SPECS[a.spec]()
    log(f"== spec {spec.name}: {spec.__doc__.strip().splitlines()[0]}")
    if a.check:
        return check_file(spec, a.check, a.cfg)
    hand_len = None
    if a.hand and spec.hand:
        hand_len, _ = hand_check(spec)
    T0 = time.time()
    for k in range(a.kmin, a.kmax + 1):
        words, cv, gv, st = cegis(spec, k)
        if words is None:
            log(f"k={k}: UNSAT on {len(cv)} test environments after {st['iters']} "
                f"round(s), {st['secs']:.1f} s -> no {k}-word program exists")
            continue
        log(f"k={k}: FOUND after {st['iters']} round(s), {st['secs']:.1f} s; "
            f"bounded check over all symbolic environments passed")
        cv = simplify_cfg(spec, words, cv, gv)
        rng = random.Random(1)
        envs = spec.initial_envs() + [spec.random_env(rng) for _ in range(a.random)]
        bad = [e for e in envs if not check_on_model(spec, words, cv, gv, e)]
        log(f"model.py replay: {len(envs) - len(bad)}/{len(envs)} environments meet the spec")
        sc = cv["side_count"]
        log("program:")
        for i, w in enumerate(words):
            mark = (" <- wrap_bottom" if i == cv["wrap_bottom"] else "") + \
                   (" <- wrap_top" if i == cv["wrap_top"] else "")
            log(f"  {i}: {w:04x}  {disassemble(w, sc)}{mark}")
        log(f"config: {cv}  globals: {gv}")
        if hand_len:
            log(f"RESULT {spec.name}: {k} words (hand-written: {hand_len}); "
                f"no program of {k - 1} words exists in S x C. Total {time.time() - T0:.1f} s")
        else:
            log(f"RESULT {spec.name}: {k} words; none of {k - 1}. Total {time.time() - T0:.1f} s")
        if a.out:
            with open(a.out, "w") as f:
                f.write(to_pasm(spec.name + "_min", words, cv, spec,
                                [f"Found by tools/superopt/superopt.py {a.spec}"]))
        return 0 if not bad else 1
    return 2


if __name__ == "__main__":
    sys.exit(main())
