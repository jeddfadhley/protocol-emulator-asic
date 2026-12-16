"""Soundness of the timing pass's verdict (docs/timing-soundness.md).

The claim checked: when `pemu.timing.analyse` does not flag a program, two
runs that differ only in data (TX FIFO word values, input pins that no WAIT
reads) and see the same environment (host FIFO traffic and flag writes on
the same ticks, the same pins under every WAIT, the same host-set X, Y and
CRC) write pins on the same ticks and change flags and FIFO levels on the
same ticks, for ever. Each tick records which pin groups the engine can
write (side-set when evaluated, the instruction's own pins when it
completes or is cancelled) and which events it changes.

1. Judge 3's two counterexamples: the model shows data moving an edge, and
   the pass must flag both.
2. Small cases for the other ways data reaches event state or a wait.
3. A differential fuzz: random small programs and configurations; for each
   one the pass does not flag, brute-force model runs over many data values
   must give the same trace. `python3 tests/test_timing_sound.py N` runs N
   programs (the test runs a few hundred).
"""

import random
import sys

import pytest

from pemu.asm import AsmError, assemble
from pemu.host import EngineConfig
from pemu.model import Effects, Engine
from pemu.oblivious import data_decisions
from pemu.timing import Cfg, analyse, own_groups

ENV_PINS = 8     # pins 0-7: the environment (WAITs read only these); pins 8-15: data


def trace(prog, cfg, env_seed, data_seed, ticks=300, tx_at=None, flag_p=0.03, words=None):
    """Run the model's engine. Returns per tick (pin groups it can write,
    flags set, flags cleared, TX pop, RX push), and the pin edges.

    env_seed fixes everything the environment does; data_seed only the TX
    word values and the data pins. tx_at: ticks of host TX pushes (default:
    random from env_seed). words: TX word values in order (overrides data_seed)."""
    env, dat = random.Random(f"env-{env_seed}"), random.Random(f"data-{data_seed}")
    wake_pin = any(w >> 13 == 7 and (w >> 5) & 7 == 5 and w & 15 == 6 for w in prog.code)
    ec = EngineConfig(out_base=0, out_count=4, set_base=4, set_count=3, side_base=7, in_base=0,
                      jmp_pin=3 if wake_pin else 8,   # a pin `wake pin` reads is the environment
                      in_right=env.random() < 0.5, out_right=env.random() < 0.5,
                      autopull=cfg.autopull, autopush=cfg.autopush, pull_thresh=cfg.pull_thresh,
                      push_thresh=cfg.push_thresh, crc_in=cfg.crc_in, crc_out=cfg.crc_out)
    e = Engine()
    e.prog, e.trap = prog.prog_reg(0), prog.trap_reg()
    e.pinmap, e.pincfg, e.shift = ec.pinmap(), ec.pincfg(prog), ec.shift()
    e.timeout = env.choice([0xFFFF, env.randrange(1, 40)])
    e.crcpoly = env.randrange(1 << 16)
    e.restart()
    e.x, e.y, e.crc = (v if v is not None else env.randrange(12) for v in (cfg.x, cfg.y, cfg.crc))
    if tx_at is None:
        tx_at = {t for t in range(-2, ticks) if env.random() < env.choice([0.02, 0.1, 0.4])}
    rx_at = {t for t in range(ticks) if env.random() < 0.1}
    words = list(words) if words is not None else None
    imem = list(prog.code) + [0] * (512 - len(prog.code))
    side = prog.side_count
    env_pins, data_pins, flags, out, oe = env.randrange(256), dat.randrange(256), 0, 0, 0
    log, edges = [], []

    def push():
        if len(e.txf) < 4:
            e.txf.append(words.pop(0) if words else dat.randrange(1 << 16) if words is None else 0)

    for t in sorted(x for x in tx_at if x < 0):   # words there before the start
        push()
    for t in range(ticks):
        for p in range(ENV_PINS):
            if env.random() < 0.03:
                env_pins ^= 1 << p
        for p in range(8):
            if dat.random() < 0.2:
                data_pins ^= 1 << p
        if env.random() < flag_p:
            flags |= 1 << env.randrange(3)
        if env.random() < flag_p:
            flags &= ~(1 << env.randrange(3))
        if t in tx_at:
            push()
        if t in rx_at and e.rxf:
            e.rxf.pop(0)
        evaluated, w = not e.delay, imem[e.fetch_index()]
        fx = Effects()
        e.execute(env_pins | data_pins << 8, flags, imem, fx, None)
        flags = (flags | fx.flag_set) & ~fx.flag_clr
        if fx.tx_pop:
            e.txf.pop(0)
        if fx.rx_push is not None:
            e.rxf.append(fx.rx_push)
        groups = ()
        if evaluated:
            groups = (("side",) if side else ()) + (own_groups(w) if not e.stalled else ())
        log.append((groups, fx.flag_set, fx.flag_clr, fx.tx_pop, fx.rx_push is not None))
        new_out = (out & ~fx.out_mask) | (fx.out_val & fx.out_mask)
        new_oe = (oe & ~fx.oe_mask) | (fx.oe_val & fx.oe_mask)
        if new_out != out or new_oe != oe:
            edges.append(t)
        out, oe = new_out, new_oe
    return log, edges


# ----- 1. Judge 3's counterexamples -----

CE1 = """.program launder
.wrap_target
    pull
    out x, 1
    clr flag, 0
    skip !xodd
    set flag, 0             ; flag 0 = the data bit
    skip !flag 0            ; tool: "event", same in both copies
    jmp late
    set pins, 1
    jmp done
late:
    nop              [6]
    set pins, 1
done:
    set pins, 0
.wrap
"""

CE2 = """.program fifo
.wrap_target
    pull
    out x, 1
    skip xodd
    pull noblock            ; data decides whether word 2 is consumed
    set pins, 1
    pull
    set pins, 0
.wrap
"""


def _judge_run(src, first_word):
    """Judge 3's setup: two words before the start, a third at tick 30, no
    other traffic; only the first word's value differs."""
    prog = assemble(src)
    _, edges = trace(prog, Cfg(), 0, 0, ticks=60, tx_at={-2, -1, 30}, flag_p=0,
                     words=[first_word, 0, 0])
    return edges


def test_ce1_data_through_a_flag_is_flagged():
    assert _judge_run(CE1, 0) != _judge_run(CE1, 1)     # data moves an edge on the model
    res = analyse(assemble(CE1))
    assert res.flagged and res.complete
    assert [f["line"] for f in res.flags] == [6]          # `skip !xodd`
    assert "flag 0" in res.flags[0]["detail"]


def test_ce2_data_through_a_fifo_level_is_flagged():
    assert _judge_run(CE2, 0) != _judge_run(CE2, 1)
    res = analyse(assemble(CE2))
    assert res.flagged and res.complete
    assert [f["line"] for f in res.flags] == [5]          # `skip xodd`
    assert "TX FIFO" in res.flags[0]["detail"]


# ----- 1b. Judge 3's round-3 counterexamples (CE-A, CE-B, CE-C, CE-T) -----

def _edges(src, cfg, first_word, pre=2, pins=lambda t: 0, flags_at=lambda t: 0, ticks=60, jmp_pin=8):
    """The judge's setup: `pre` words before the start (the first one is the
    data), GPIO levels pins(t), host flag sets flags_at(t); pin edge ticks."""
    prog = assemble(src)
    ec = EngineConfig(out_base=0, out_count=4, set_base=4, set_count=3, side_base=7, in_base=0,
                      jmp_pin=jmp_pin, autopull=cfg.autopull, pull_thresh=cfg.pull_thresh)
    e = Engine()
    e.prog, e.trap = prog.prog_reg(0), prog.trap_reg()
    e.pinmap, e.pincfg, e.shift = ec.pinmap(), ec.pincfg(prog), ec.shift()
    e.restart()
    e.x, e.y = cfg.x or 0, cfg.y or 0
    e.txf = ([first_word] + [0] * (pre - 1)) if pre else []
    imem = list(prog.code) + [0] * (512 - len(prog.code))
    out, flags, edges = 0, 0, []
    for t in range(ticks):
        flags |= flags_at(t)
        fx = Effects()
        e.execute(pins(t), flags, imem, fx, None)
        flags = (flags | fx.flag_set) & ~fx.flag_clr
        if fx.tx_pop:
            e.txf.pop(0)
        new = (out & ~fx.out_mask) | (fx.out_val & fx.out_mask)
        if new != out:
            edges.append(t)
        out = new
    return edges


CEA = """.wrap_target
    pull
    out x, 1
    skip xodd
    out null, 15        ; data decides whether the OSR count reaches 16
    wake osre
    wait 1 gpio 0
    set pins, 1
    set pins, 0
.wrap
"""

CEA2 = """.wrap_target
    pull
    out x, 1
    set y, 0
    skip xodd
    set y, 1
    set x, 1
    wake x==y
    wait 1 gpio 0
    set pins, 1
    set pins, 0
.wrap
"""

CEB = ("    pull\n    out x, 16\n    page 1\n    .word 0x0024\n    nop [6]\n    set pins, 1\n"
       "    set pins, 0\n    .word 0x0000\n" + "    nop\n" * 60 +
       "    set pins, 1\n    set pins, 0\n    page 0\n    .word 0x0000\n")

CEC = """    jmp !x, fast
    nop [6]
fast:
    set pins, 1
    set pins, 0
    pull
    out x, 16
    jmp tail
.wrap
tail:
    nop
"""

CET = """    pull
    out x, 1
    skip !xodd
    set flag, 0
    wait 1 flag 0
    set pins, 1
    set pins, 0
"""


def test_cea_wake_constant_in_each_copy_is_flagged():
    gpio = lambda t: 1 if 20 <= t <= 22 else 0
    for src, line in ((CEA, 4), (CEA2, 5)):
        assert _edges(src, Cfg(), 0x0000, 1, gpio) != _edges(src, Cfg(), 0xFFFF, 1, gpio)
        res = analyse(assemble(src))
        assert res.flagged and res.complete
        assert [f["line"] for f in res.flags] == [line]          # the data `skip`
        assert "wake" in res.flags[0]["detail"]


def test_ceb_jump_under_page_is_a_decision():
    assert _edges(CEB, Cfg(), 0x0000) != _edges(CEB, Cfg(), 0xFFFF)
    res = analyse(assemble(CEB))
    assert res.flagged and res.complete
    assert [f["line"] for f in res.flags] == [4]                  # the `jmp !x` under `page 1`


def test_cec_running_past_the_end_is_flagged():
    assert _edges(CEC, Cfg(x=0), 0x0000) != _edges(CEC, Cfg(x=0), 0xFFFF)
    res = analyse(assemble(CEC), Cfg(x=0))
    assert res.flagged
    assert any("past the last word" in f["why"] for f in res.flags)
    # without any data at all: running off the end never qualifies
    res = analyse(assemble("set pins, 1\n jmp 2\n.wrap\n nop\n"))
    assert res.flagged and "past the last word" in res.flags[0]["why"]


def test_cet_skip_through_a_flag_into_a_wait_is_flagged():
    host = lambda t: 1 if t == 20 else 0
    assert _edges(CET, Cfg(), 0x8000, flags_at=host) != _edges(CET, Cfg(), 0x0000, flags_at=host)
    res = analyse(assemble(CET))
    assert [f["line"] for f in res.flags] == [3] and "flag 0" in res.flags[0]["detail"]


# ----- 1c. Judge 3's round-4 counterexamples -----

R4_CE4 = """    wait 1 flag 0
    jmp pin, a
    mov x, ~x
    jmp b
a:  mov x, ::x
    nop
b:  jmp x!=y, c
    nop [7]
c:  set pins, 1
    set pins, 0
h:  jmp h
"""

R4_CE5 = "top:\n    pull block\n    out x, 16\n" + "    nop\n" * 61 + \
    "    jmp !x, top\n    set pins, 1\n    set pins, 0\nh:  jmp h\n"

R4_CE6 = ("    pull block\n    out x, 16\n    page 1\n    jmp !x, 4\n    set pins, 1\n    set pins, 0\n"
          "h:  jmp h\n" + "    nop\n" * 64 + "    set pins, 1\n    set pins, 0\nh2: jmp h2\n")

R4_CE2 = """.side_set 1
.wrap_target
    mov x, pins   side 0
hi: jmp x--, hi   side 1
.wrap
"""


def test_r4_ce4_host_derived_values_do_not_merge():
    # ~X and ::X are both "a value derived from the host's X"; equal symbols are not equal values
    run = lambda pin: _edges(R4_CE4, Cfg(x=1, y=0xFFFE), 0, 0, pins=lambda t: pin << 8,
                             flags_at=lambda t: 1 if t == 3 else 0)
    assert run(0) != run(1)
    res = analyse(assemble(R4_CE4), Cfg(x=1, y=0xFFFE))
    assert [f["line"] for f in res.flags] == [2]                  # `jmp pin, a`
    res = analyse(assemble(R4_CE4))                                # host X, Y unknown: the same
    assert [f["line"] for f in res.flags] == [2]


def test_r4_ce5_ce6_next_word_shortcut_uses_the_full_address():
    for src, line in ((R4_CE5, 65), (R4_CE6, 4)):
        assert len(assemble(src)) > 64
        assert _edges(src, Cfg(), 0x0000, 1, ticks=90) != _edges(src, Cfg(), 0x0001, 1, ticks=90)
        res = analyse(assemble(src))
        assert [f["line"] for f in res.flags] == [line]           # the `jmp !x`


def test_r4_ce2_data_loop_with_side_set_is_flagged():
    # side-set writes every tick; the data (a pin read) sets the pulse width
    assert _edges(R4_CE2, Cfg(), 0, 0, pins=lambda t: 3) != _edges(R4_CE2, Cfg(), 0, 0, pins=lambda t: 9)
    res = analyse(assemble(R4_CE2))
    assert [f["line"] for f in res.flags] == [4] and "side-set" in res.flags[0]["detail"]


# ----- 1d. Judge 3's round-5 counterexamples: two registers, one host symbol -----
# After `mov y, x; jmp x--` X and Y both carry the host symbol "X0" but differ by 1.
# A data `skip` then cancels a second `mov y, x` in one copy only. The tool kept
# a decrement count per register but not which register's value it counts from,
# so both copies looked equal and merged. Now k holds (base register, count).

R5_N1 = """    mov y, x
    jmp x--, l1
l1: skip pin
    mov y, x
    jmp x!=y, c
    nop [7]
c:  set pins, 1
    set pins, 0
h:  jmp h
"""

R5_N2 = """    mov x, ~x
    mov y, ::y
    skip pin
    mov y, x
    jmp !y, c
    nop [7]
c:  set pins, 1
    set pins, 0
h:  jmp h
"""

R5_N3 = """    mov y, x
    jmp x--, l1
l1: skip pin
    mov y, x
    wake x==y
    wait 1 flag 1
    set pins, 1
    set pins, 0
h:  jmp h
"""

R5_N4 = """.side_set 1
    mov y, x        side 0
    jmp x--, l1     side 0
l1: skip pin        side 0
    mov y, x        side 0
    jmp x!=y, c     side 0
    nop             side 0 [7]
c:  nop             side 1
h:  jmp h           side 0
"""


@pytest.mark.parametrize("src,x,y", [(R5_N1, 5, 0), (R5_N2, 0xFFFF, 1), (R5_N3, 5, 0), (R5_N4, 5, 0)],
                         ids=["n1", "n2", "n3", "n4"])
def test_r5_registers_sharing_a_host_symbol_are_not_equal(src, x, y):
    host = Cfg(x=x, y=y)   # the model's X and Y; the tool sees them as unknown host values
    run = lambda pin: _edges(src, host, 0, 0, pins=lambda t: pin << 8)
    assert run(0) != run(1)                                         # data moves (or removes) an edge
    res = analyse(assemble(src))
    assert [f["src"].split()[0:2] for f in res.flags] == [["skip", "pin"]]


# ----- 2. other ways data reaches event state or a wait -----

def test_cancelled_wake_is_flagged():
    # data decides whether `wake txdata` is armed, so whether the wait ends early
    res = analyse(assemble("pull\n out x, 1\n skip xodd\n wake txdata\n wait 1 gpio 0\n set pins, 1"))
    assert [f["line"] for f in res.flags] == [3]


def test_wake_on_data_is_flagged():
    res = analyse(assemble("pull\n out x, 1\n wake xodd\n wait 1 gpio 0\n set pins, 1"))
    assert [f["line"] for f in res.flags] == [4] and "wake" in res.flags[0]["why"]


def test_wake_on_an_event_is_not_flagged():
    res = analyse(assemble("pull\n out x, 1\n wake txdata\n wait 1 gpio 0\n set pins, 1"))
    assert not res.flagged


def test_data_skip_over_a_nonblocking_push_is_flagged():
    res = analyse(assemble("pull\n out x, 1\n skip xodd\n push noblock\n push\n set pins, 1"))
    assert [f["line"] for f in res.flags] == [3]


def test_cancelled_out_changes_a_nonblocking_ifempty_pull():
    # the OSR count after a cancelled `out` decides whether `pull ifempty noblock` takes a word
    res = analyse(assemble("pull\n out x, 1\n skip xodd\n out null, 15\n pull ifempty noblock\n set pins, 1"),
                  Cfg(pull_thresh=16))
    assert [f["line"] for f in res.flags] == [3]


def test_data_value_to_the_mac_busy_time_is_flagged():
    res = analyse(assemble("pull\n out x, 4\n mput mac.run, x\n mget y, mac.res\n set pins, 1"))
    assert [f["line"] for f in res.flags] == [3]
    res = analyse(assemble("set x, 3\n mput mac.run, x\n mget y, mac.res\n set pins, 1"))
    assert not res.flagged


def test_same_flag_write_on_both_sides_is_not_flagged():
    # equal-length branches that both set flag 0 on the same tick
    res = analyse(assemble("""
        pull
        out x, 1
        jmp !x, zero
        set flag, 0
        jmp done
    zero:
        set flag, 0
        nop
    done:
        set pins, 1
    """))
    assert not res.flagged


# ----- 3. differential fuzz -----

CONDS = ["x<y", "x==y", "xneg", "xodd", "txdata", "rxfull", "pin", "osre", "flag 0", "flag 1", "flag 2"]


def gen_program(rng):
    """A random program: single instructions of every kind (no MAC, no
    computed jumps), and blocks in the shapes that carry data into timing:
    a data skip over an event change, a read of that event, a branch around
    a delay, a pin write."""
    sc = rng.choice([0, 0, 0, 1, 2])
    body, nlab = [], [0]

    def lab():
        nlab[0] += 1
        return f"L{nlab[0]}"

    def ins():
        k = rng.choice(["pull", "pull", "push", "out", "out", "in", "mov", "set", "set", "flag", "flag",
                        "skip", "skip", "skip", "wake", "wait", "wait", "nop"])
        if k == "pull":
            return "pull" + rng.choice(["", " noblock", " ifempty", " ifempty noblock"])
        if k == "push":
            return "push" + rng.choice(["", " noblock", " iffull", " iffull noblock"])
        if k == "out":
            return f"out {rng.choice(['x', 'y', 'pins', 'null', 'isr', 'pindirs'])}, {rng.randrange(1, 17)}"
        if k == "in":
            return f"in {rng.choice(['pins', 'x', 'y', 'null', 'isr', 'osr'])}, {rng.randrange(1, 17)}"
        if k == "mov":
            d = rng.choice(["x", "y", "isr", "osr", "pins", "crc"])
            s = rng.choice(["pins", "x", "y", "null", "crc", "time", "isr", "osr"])
            if d in ("x", "y") and rng.random() < 0.3:
                return f"mov {d}, {d} + {s}"
            return f"mov {d}, {rng.choice(['', '~'])}{s}"
        if k == "set":
            return f"set {rng.choice(['pins', 'pins', 'x', 'y', 'pindirs'])}, {rng.randrange(4)}"
        if k == "flag":
            return f"{rng.choice(['set', 'clr'])} flag, {rng.randrange(3)}"
        if k in ("skip", "wake"):
            return f"{k} {rng.choice(['', '!'])}{rng.choice(CONDS)}"
        if k == "wait":
            src = rng.choice(["gpio", "pin", "flag"])
            idx = rng.randrange(3 if src == "flag" else ENV_PINS)
            return f"wait {rng.randrange(2)} {src} {idx}" + (" timeout" if rng.random() < 0.3 else "")
        return "nop"

    def block():
        r = rng.random()
        if r < 0.15:   # data into X
            return [rng.choice(["pull", "pull ifempty"]), f"out x, {rng.randrange(1, 4)}"] if rng.random() < 0.6 \
                else [rng.choice(["mov x, pins", "mov x, ~pins"])]
        if r < 0.32:   # a data skip over an event change
            return [f"skip {rng.choice(['', '!'])}{rng.choice(['xodd', 'pin', 'x<y', 'x==y'])}",
                    rng.choice([f"set flag, {rng.randrange(3)}", f"clr flag, {rng.randrange(3)}", "pull noblock",
                                "push noblock", "pull ifempty noblock", "push iffull noblock",
                                f"out null, {rng.randrange(1, 17)}", f"in null, {rng.randrange(1, 17)}",
                                f"wake {rng.choice(['txdata', 'flag 0', 'pin', 'xodd'])}"])]
        if r < 0.47:   # an event read: a skip over a jump, or a wait
            L = lab()
            return [[f"skip {rng.choice(['', '!'])}{rng.choice(['flag 0', 'flag 1', 'txdata', 'rxfull', 'osre'])}",
                     f"jmp {L}", f"nop [{rng.randrange(1, 4)}]" if sc < 2 else "nop", (L, "set pins, 1")],
                    [rng.choice(["wait 1 flag 0", "wait 0 flag 1", "pull", "push", "wait 1 gpio 2 timeout"])],
                    [f"jmp !osre, {L}", "nop", (L, "set pins, 2")]][rng.randrange(3)]
        if r < 0.57:   # a data branch around a delay, or of equal length
            L = lab()
            c = rng.choice(["!x", "x--", "pin", "x!=y"])
            pad = rng.choice(["nop", "nop [1]", "nop [2]"]) if sc < 2 else "nop"
            return [f"jmp {c}, {L}", pad, (L, "set pins, 3")]
        if r < 0.7:
            return [rng.choice(["set pins, 0", "set pins, 1", "out pins, 2", "mov pins, x", "set pindirs, 1"])]
        return [ins()]

    for _ in range(rng.randrange(2, 7)):
        body += block()
    labels = [b[0] for b in body if isinstance(b, tuple)]
    for _ in range(rng.randrange(0, 2)):   # a back edge
        c = rng.choice(["", "x--", "y--", "!osre", "!x"])
        t = labels.append(lab()) or labels[-1]
        k = rng.randrange(len(body))
        body[k] = (t, body[k] if isinstance(body[k], str) else body[k][1])
        if isinstance(body[k][1], tuple):
            body[k] = (t, body[k][1][1])
        body.insert(rng.randrange(k + 1, len(body) + 1), f"jmp {c + ', ' if c else ''}{t}")
    lines = [".program fuzz", f".side_set {sc}" if sc else "",
             f".trap {rng.choice(labels)}" if labels else "", ".wrap_target"]
    for b in body:
        label, text = b if isinstance(b, tuple) else (None, b)
        if sc < 2 and "[" not in text and rng.random() < 0.25:
            text += f" [{rng.randrange(1, 4)}]"
        if sc:
            text += f" side {rng.randrange(1 << sc)}"
        lines.append((f"{label}: " if label else "") + text)
    lines.append(".wrap")
    return "\n".join(lines) + "\n"


def gen_cfg(rng):
    return Cfg(autopull=rng.random() < 0.3, autopush=rng.random() < 0.3,
               pull_thresh=rng.choice([16, rng.randrange(1, 17)]), push_thresh=rng.choice([16, rng.randrange(1, 17)]),
               crc_in=rng.random() < 0.2, crc_out=rng.random() < 0.2,
               x=rng.choice([None, rng.randrange(6)]), y=rng.choice([None, rng.randrange(6)]))


def fuzz(count, seed=0, envs=3, datas=6, ticks=300):
    """Returns (stats, holes): holes are programs the pass does not flag
    whose trace changes with the data."""
    stats = dict(programs=0, no_pins=0, unflagged=0, flagged=0, incomplete=0, runs=0, flagged_moved=0)
    holes = []
    rng = random.Random(f"timing-sound-{seed}")
    while stats["programs"] < count:
        src = gen_program(rng)
        cfg = gen_cfg(rng)
        try:
            prog = assemble(src)
        except AsmError:
            continue
        res = analyse(prog, cfg)
        stats["programs"] += 1
        if not res.writes_pins:   # no claim to check
            stats["no_pins"] += 1
            continue
        if not res.complete:
            stats["incomplete"] += 1
            continue
        stats["unflagged" if not res.flagged else "flagged"] += 1
        moved = False
        for env in range(envs):
            base = trace(prog, cfg, (seed, stats["programs"], env), 0, ticks)[0]
            for d in range(1, datas):
                stats["runs"] += 1
                other = trace(prog, cfg, (seed, stats["programs"], env), d, ticks)[0]
                if other != base:
                    moved = True
                    if not res.flagged:
                        tick = next(i for i, (p, q) in enumerate(zip(base, other)) if p != q)
                        holes.append(dict(src=src, cfg=cfg, env=env, data=d, tick=tick))
                    break
            if moved:
                break
        stats["flagged_moved"] += moved and res.flagged
    return stats, holes


def test_differential_fuzz():
    stats, holes = fuzz(250, seed=1)
    assert stats["unflagged"] > 50 and stats["flagged_moved"] > 20, stats
    assert not holes, holes[:3]


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    st, hs = fuzz(n, seed)
    print(st)
    for h in hs[:10]:
        print(h["cfg"], "env", h["env"], "data", h["data"], "tick", h["tick"])
        print(h["src"])
    sys.exit(1 if hs else 0)


# ----- 4. bounded exhaustive check (tests/timing_enum.py; the full runs are on GitHub) -----

def test_exhaustive_one_instruction_programs():
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import timing_enum
    assert timing_enum.main(["--alphabet", "full", "--n", "1"]) == 0


# ----- 5. every counterexample of Judge 3's rounds 4 to 10, as files, against the oracle -----
# tests/timing_ce/: r4_ce1-6 to r10_* as the judge wrote them. For each one the
# brute-force oracle (timing_enum.oracle: model runs only, over the wide data domain and
# several host settings) must see the data change the record, and the tool must flag it.

def _enum():
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import timing_enum
    return timing_enum


def _ce_files():
    import glob
    import os
    return sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "timing_ce", "*.pasm")))


def _ce_cfg(path):
    from pemu.timing import parse_cfg
    for line in open(path):
        if line.startswith("; timing-config:"):
            return parse_cfg(line.split(":", 1)[1])
    return Cfg()


@pytest.mark.parametrize("path", _ce_files(), ids=lambda p: p.rsplit("/", 1)[-1][:-5])
def test_judge3_counterexample_files(path):
    from pemu.asm import assemble_file
    te = _enum()
    prog, cfg = assemble_file(path), _ce_cfg(path)
    assert te.oracle(prog, cfg, wide=True, hosts=(None,) + te.HOSTS, ticks=128) is not None, "the data no longer moves it"
    assert analyse(prog, cfg).flagged
    assert data_decisions(prog, cfg)          # the independent syntactic check rejects it too


def test_m4_without_crc_fcs_is_not_a_hole():
    # m4 moves an edge only under CRC_FCS. Told the configuration without it, the tool does
    # not flag m4, and the oracle agrees: under that configuration the data moves nothing.
    import os
    from pemu.asm import assemble_file
    te = _enum()
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "timing_ce", "r6_m4.pasm")
    prog = assemble_file(path)
    assert not analyse(prog, Cfg()).flagged
    assert te.oracle(prog, Cfg(), wide=True, hosts=(None,) + te.HOSTS) is None


def test_shipped_unflagged_programs_pass_the_oracle():
    # every shipped configuration the tool does not flag: run by the oracle (quick domain), and
    # passed by the independent syntactic check (no decision reads data), so the count of 17
    # does not rest on the tool alone
    import glob
    import os
    from pemu import timing
    te = _enum()
    here = os.path.dirname(os.path.abspath(__file__))
    n = 0
    for path in sorted(glob.glob(os.path.join(here, "..", "programs", "*.pasm"))):
        prog = timing.load_shipped(path)
        for cfg in timing.shipped_cfgs(prog.name):
            res = analyse(prog, cfg)
            if res.writes_pins and not res.flagged:
                n += 1
                assert te.check(prog, cfg) is None, prog.name
                assert data_decisions(prog, cfg) == [], prog.name
    assert n == 17


# ----- 6. the value-provenance table, checked against the model for every word -----

def test_moves_table_matches_the_model():
    """pemu.timing._moves says, for each instruction word, which of X, Y, CRC
    and ISR it writes, and which writes are a plain copy or a decrement. Run
    every one of the 65,536 words once on the model (random registers, several
    configurations) and check: a register not listed keeps its value; a copy
    gets the source's old value; a decrement gets its old value minus 1."""
    from pemu.timing import _moves
    rng = random.Random(6)
    regs = ("x", "y", "crc", "isr")
    for cfg in (Cfg(), Cfg(crc_in=True, crc_out=True, crc_fcs=True, autopush=True, autopull=True,
                           pull_thresh=4, push_thresh=4)):
        ec = EngineConfig(out_base=0, out_count=4, set_base=4, set_count=3, in_base=0, jmp_pin=8,
                          autopull=cfg.autopull, autopush=cfg.autopush, pull_thresh=cfg.pull_thresh,
                          push_thresh=cfg.push_thresh, crc_in=cfg.crc_in, crc_out=cfg.crc_out,
                          crc_fcs=cfg.crc_fcs)
        for word in range(1 << 16):
            e = Engine()
            e.pinmap, e.shift, e.crcpoly = ec.pinmap(), ec.shift(), 0x1021
            e.restart()
            e.x, e.y, e.crc, e.isr, e.osr = (rng.randrange(1 << 16) for _ in range(5))
            e.crc_x = rng.randrange(1 << 16)
            e.isr_cnt, e.osr_cnt = rng.randrange(17), rng.randrange(17)
            e.txf = [rng.randrange(1 << 16)] if rng.random() < 0.7 else []
            old = {r: getattr(e, r) for r in regs}
            imem = [word] + [0] * 511
            e.execute(rng.randrange(1 << 16), rng.randrange(256), imem, Effects(), None)
            m = _moves(word, cfg)
            for i, r in enumerate(regs):
                new = getattr(e, r)
                eff = m.get(i)
                if eff is None:
                    assert new == old[r], (hex(word), r)
                elif eff[0] == "copy":
                    assert new == old[regs[eff[1]]], (hex(word), r, eff)
                elif eff[0] == "dec":
                    assert new == (old[r] - 1) & 0xFFFF, (hex(word), r)


# ----- 7. configuration the tool does not model is refused (Judge 3 round 7, t0) -----

def test_threshold_zero_means_sixteen_and_bad_config_is_refused():
    from pemu.timing import main, parse_cfg
    assert parse_cfg("pull_thresh=0") == Cfg() and parse_cfg("push_thresh=0") == Cfg()
    for bad in ("pull_thresh=17", "push_thresh=-1", "x=0x10000", "crc32", "autopull=maybe", "loopback"):
        with pytest.raises(ValueError):
            parse_cfg(bad)
    import os
    t0 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "timing_ce", "r7_t0.pasm")
    assert main([t0, "--config", "pull_thresh=17"]) == 2          # INCOMPLETE: no guarantee
    assert main([t0, "--config", "pull_thresh=0"]) == 0           # read as 16: flagged, as the hardware


# ----- 8. pin feedback (Judge 3 round 9): a wait on a pin the program writes with data -----

FEED = """
.wrap_target
    pull
    {write}
    {wait}
    set pins, 1
    set pins, 0
.wrap
"""


@pytest.mark.parametrize("write,wait,cfgtxt,flag", [
    # the round-9 shape: flagged with the pin map unknown, and with IN_BASE = OUT_BASE
    ("out pins, 1 [3]", "wait 1 pin 0 timeout", "", True),
    ("out pins, 1 [3]", "wait 1 pin 0 timeout", "in_base=0,out_base=0,out_count=1,diff=0", True),
    ("out pindirs, 2", "wait 1 pin 1", "in_base=4,out_base=4,out_count=2,diff=0", True),
    ("out pins, 1", "wait 1 gpio 3", "out_base=3,out_count=1,diff=0", True),
    ("out pins, 1", "wait any edge 2", "in_base=0,out_base=2,out_count=1,diff=0", True),
    ("mov pins, osr", "wait 1 pin 0", "in_base=4,out_base=0,out_count=8,diff=0", True),
    ("out pins, 1", "wait 1 pin 0", "in_base=1,out_base=0,out_count=1", True),       # DIFF unknown: pin 1 mirrors
    ("out pins, 1", "set y, 0\n    wake pin\n    wait 1 flag 0", "out_base=0,out_count=1,diff=0,jmp_pin=0", True),
    ("out pins, 1", "wait 1 pin 2", "in_base=0,out_base=1,out_count=1,diff=1", True),        # DIFF: OUT_BASE + 1 mirrors
    # no overlap, or only constants on the pin: not flagged
    ("out pins, 1 [3]", "wait 1 pin 0 timeout", "in_base=1,out_base=0,out_count=1,diff=0", False),
    ("set pins, 1", "wait 1 pin 0", "", False),
    ("set x, 3\n    mov pins, x", "wait 1 pin 0", "", False),
    ("out pins, 1", "wait 1 flag 0", "", False),
    ("out pins, 1", "set y, 0\n    wake pin\n    wait 1 flag 0", "out_base=0,out_count=1,diff=0,jmp_pin=5", False),
])
def test_pin_feedback(write, wait, cfgtxt, flag):
    from pemu.timing import parse_cfg
    prog, cfg = assemble(FEED.format(write=write, wait=wait)), parse_cfg(cfgtxt)
    res = analyse(prog, cfg)
    fb = [f for f in res.flags if "which the program also writes" in f["why"]]
    assert bool(fb) == flag, res.flags
    if "wake" not in wait:   # `wake pin` is a data decision to the independent check already
        assert any("writes with data" in t for _, t in data_decisions(prog, cfg)) == flag


def test_pin_fields_parse_and_refuse():
    from pemu.timing import parse_cfg
    c = parse_cfg("in_base=4,out_base=4,out_count=0,jmp_pin=15,diff=0,line_en=0,rx_pin=3")
    assert (c.in_base, c.out_base, c.out_count, c.jmp_pin, c.diff) == (4, 4, 16, 15, False)
    assert (c.line_en, c.rx_pin) == (False, 3)
    for bad in ("in_base=16", "out_count=17", "jmp_pin=-1", "diff=2", "x=1,x=2", "rx_pin=16", "line_en=2"):
        with pytest.raises(ValueError):
            parse_cfg(bad)


# ----- 9. round 10: constant writes under data control, and the line decoder -----
# Class A (Judge 3 round 10): a constant write that runs while the two copies differ (a
# `skip pin` over `set pins, 1`, equal-length branches writing 0 or 1, X set under a skip
# then `mov pins, x`) reads back differently. The files are r10_x*.pasm in timing_ce/
# (checked by test_judge3_counterexample_files); these are the small shapes.

@pytest.mark.parametrize("body,cfgtxt,flag", [
    ("skip pin\n    set pins, 1\n    wait 1 gpio 4", "", True),
    ("skip pin\n    set pins, 1\n    wait 1 gpio 4", "in_base=0,out_base=0,out_count=4,jmp_pin=8,diff=0", True),
    ("set x, 0\n    skip pin\n    set x, 1\n    mov pins, x\n    wait 1 gpio 0", "", True),
    ("set x, 0\n    skip pin\n    set x, 1\n    mov pins, x\n    wait 1 gpio 0",
     "in_base=0,out_base=0,out_count=4,jmp_pin=8,diff=0", True),
    # the same write with no data decision, or a data decision with no pin write after it
    ("set pins, 1\n    wait 1 gpio 4", "", False),
    ("set x, 1\n    mov pins, x\n    wait 1 gpio 0", "", False),
    ("skip pin\n    nop\n    wait 1 gpio 4", "", False),
])
def test_constant_write_under_data(body, cfgtxt, flag):
    from pemu.timing import parse_cfg
    prog = assemble(".wrap_target\n    " + body + "\n    set pins, 0\n.wrap\n")
    assert analyse(prog, parse_cfg(cfgtxt)).flagged == flag


def test_line_decoder_feedback():
    """CE-L: with LINECFG.EN the engine's pins 12-14 are decoded from RX_PIN. On the
    whole-chip model (LOOPBACK, RX_PIN 0, NRZ) the TX bit on pin 0 decides when
    `wait 1 gpio 12` ends; without the decoder it does not. Both checkers flag it unless
    told the decoder is off (or listens to another pin)."""
    import os
    from pemu.asm import assemble_file
    from pemu.host import ModelHost, ctrl, ext_writes, setup_writes
    from pemu.model import A_CTRL, A_PIN_OE, A_PIN_OUT, R_FIFO, Core, engine_base
    from pemu.timing import parse_cfg
    prog = assemble_file(os.path.join(os.path.dirname(os.path.abspath(__file__)), "timing_ce", "r10_lc.pasm"))

    def run(word, line):
        c = Core()
        h = ModelHost(c)
        h.apply(setup_writes(0, prog, 0, EngineConfig(out_base=0, out_count=1, set_base=4, set_count=1,
                                                       in_base=0, jmp_pin=8)))
        h.write(A_PIN_OUT, 0)
        h.write(A_PIN_OE, 0xFF)
        if line:
            h.apply(ext_writes(0, {0: 0x10, 1: 0x4000, 2: 0x80}))   # LINECFG EN, RX_PIN 0, NRZ; BITINC; SAMPLE
        h.write(engine_base(0) + R_FIFO, word)
        h.write(A_CTRL, ctrl(enable=1, loopback=True, restart=1))
        log = []
        for _ in range(60):
            h.idle()
            log.append((c.engines[0].pc, c.pin_out >> 4 & 1))
        return log
    assert run(0x0000, True) != run(0x8000, True)
    assert run(0x0000, False) == run(0x8000, False)
    pm = "in_base=0,out_base=0,out_count=1,jmp_pin=8,diff=0"
    for extra, flag in (("", True), (",line_en=1", True), (",line_en=1,rx_pin=0", True),
                        (",line_en=1,rx_pin=5", False), (",line_en=0", False)):
        cfg = parse_cfg(pm + extra)
        assert analyse(prog, cfg).flagged == flag, extra
        assert bool(data_decisions(prog, cfg)) == flag, extra


def _not_hole_files():
    import glob
    import os
    return sorted(glob.glob(os.path.join(os.path.dirname(os.path.abspath(__file__)), "timing_ce", "not_holes", "*.pasm")))


@pytest.mark.parametrize("path", _not_hole_files(), ids=lambda p: p.rsplit("/", 1)[-1][:-5])
def test_judge3_not_holes(path):
    # programs a judge tried that the data does not move: the tool may flag them (cautious),
    # but if it passes one the oracle must agree
    from pemu.asm import assemble_file
    te = _enum()
    prog, cfg = assemble_file(path), _ce_cfg(path)
    if not analyse(prog, cfg).flagged:
        assert te.oracle(prog, cfg, wide=True, hosts=(None,) + te.HOSTS, ticks=128) is None


# ----- 10. the IN source field (16 Dec 2026, docs/timing-soundness-2026-12-16-oblivious-fix.md) -----
# Both taint fixpoints (oblivious.taint and timing._data_regs) read IN's source from bits 2:0,
# the low bits of the bit count, instead of bits 7:5 (docs/isa.md, "Sources"). So `in pins, 1`
# was read as `in x, 1` and left ISR clean.

IN_JMP = """.wrap_target
    in pins, 1
    mov x, isr
    jmp !x, short
    set pins, 1 [7]
short:
    set pins, 0
.wrap
"""

IN_FEEDBACK = """.wrap_target
    in pins, 1
    mov pins, isr
    wait 1 gpio 0
    set pins, 1
    set pins, 0
.wrap
"""


def _in_pin_edges(src, bit, loopback, ticks=60):
    """Pin edge ticks on the model with IN_BASE 8, OUT_BASE 0: input pin 8 holds one data
    bit; with loopback the outputs read back on pins 0-7."""
    prog = assemble(src)
    ec = EngineConfig(out_base=0, out_count=4, set_base=0, set_count=3, side_base=7, in_base=8, jmp_pin=8)
    e = Engine()
    e.prog, e.trap = prog.prog_reg(0), prog.trap_reg()
    e.pinmap, e.pincfg, e.shift = ec.pinmap(), ec.pincfg(prog), ec.shift()
    e.restart()
    imem = list(prog.code) + [0] * (512 - len(prog.code))
    out, edges = 0, []
    for t in range(ticks):
        fx = Effects()
        e.execute((bit << 8) | (out & 0xFF if loopback else 0), 0, imem, fx, None)
        new = (out & ~fx.out_mask) | (fx.out_val & fx.out_mask)
        if new != out:
            edges.append(t)
        out = new
    return edges


@pytest.mark.parametrize("src,loopback,why", [(IN_JMP, False, "a jump on data"),
                                              (IN_FEEDBACK, True, "writes with data")])
def test_in_pins_one_bit_is_data(src, loopback, why):
    assert _in_pin_edges(src, 0, loopback) != _in_pin_edges(src, 1, loopback)   # real on the model
    from pemu.timing import parse_cfg
    prog = assemble(src)
    for cfg in (Cfg(), parse_cfg("in_base=8,out_base=0,out_count=4,diff=0")):
        assert any(why in t for _, t in data_decisions(prog, cfg)), cfg.text()
        assert analyse(prog, cfg).flagged, cfg.text()


IN_TABLE = """.wrap_target
    pull
    out y, 1
    in {src}, {n}
    mov x, isr
    jmp !x, short
    set pins, 1 [7]
short:
    set pins, 0
.wrap
"""


@pytest.mark.parametrize("src", ["pins", "x", "y", "null", "crc", "time", "isr", "osr"])
def test_in_source_taint_every_encoding(src):
    # every source and every bit count: ISR is data exactly when the source is (pins, TIME,
    # OSR, and Y, which `out y` loads from data); the count field must not matter
    data = src in ("pins", "time", "osr", "y")
    for n in range(1, 17):
        prog = assemble(IN_TABLE.format(src=src, n=n))
        assert bool(data_decisions(prog, Cfg())) == data, (src, n)
        if data:
            assert analyse(prog, Cfg()).flagged, (src, n)


def test_in_source_feeds_pin_feedback():
    # timing._data_regs: `in time` / `in osr` then `mov pins, isr` makes the pins data
    from pemu.timing import data_pins, parse_cfg
    cfg = parse_cfg("in_base=8,out_base=0,out_count=4,diff=0")
    for src, data in (("pins", True), ("time", True), ("osr", True), ("null", False), ("x", False)):
        for n in (1, 2, 4, 8, 16):
            prog = assemble(IN_FEEDBACK.replace("in pins, 1", f"in {src}, {n}"))
            assert bool(data_pins(prog, cfg)) == data, (src, n)
            assert any("writes with data" in t for _, t in data_decisions(prog, cfg)) == data, (src, n)
            if data:
                assert analyse(prog, cfg).flagged, (src, n)
