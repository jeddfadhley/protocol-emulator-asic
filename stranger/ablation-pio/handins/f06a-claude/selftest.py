"""python3 selftest.py valid [SEEDS [FIRST_SEED]] | errors: many random tests through the kit's
own rxcommon.run and pio_rule; or window edges and framing errors.
WORKERS=n sets the number of processes (default: all cores)."""
import asyncio
import os
import pickle
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.join(HERE, "..", "kit")
sys.path[:0] = [HERE, KIT, os.path.join(HERE, "..", "..", "sw")]
import gen                                   # noqa: E402
import pio_rule                              # noqa: E402
import rxcommon                              # noqa: E402
from run_receive import SlowBench            # noqa: E402


def play(ch, n, k, w, slow):
    A = rxcommon.load(os.path.join(HERE, "handin.py"), "handin")
    b = SlowBench(slow)
    rule = pio_rule.attach(b)
    s = [v << 16 for v in gen.expand(ch, n)]
    got, rep = asyncio.run(rxcommon.run(b, s, 3 << 16, A, k, 4 * w + 64, w + 16, 1000))
    ovf = b.core.engines[1].rx_overflow if hasattr(b.core.engines[1], "rx_overflow") else 0
    return got, rep, rep["problems"] + ([f"rule {rule.uses}"] if rule.uses else []) + (["ovf"] if ovf else [])


def good(job):
    seed, mode, slow, msgs = job
    ch, n, msgs = gen.make(seed, mode, msgs)
    w = sum(len(m) + 4 for m in msgs)
    got, rep, bad = play(ch, n, len(msgs), w, slow)
    return job[:3], got == msgs and not bad, bad, len(msgs), rep["reads"] / rep["read_limit"]


class Fork:
    """A process pool of plain forks and pipes (needs no semaphores)."""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass

    def map(self, fn, jobs):
        k = min(int(os.environ.get("WORKERS", os.cpu_count() or 1)), len(jobs))
        pipes = []
        for i in range(k):
            r, w = os.pipe()
            if os.fork() == 0:
                with os.fdopen(w, "wb") as f:
                    try:
                        f.write(pickle.dumps([fn(j) for j in jobs[i::k]]))
                    except BaseException as e:      # noqa: BLE001
                        f.write(pickle.dumps(repr(e)))
                os._exit(0)
            os.close(w)
            pipes.append(r)
        out = [None] * len(jobs)
        for i, r in enumerate(pipes):
            with os.fdopen(r, "rb") as f:
                got = pickle.loads(f.read())
            if isinstance(got, str):
                raise RuntimeError(got)
            out[i::k] = got
        return out


M = [[12, 200], [1, 2, 3], [255] * 5]


def edge(job):
    """One changed duration in the middle message (or before it)."""
    name, where, kind, dur, slow = job
    gi, bi, p = where

    def hook(g, b, q, k, d):
        return dur if (g, b, q, k) == (gi, bi, p, kind) else d
    ch, n = gen.signal([gen.bursts(m) for m in M], random.Random(1), jit=0, gap=(1500, 1500), hook=hook)
    ref, err = gen.decode(gen.expand(ch, n))
    got, rep, bad = play(ch, n, 3, 60, slow)
    return name, dur, got, ref, bool(err), bad


def frame(job):
    name, group = job
    ch, n = gen.signal([gen.bursts(M[0]), group, gen.bursts(M[2])], random.Random(2))
    ref, err = gen.decode(gen.expand(ch, n))
    got, rep, bad = play(ch, n, 3, 60, 0)
    return name, got, ref, bool(err), bad


def main():
    part = sys.argv[1] if len(sys.argv) > 1 else "valid"
    seeds = int(sys.argv[2]) if len(sys.argv) > 2 else 2
    first = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    if part == "errors":
        return errors()
    jobs = [(s, m, slow, None) for m in gen.MODES for s in range(first, first + seeds) for slow in (0, 220)]
    rng = random.Random(5)
    # every length, all-0 (shortest) and all-1 (longest) bursts
    for mode in ("fastmin", "slow-"):
        for slow in (0, 220):
            jobs += [(90, mode, slow, [[rng.randrange(256) for _ in range(k)] for k in range(i, 16, 2)]) for i in (1, 2)]
            jobs += [(91, mode, slow, [[v] * 15] * 8) for v in (0, 0x24, 255)]
            jobs += [(92, mode, slow, [[v]] * 16) for v in (0, 255)]
    with Fork() as ex:
        r = list(ex.map(good, jobs))
        fails = [x for x in r if not x[1]]
        print(f"valid captures: {len(r) - len(fails)} of {len(r)} exact, {sum(x[3] for x in r)} messages, "
              f"most reads used {max(x[4] for x in r):.0%} of the limit")
        for f in fails[:10]:
            print("  FAIL", f)


def errors():
    with Fork() as ex:
        E = []
        for d in range(34, 67):
            E += [("high in burst", (1, 0, 2), "h", d, 0), ("high first of burst", (1, 3, 0), "h", d, 0),
                  ("low in burst", (1, 0, 2), "l", d, 0)]
        for d in list(range(150, 170)) + list(range(232, 252)):
            E.append(("low between bursts", (1, 2, None), "l", d, 0))
        for d in [300, 500] + list(range(570, 615, 2)):
            E.append(("low between messages", (0, 9, 4), "l", d, 0))
        # the last pulse of burst 2 of M[1]
        last = gen.bursts(M[1])[2][0] - 1
        E = [(a, (b[0], b[1], last if b[2] is None else b[2]), c, d, e) for a, b, c, d, e in E]
        acc = {}
        for name, dur, got, ref, err, bad in ex.map(edge, E):
            assert not bad, bad
            if not err:
                assert got == M, (name, dur, got)
            acc.setdefault(name, ([], []))[0 if got == M else 1].append(dur)
            if err:
                assert all(m in M for m in got), (name, dur, got)
        for k, (a, b) in acc.items():
            print(f"{k}: all received at {min(a)}..{max(a)}; tried {min(a + b)}..{max(a + b)}, rejected {b}")
        g, B = M[1], gen.bursts
        F = [("ok", B(g)), ("no start marker", B(g)[1:]), ("start d=0", [(5, 0)] + B(g)[1:]),
             ("no end marker", B(g)[:-1]), ("end d=1", B(g)[:-1] + [(5, 1)]),
             ("marker only", [(5, 1)]), ("empty", [(5, 1), (5, 0)]),
             ("symbol lost", B(g)[:4] + B(g)[5:]), ("symbol extra", B(g)[:-1] + [(1, 0), (5, 0)]),
             ("K=1", [(5, 1)] + [((v >> 1) + 1, v & 1) for v in (2, 6, 4)] + [(5, 0)]),
             ("K=17", B([7] * 16)), ("K=16", B([7] * 15)), ("bursts of 6", [(6, 1)] + B(g)[1:]),
             ("burst of 6 inside", B(g)[:3] + [(6, 1)] + B(g)[4:]),
             ("start marker inside", B(g)[:3] + B(g)), ("end marker inside", B(g)[:3] + [(5, 0)] + B(g)[3:])]
        F += [(f"check bit {i} wrong", B(g, chk=gen.check(g) ^ 1 << i)) for i in range(8)]
        F += [(f"pad {p} len {k}", B([9] * k, pad=p)) for k in (1, 3, 4) for p in (1, 2, 3) if p >> (-8 * (k + 1) % 3) == 0]
        F += [(f"{e} extra symbols of 0, len {k}", B([9] * k)[:-1] + [(1, 0)] * e + [(5, 0)]) for k in (1, 2, 3) for e in (1, 2)]
        n = 0
        for name, got, ref, err, bad in ex.map(frame, F):
            assert not bad, bad
            if got == ref:
                n += 1
            else:
                print(f"  differs from the spec's decoder: {name}: got {got}, spec {ref}")
        print(f"framing cases: {n} of {len(F)} as the spec's decoder")


if __name__ == "__main__":
    main()
