"""A second timing class: **balanced**.

`pemu.timing` (the first class, "fixed") holds a side-set program to a
stronger rule than other pin writes: two runs that differ only in data must
run the same instruction on every tick, so the side-set *values* are the
same too. A program whose arms after a data decision take the same ticks
but drive different side-set levels (a Manchester encoder) is flagged by
it, although data cannot move any of its writes.

This module checks the weaker claim for such programs and leaves the first
class untouched:

    balanced: in the same environment, two runs that differ only in data
    write the same pin groups on the same ticks (with side-set: evaluate an
    instruction on the same ticks), change flags, FIFO levels and the MAC on
    the same ticks, and reach and leave every wait together. Data chooses
    only the values written, the side-set values included.

That is the rule the first class already applies to `out pins` and
`set pins`; here it is applied to side-set as well. The check is the first
class's two-copy search (`timing._flags`) with one rule taken out: "with
side-set, the copies run the same instruction". Everything else is the
same code, so every other rule and fix of that search applies here too.

Two rules are added.

* Rejoin. After a decision on data the two runs must be at the same
  instruction again within a bounded number of ticks, N (`rejoin_bound`;
  the report prints N). Without it a side-set program with no delays would
  pass whatever it does between events, since every tick is a write: a
  pulse whose width is a data loop count, then a halt, for example.
* No pin reads. The values on the program's own pins now depend on data,
  so a balanced program must not read a pin in any way (`wait` on a pin or
  an edge, `wake pin`, `skip pin`, `jmp pin`, `in pins`, `mov` from the
  pins). The first class's pin-feedback rule uses the pin map; that map has
  no side-set base, so here every pin read is barred.

`classify(prog, cfg)` returns a `Verdict` with `cls` one of

* "none":     writes no pins
* "fixed":    the first class (not flagged by `timing.analyse`)
* "balanced": flagged there, but passes the check above
* "flagged":  neither; `reasons` says why

The argument, its assumptions and its tests: docs/timing-soundness.md,
"A second class: balanced".

    python3 -m pemu.balanced prog.pasm [--config autopull,pull_thresh=8]
    python3 -m pemu.balanced --shipped
"""

import sys
from dataclasses import dataclass, field

from . import timing
from .asm import OP_IN, OP_JMP, OP_JMP_HI, OP_MOV, OP_SET, OP_WAIT
from .timing import Cfg, Result, analyse, initial_state, step_info


class _NoSideRule:
    """The program as `timing._flags` sees it here: the same in everything,
    except that `side_count` reads 0. `_flags` uses `prog.side_count` only
    to apply the same-instruction rule (a test checks that it has no other
    use); the instructions themselves are decoded by `step_info` from the
    real program, with the real side-set width."""

    side_count = 0

    def __init__(self, prog):
        self._prog = prog

    def __getattr__(self, name):
        return getattr(self._prog, name)


def pin_reads(prog):
    """[(word index, what)] for every instruction that reads an input pin."""
    out = []
    for pc, w in enumerate(prog.code):
        op, f = w >> 13, (w >> 5) & 7
        if op == OP_WAIT and (w >> 5) & 3 != 2:
            out.append((pc, "a wait on a pin"))
        elif op in (OP_JMP, OP_JMP_HI) and f == 6:
            out.append((pc, "`jmp pin`"))
        elif op == OP_SET and f in (5, 6) and w & 15 == 6:
            out.append((pc, "`wake pin`" if f == 5 else "`skip pin`"))
        elif op == OP_IN and f == 0:
            out.append((pc, "`in pins`"))
        elif op == OP_MOV and w & 7 == 0:
            out.append((pc, "`mov` from the pins"))
    return out


@dataclass
class Verdict:
    cls: str                                       # "none", "fixed", "balanced" or "flagged"
    fixed: Result                                  # the first class's result, unchanged
    flags: list = field(default_factory=list)      # the balanced check's flags (timing's format)
    reasons: list = field(default_factory=list)    # text: why it is not balanced
    complete: bool = True
    rejoin: int = None                             # balanced: the most ticks two runs can be at different instructions

    @property
    def qualifies(self):
        return self.cls in ("fixed", "balanced")


def _runs_off(prog, cfg, info):
    """A word that can send the PC past the last word, or None (as phase 1 of `timing.analyse`)."""
    s0 = initial_state(cfg)
    seen, todo = {s0}, [s0]
    while todo:
        s = todo.pop()
        inf = info(s)
        if inf.kind == "off":
            continue
        for t in list(inf.succs) + ([inf.trap] if inf.trap else []):
            if t[0] >= len(prog.code):
                return s[0]
            if t not in seen:
                seen.add(t)
                todo.append(t)
    return None


def balanced_flags(prog, cfg=None):
    """The two-copy search without the same-instruction rule: a `Result`
    whose `flags` list every data decision that can make the runs write a
    pin group, change an event or reach a wait on different ticks."""
    cfg = cfg or Cfg()
    res = Result(prog, cfg)
    res.writes_pins = bool(prog.side_count) or any(timing.own_groups(w) for w in prog.code)
    infos = {}

    def info(s):
        if s not in infos:
            infos[s] = step_info(prog, cfg, s)
        return infos[s]

    timing._flags(_NoSideRule(prog), cfg, res, info)
    return res, info


def rejoin_bound(prog, cfg, info, limit=None):
    """The longest time two runs can be at different instructions: (N, None),
    or (None, why) when some pair of runs never comes back together.

    Its own small search, over pairs of abstract engine copies (state, delay
    left). It starts from every decision that is not a constant or an event
    (data, and host-set values too: equal symbols need not be equal values),
    with the two copies going different ways, and follows every way either
    copy can go until the two are equal again. A cycle before that means the
    copies can stay apart for ever. N counts ticks from the decision to the
    end of the last instruction that differs; ticks stalled at a wait both
    copies share are not counted. Only called once `balanced_flags` has
    passed, so the copies are in step and reach waits together."""
    limit = limit or timing.PAIR_LIMIT
    s0 = initial_state(cfg)
    seen, todo, starts = {s0}, [s0], []
    while todo:                                    # every reachable state
        s = todo.pop()
        inf = info(s)
        if inf.kind == "off":
            continue
        if len(inf.succs) > 1 and inf.fork != "event":
            starts += [((t, inf.delay), (u, inf.delay)) for t in inf.succs for u in inf.succs if t != u]
        for t in list(inf.succs) + ([inf.trap] if inf.trap else []):
            if t not in seen:
                seen.add(t)
                todo.append(t)

    def step(c):
        """One tick of a copy: (is a wait, [next copies], [the copy after its timeout trap])."""
        s, d = c
        if d:
            return False, [(s, d - 1)], []
        inf = info(s)
        return (inf.kind == "anchor", [(t, inf.delay) for t in inf.succs],
                [(inf.trap, 0)] if inf.kind == "anchor" and inf.trap else [])

    def nexts(p):
        (wa, na, ta), (wb, nb, tb) = step(p[0]), step(p[1])
        if (wa or wb) and not (wa and wb and p[0][0][0] == p[1][0][0]):
            return None       # a wait in one copy only: not in step (`balanced_flags` rules it out for real runs)
        # at a shared wait both complete together or both trap together
        return [(t, u) for t in na for u in nb] + list(zip(ta, tb))

    # longest path to a pair of equal copies; depth-first, a pair met again on the way is a cycle
    depth, state = {}, {}                          # state: 1 on the path, 2 done
    for p0 in dict.fromkeys(starts):
        if p0 in state:
            continue
        stack = [(p0, None)]
        while stack:
            p, it = stack[-1]
            if it is None:
                state[p] = 1
                nx = nexts(p)
                if nx is None or len(state) > limit:
                    return None, "could not show that the runs come back to the same instruction after a decision on data"
                # met again: the instruction just evaluated still has its delay to run
                depth[p] = 1 + max((q[0][1] for q in nx if q[0] == q[1]), default=0)
                it = iter([q for q in nx if q[0] != q[1]])
                stack[-1] = (p, it)
            q = next(it, None)
            if q is None:
                state[p] = 2
                stack.pop()
                if stack:
                    depth[stack[-1][0]] = max(depth[stack[-1][0]], depth[p] + 1)
            elif state.get(q) == 1:
                pc = q[0][0][0]
                return None, (f"after a decision on data the runs may never be at the same instruction again "
                              f"(for example around line {prog.lines[pc][0]} `{prog.lines[pc][1]}`)")
            elif state.get(q) == 2:
                depth[p] = max(depth[p], depth[q] + 1)
            else:
                stack.append((q, None))
    return max((depth[p] for p in dict.fromkeys(starts)), default=0), None


def classify(prog, cfg=None):
    cfg = cfg or Cfg()
    fixed = analyse(prog, cfg)
    if not fixed.writes_pins:
        return Verdict("none", fixed)
    if not fixed.flagged:
        return Verdict("fixed", fixed)
    if not fixed.complete:
        return Verdict("flagged", fixed, reasons=[timing.INCOMPLETE], complete=False)
    res, info = balanced_flags(prog, cfg)
    reasons, bound = [], None
    off = _runs_off(prog, cfg, info)
    if off is not None:
        reasons.append(f"line {prog.lines[off][0]} `{prog.lines[off][1]}` can run past the last word")
    if not res.complete:
        reasons.append(timing.INCOMPLETE)
    for f in res.flags:
        reasons.append(f"line {f['line']} `{f['src']}` decides on {f['why']}: {f['detail']}")
    if not reasons:
        # only now do the two added rules matter: the arms must meet again, and no pin is read
        bound, why = rejoin_bound(prog, cfg, info)
        if why:
            reasons.append(why)
        for pc, what in pin_reads(prog):
            reasons.append(f"line {prog.lines[pc][0]} `{prog.lines[pc][1]}`: {what}, in a program whose "
                           f"pin values depend on data (the pin it reads may be one it drives)")
    return Verdict("flagged" if reasons else "balanced", fixed, res.flags, reasons, res.complete, bound)


def report(prog, cfg, v):
    head = f"; class: {prog.name} ({cfg.text()}): "
    if v.cls == "none":
        return head + "writes no output pins"
    if v.cls == "fixed":
        return head + ("fixed: data cannot move a pin write to another tick, and cannot change a side-set value. "
                       "Tested, not proved: docs/timing-soundness.md")
    if v.cls == "balanced":
        return head + ("balanced: data chooses the values written (side-set included), never the ticks on which "
                       "pins are written, events change or waits are reached; after a decision on data the runs "
                       f"are at the same instruction again within {v.rejoin} ticks; it reads no pin. "
                       "Tested, not proved: docs/timing-soundness.md")
    return "\n".join([head + "flagged: data can move a pin write or an event"] + [f";   {r}" for r in v.reasons])


def shipped():
    """[(name, cfg, Verdict)] for every shipped program configuration."""
    import glob
    import os
    out = []
    here = os.path.dirname(os.path.abspath(__file__))
    for path in sorted(glob.glob(os.path.join(here, "..", "programs", "*.pasm"))):
        prog = timing.load_shipped(path)
        for cfg in timing.shipped_cfgs(prog.name):
            out.append((prog, cfg, classify(prog, cfg)))
    return out


def main(argv=None):
    import argparse

    from .asm import AsmError, assemble_file
    ap = argparse.ArgumentParser(description="PEMU timing classes: fixed, balanced, flagged")
    ap.add_argument("source", nargs="?")
    ap.add_argument("--config", help="timing config, e.g. 'autopull,pull_thresh=8'")
    ap.add_argument("--shipped", action="store_true", help="classify every program in sw/programs")
    args = ap.parse_args(argv)
    if args.shipped:
        count = {}
        for prog, cfg, v in shipped():
            count[v.cls] = count.get(v.cls, 0) + 1
            first = f"  ({v.reasons[0]})" if v.reasons else ""
            print(f"{prog.name:20} {cfg.text():42} {v.cls}{first}")
        print(count)
        return 0
    if not args.source:
        ap.error("a source file is needed")
    try:
        prog = assemble_file(args.source)
        cfgs = [timing.parse_cfg(args.config)] if args.config is not None else timing.shipped_cfgs(prog.name)
    except (AsmError, ValueError) as exc:
        print(f"{args.source}: INCOMPLETE: no guarantee ({exc})", file=sys.stderr)
        return 2
    rc = 0
    for cfg in cfgs:
        v = classify(prog, cfg)
        print(report(prog, cfg, v))
        rc |= 0 if v.cls != "flagged" else 2 if not v.complete else 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
