#!/usr/bin/env python3
"""Step B4, whole programs: a test of the composition argument (RESULTS,
"From words to programs"), not part of the proof.

For each program and configuration cfg it runs the real oblivious.py and
evaluates the proved rule itself (rule.vh, from build/ni_rule.aag, which
aig_eq.ys proves equal to ni_rule.v) on every word, with
  T        = oblivious.taint(prog, cfg) restricted to x, y, crc, isr
  envmask  = the pins the program's waits read (gpio idx; pin IN_BASE + idx;
             edge IN_BASE + idx[2:0])
  fbmask   = every pin
  SHIFT[12], SHIFT[13], PINMAP[15:12], PINMAP[3:0], PINCFG[10], PINCFG[3:0]
           = crc_in, crc_out, in_base, out_base, diff, out_count; every
             value a field left unknown (None) can take; every other bit 0
             (miter.v shows the rule reads no other bit of these registers)
and checks
  SOUND  oblivious.py accepts and no word is mput/mget  =>  every word
         passes the rule, for every such register value
  EXACT  with in_base, out_base, out_count and diff given and line_en
         False, no mput/mget: accepts  <=>  every word passes
Programs: every shipped program (sw/programs/*.pasm as timing.py loads them)
in each shipped configuration and in random configurations, and random
programs. Usage: progcheck.py [--random N] [--seed S] [--json OUT]
"""

import argparse
import glob
import json
import os
import random
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.normpath(os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, SW)
sys.path.insert(0, HERE)

from aig import Aig                                   # noqa: E402
from pemu import oblivious as OBL                     # noqa: E402
from pemu.asm import Program                          # noqa: E402
from pemu.timing import Cfg, load_shipped, shipped_cfgs   # noqa: E402

RULE = Aig(os.path.join(HERE, "build", "ni_rule.aag"), os.path.join(HERE, "build", "ni_rule.map"))
REGS = {OBL.X: 0, OBL.Y: 1, OBL.CRC: 2, OBL.ISR: 3}


def is_mac(w):
    return w >> 13 == 4 and w >> 4 & 1


def wait_pin(w, ib):
    """The pin a pin, GPIO or edge wait reads (docs/isa.md), or None."""
    if w >> 13 != 1 or (w >> 5) & 3 == 2:
        return None
    src, idx = (w >> 5) & 3, w & 15
    return idx if src == 0 else (ib + idx) & 15 if src == 1 else (ib + (idx & 7)) & 15


def concretes(c):
    ibs = range(16) if c.in_base is None else [c.in_base]
    obs = range(16) if c.out_base is None else [c.out_base]
    ocs = range(16) if c.out_count is None else [c.out_count & 15]
    ds = (0, 1) if c.diff is None else [int(c.diff)]
    return np.array([(ib, ob, oc, d) for ib in ibs for ob in obs for oc in ocs for d in ds], dtype=np.int64)


def rule_all(code, c, T):
    """For every concretisation of cfg: does every word pass the rule?"""
    H = concretes(c)
    ib, ob, oc, d = H[:, 0], H[:, 1], H[:, 2], H[:, 3]
    env = np.zeros(len(H), dtype=np.int64)
    for w in code:
        if wait_pin(w, 0) is not None:
            env |= np.array([1 << wait_pin(w, int(i)) for i in ib], dtype=np.int64)
    ok = np.ones(len(H), dtype=bool)
    sc = int(c.crc_in) << 12 | int(c.crc_out) << 13
    for w in code:
        r = RULE.eval(instr=w, tx=T >> 0 & 1, ty=T >> 1 & 1, tcrc=T >> 2 & 1, tisr=T >> 3 & 1,
                      envmask=env, fbmask=0xFFFF, r_sc=sc, r_pm=ib << 12 | ob, r_pcf=d << 10 | oc, wk=0)
        ok &= r["ok"].astype(bool)
    return ok


def prog(code):
    return Program(name="pc", code=list(code), labels={}, wrap_bottom=0, wrap_top=max(len(code) - 1, 0),
                   lines=[(i + 1, f"{w:#06x}") for i, w in enumerate(code)])


def one(code, c, stats, bad, tag):
    p = prog(code)
    acc = not OBL.data_decisions(p, c)
    T = sum(1 << REGS[r] for r in OBL.taint(p, c) if r in REGS)
    mac = any(is_mac(w) for w in code)
    stats["programs"] += 1
    stats["accepted"] += acc
    if mac:
        stats["mac"] += 1
        return
    ok = rule_all(code, c, T)
    exact = None not in (c.in_base, c.out_base, c.out_count, c.diff) and c.line_en is False
    if acc:
        stats["sound_checked"] += 1
        stats["with_wait_and_pin_write"] += any(wait_pin(w, 0) is not None for w in code) and bool(
            OBL.fed_back(p, c, OBL.taint(p, c)))
        if not ok.all():
            bad.append(dict(kind="SOUND", tag=tag, code=[f"{w:#06x}" for w in code], cfg=repr(c)))
    if exact:
        stats["exact_checked"] += 1
        if acc != bool(ok.all()):
            bad.append(dict(kind="EXACT", tag=tag, code=[f"{w:#06x}" for w in code], cfg=repr(c),
                            accepted=acc, rule=bool(ok.all())))


def rand_cfg(rng, concrete):
    def maybe(v):
        return v if concrete or rng.random() < 0.7 else None
    return Cfg(crc_in=rng.random() < 0.5, crc_out=rng.random() < 0.5,
               in_base=maybe(rng.randrange(16)), out_base=maybe(rng.randrange(16)),
               out_count=maybe(rng.randrange(1, 17)), diff=maybe(rng.random() < 0.3),
               line_en=False if concrete else rng.choice([None, True, False]),
               rx_pin=None if concrete else rng.choice([None] + list(range(16))))


def rand_word(rng):
    """Mostly words a careful program would use, so that some programs pass."""
    if rng.random() < 0.25:
        return rng.randrange(1 << 16)
    op = rng.choice([0, 1, 1, 2, 2, 3, 3, 4, 5, 5, 5, 6, 7])
    f = rng.randrange(8)
    lo = rng.randrange(32)
    if op in (0, 6) and rng.random() < 0.6:
        f = rng.choice([0, 7])
    if op == 7 and rng.random() < 0.5:
        lo = rng.choice([4, 5, 7, 8, 12, 20])
    if op in (3, 5) and rng.random() < 0.4:
        f = rng.choice([0, 4])              # pin and pindir writes, to meet the waits
    if op == 4 and rng.random() < 0.8:
        lo &= 15                            # push/pull, not the MAC
    return op << 13 | rng.randrange(32) << 8 | f << 5 | lo


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--random", type=int, default=200_000)
    ap.add_argument("--seed", type=int, default=20261217)
    ap.add_argument("--json")
    a = ap.parse_args()
    t0 = time.time()
    rng = random.Random(a.seed)
    out = {}
    bad = []

    st = out.setdefault("shipped", dict(programs=0, accepted=0, mac=0, sound_checked=0, exact_checked=0,
                                        with_wait_and_pin_write=0))
    paths = sorted(glob.glob(os.path.join(SW, "programs", "*.pasm")))
    for path in paths:
        pr = load_shipped(path)
        cfgs = list(shipped_cfgs(pr.name)) + [rand_cfg(rng, True) for _ in range(8)]
        for c in cfgs:
            one(pr.code, c, st, bad, os.path.basename(path))
    st["files"] = len(paths)

    st = out.setdefault("random", dict(programs=0, accepted=0, mac=0, sound_checked=0, exact_checked=0,
                                       with_wait_and_pin_write=0))
    for i in range(a.random):
        code = [rand_word(rng) for _ in range(rng.randint(1, 10))]
        one(code, rand_cfg(rng, rng.random() < 0.8), st, bad, f"random {i}")
    res = dict(seed=a.seed, results=out, failures=len(bad), first=bad[:20], seconds=round(time.time() - t0, 1),
               verdict="PASS" if not bad else "FAIL")
    print(json.dumps({k: v for k, v in res.items() if k != "first"}, indent=1))
    for b in bad[:5]:
        print(b)
    if a.json:
        with open(a.json, "w") as f:
            json.dump(res, f, indent=1)
    sys.exit(0 if not bad else 1)


if __name__ == "__main__":
    main()
