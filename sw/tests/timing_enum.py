"""Bounded exhaustive check of the timing pass's verdict (docs/timing-soundness.md).

Every program of exactly N instructions over an alphabet, in every layout
and configuration below, is given to `pemu.timing.analyse`. For each one it
does not flag (and that writes pins), the model's engine runs it in several
fixed environments, each with every data value of a small domain, and the
per-tick record (pin groups it can write, flags set and cleared, TX pops,
RX pushes, MAC commands) must not change with the data. A change is a hole
in the tool.

    python3 tests/timing_enum.py --alphabet full --n 3 --shard 0/40
    python3 tests/timing_enum.py --alphabet reduced --n 4 --shard 7/40

Alphabets (each letter is one instruction word; operands in small domains):

* full: every opcode. jmp with all 8 conditions to every word 0..N (N is
  past the end), the wait sources and polarities with and without timeout,
  in/out/mov to and from every register class, every push/pull form,
  mput (timing and non-timing commands, data and constant values) and mget,
  set to pins/pindirs/X/Y, flag set and clear, skip and wake on all 11
  condition kinds (flag 0 for the flags) and their negations, page 0 and
  page 1, and delays.
* reduced: the subset that carries data into timing, for N = 4.
* micro: 14 letters for N = 5, long enough for Judge 3's CE-A shape
  (pull, out, a data skip over an OSR count change, wake osre, then TAIL).
* regs: not a free alphabet but one letter list per word (9 words, 6 of
  them varied, 26,244 programs): host-register moves (`mov y, x`,
  `jmp x--`, `~`, `::` ...), a data skip, another move, a decision on X or
  Y, then a pin write. Judge 3's round-5 shape (two registers carrying one
  host symbol with different values). `python3 tests/timing_enum.py --alphabet regs`
* prov: the same idea for round 6 (10 words, 7 varied, 157,464 programs):
  a host value carried through ISR or CRC, with CRC_FCS among the
  configurations.
* fb: round 10 (8 words, 5 varied, 3,500 programs): a constant pin or
  register write under a data decision, then a wait on the pin it drives.
  Only the two feedback environments can show these.

Variants per program: side-set 0 or 1 (value 1 on even words), wrap at the
last word or one before it (and, for the reduced alphabet, the letters
followed by TAIL, a wait and a pin write), and the timing configurations in
CFGS.
With a `page 1` letter, page 1 holds `set pins, 1`, `page 0`, `jmp 0` at
words 64-66, so a jump under `page 1` lands on real code.

The oracle (`oracle`, also used by tests/test_timing_sound.py) only runs
the model; it shares nothing with the tool. When the configuration leaves
X, Y or CRC to the host, it also tries each setting in HOSTS.

Environments (fixed per run, the same for every data value): host TX words
before the start and at fixed ticks, RX pops, flag 0-2 changes, input pins
0-7 (the only pins waits read), the timeout, X, Y and CRC where the host
does not set them, and the MAC's RAM. Data: TX word values (all of
DATA_WORDS for the first two words) and input pins 8-15. In the last two
environments (added for Judge 3's round 9) pins 0-7 are not set by the
environment but read the engine's own outputs back, 2 ticks late: push-pull
(PIN_OE all on) and open drain (PIN_OE off until the program writes
directions; a released pin reads 1 after a 3-tick rise). There a program
that writes a waited pin with data shows the change.
"""

import argparse
import itertools
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))

from pemu.asm import Program, assemble, disassemble  # noqa: E402
from pemu.host import EngineConfig  # noqa: E402
from pemu.model import Effects, Engine, Mac  # noqa: E402
from pemu import timing  # noqa: E402
from pemu.timing import Cfg, analyse, own_groups  # noqa: E402

TICKS = 64
DATA_WORDS = (0x0000, 0xFFFF, 0x0001, 0x8000)
CONDS = ["x<y", "x==y", "xneg", "xodd", "txdata", "rxfull", "pin", "osre", "flag 0"]


def _letters_full(n):
    L = []
    for c in ["", "!x", "x--", "!y", "y--", "x!=y", "pin", "!osre"]:
        for t in range(n + 1):
            L.append(f"jmp {c + ', ' if c else ''}{t}")
    L += ["wait 1 gpio 0", "wait 0 gpio 0", "wait 1 pin 1", "wait 1 flag 0", "wait 0 flag 0",
          "wait 1 edge 0", "wait any edge 1", "wait 1 gpio 0 timeout", "wait 1 flag 0 timeout"]
    L += ["in pins, 1", "in pins, 16", "in x, 16", "in null, 1", "in osr, 4"]
    L += ["out pins, 1", "out x, 1", "out x, 16", "out y, 2", "out null, 1", "out null, 16",
          "out pindirs, 1", "out pc, 1", "out isr, 1"]
    L += ["pull", "pull noblock", "pull ifempty", "pull ifempty noblock",
          "push", "push noblock", "push iffull", "push iffull noblock"]
    L += ["mput mac.run, x", "mput mac.run, isr", "mput mac.cfg, y", "mput mac.bias, x", "mput mac.give, x",
          "mput mac.pa, x", "mput mac.rd, x", "mget x, mac.res", "mget osr, mac.rdq"]
    L += ["mov x, pins", "mov x, y", "mov y, x", "mov x, osr", "mov x, isr", "mov x, time", "mov x, crc",
          "mov x, ~x", "mov x, x + y", "mov y, y + x", "mov pins, x", "mov pindirs, y", "mov pins, ~null",
          "mov pc, x", "mov pc, y", "mov isr, x", "mov osr, y", "mov crc, x", "mov x, ::y"]
    L += ["set pins, 0", "set pins, 1", "set pindirs, 1", "set x, 0", "set x, 1", "set y, 0", "set y, 1",
          "set flag, 0", "clr flag, 0"]
    for k in ("skip", "wake"):
        for c in CONDS:
            L += [f"{k} {c}", f"{k} !{c}"]
    L += ["page 0", "page 1", "nop", "nop [3]", "set pins, 1 [2]", "jmp 0 [1]"]
    return L


def _letters_reduced(n):
    L = []
    for c in ["", "!x", "x--", "!osre"]:
        for t in range(n + 1):
            L.append(f"jmp {c + ', ' if c else ''}{t}")
    L += ["wait 1 gpio 0", "wait 1 flag 0 timeout", "out x, 1", "out null, 15", "pull", "pull noblock",
          "set pins, 1", "set y, 1", "set flag, 0", "skip xodd", "skip osre", "skip flag 0",
          "wake osre", "wake x==y", "page 1", "nop [3]"]
    return L


def _letters_micro(n):
    return ["pull", "out x, 1", "out null, 15", "skip xodd", "skip pin", "wake osre", "wake x==y",
            "set y, 1", "set flag, 0", "page 1", "jmp !x, 0", "jmp !x, 2", "jmp x!=y, 0", "mov x, ~x",
            "mov x, ::x", "set pins, 1"]


def _positions_regs():
    """Judge 3's round-5 shape, one letter list per word (not a free alphabet):
    two host-register moves, a data decision, a third move, a host decision
    on X or Y, a filler, then a pin write at word 6 and a stop. Words 0-5
    vary; 6-8 are fixed. Long enough for CE-1 to CE-4 (n1-n4)."""
    def moves(w):
        return ["mov y, x", "mov x, y", f"jmp x--, {w + 1}", f"jmp y--, {w + 1}", "mov x, ~x",
                "mov y, ::y", "mov x, ::x", "set y, 0", "nop"]
    return [moves(0), moves(1), ["skip pin", "skip !pin"], moves(3),
            ["jmp x!=y, 6", "jmp !x, 6", "jmp !y, 6", "jmp x--, 6", "jmp y--, 6",
             "skip x==y", "skip !x<y", "wake x==y", "wake x<y"],
            ["nop [7]", "wait 1 flag 1"], ["set pins, 1"], ["set pins, 0"], ["jmp 8"]]


def _positions_prov():
    """Judge 3's round-6 shape: a host value carried through ISR or CRC (and
    CRC_FCS, where the CRC reads back as bitrev16(~V)). Two moves, a data
    decision, two more moves, a decision on X or Y, a filler, then a pin
    write at word 7. Words 0-6 vary (157,464 programs). Long enough for m1,
    m3 and m5 (and m4's shape with a skip in place of the branch)."""
    def moves(w):
        return ["mov isr, x", "mov y, isr", "mov x, isr", "mov y, x", f"jmp x--, {w + 1}",
                "mov y, crc", "mov crc, y", "mov x, crc", "nop"]
    return [moves(0), moves(1), ["skip pin", "skip !pin"], moves(3), moves(4),
            ["jmp x!=y, 7", "jmp !x, 7", "jmp !y, 7", "skip x==y", "wake x==y", "jmp y--, 7"],
            ["nop [7]", "wait 1 flag 1"], ["set pins, 1"], ["set pins, 0"], ["jmp 9"]]


def _positions_fb():
    """Judge 3's round-10 shape (class A): a constant pin or register write whose
    occurrence or value data decides, then a wait on a pin it drives. A setup word, a
    data decision (or none), a write, a second write, a wait, then a pin write.
    Words 0-4 vary (3,500 programs). In the oracle's pin map OUT is pins 0-3 and SET
    pins 4-6, so `wait 1 gpio 4` reads the SET pin back in the feedback environments."""
    return [["set x, 0", "set pins, 0", "set pindirs, 1", "pull", "nop"],
            ["skip pin", "skip !pin", "jmp pin, 3", "out y, 1", "nop"],
            ["set pins, 1", "set pindirs, 0", "set x, 1", "mov pins, ~null", "mov pindirs, ~null", "nop",
             "jmp !y, 4"],
            ["mov pins, x", "set pins, 0", "nop", "mov pindirs, x"],
            ["wait 1 gpio 0", "wait 1 gpio 4", "wait any edge 4", "wait 0 pin 0", "wait 1 gpio 4 timeout"],
            ["set pins, 1"], ["set pins, 0"], ["jmp 7"]]


ALPHABETS = {"full": _letters_full, "reduced": _letters_reduced, "micro": _letters_micro,
             "regs": lambda n: _positions_regs(), "prov": lambda n: _positions_prov(),
             "fb": lambda n: _positions_fb()}
POSITIONAL = {"regs", "prov", "fb"}   # one letter list per word: --n is ignored

# timing configurations: host X, Y left to the environment, or set
CFGS = (
    Cfg(),
    Cfg(autopull=True, autopush=True, pull_thresh=2, push_thresh=2, crc_in=True, x=0, y=1),
    Cfg(pull_thresh=1, push_thresh=1, crc_out=True, x=1, y=1),
)


def words_of(letters):
    """letter -> 16-bit word (delay field as written, side-set bits clear)."""
    out = []
    for text in letters:
        w = assemble(text + "\n").code[0]
        out.append((text, w))
    return out


TAIL = (("wait 1 gpio 0", 0x2080), ("set pins, 1", 0xE001))


BASE = 62   # the "boundary" layout puts the letters at words 62, 63, 64, ...


def _rebase_jump(w):
    """A jmp letter's target t (0..N) as word BASE + t, kept in the page of
    the word it runs from (the field holds 6 bits)."""
    if w >> 13 not in (0, 6):
        return w
    f = ((w & 31) | (32 if w >> 13 == 6 else 0)) + BASE & 63
    return ((6 if f >= 32 else 0) << 13) | (w & 0x1FE0) | (f & 31)


def build(seq, sc, layout, page1):
    """A Program from (text, word) letters. sc: side-set count (0 or 1).
    layout: "plain" (wrap at the last word), "early" (wrap one word before
    it), "tail" (TAIL appended: a wait and a pin write after the letters) or
    "boundary" (the letters at words 62, 63, 64, ..., across the page
    boundary; word 0 jumps to 62; jmp targets t go to 62 + t within the
    page they run from).
    page1: put a short routine in page 1 (words 64..)."""
    if layout == "tail":
        seq = tuple(seq) + TAIL
    if layout == "boundary":
        seq = tuple((t, _rebase_jump(w)) for t, w in seq)
    code, lines = [], []
    for i, (text, w) in enumerate(seq):
        if sc:
            dly = (w >> 8) & 31
            if dly > 15:
                return None
            w = (w & ~(31 << 8)) | ((i + 1) % 2) << 12 | dly << 8
        code.append(w)
        lines.append((i + 1, text + (f" side {(i + 1) % 2}" if sc else "")))
    n = len(code)
    if layout == "boundary":
        code = [0xC000 | (BASE & 31)] + [0xA042] * (BASE - 1) + code     # jmp 62; mov y, y ...
        lines = ([(1, f"jmp {BASE}")] + [(2 + i, "mov y, y") for i in range(BASE - 1)]
                 + [(BASE + 1 + i, t) for i, (_, t) in enumerate(lines)])
        return Program(name="enum", code=code, labels={}, wrap_bottom=BASE, wrap_top=BASE + n - 1,
                       side_count=sc, side_pindir=False, trap=0, lines=lines)
    if page1:
        # page 1: a pin write, then back to word 0 (page 0; jmp 0), padded with no-ops
        pad = [0xA042] * (64 - n)   # mov y, y
        code = code + pad + [0xE001, 0xE0E0, 0x0000]
        lines = (lines + [(n + 1 + i, "mov y, y") for i in range(64 - n)]
                 + [(65, "set pins, 1"), (66, "page 0"), (67, "jmp 0")])
    top = n - 2 if layout == "early" else n - 1
    return Program(name="enum", code=code, labels={}, wrap_bottom=0, wrap_top=top,
                   side_count=sc, side_pindir=False, trap=0, lines=lines)


# ----- the model, in a fixed environment -----

ENVS = (
    # (TX words before start, TX push ticks, RX pop period, flag events {tick: (set mask, clr mask)},
    #  env pin function, timeout, X, Y, CRC, in_right, out_right)
    dict(pre=2, tx=(12, 30, 50), rxp=5, flags={8: (1, 0), 20: (0, 1), 26: (3, 0), 40: (0, 3)},
         pins=lambda t: 0x01 if 20 <= t <= 22 else 0x02 if t % 9 < 4 else 0, timeout=7, x=0, y=0, crc=0, ir=0, orr=0),
    dict(pre=1, tx=(30,), rxp=0, flags={15: (1, 0)}, pins=lambda t: 0xFF if 9 <= t <= 40 else 0,
         timeout=0xFFFF, x=2, y=2, crc=1, ir=1, orr=1),
    dict(pre=4, tx=tuple(range(0, TICKS, 3)), rxp=2, flags={t: (5, 0) if t % 10 < 5 else (0, 5) for t in range(0, TICKS, 5)},
         pins=lambda t: 0xAA if (t // 6) % 2 else 0x55, timeout=3, x=0, y=3, crc=0, ir=1, orr=0),
    # pin feedback (judge 3, round 9): pins 0-7 read the engine's own outputs back, 2 ticks
    # late (the synchroniser). Push-pull (PIN_OE all on, so a pin reads PIN_OUT), and open
    # drain (PIN_OE starts off, the program drives the directions, a released pin reads 1
    # after a 3-tick rise).
    dict(pre=2, tx=(12, 30, 50), rxp=5, flags={8: (1, 0), 20: (0, 1)}, pins=None,
         loop=dict(lag=2, rise=0, oe=0xFF), timeout=7, x=0, y=0, crc=0, ir=0, orr=0),
    dict(pre=2, tx=(12, 30, 50), rxp=5, flags={8: (1, 0), 20: (0, 1)}, pins=None,
         loop=dict(lag=2, rise=3, oe=0x00), timeout=12, x=0, y=0, crc=0, ir=0, orr=0),
)
NDATA = len(DATA_WORDS) ** 2


def _data_words(d, i):
    if i < 2:
        return DATA_WORDS[(d >> (2 * i)) & 3]
    return DATA_WORDS[(d + i) & 3]


# The wide data domain for the oracle: the first two TX words as before (4
# bits of d), and the data pins at one of 4 levels in each of WIDE_SEGS
# segments of WIDE_SEG ticks (2 bits each), the last level held after that.
WIDE_SEG, WIDE_SEGS = 4, 3
NDATA_WIDE = NDATA * 4 ** WIDE_SEGS
DPIN_LEVELS = (0x00, 0xFF, 0x0F, 0xF0)
# Host-set X, Y, CRC the oracle also tries (where the configuration leaves them to the host)
HOSTS = ((5, 0, 0), (1, 0xFFFE, 3), (0xFFFF, 1, 0x8001))


def run(prog, cfg, env, d, ticks=TICKS, wide=False, host=None):
    """The model's per-tick record for data value d in environment env.
    wide: d indexes the wide domain (NDATA_WIDE values). host: (X, Y, CRC)
    in place of the environment's."""
    # the pin `wake pin` reads is the environment (JMP_PIN 3); otherwise JMP_PIN is a data pin
    wake_pin = any(w >> 13 == 7 and (w >> 5) & 7 == 5 and w & 15 == 6 for w in prog.code)
    ec = EngineConfig(out_base=0, out_count=4, set_base=4, set_count=3, side_base=7, in_base=0,
                      jmp_pin=3 if wake_pin else 8, in_right=env["ir"], out_right=env["orr"],
                      autopull=cfg.autopull, autopush=cfg.autopush, pull_thresh=cfg.pull_thresh,
                      push_thresh=cfg.push_thresh, crc_in=cfg.crc_in, crc_out=cfg.crc_out,
                      crc_fcs=cfg.crc_fcs)
    e = Engine()
    e.prog, e.trap = prog.prog_reg(0), prog.trap_reg()
    e.pinmap, e.pincfg, e.shift = ec.pinmap(), ec.pincfg(prog), ec.shift()
    e.timeout = env["timeout"]
    e.crcpoly = 0x1021
    e.restart()
    hx, hy, hc = host or (env["x"], env["y"], env["crc"])
    e.x = hx if cfg.x is None else cfg.x
    e.y = hy if cfg.y is None else cfg.y
    e.crc = hc if cfg.crc is None else cfg.crc
    has_mac = any(w >> 13 == 4 and w & 16 for w in prog.code)
    mac, ram = Mac(), [0x0101 * (i & 7) for i in range(1024)]
    mac.en = int(has_mac)
    imem = list(prog.code) + [0] * (512 - len(prog.code))
    nw = [0]

    def push():
        if len(e.txf) < 4:
            e.txf.append(_data_words(d, nw[0]))
            nw[0] += 1
    for _ in range(env["pre"]):
        push()
    tx, rxp, fl_ev, pins = set(env["tx"]), env["rxp"], env["flags"], env["pins"]
    side = prog.side_count
    flags, log = 0, []
    loop = env.get("loop")
    if loop:   # pin feedback: the wire levels of pins 0-7, oldest first
        po, poe, high = 0, loop["oe"], [loop["rise"] + 1] * 8
        wires = [((po & poe) | ~poe) & 0xFF] * loop["lag"]
    for t in range(ticks):
        if t in fl_ev:
            s, c = fl_ev[t]
            flags = (flags | s) & ~c
        if t in tx:
            push()
        if rxp and t % rxp == 0 and e.rxf:
            e.rxf.pop(0)
        if wide:
            dpins = DPIN_LEVELS[(d >> 4 >> 2 * min(t // WIDE_SEG, WIDE_SEGS - 1)) & 3]
        else:
            dpins = DPIN_LEVELS[(d + t // 7) & 3]
        evaluated, w, pc = not e.delay, imem[e.fetch_index()], e.pc
        fx = Effects()
        own = mac.en and mac.owner == 0
        low = wires[-loop["lag"]] if loop else pins(t)
        e.execute(low | dpins << 8, flags, imem, fx, mac if own else None)
        if loop:
            po = (po & ~fx.out_mask) | (fx.out_val & fx.out_mask)
            poe = (poe & ~fx.oe_mask) | (fx.oe_val & fx.oe_mask)
            driven = ((po & poe) | ~poe) & 0xFF
            high = [high[i] + 1 if driven >> i & 1 else 0 for i in range(8)]
            wires.append(sum(1 << i for i in range(8) if high[i] > loop["rise"]))
        if not own:
            fx.mac_cmd = None
        flags = (flags | fx.flag_set) & ~fx.flag_clr
        if fx.tx_pop:
            e.txf.pop(0)
        if fx.rx_push is not None:
            e.rxf.append(fx.rx_push)
        if has_mac:
            mac.step(True, ram, fx.mac_cmd)
        groups = ()
        if evaluated:
            # with side-set the claim is stronger: the same instruction on every evaluated tick
            groups = (("side", pc) if side else ()) + (own_groups(w) if not e.stalled else ())
        log.append((groups, fx.flag_set, fx.flag_clr, fx.tx_pop, fx.rx_push is not None,
                    fx.mac_cmd is not None, e.pc if e.pc >= len(prog.code) else -1))
    return log


def reads_data(prog):
    """False when no instruction can read data (TX words, data pins, TIME):
    then the runs cannot differ."""
    for w in prog.code:
        op = w >> 13
        if op == 4 and not w & 16 and w & 128:           # pull
            return True
        if op in (2, 3):                                  # in (pins, osr...), out (OSR from a pull)
            return True
        if op == 5 and w & 7 in (0, 5, 6, 7):            # mov from pins, time, isr, osr
            return True
        if op in (0, 6) and (w >> 5) & 7 == 6:           # jmp pin
            return True
        if op == 7 and (w >> 5) & 7 in (5, 6) and w & 15 == 6:   # skip/wake pin
            return True
        if op == 4 and w & 16 and w & 128:               # mget
            return True
    return False


def oracle(prog, cfg, envs=ENVS, wide=False, hosts=(None,), ticks=TICKS):
    """The brute-force oracle: run the model for every data value of the
    domain (NDATA values, or NDATA_WIDE with wide) in each environment and
    with each host setting, and compare the per-tick records (pin groups
    written, and with side-set the instruction evaluated; flags; TX pops; RX
    pushes; MAC commands). None if the data never changes the record, else
    (env index, host, data value, first tick that differs). Independent of
    the timing pass: it only runs the model."""
    nd = NDATA_WIDE if wide else NDATA
    for ei, env in enumerate(envs):
        for host in hosts:
            base = run(prog, cfg, env, 0, ticks, wide, host)
            for d in range(1, nd):
                other = run(prog, cfg, env, d, ticks, wide, host)
                if other != base:
                    tick = next(i for i, (p, q) in enumerate(zip(base, other)) if p != q)
                    return ei, host, d, tick
    return None


def check(prog, cfg):
    """The enumeration's oracle: every data value of the quick domain, in
    ENVS, and the extra host settings when the configuration leaves X, Y or
    CRC to the host. None, or (env, data, tick)."""
    hosts = (None,) + (HOSTS if None in (cfg.x, cfg.y, cfg.crc) else ())
    r = oracle(prog, cfg, hosts=hosts)
    return None if r is None else (r[0], r[2], r[3])


LAYOUTS = {"full": ("plain", "boundary"), "reduced": ("plain", "tail", "boundary"),
           "micro": ("plain", "tail", "boundary"), "regs": ("plain",), "prov": ("plain",), "fb": ("plain",)}


# the prov alphabet also runs with CRC_FCS, and with X, Y and CRC all left to the host
CFGS_BY_ALPHABET = {"prov": CFGS + (Cfg(crc_fcs=True), Cfg(crc_fcs=True, crc_in=True, autopush=True))}


def variants(seq, layouts=("plain", "early"), cfgs=CFGS):
    has_page1 = any(t.startswith("page 1") for t, _ in seq)
    for sc in (0, 1):
        for layout in layouts:
            if layout == "early" and len(seq) < 2:
                continue
            prog = build(seq, sc, layout, has_page1 and layout != "boundary")
            if prog is None:
                continue
            for ci, cfg in enumerate(cfgs):
                yield (sc, layout, ci), prog, cfg


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--alphabet", choices=sorted(ALPHABETS), default="full")
    ap.add_argument("--n", type=int, default=3)
    ap.add_argument("--shard", default="0/1", help="i/k: this job takes programs i, i+k, i+2k, ...")
    ap.add_argument("--random", type=int, default=0, metavar="K",
                    help="instead: K random programs from the alphabet (seed --seed)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0, help="stop after this many programs (a quick run)")
    ap.add_argument("--out", help="write a JSON summary here")
    ap.add_argument("--cap", type=int, default=4000,
                    help="the tool's state limit here (its own is 200,000); a program over it is INCOMPLETE "
                         "and counted as capped, not checked")
    args = ap.parse_args(argv)
    si, sk = map(int, args.shard.split("/"))
    saved = timing.NODE_LIMIT, timing.PAIR_LIMIT
    timing.NODE_LIMIT, timing.PAIR_LIMIT = args.cap, 2 * args.cap
    try:
        return _enumerate(args, si, sk)
    finally:
        timing.NODE_LIMIT, timing.PAIR_LIMIT = saved


def _enumerate(args, si, sk):
    if args.alphabet in POSITIONAL:
        positions = [words_of(p) for p in ALPHABETS[args.alphabet](args.n)]
        letters = sorted({x for p in positions for x in p})
        args.n = len(positions)
    else:
        letters = words_of(ALPHABETS[args.alphabet](args.n))
        positions = [letters] * args.n
    st = dict(alphabet=args.alphabet, n=args.n, letters=len(letters), shard=args.shard, programs=0,
              cases=0, no_pins=0, flagged=0, incomplete=0, cap=args.cap, qualified=0, checked_runs=0, no_data=0, holes=0)
    holes = []
    t0 = time.time()
    if args.random:
        import random
        rng = random.Random(args.seed)
        programs = ([rng.choice(p) for p in positions] for _ in range(args.random))
    else:
        programs = itertools.product(*positions)
    for idx, seq in enumerate(programs):
        if idx % sk != si:
            continue
        if args.limit and st["programs"] >= args.limit:
            break
        st["programs"] += 1
        for var, prog, cfg in variants(seq, LAYOUTS[args.alphabet], CFGS_BY_ALPHABET.get(args.alphabet, CFGS)):
            st["cases"] += 1
            res = analyse(prog, cfg)
            if not res.writes_pins:
                st["no_pins"] += 1
                continue
            if not res.complete:
                st["incomplete"] += 1
                continue
            if res.flags:
                st["flagged"] += 1
                continue
            st["qualified"] += 1
            if not reads_data(prog):
                st["no_data"] += 1
                continue
            st["checked_runs"] += len(ENVS) * NDATA * (1 + (len(HOSTS) if None in (cfg.x, cfg.y, cfg.crc) else 0))
            bad = check(prog, cfg)
            if bad:
                st["holes"] += 1
                h = dict(program=[t for t, _ in seq], variant=dict(side_set=var[0], layout=var[1],
                         cfg=repr(cfg)), env=bad[0], data=bad[1], tick=bad[2])
                holes.append(h)
                print("HOLE", json.dumps(h), flush=True)
    st["seconds"] = round(time.time() - t0, 1)
    st["hole_list"] = holes[:200]
    print(json.dumps({k: v for k, v in st.items() if k != "hole_list"}))
    if args.out:
        with open(args.out, "w") as f:
            json.dump(st, f, indent=1)
    return 1 if holes else 0


if __name__ == "__main__":
    sys.exit(main())
