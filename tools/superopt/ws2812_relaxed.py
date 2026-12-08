"""Does a LOOSER WS2812 spec allow a 3-word program?

The ws2812 spec in specs.py is the shipped program's exact waveform
(constant 10-tick bits, high 2 or 7). Real LEDs accept a window. This
experiment uses an ASSUMED tolerance window, in 125 ns ticks (CLKDIV for
8 MHz), close to commonly quoted WS2812B figures -- check the datasheet of
the part actually used before relying on it:
    a 0 bit: high 2-3 ticks;  a 1 bit: high 5-8 ticks;
    the low after every bit: 5-8 ticks (the last bit before the FIFO runs
    dry: low for as long as the FIFO is empty).
Bits are MSB first from TX word bits [15:8] (autopull, threshold free).

    python3 tools/superopt/ws2812_relaxed.py [k]     (default 3)

1. asks the solver (yices) for a 3-word program meeting this on two concrete streams;
2. checks the candidate and a hand-written 3-word program on model.py over
   a long random stream with a run-length checker (independent of z3).
Takes a few minutes, one solver process.
"""

import os
import random
import sys
import time

import z3

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "sw"))

from engine import Config, Env, run, word_in_S      # noqa: E402
from modelrun import run_model                       # noqa: E402
from pemu.asm import assemble, disassemble           # noqa: E402

H0, H1, LO = (2, 3), (5, 8), (5, 8)
L0 = 4          # first bit goes high within L0 ticks of start (data queued)


def relaxed(tr, env, bits):
    """z3: the trace is high runs / low runs matching bits in the window."""
    T = env.T
    line = tr.line
    cs = list(tr.valid) + [z3.Not(s) for s in tr.stray]
    s = z3.BitVec("s0_%d" % id(env), 16)
    cs += [z3.ULE(s, L0)]
    starts, highs = [], []
    for j, b in enumerate(bits):
        h = z3.BitVec(f"h{j}_{id(env)}", 16)
        lo = z3.BitVec(f"l{j}_{id(env)}", 16)
        hr = H1 if b else H0
        cs += [z3.ULE(hr[0], h), z3.ULE(h, hr[1])]
        if j < len(bits) - 1:
            cs += [z3.ULE(LO[0], lo), z3.ULE(lo, LO[1])]
        starts.append(s)
        highs.append(h)
        s = s + h + lo
    for t in range(T):
        tt = z3.BitVecVal(t, 16)
        hi = z3.Or(*[z3.And(z3.ULE(st, tt), z3.ULT(tt, st + h)) for st, h in zip(starts, highs)])
        cs.append(line[t] == hi)
    # Only the window is constrained (a prefix: bits that would start after
    # tick T are free), so UNSAT on it is a sound impossibility result.
    # After the last bit the line is low (the FIFO is empty).
    return z3.And(*cs)


def stream_env(words, T):
    return Env(T, tx=[(0, w) for w in words], line0=0)


def bits_of(words):
    return [(w >> (15 - i)) & 1 for w in words for i in range(8)]


def runlength_check(line, bits):
    """Independent checker on a model.py trace."""
    runs, cur, n = [], line[0], 0
    for v in line:
        if v == cur:
            n += 1
        else:
            runs.append((cur, n))
            cur, n = v, 1
    runs.append((cur, n))
    if runs and runs[0][0] == 0:
        if runs[0][1] > L0 + 1:
            return f"first bit late ({runs[0][1]} ticks)"
        runs = runs[1:]
    highs = [n for v, n in runs if v == 1]
    lows = [n for v, n in runs if v == 0]
    if len(highs) != len(bits):
        return f"{len(highs)} high pulses for {len(bits)} bits"
    for j, (b, h) in enumerate(zip(bits, highs)):
        r = H1 if b else H0
        if not r[0] <= h <= r[1]:
            return f"bit {j} ({b}): high {h}"
    for j, lo in enumerate(lows[:len(bits) - 1]):
        if not LO[0] <= lo <= LO[1]:
            return f"low after bit {j}: {lo}"
    return None


def model_check(words, cfg, n_words=300, seed=3):
    rng = random.Random(seed)
    data = [rng.randrange(256) << 8 | rng.randrange(256) for _ in range(n_words)]
    data[:4] = [0xFF00, 0x0000, 0xAA00, 0x5500]
    env = Env(n_words * 8 * 12 + 200, line0=0)
    line, _, ok = run_model(words, cfg, env, feed=data)
    if not ok:
        return "PC left the program"
    # all words were fed with no gaps; compare the whole stream
    return runlength_check(line, bits_of(data))


def main():
    k = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    t0 = time.time()
    words = [z3.BitVec(f"w{i}", 16) for i in range(k)]
    cfg = Config(k, fixed=dict(in_base=0, jmp_pin=0))
    import superopt as SO
    smt = SO.SmtText()
    smt.add(*cfg.cons, *[word_in_S(w, k) for w in words])
    for ws in ([0xA500, 0x3C00], [0x0F00, 0xF000]):
        env = stream_env(ws, 2 * 8 * 11 + 12)
        smt.add(relaxed(run(words, cfg, env), env, bits_of(ws)))
    decls = [v for v in list(words) + list(cfg.v.values())
             if z3.is_const(v) and v.decl().kind() == z3.Z3_OP_UNINTERPRETED]
    r, m = SO.yices_check(smt, decls, words)
    print(f"yices, k={k}, relaxed spec on 2 streams: {r} ({time.time() - t0:.0f} s)")
    if r == z3.unsat:
        print(f"  no {k}-word program from S x C meets the relaxed spec even on these"
              " two streams, so none meets it at all")
        return
    if r == z3.sat:
        wv = [m.eval(w, model_completion=True).as_long() for w in words]
        cv = cfg.value(m)
        print("  candidate:", [disassemble(w, cv["side_count"]) for w in wv])
        print("  config:", {n: v for n, v in cv.items()})
        print("  model.py, 300 random words, run-length check:",
              model_check(wv, cv) or "meets the relaxed spec")
    hand = assemble(""".program ws3
.side_set 1
.wrap_target
bit:
    out x, 1   side 0 [4]   ; low 5 (the low after the previous bit)
    jmp !x, bit side 1 [1]  ; high 2: a 0
    jmp bit    side 1 [3]   ; high 2 + 4 = 6: a 1
.wrap
""")
    hc = dict(out_base=0, set_base=0, side_base=8, in_base=0, jmp_pin=0, out_count=1,
              set_count=0, side_count=1, in_right=False, out_right=False, autopush=False,
              autopull=True, push_thresh=16, pull_thresh=8, x=0, y=0, crc=0,
              wrap_bottom=hand.wrap_bottom, wrap_top=hand.wrap_top, trap=hand.trap)
    print("hand 3-word (out x,1 side 0 [4] / jmp !x,0 side 1 [1] / jmp 0 side 1 [3]):",
          model_check(hand.code, hc) or "meets the relaxed spec on model.py")


if __name__ == "__main__":
    main()
