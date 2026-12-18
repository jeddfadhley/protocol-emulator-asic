#!/usr/bin/env python3
"""Step B4, the enumeration half: the real sw/pemu/oblivious.py against its
transcription obl_word.v (evaluated from build/obl_word.aag, which aig_eq.ys
proves equal to the Verilog) on EVERY point of the transcription's domain.

oblivious.py is called through its own functions on small programs built for
each point, so the code under test is the file itself, not a copy:

  E1 closed   every word w, taint set T (16), crc_in, crc_out (4):
              taint([w] + seeds(T)) == T + {osr, data}  <=>  closed(w, T, ci, co)
              (seeds(T) are words that taint exactly T: `out x, 2`, `out y, 2`,
              `out isr, 2`, `mov crc, osr`)
  E2 flag     the same points where E1 says closed: data_decisions() flags
              word 0  <=>  flag(w, T); it never flags a seed
  E3 fed      every w, T, out_base (16), out_count (1..16), diff (2):
              fed_back([w], cfg, T + {osr, data}) == fed(w, T, ob, oc, diff);
              and with any of the three unknown (None): a superset of fed()
              over every value the unknown field can take
  E4 wait     every w, in_base (16), written pin p (16), line_en False:
              data_decisions([w, `out pins, 1` at OUT_BASE p]) flags word 0
              <=> data_decisions([w, `out null, 1`]) flags it, or
                  is_wait(w) and wreads(w, in_base) has bit p
              and a wait word is never flagged without the pin write
  S4 unknown  every w, in_base (None, 0..15), line_en (None, True, False),
              rx_pin (None, 0..15; None only when line_en is False):
              a wait word reads (is flagged against) a superset of the pins
              wreads() gives for every in_base it can be; any other word gets
              the same verdict as with no pin write and line_en False

Exit 0 only if every point agrees. Usage:
  enumerate.py [--oblivious PATH] [--jobs N] [--words A:B] [--fail-fast] [--json OUT]
"""

import argparse
import hashlib
import importlib.util
import json
import multiprocessing as mp
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.normpath(os.path.join(HERE, "..", "..", "sw"))
sys.path.insert(0, SW)
sys.path.insert(0, HERE)

from aig import Aig                                  # noqa: E402
from pemu.asm import Program, assemble               # noqa: E402
from pemu.timing import Cfg                          # noqa: E402

OBL = None          # the module under test, loaded per worker
G = None            # obl_word graph
SEED = {}           # T (4 bits: tx, ty, tcrc, tisr) -> seed words
W_NULL = W_PIN1 = W_PIN16 = None
NAMES = ("x", "y", "crc", "isr")
CFG_PIN = {}        # cached Cfg objects


def load_oblivious(path):
    spec = importlib.util.spec_from_file_location("pemu._b4_under_test", path)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = "pemu"
    spec.loader.exec_module(mod)
    return mod


def prog(code):
    return Program(name="b4", code=list(code), labels={}, wrap_bottom=0, wrap_top=len(code) - 1,
                   lines=[(i + 1, f"{w:#06x}") for i, w in enumerate(code)])


def init(path):
    global OBL, G, SEED, W_NULL, W_PIN1, W_PIN16
    OBL = load_oblivious(path)
    G = Aig(os.path.join(HERE, "build", "obl_word.aag"), os.path.join(HERE, "build", "obl_word.map"))
    s = assemble("out x, 2\nout y, 2\nmov crc, osr\nout isr, 2\nout null, 1\nout pins, 1\nout pins, 16\n",
                 name="seeds").code
    sx, sy, scrc, sisr, W_NULL, W_PIN1, W_PIN16 = s
    for T in range(16):
        SEED[T] = [wd for b, wd in enumerate((sx, sy, scrc, sisr)) if T >> b & 1]


def tset(T):
    return {OBL.OSR, OBL.DATA} | {getattr(OBL, n.upper()) for b, n in enumerate(NAMES) if T >> b & 1}


def cfg(**kw):
    key = tuple(sorted(kw.items()))
    c = CFG_PIN.get(key)
    if c is None:
        c = CFG_PIN[key] = Cfg(**kw)
    return c


def flagged(code, c):
    return {pc for pc, _ in OBL.data_decisions(prog(code), c)}


def mask(pins):
    m = 0
    for p in pins:
        m |= 1 << p
    return m


def check_seeds():
    """seeds(T) alone taint exactly T and are never flagged."""
    bad = []
    for T in range(16):
        for ci in (False, True):
            for co in (False, True):
                p, c = prog(SEED[T]), cfg(crc_in=ci, crc_out=co)
                if OBL.taint(p, c) != tset(T) or OBL.data_decisions(p, c):
                    bad.append(dict(check="seeds", T=T, ci=ci, co=co))
    return bad


def word(w):
    """All checks for one word. Returns (counts, mismatches)."""
    cnt = dict(E1=0, E2=0, E3=0, E3sup=0, E4=0, S4=0)
    bad = []

    def miss(**kw):
        bad.append(dict(w=f"{w:#06x}", **kw))

    # ---- E1, E2: T x ci x co
    T = np.repeat(np.arange(16), 4)
    ci, co = np.tile([0, 0, 1, 1], 16), np.tile([0, 1, 0, 1], 16)
    tr = G.eval(w=w, tx=T & 1, ty=T >> 1 & 1, tcrc=T >> 2 & 1, tisr=T >> 3 & 1, ci=ci, co=co,
                ib=0, ob=0, oc=0, diff=0)
    for k in range(64):
        Tk, c = int(T[k]), cfg(crc_in=bool(ci[k]), crc_out=bool(co[k]))
        code = [w] + SEED[Tk]
        t = OBL.taint(prog(code), c)
        cnt["E1"] += 1
        if not tset(Tk) <= t:
            miss(check="E1-seed", T=Tk, ci=int(ci[k]), co=int(co[k]))
            continue
        closed_py = t == tset(Tk)
        if closed_py != bool(tr["closed"][k]):
            miss(check="E1", T=Tk, ci=int(ci[k]), co=int(co[k]), py=closed_py, tr=int(tr["closed"][k]))
            continue
        if closed_py:
            cnt["E2"] += 1
            f = flagged(code, c)
            if not f <= {0} or (0 in f) != bool(tr["flag"][k]):
                miss(check="E2", T=Tk, ci=int(ci[k]), co=int(co[k]), py=sorted(f), tr=int(tr["flag"][k]))

    # ---- E3: T x out_base x out_count x diff, and the unknowns
    idx = np.arange(16 * 16 * 16 * 2)
    Ta, oba, oca, da = idx >> 9 & 15, idx >> 5 & 15, idx >> 1 & 15, idx & 1
    fed = G.eval(w=w, tx=Ta & 1, ty=Ta >> 1 & 1, tcrc=Ta >> 2 & 1, tisr=Ta >> 3 & 1, ci=0, co=0,
                 ib=0, oc=oca, ob=oba, diff=da)["fed"].reshape(16, 16, 16, 2)     # [T, ob, oc reg, diff]
    p1 = prog([w])
    obs, ocs, ds = [None] + list(range(16)), [None] + list(range(1, 17)), [None, False, True]
    for Tk in range(16):
        t = tset(Tk)
        F = fed[Tk]
        for ob in obs:
            Fo = np.bitwise_or.reduce(F, axis=0) if ob is None else F[ob]
            for oc in ocs:
                Foc = np.bitwise_or.reduce(Fo, axis=0) if oc is None else Fo[oc & 15]
                for d in ds:
                    want = int(np.bitwise_or.reduce(Foc)) if d is None else int(Foc[int(d)])
                    got = mask(OBL.fed_back(p1, cfg(out_base=ob, out_count=oc, diff=d), t))
                    if ob is None or oc is None or d is None:
                        cnt["E3sup"] += 1
                        if want & ~got:
                            miss(check="E3sup", T=Tk, ob=ob, oc=oc, diff=d, py=hex(got), tr_union=hex(want))
                    else:
                        cnt["E3"] += 1
                        if got != want:
                            miss(check="E3", T=Tk, ob=ob, oc=oc, diff=d, py=hex(got), tr=hex(want))

    # ---- E4: in_base x written pin, line_en False
    ibs = np.arange(16)
    tw = G.eval(w=w, tx=0, ty=0, tcrc=0, tisr=0, ci=0, co=0, ib=ibs, ob=0, oc=0, diff=0)
    is_wait = bool(tw["is_wait"][0])
    for ib in range(16):
        f0 = flagged([w, W_NULL], cfg(in_base=ib, line_en=False))
        cnt["E4"] += 1
        if not f0 <= {0} or (is_wait and f0):
            miss(check="E4-null", ib=ib, py=sorted(f0))
        for p in range(16):
            fp = flagged([w, W_PIN1], cfg(in_base=ib, out_base=p, diff=False, line_en=False))
            want = (0 in f0) or (is_wait and bool(int(tw["wreads"][ib]) >> p & 1))
            cnt["E4"] += 1
            if not fp <= {0} or (0 in fp) != want:
                miss(check="E4", ib=ib, p=p, py=sorted(fp), tr=want)

    # ---- S4: unknown in_base, line decoder on or unknown
    union_all = int(np.bitwise_or.reduce(tw["wreads"]))
    base = 0 in flagged([w, W_NULL], cfg(in_base=0, line_en=False))
    for ib in [None] + list(range(16)):
        for le in (None, True, False):
            for rx in ([None] + list(range(16)) if le is not False else [None]):
                cnt["S4"] += 1
                if is_wait:
                    got = 0
                    for p in range(16):
                        if 0 in flagged([w, W_PIN1], cfg(in_base=ib, out_base=p, diff=False, line_en=le, rx_pin=rx)):
                            got |= 1 << p
                    want = union_all if ib is None else int(tw["wreads"][ib])
                    if want & ~got:
                        miss(check="S4-wait", ib=ib, line_en=le, rx=rx, py=hex(got), tr=hex(want))
                else:
                    f = flagged([w, W_PIN16], cfg(in_base=ib, out_base=0, diff=False, line_en=le, rx_pin=rx))
                    if not f <= {0} or (0 in f) != base:
                        miss(check="S4-other", ib=ib, line_en=le, rx=rx, py=sorted(f), base=base)
    return cnt, bad


def chunk(ks):
    tot, bad = {}, []
    for k in ks:
        w = (k & 7) << 13 | k >> 3          # every opcode early: controls fail fast
        c, b = word(w)
        for n, v in c.items():
            tot[n] = tot.get(n, 0) + v
        bad += b
    return len(ks), tot, bad


def sha(p):
    with open(p, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--oblivious", default=os.path.join(SW, "pemu", "oblivious.py"))
    ap.add_argument("--jobs", type=int, default=os.cpu_count())
    ap.add_argument("--words", default="0:65536", help="range of the enumeration index k (w is a permutation of k)")
    ap.add_argument("--chunk", type=int, default=64)
    ap.add_argument("--fail-fast", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args()
    lo, hi = map(int, a.words.split(":"))
    t0 = time.time()
    init(a.oblivious)
    bad = check_seeds()
    tot, done = {}, 0
    ks = list(range(lo, hi))
    parts = [ks[i:i + a.chunk] for i in range(0, len(ks), a.chunk)]
    with mp.Pool(a.jobs, initializer=init, initargs=(a.oblivious,)) as pool:
        for n, c, b in pool.imap_unordered(chunk, parts):
            done += n
            for k, v in c.items():
                tot[k] = tot.get(k, 0) + v
            bad += b
            if done % 4096 < a.chunk or b:
                print(f"{done}/{len(ks)} words, {len(bad)} mismatches, {time.time() - t0:.0f} s", flush=True)
            if bad and a.fail_fast:
                pool.terminate()
                break
    res = dict(oblivious=os.path.relpath(a.oblivious, os.getcwd()), oblivious_sha256=sha(a.oblivious),
               obl_word_aag_sha256=sha(os.path.join(HERE, "build", "obl_word.aag")),
               words=f"{lo}:{hi}", words_done=done, points=tot, mismatches=len(bad), first=bad[:40],
               seconds=round(time.time() - t0, 1), verdict="PASS" if not bad and done == len(ks) else "FAIL")
    print(json.dumps({k: v for k, v in res.items() if k != "first"}, indent=1))
    for b in bad[:10]:
        print("MISMATCH", b)
    if a.json:
        with open(a.json, "w") as f:
            json.dump(res, f, indent=1)
    sys.exit(0 if res["verdict"] == "PASS" else 1)


if __name__ == "__main__":
    main()
