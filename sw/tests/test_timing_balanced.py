"""The second timing class, "balanced" (pemu/balanced.py; docs/timing-soundness.md).

The claim checked: when `classify` says "balanced", two runs that differ
only in data, in the same environment, write the same pin groups on the
same ticks (side-set: evaluate on the same ticks), change flags and FIFO
levels on the same ticks, and reach every wait together. The side-set
values written may differ.

The oracle here is `timing_enum.run` (model runs only) with one change to
its record: for side-set it keeps *that* side-set was written on a tick,
not which instruction wrote it. `python3 tests/test_timing_balanced.py`
runs the whole program family below.
"""

import inspect
import os
import random
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..")]

import timing_enum as te  # noqa: E402
from pemu import balanced, timing  # noqa: E402
from pemu.asm import assemble  # noqa: E402
from pemu.balanced import classify  # noqa: E402
from pemu.host import EngineConfig  # noqa: E402
from pemu.model import Effects, Engine  # noqa: E402
from pemu.timing import Cfg, analyse  # noqa: E402


# ----- the oracle: write ticks, not side-set values -----

def _record(prog, cfg, env, d, ticks, wide, host):
    log = te.run(prog, cfg, env, d, ticks, wide, host)
    if not prog.side_count:
        return log
    # groups is ("side", pc) + own groups on an evaluated tick: drop the pc
    return [((r[0][:1] + r[0][2:]),) + tuple(r[1:]) for r in log]


def oracle(prog, cfg, ticks=te.TICKS, wide=False, hosts=(None,)):
    """None if no data value changes the per-tick record (pin groups written,
    flags, TX pops, RX pushes, MAC commands), else (env, host, data, tick)."""
    nd = te.NDATA_WIDE if wide else te.NDATA
    for ei, env in enumerate(te.ENVS):
        for host in hosts:
            base = _record(prog, cfg, env, 0, ticks, wide, host)
            for d in range(1, nd):
                other = _record(prog, cfg, env, d, ticks, wide, host)
                if other != base:
                    return ei, host, d, next(i for i, (p, q) in enumerate(zip(base, other)) if p != q)
    return None


def apart(prog, cfg, ticks=te.TICKS):
    """The longest stretch of ticks, over the oracle's environments and every pair of its data
    values, on which two runs are at different instructions (side-set programs only: the
    record names the instruction evaluated; a delay tick belongs to the one before it)."""
    worst = 0
    for env in te.ENVS:
        runs = []
        for d in range(te.NDATA):
            pcs, last = [], None
            for g, *_ in te.run(prog, cfg, env, d, ticks):
                last = g[1] if g else last
                pcs.append(last)
            runs.append(pcs)
        for i, a in enumerate(runs):
            for b in runs[:i]:
                n = 0
                for p, q in zip(a, b):
                    n = n + 1 if p != q else 0
                    worst = max(worst, n)
    return worst


def side_pin(src, word, ticks=200):
    """The side-set pin's level on every tick, and the ticks it is written, for one TX word."""
    prog = assemble(src)
    ec = EngineConfig(out_base=0, out_count=4, set_base=4, set_count=3, side_base=7, in_base=0, jmp_pin=8)
    e = Engine()
    e.prog, e.trap = prog.prog_reg(0), prog.trap_reg()
    e.pinmap, e.pincfg, e.shift = ec.pinmap(), ec.pincfg(prog), ec.shift()
    e.restart()
    e.txf = [word]
    imem = list(prog.code) + [0] * (512 - len(prog.code))
    out, levels, writes = 0, [], set()
    for t in range(ticks):
        fx = Effects()
        e.execute(0, 0, imem, fx, None)
        if fx.tx_pop:
            e.txf.pop(0)
        if fx.out_mask >> 7 & 1:
            writes.add(t)
        out = (out & ~fx.out_mask) | (fx.out_val & fx.out_mask)
        levels.append(out >> 7 & 1)
    return levels, writes


# ----- positive: a Manchester encoder with balanced arms -----
# One 16-bit word per frame, MSB first, after a start bit (a 1). A 1 is low
# then high, a 0 is high then low; each half is 4 ticks. Side-set is written
# by every instruction, so the level of the second half lives in the PC:
# tail1/more1 run while the line is high, tail0/more0 while it is low.

MANCHESTER = """.program manchester_tx
.side_set 1
.wrap_target
frame:
    pull                side 0      ; idle low; then the start bit's low half:
    set y, 16           side 0 [2]  ;   1 + 3 ticks
tail1:                              ; second half of a 1: high for 4 ticks
    jmp y--, more1      side 1
    jmp frame           side 1 [2]  ; the word is done
more1:
    out x, 1            side 1 [1]
    jmp !x, zero        side 1
one:
    jmp tail1           side 0 [3]  ; a 1: low for 4, then high
tail0:                              ; second half of a 0: low for 4 ticks
    jmp y--, more0      side 0
    jmp frame           side 0 [2]
more0:
    out x, 1            side 0 [1]
    jmp x--, one        side 0
zero:
    jmp tail0           side 1 [3]  ; a 0: high for 4, then low
.wrap
"""

# the WS2812 shape with both arms the same length (the shipped ws2812_bridge is 10 and 11 ticks)
PULSE = """.program pulse_balanced
.side_set 1
.wrap_target
bit:
    out x, 1            side 0 [2]
    jmp !x, zero        side 1 [2]
    jmp bit             side 1 [2]  ; a 1: high 3 more
zero:
    jmp bit             side 0 [2]  ; a 0: low 3
.wrap
"""
PULSE_CFG = Cfg(autopull=True, pull_thresh=8)


def test_manchester_is_balanced_not_fixed():
    prog = assemble(MANCHESTER)
    v = classify(prog, Cfg())
    assert analyse(prog, Cfg()).flagged            # the first class is unchanged: it flags it
    assert v.cls == "balanced" and v.qualifies and not v.reasons
    # the two runs are apart from the first data bit to the end of the word, and the bound says so
    assert v.rejoin == 135 and 120 <= apart(prog, Cfg(), ticks=400) <= 135
    # the model, over the data domain: the first class's oracle sees the data (the instruction
    # differs), this one does not (the write ticks are the same)
    assert te.oracle(prog, Cfg(), ticks=400) is not None
    assert oracle(prog, Cfg(), ticks=400) is None


def test_manchester_on_the_wire():
    # it is Manchester: each data bit b is ~b then b for 4 ticks each, after the start bit;
    # and for every word the pin is written on the same ticks and changes only on those
    ref = None
    for word in (0x0000, 0xFFFF, 0xA5C3, 0x8001, 0x1234):
        levels, writes = side_pin(MANCHESTER, word)
        halves = [levels[t] for t in range(0, 8 * 17, 4)]
        assert all(levels[t:t + 4] == [levels[t]] * 4 for t in range(0, 8 * 17, 4))
        bits = [1] + [word >> (15 - i) & 1 for i in range(16)]
        assert halves == [h for b in bits for h in (1 - b, b)]
        changes = {t for t in range(1, len(levels)) if levels[t] != levels[t - 1]}
        assert changes <= writes
        ref = ref or writes
        assert writes == ref
    # the edges themselves do depend on the data (that is the encoding)
    assert side_pin(MANCHESTER, 0)[0] != side_pin(MANCHESTER, 0xFFFF)[0]


def test_balanced_pulse_code():
    prog = assemble(PULSE)
    assert analyse(prog, PULSE_CFG).flagged
    v = classify(prog, PULSE_CFG)
    assert v.cls == "balanced" and v.rejoin == 8      # an upper bound: until the next `out x` has run in both
    assert oracle(prog, PULSE_CFG, ticks=300) is None
    assert apart(prog, PULSE_CFG, ticks=300) == 3     # on the model: the arm


# ----- negative -----

def _neg(src, cfg=Cfg(), moved=True, ticks=400):
    prog = assemble(src)
    v = classify(prog, cfg)
    assert v.cls == "flagged" and v.reasons and not v.qualifies
    if moved:   # and the model agrees that data moves something
        assert oracle(prog, cfg, ticks=ticks) is not None
    return v


def test_unbalanced_arm_is_flagged():
    # the obvious way to write it: the 0 tail falls into an extra `jmp one`, one tick longer
    src = MANCHESTER.replace("    jmp x--, one        side 0\n",
                             "    jmp !x, zero        side 0\n    jmp one             side 0\n")
    v = _neg(src)
    assert any("jmp !x, zero" in r for r in v.reasons)


def test_delay_field_mismatch_is_flagged():
    v = _neg(MANCHESTER.replace("jmp tail0           side 1 [3]", "jmp tail0           side 1 [2]"))
    assert any("nothing" in r and "side-set" in r for r in v.reasons)
    _neg(PULSE.replace("jmp bit             side 0 [2]", "jmp bit             side 0 [1]"), PULSE_CFG)


def test_wait_inside_a_branch_is_flagged():
    # one arm waits for a flag: the same length when the flag is already set, any length otherwise
    src = MANCHESTER.replace("jmp tail1           side 0 [3]",
                             "wait 1 flag 0       side 0 [2]\n    jmp tail1           side 0")
    v = _neg(src)
    assert any("wait" in r for r in v.reasons)


def test_own_pin_write_in_one_arm_is_flagged():
    src = PULSE.replace("jmp bit             side 0 [2]", "set pins, 1         side 0 [1]\n    jmp bit             side 0")
    v = _neg(src, PULSE_CFG)
    assert any("SET pins" in r for r in v.reasons)


def test_event_in_one_arm_is_flagged():
    src = PULSE.replace("jmp bit             side 0 [2]", "set flag, 1         side 0 [1]\n    jmp bit             side 0")
    v = _neg(src, PULSE_CFG)
    assert any("flag 1" in r for r in v.reasons)


def test_fifo_access_in_different_arms_is_flagged():
    # the tails autopull at different words: the copies reach a wait at different instructions
    src = MANCHESTER.replace("    pull                side 0      ; idle low; then the start bit's low half:\n",
                             "    nop                 side 0\n")
    v = _neg(src, Cfg(autopull=True, pull_thresh=4), moved=False)
    assert any("next wait" in r for r in v.reasons)


@pytest.mark.parametrize("line, what", [
    ("wait 1 gpio 0       side 0", "a wait on a pin"),
    ("wait 0 pin 1        side 0", "a wait on a pin"),
    ("wait 1 edge 0       side 0", "a wait on a pin"),
    ("in pins, 1          side 0", "`in pins`"),
    ("mov isr, pins       side 0", "`mov` from the pins"),
    ("wake pin            side 0", "`wake pin`"),
])
def test_pin_read_disqualifies(line, what):
    # every arm is still the same length (the wait is before the branch, at one instruction),
    # but the program drives a pin from data and reads a pin: the pin map is not modelled,
    # so the pin read may be the one driven
    src = PULSE.replace("bit:\n", f"bit:\n    {line}\n")
    prog = assemble(src)
    assert not balanced.balanced_flags(prog, PULSE_CFG)[0].flags
    v = classify(prog, PULSE_CFG)
    assert v.cls == "flagged" and any(what in r for r in v.reasons)


def test_the_pin_rule_is_needed():
    # the oracle's loopback environments feed the side-set pin (pin 7) back to the inputs. A
    # wait on it, at one instruction and before the branch, passes the two-copy search, and
    # the model shows the data moving the writes: after a 1 the pin is still high when the wait starts.
    prog = assemble(PULSE.replace("bit:\n", "bit:\n    wait 0 gpio 7       side 0\n"))
    assert not balanced.balanced_flags(prog, PULSE_CFG)[0].flags
    assert classify(prog, PULSE_CFG).cls == "flagged"
    assert oracle(prog, PULSE_CFG, ticks=200) is not None


def test_jmp_pin_and_skip_pin_disqualify():
    for decide in ("jmp pin, zero       side 1 [2]", ):
        prog = assemble(PULSE.replace("jmp !x, zero        side 1 [2]", decide))
        v = classify(prog, PULSE_CFG)
        assert v.cls == "flagged" and any("`jmp pin`" in r for r in v.reasons)
    prog = assemble(PULSE.replace("jmp !x, zero        side 1 [2]", "skip pin            side 1 [2]")
                         .replace("jmp bit             side 1 [2]", "jmp one             side 1 [2]")
                         .replace("zero:\n", "    jmp bit             side 1 [2]\none:\n"))
    v = classify(prog, PULSE_CFG)
    assert v.cls == "flagged" and any("`skip pin`" in r for r in v.reasons)


def test_running_past_the_end_is_flagged():
    # the arms are equal, but the wrap is before the last word: the 0 arm runs off the end
    src = (".side_set 1\nb:\n    out x, 1 side 0\n    jmp !x, z side 1\n    nop side 1\n.wrap\n"
           "z:\n    nop side 0\n")
    v = classify(assemble(src), Cfg(autopull=True))
    assert v.cls == "flagged" and any("past the last word" in r for r in v.reasons)


def test_data_loop_count_with_a_fifo_access_is_flagged():
    # round 4's side-set counterexample: a pulse whose width is a data loop count
    src = """.side_set 1
.wrap_target
    pull            side 0
    out x, 4        side 0
w:  jmp x--, w      side 1
.wrap
"""
    _neg(src, ticks=120)


def test_data_pulse_width_without_any_event_is_flagged():
    # the same pulse, then a halt: no FIFO access, flag or wait follows, and with side-set every
    # tick is a write in both runs, so the two-copy search alone has nothing to flag. The runs
    # never come back to the same instruction: not balanced.
    src = """.side_set 1
    pull            side 0
    out x, 4        side 0
w:  jmp x--, w      side 1 [3]
h:  jmp h           side 0 [3]
"""
    prog = assemble(src)
    assert not balanced.balanced_flags(prog, Cfg())[0].flags
    v = classify(prog, Cfg())
    assert v.cls == "flagged" and any("never be at the same instruction again" in r for r in v.reasons)


def test_level_kept_in_the_pc_for_ever_is_flagged():
    # an NRZI-style encoder with no frame: after two different bits the runs are in different
    # halves of the program for as long as the data says. In step, but never rejoined: flagged.
    src = """.side_set 1
hi: out x, 1        side 1 [1]
    jmp !x, lo      side 1 [1]
    jmp hi          side 1 [1]
lo: out x, 1        side 0 [1]
    jmp !x, hi      side 0 [1]
    jmp lo          side 0 [1]
"""
    prog = assemble(src)
    assert not balanced.balanced_flags(prog, Cfg())[0].flags
    assert classify(prog, Cfg()).cls == "flagged"


# ----- the first class is untouched, and the relaxation is exactly one rule -----

def test_only_the_same_instruction_rule_is_removed():
    # `timing._flags` reads prog.side_count once, for the same-instruction rule. If that
    # changes, balanced.py's way of switching the rule off must be looked at again.
    src = inspect.getsource(timing._flags)
    assert src.count("side_count") == 1 and "run different instructions" in src


class _cap:
    """The enumeration's state limit (timing_enum --cap): keeps random programs quick."""

    def __enter__(self):
        self.saved = timing.NODE_LIMIT, timing.PAIR_LIMIT
        timing.NODE_LIMIT, timing.PAIR_LIMIT = 4000, 8000

    def __exit__(self, *exc):
        timing.NODE_LIMIT, timing.PAIR_LIMIT = self.saved


def test_without_side_set_the_classes_agree():
    # no side-set: nothing is relaxed, so nothing may become "balanced"
    rng = random.Random(5)
    letters = te.ALPHABETS["reduced"](3)
    n = 0
    with _cap():
        for _ in range(60):
            seq = te.words_of([rng.choice(letters) for _ in range(3)])
            for (sc, layout, ci), prog, cfg in te.variants(seq, te.LAYOUTS["reduced"], te.CFGS):
                if sc == 0:
                    n += 1
                    v = classify(prog, cfg)
                    assert v.cls != "balanced"
                    if v.cls == "flagged" and v.complete:
                        # the same flags as the first class, found by the same search
                        assert {f["pc"] for f in v.flags} == {f["pc"] for f in v.fixed.flags
                                                              if "past the last word" not in f["why"]}
    assert n > 300


def _ce_files():
    import glob
    return sorted(glob.glob(os.path.join(HERE, "timing_ce", "*.pasm")))


@pytest.mark.parametrize("path", _ce_files(), ids=lambda p: p.rsplit("/", 1)[-1][:-5])
def test_judge3_counterexamples_under_the_balanced_class(path):
    # each of Judge 3's programs is still flagged: none of them only changes side-set values
    from pemu.asm import assemble_file
    cfg = Cfg()
    for line in open(path):
        if line.startswith("; timing-config:"):
            cfg = timing.parse_cfg(line.split(":", 1)[1])
    assert classify(assemble_file(path), cfg).cls == "flagged"


# ----- a family of branching side-set programs: balanced must mean the write ticks do not move -----
# The free alphabets of timing_enum almost never give a data `jmp` with equal arms (0 balanced in
# 1,080 random side-set variants), so this family is built around one:
#
#       pull | nop          the data: a blocking pull, or autopull in the `out`
#       out x, 1
#       DECIDE              jmp !x, arm2 | jmp x--, arm2 | skip xodd | jmp y--, arm2 (not data)
#       A1                  arm 1, first word
#       jmp join [d]
# arm2: A2                  arm 2, first word
#       B2                  arm 2, second word
# join: TAIL
#
# with every word's side-set value and the arm words' delays varied. Most members are near
# misses (a delay off by one, a pin write, flag, FIFO access or wait in one arm only).

FAM_DECIDE = ("jmp !x, arm2", "jmp x--, arm2", "skip xodd", "jmp y--, arm2")
FAM_ARM = ("nop", "nop [1]", "nop [2]", "set pins, 1", "set pins, 1 [1]", "set flag, 0", "out null, 1",
           "in null, 1", "set y, 1 [1]", "wait 1 flag 0", "mov pins, x", "push noblock")
FAM_JOIN = ("jmp join", "jmp join [1]")
FAM_B2 = ("nop", "nop [1]", "set pins, 0")
FAM_TAIL = ("nop", "set pins, 1 [1]", "wait 1 flag 1")
FAM_CFGS = (Cfg(), Cfg(autopull=True, pull_thresh=3, autopush=True, push_thresh=2, y=1),
            Cfg(autopull=True, pull_thresh=1, x=1, y=0))
FAM_SIZE = len(FAM_DECIDE) * len(FAM_ARM) ** 2 * len(FAM_JOIN) * len(FAM_B2) * len(FAM_TAIL) * 2


def family(i, sides):
    """Member i of the family (0 <= i < FAM_SIZE), with side-set values from the bits of `sides`."""
    def pick(options):
        nonlocal i
        i, r = divmod(i, len(options))
        return options[r]
    head = pick(("pull", "nop"))
    body = [head, "out x, 1", pick(FAM_DECIDE), pick(FAM_ARM), pick(FAM_JOIN),
            "arm2:", pick(FAM_ARM), pick(FAM_B2), "join:", pick(FAM_TAIL)]
    lines, k = [".side_set 1", ".wrap_target"], 0
    for ins in body:
        if ins.endswith(":"):
            lines.append(ins)
            continue
        op, _, dly = ins.partition(" [")
        lines.append(f"    {op} side {sides >> k & 1}" + (f" [{dly}" if dly else ""))
        k += 1
    return assemble("\n".join(lines + [".wrap", ""]))


def family_check(members, seed=0):
    """Classify family members (an iterable of indices) in each configuration; run every one
    called balanced on the oracle. Returns counts by class and the holes."""
    rng = random.Random(seed)
    count, holes = {}, []
    with _cap():
        for i in members:
            sides = rng.randrange(256)
            prog = family(i, sides)
            for cfg in FAM_CFGS:
                v = classify(prog, cfg)
                count[v.cls] = count.get(v.cls, 0) + 1
                if v.cls == "balanced":
                    hosts = (None,) + (te.HOSTS if None in (cfg.x, cfg.y, cfg.crc) else ())
                    r = oracle(prog, cfg, hosts=hosts)
                    if r is not None:
                        holes.append((i, sides, cfg, r))
                    elif apart(prog, cfg) > v.rejoin:
                        holes.append((i, sides, cfg, "apart for longer than the bound"))
    return count, holes


def test_family_balanced_programs_pass_the_oracle():
    rng = random.Random(7)
    count, holes = family_check([rng.randrange(FAM_SIZE) for _ in range(500)], seed=7)
    assert not holes, holes[:3]
    assert count.get("balanced", 0) >= 20 and count.get("flagged", 0) >= 200, count


def test_family_flagged_members_do_move():
    # the other direction, as a sanity check on the family and the oracle: of the members the
    # check flags, the oracle sees data move something in a good share (not all: the check is
    # cautious, and the oracle's data domain and 64 ticks are small)
    rng = random.Random(8)
    flagged = moved = 0
    with _cap():
        for _ in range(150):
            prog = family(rng.randrange(FAM_SIZE), rng.randrange(256))
            if classify(prog, FAM_CFGS[0]).cls == "flagged":
                flagged += 1
                moved += oracle(prog, FAM_CFGS[0]) is not None
    assert flagged >= 40 and moved >= flagged // 3, (flagged, moved)


# ----- the shipped programs -----

def test_shipped_recount():
    # 48 shipped configurations write pins: 17 fixed (unchanged), and none of the other 31
    # is balanced; each has a reason
    count = {}
    for prog, cfg, v in balanced.shipped():
        count[v.cls] = count.get(v.cls, 0) + 1
        assert v.cls != "flagged" or v.reasons
        if v.cls == "balanced":
            assert oracle(prog, cfg) is None, prog.name
    assert count == {"none": 25, "fixed": 17, "flagged": 31}


if __name__ == "__main__":
    # the whole family (or every k-th member): python3 tests/test_timing_balanced.py [k] [seed]
    step = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    count, holes = family_check(range(0, FAM_SIZE, step), seed=seed)
    print(f"family: {FAM_SIZE} programs, every {step}th, {len(FAM_CFGS)} configurations: {count}, {len(holes)} holes")
    for h in holes[:5]:
        print("  ", h)
    sys.exit(bool(holes))
