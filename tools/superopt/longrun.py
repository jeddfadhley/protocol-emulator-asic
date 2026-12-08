"""Long-run differential check on the reference model (sw/pemu/model.py).

The bounded checks cover a short window (under 300 ticks), so they cannot
see a program that depends on a 16-bit counter running out much later
(e.g. a `jmp y--` loop with Y = 32768 that only misbehaves after 32768
iterations). This check runs a candidate and the shipped program side by
side for LONG ticks (default 1,100,000 > 16 x 65536) with adversarial data
(all ones, all zeros, random), data always available (TX fed like a DMA)
or an input waveform with edges as close as the spec allows, and requires
identical behaviour up to a constant latency shift:
  - output specs: the same pin waveform, shifted by d ticks (|d| <= 16),
    compared from tick 2000 on (the start-up is left to the bounded check);
  - input specs: the same RX words (offset by the spec constant c).
It is a test, not a proof; it closes the "long counter" loophole that the
bounded check leaves open.
"""

import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))

from engine import Env                    # noqa: E402
from modelrun import run_model            # noqa: E402
from pemu.asm import assemble_file        # noqa: E402

PROGRAMS = os.path.join(HERE, "..", "..", "sw", "programs")
_ref_cache = {}


def _hand(spec, hand_cfg, cfg_default):
    prog = assemble_file(os.path.join(PROGRAMS, spec.hand + ".pasm"))
    cfg = dict(cfg_default, **hand_cfg[spec.hand])
    cfg.update(side_count=prog.side_count, wrap_bottom=prog.wrap_bottom, wrap_top=prog.wrap_top, trap=prog.trap)
    return prog.code, cfg


def _patterns(spec, ticks, rng):
    if getattr(spec, "drives", True):
        per = 80 if spec.name.startswith("ws2812") else spec.FRAME
        n = ticks // per + 8
        return [("ones", Env(ticks, line0=int(getattr(spec, "idle", 0))), [0xFFFF] * n),
                ("zeros", Env(ticks, line0=int(getattr(spec, "idle", 0))), [0x0000] * n),
                ("random", Env(ticks, line0=int(getattr(spec, "idle", 0))),
                 [rng.randrange(65536) for _ in range(n)])]
    out = []
    for name, lo, hi in (("fastest", spec.SPACING, spec.SPACING), ("random", spec.SPACING, 40)):
        q, lvl = [1] * 5, 1
        while len(q) < ticks:
            lvl ^= 1
            if name == "fastest" or spec.name.startswith("sent"):
                # sent: falls SPACING apart, the rise in between
                if spec.name.startswith("sent"):
                    a = rng.randint(1, max(1, rng.randint(lo, hi) - 1))
                    b = max(1, rng.randint(lo, hi) - a)
                    q += [0] * a + [1] * b
                    continue
            q += [lvl] * rng.randint(lo, hi)
        out.append((name, Env(ticks, q=q[:ticks]), None))
    return out


def long_check(spec, words, cfg, gv, hand_cfg, cfg_default, ticks=1_100_000, seed=7):
    """Returns None if equivalent to the shipped program on every pattern,
    else a description of the first difference."""
    rng = random.Random(seed)
    hw, hc = _hand(spec, hand_cfg, cfg_default)
    for name, env, feed in _patterns(spec, ticks, rng):
        key = (spec.name, name, ticks, seed)
        if key not in _ref_cache:
            _ref_cache[key] = run_model(hw, hc, env, feed=feed)
        rl, rrx, rok = _ref_cache[key]
        cl, crx, cok = run_model(words, cfg, env, feed=feed)
        if not cok:
            return f"{name}: PC left the program"
        if getattr(spec, "drives", True):
            if not _shift_equal(rl, cl):
                return f"{name}: pin waveform differs from the shipped program's"
        else:
            c = gv.get("c", 1)
            rv = [v for _, v in rrx]
            cv = [(v - c + 1) & 0xFFFF for _, v in crx]
            skip = 1 if spec.name.startswith("sent") else 0   # word 0 is meaningless
            # the candidate may stamp one extra leading edge (edge_stamp_any)
            ok = False
            for off in (0, 1):
                m = min(len(rv), len(cv) - off) - 1
                if m > 100 and abs(len(rv) + off - len(cv)) <= 1 and \
                        rv[skip:m] == cv[off + skip:off + m]:
                    ok = True
            if not ok:
                return f"{name}: RX words differ from the shipped program's"
    return None


def _shift_equal(a, b, maxd=16):
    n = len(a)
    for d in range(-maxd, maxd + 1):
        lo, hi = max(0, d) + 2000, min(n, n + d) - 2000
        # compare steady state only (skip the first 2000 ticks)
        if all(a[t] == b[t - d] for t in range(lo, hi, 1)):
            return True
    return False
