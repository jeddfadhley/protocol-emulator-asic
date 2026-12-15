"""Differential harness: the official model (sw/pemu/model.py) against the
clean-room model2 (sw/indep/model2.py, written from the docs only).

Both models get the same clock-by-clock stimulus: host register accesses
(one per clock, as on the official model's bus) and pad inputs. After every
clock the harness compares engine 0's observable state: PIN_OUT, PIN_OE,
PIN_LATE, FLAGS, both FIFOs' contents, STATUS, PC, X, Y, ISR, OSR, CRC and
TIME. The first difference of a run is reported.

Workloads: every sw/programs/*.pasm with random configuration and stimuli,
plus random instruction words.

    python3 sw/indep/diff.py                 # all programs + 300 random
    python3 sw/indep/diff.py --random 2000 --clocks 1500
    python3 sw/indep/diff.py --program uart_tx --seed 3 --trace
"""

import argparse
import glob
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from pemu.asm import assemble_file  # noqa: E402
from pemu.timing import load_shipped  # noqa: E402  (vga_scene.pasm is a template)
from pemu.model import Core  # noqa: E402
from indep.model2 import Model2  # noqa: E402

FIELDS = ("pin_out", "pin_oe", "pin_late", "flags", "tx", "rx", "status",
          "pc", "x", "y", "isr", "osr", "crc", "time")


def obs_official(c):
    e = c.engines[0]
    return dict(pin_out=c.pin_out, pin_oe=c.pin_oe, pin_late=c.pin_late,
                flags=c.flags, tx=tuple(e.txf), rx=tuple(e.rxf),
                status=e.status(), pc=e.pc, x=e.x, y=e.y, isr=e.isr,
                osr=e.osr, crc=e.crc, time=e.time)


class Pair:
    """Drives both models with one stimulus and compares after each clock."""

    def __init__(self, trace=False, readings=None):
        self.a = Core()
        self.b = Model2(**(readings or {}))
        self.t = 0
        self.trace = trace
        self.log = []

    def clock(self, pads=0, op=None):
        """op: None, ('w', addr, data), ('load',), ('commit',)."""
        kw = dict(ui_in=(pads >> 8) & 0xFF, uio_in=pads & 0xFF)
        if op and op[0] == "w":
            kw.update(we=True, addr=op[1], wdata=op[2])
            self.b.write(op[1], op[2])
        elif op and op[0] == "load":
            kw.update(re=True, addr=0x4F)
            self.b.read_load()
        elif op and op[0] == "commit":
            kw.update(rc=True, addr=0x4F)
            self.b.read_commit()
        self.a.clock(**kw)
        self.b.clock(pads)
        self.log.append((self.t, pads, op))
        self.t += 1
        oa, ob = obs_official(self.a), self.b.observe()
        if self.trace:
            print(self.t, f"pads={pads:04x}", op, {k: oa[k] for k in ("pc", "pin_out", "x", "isr", "osr")})
        diffs = [k for k in FIELDS if oa[k] != ob[k]]
        if diffs:
            return {k: (oa[k], ob[k]) for k in diffs}
        return None


def setup_ops(code, origin, cfg, prog_reg, trap_reg):
    """Host writes that load and configure engine 0, then start it."""
    ops = []
    if len(code) > 64:
        origin = 0
    for page in range((len(code) + 63) // 64):
        ops.append(("w", 0x71, page))
        for i, w in enumerate(code[page * 64:(page + 1) * 64]):
            ops.append(("w", (origin + i) % 64, w))
    ops.append(("w", 0x71, 0))
    ops += [("w", 0x40, cfg["clkdiv"]), ("w", 0x41, prog_reg),
            ("w", 0x42, cfg["pinmap"]), ("w", 0x43, cfg["pincfg"]),
            ("w", 0x44, cfg["shift"]), ("w", 0x45, cfg["timeout"]),
            ("w", 0x46, trap_reg), ("w", 0x47, cfg["crcpoly"]),
            ("w", 0x48, cfg["crc"]), ("w", 0x49, cfg["x"]), ("w", 0x4A, cfg["y"]),
            ("w", 0x63, cfg["pin_out"]), ("w", 0x64, cfg["pin_oe"])]
    ops.append(("w", 0x60, 0x11 | (4 if cfg["loopback"] else 0)))
    return ops


def random_cfg(rng, side_count, side_pindir):
    return dict(
        clkdiv=rng.choice([0, 0, 0, 1, 2, 3]),
        pinmap=rng.getrandbits(16),
        pincfg=(rng.getrandbits(16) & ~(3 << 7) & ~(1 << 9) & ~(1 << 11))
        | side_count << 7 | side_pindir << 9,
        shift=rng.getrandbits(16),
        timeout=rng.choice([0, 1, 2, 5, 17, 40, 0xFFFF]),
        crcpoly=rng.getrandbits(16), crc=rng.getrandbits(16),
        x=rng.getrandbits(16), y=rng.choice([0, 1, 7, rng.getrandbits(16)]),
        pin_out=rng.getrandbits(16), pin_oe=rng.getrandbits(8),
        loopback=rng.random() < 0.3)


READINGS = {}
WILD = 0.0


def wild_op(rng, n):
    """A host write that pokes running state (--wild)."""
    k = rng.randrange(12)
    if k == 0: return ("w", 0x60, rng.choice([0x11, 0x10, 0x01, 0x00, 0x41, 0x40, 0x100, 0x101, 0x50, 0x05, 0x15]))
    if k == 1: return ("w", 0x49, rng.getrandbits(16))
    if k == 2: return ("w", 0x4A, rng.getrandbits(16))
    if k == 3: return ("w", 0x48, rng.getrandbits(16))
    if k == 4: return ("w", 0x40, rng.choice([0, 1, 2]))
    if k == 5: return ("w", 0x42, rng.getrandbits(16))
    if k == 6: return ("w", 0x63, rng.getrandbits(16))
    if k == 7: return ("w", 0x64, rng.getrandbits(16))
    if k == 8: return ("w", rng.randrange(64), rng.getrandbits(16))
    if k == 9: return ("w", 0x61, rng.getrandbits(8))
    if k == 10: return ("w", 0x44, rng.getrandbits(16))
    return ("w", 0x45, rng.choice([0, 1, 3, 0xFFFF]))


def run(code, prog_reg, trap_reg, cfg, rng, clocks, trace=False, host=True):
    p = Pair(trace, READINGS)
    pads = rng.getrandbits(16)
    for op in setup_ops(code, cfg.get("origin", 0), cfg, prog_reg, trap_reg):
        d = p.clock(pads, op)
        if d:
            return p, d
    load_pending = False
    for _ in range(clocks):
        if rng.random() < 0.08:
            pads ^= 1 << rng.randrange(16)
        op = None
        r = rng.random()
        if host:
            if load_pending:
                op, load_pending = ("commit",), False
            elif r < 0.05:
                op = ("w", 0x4F, rng.getrandbits(16))
            elif r < 0.09:
                op, load_pending = ("load",), True
            elif r < 0.095:
                op = ("w", 0x6C, 1 << rng.randrange(8))
            elif r < 0.10:
                op = ("w", 0x6D, 1 << rng.randrange(8))
            elif r < 0.102:
                op = ("w", 0x4D, 0x7000)
            elif r < 0.102 + WILD:
                op = wild_op(rng, len(code))
        d = p.clock(pads, op)
        if d:
            return p, d
    return p, None


def programs():
    for f in sorted(glob.glob(os.path.join(HERE, "..", "programs", "*.pasm"))):
        yield os.path.basename(f)[:-5], load_shipped(f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=5, help="runs per program")
    ap.add_argument("--random", type=int, default=300, help="random programs")
    ap.add_argument("--clocks", type=int, default=1500)
    ap.add_argument("--program")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--trace", action="store_true")
    ap.add_argument("--no-host", action="store_true", help="no host accesses while running")
    ap.add_argument("--reading", action="append", default=[],
                    help="switch a model2 reading (see Model2.READINGS)")
    ap.add_argument("--wild", type=float, default=0.0,
                    help="probability per clock of a state-poking host write")
    args = ap.parse_args()
    global WILD
    WILD = args.wild
    for r in args.reading:
        READINGS[r] = True

    fails = []
    total = 0
    for name, prog in programs():
        if args.program and name != args.program:
            continue
        seeds = [args.seed] if args.seed is not None else range(args.seeds)
        for s in seeds:
            rng = random.Random(f"{name}:{s}")
            cfg = random_cfg(rng, prog.side_count, int(prog.side_pindir))
            if len(prog.code) <= 64:
                cfg["origin"] = 4 * rng.randrange(16)
            pr = prog.prog_reg(cfg.get("origin", 0))
            total += 1
            p, d = run(prog.code, pr, prog.trap_reg(), cfg, rng, args.clocks,
                       args.trace, not args.no_host)
            if d:
                fails.append((name, s, p.t, d, p.log[-3:]))
    if not args.program:
        for s in range(args.random if args.seed is None else 0):
            rng = random.Random(f"rand:{s}")
            n = rng.randrange(2, 24)
            code = [rng.getrandbits(16) for _ in range(n)]
            sc = rng.randrange(4)
            cfg = random_cfg(rng, sc, rng.randrange(2))
            cfg["origin"] = 4 * rng.randrange(16)
            wb, wt = rng.randrange(n), rng.randrange(n)
            lo, hi = min(wb, wt), max(wb, wt)
            prog_reg = (cfg["origin"] >> 2) | lo << 4 | hi << 10
            trap_reg = rng.randrange(n)
            total += 1
            p, d = run(code, prog_reg, trap_reg, cfg, rng, args.clocks // 3,
                       args.trace, not args.no_host)
            if d:
                fails.append((f"rand{s}", s, p.t, d, p.log[-3:]))
    for f in fails:
        print("DIFF", f[0], "seed", f[1], "clock", f[2],
              {k: (hex(a) if isinstance(a, int) else a, hex(b) if isinstance(b, int) else b)
               for k, (a, b) in f[3].items()}, "last ops", [x[2] for x in f[4]])
    print(f"{total} runs, {len(fails)} with a difference")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
