"""Cross-check the z3 engine encoding (engine.py) against the reference model
(sw/pemu/model.py) on random programs from subset S with random
configurations and random environments.

    python3 tools/superopt/check_encoding.py [N] [seed] [--targeted]

Every program is run both ways; the pin-P trace, the RX pushes, the PC and
the "PC stays inside the program" flag must agree on every tick. Fixed cases
exercise redirect outcomes, annulled PAGE/JMP and leaving the first page. The minimality
results rest on engine.py being faithful, so this is run before trusting
them. Recorded runs: 1500 uniform programs (seed 7), all agree, about
14 min; --targeted (see targeted_word: edge / any-edge waits on the signal
pin, `in time` with autopush, skip-then-wait, k = 1 programs, random
initial TIME) at the count in RESULTS.txt.
"""

import random
import sys

import z3

from engine import CFG_FIELDS, Config, Env, run, word_in_S
from modelrun import run_model


def rand_word(rng, k):
    """A random canonical word of S (rejection sampling, biased to useful ops)."""
    while True:
        op = rng.choice([0, 0, 1, 2, 3, 4, 5, 5, 7, 7])
        sd = rng.randrange(32) if rng.random() < 0.5 else rng.randrange(4)
        lo = rng.randrange(256)
        if op == 0:
            lo = (lo & 0xE0) | rng.randrange(k)
        if op == 4:
            lo &= 0xE0
        w = op << 13 | sd << 8 | lo
        if z3.is_true(z3.simplify(word_in_S(z3.BitVecVal(w, 16), k))):
            return w


def rand_cfg(rng, k):
    c = {}
    for name, w in CFG_FIELDS.items():
        if w == "bool":
            c[name] = rng.random() < 0.5
        else:
            c[name] = rng.randrange(1 << w)
    for f in ("out_count", "push_thresh", "pull_thresh"):
        c[f] = rng.randint(1, 16)
    for f in ("out_base", "set_base", "side_base", "in_base", "jmp_pin"):
        if rng.random() < 0.6:
            c[f] = 8 - rng.randrange(3) if f != "in_base" else 8
    c["set_count"] = rng.randrange(6)
    c["side_count"] = rng.randrange(4)
    c["wrap_bottom"] = rng.randrange(k)
    c["wrap_top"] = rng.randrange(k)
    c["trap"] = rng.choice([0, rng.randrange(k), rng.randrange(512)])
    for f in ("x", "y"):
        if rng.random() < 0.5:
            c[f] = rng.randrange(8)
    return c


def rand_env(rng, T):
    q, lvl = [], rng.randrange(2)
    for _ in range(T):
        if rng.random() < 0.15:
            lvl ^= 1
        q.append(lvl)
    tx, t = [], 0
    for _ in range(rng.randrange(5)):
        t += rng.randrange(1, 25)
        tx.append((t, rng.randrange(65536)))
    return Env(T, q=q, tx=tx, line0=rng.randrange(2))


def targeted_word(rng, k):
    """Biased to what the input specs exercise: waits on the signal pin,
    `in time` / `in pins` with autopush, skip (then a wait), short jumps."""
    r = rng.random()
    sd = rng.choice([0, 0, 0, 1, 2])
    if r < 0.4:                       # wait edge / any edge / pin, index 0-1
        kind = rng.random()
        if kind < 0.4:
            lo = 3 << 5 | 8 | rng.choice([0, 0, 1])                 # any edge
        elif kind < 0.8:
            lo = rng.randrange(2) << 7 | 3 << 5 | rng.choice([0, 0, 1])  # edge
        else:
            lo = rng.randrange(2) << 7 | 1 << 5 | rng.choice([0, 0, 1])  # pin
        return 1 << 13 | sd << 8 | lo
    if r < 0.65:                      # in time / in pins
        return 2 << 13 | sd << 8 | rng.choice([5, 5, 0]) << 5 | rng.choice([0, 0, 8, 1])
    if r < 0.8:                       # skip on pin / !pin / osre / xodd / x<y
        return 7 << 13 | sd << 8 | 6 << 5 | rng.choice([6, 0x16, 7, 3, 0])
    if r < 0.9:
        return 0 << 13 | sd << 8 | rng.choice([0, 6, 2]) << 5 | rng.randrange(k)
    return rand_word(rng, k)


def one(rng, T=60, targeted=False):
    k = rng.randint(1, 4) if targeted else rng.randint(2, 6)
    words = [(targeted_word if targeted else rand_word)(rng, k) for _ in range(k)]
    cfg = rand_cfg(rng, k)
    env = rand_env(rng, T)
    if targeted:
        cfg.update(in_base=rng.choice([8, 8, 8, 7]), jmp_pin=rng.choice([8, 8, 3]),
                   autopush=rng.random() < 0.8, push_thresh=rng.choice([16, 16, 8, 1]))
        env.time0 = rng.choice([0, rng.randrange(65536), 0xFFF0 + rng.randrange(16)])
    return compare(words, cfg, env)


def compare(words, cfg, env):
    k = len(words)
    pcs = []
    line_m, rx_m, ok_m = run_model(words, cfg, env, pc_trace=pcs)
    tr = run([z3.BitVecVal(w, 16) for w in words], Config(k, fixed=cfg), env)
    # compare up to the first tick at which the PC leaves the program
    nm = len(line_m)
    for t in range(nm):
        if z3.simplify(tr.pc[t]).as_long() != pcs[t]:
            return f"PC differs before tick {t}", words, cfg, env
        v_enc = z3.is_true(z3.simplify(tr.valid[t + 1]))
        v_mod = ok_m or t < nm - 1
        if v_enc != v_mod:
            return f"PC-inside differs after tick {t}", words, cfg, env
        le = z3.is_true(z3.simplify(tr.line[t]))
        if int(le) != line_m[t]:
            return f"line differs at tick {t}", words, cfg, env
        pz = z3.simplify(tr.push[t][0])
        pm = [v for (tt, v) in rx_m if tt == t]
        if z3.is_true(pz) != bool(pm):
            return f"push differs at tick {t}", words, cfg, env
        if pm and z3.simplify(tr.push[t][1]).as_long() != pm[0]:
            return f"push value differs at tick {t}", words, cfg, env
    return True


def check_redirects():
    from pemu.asm import assemble
    from superopt import CFG_DEFAULT

    cases = 0
    for prefix in ("", "page 0"):
        prog = assemble(f"""
            skip xodd
            {prefix}
            jmp pin, dest
            in time, 16
        dest:
            in time, 16
            jmp 0
        """)
        for x in (0, 1):                   # cancel the JMP or its preceding PAGE
            for level in (0, 1):          # fall through or branch
                for trap in (0, prog.labels["dest"]):
                    cfg = dict(CFG_DEFAULT, x=x, jmp_pin=8, autopush=True, trap=trap,
                               wrap_bottom=0, wrap_top=len(prog) - 1)
                    assert compare(prog.code, cfg, Env(16, q=[level] * 16)) is True, (prefix, x, level, trap)
                    cases += 1
    # JMP_HI from PC 0 to PC 63, then fall through to 64, outside the supplied page.
    prog = assemble("jmp 63\n" + "nop\n" * 63)
    cfg = dict(CFG_DEFAULT, wrap_bottom=0, wrap_top=62)
    del cfg["trap"]                       # a saved, pre-pipeline configuration
    assert all(z3.is_true(z3.simplify(word_in_S(z3.BitVecVal(w, 16), 64))) for w in prog.code)
    assert compare(prog.code, cfg, Env(5)) is True
    return cases + 1


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    targeted = "--targeted" in sys.argv
    N = int(args[0]) if args else 300
    print(f"{check_redirects()} directed pipeline cases agree", flush=True)
    rng = random.Random(int(args[1]) if len(args) > 1 else 1)
    bad = 0
    for i in range(N):
        r = one(rng, targeted=targeted)
        if r is not True:
            bad += 1
            msg, words, cfg, env = r
            from pemu.asm import disassemble
            print("MISMATCH", msg)
            print("  ", [disassemble(w, cfg["side_count"]) for w in words])
            print("  ", cfg, env.tx, env.line0)
            if bad > 5:
                break
    print(f"{N} {'targeted' if targeted else 'random'} programs: {N - bad if bad <= 5 else '?'} agree, {bad} differ")
    sys.exit(1 if bad else 0)
