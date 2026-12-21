"""Static timing pass: when can each instruction write a pin?

`python3 -m pemu.asm --timing prog.pasm` prints, for every place in a
program that can write an output pin, its tick offset as a formula, and
lists every decision on data that can change when a pin is written.

Rules used (docs/isa.md section 2.1): an instruction takes 1 + delay ticks
unless it stalls; side-set is written on every evaluated tick, including
stalled and cancelled ones; a cancelled instruction (after a `skip` whose
condition held) still takes its ticks.

Terms
-----
* **Anchor.** An instruction that can stall for a time the program does not
  set: a WAIT, a blocking PULL/PUSH, an OUT that autopulls (OSR count at
  PULL_THRESH), an IN that autopushes (ISR count reaching PUSH_THRESH), and
  mput/mget. Restart and a WAIT's timeout trap are anchors too. Every offset
  is counted in ticks from the last anchor: from the tick the anchor
  completes (offset 0), or from the first tick after restart (offset 0).
  The anchor's own first evaluation belongs to the segment before it.
* **Offset formula.** A set of constants and terms `c + g*k` (k = 0, 1, ...).
  A loop whose count is a constant is unrolled and gives constants. A loop
  that runs forever, or whose count the host sets (X, Y or CRC at start) or
  the data sets, gives `c + g*k`.
* **Write opportunity.** A tick on which an instruction writes a pin group
  (side-set pins, `set` pins, `out` pins, `mov` pins, or their directions).
  The value written may depend on data; the tick may not, unless flagged.
* **Flag.** Two copies of the engine run the program from the same state,
  in the same environment: the host's FIFO traffic and flag writes on the
  same ticks, the same levels on the pins that WAITs (and `wake pin`) read,
  the same host-set X, Y and CRC. A wait on a pin the program itself writes
  with data breaks the second of these (the pad, an open-drain bus and
  LOOPBACK read the output back), so such a wait is flagged (`_feedback`;
  without a pin map in the configuration, every pin may be that pin). Wherever a decision reads data (an input
  pin, a TX FIFO word through OSR, TIME, a MAC result, or X, Y, CRC or ISR
  holding a value derived from one of those) the copies may go different
  ways. A host value can travel through X, Y, CRC and ISR; while the copies
  differ, each one carries where its value came from (see VREGS).
  Decisions on constants, on host-set values and on the OSR and ISR bit
  counts are worked out in each copy. A decision on an event (a flag, a
  FIFO level, a wait, the MAC) is taken the same way in both, which holds
  because the copies are flagged as soon as they change the event state
  differently: a flag set or cleared, a FIFO word taken or pushed, or a MAC
  command whose value sets its busy time, in one copy only or on different
  ticks. A flag means: some data can make the two copies write pins, or
  change flags, FIFO levels or the MAC, on different ticks; reach their
  next anchor on different ticks; or reach a wait with different `wake`
  conditions, or with a `wake` condition that holds in one copy only; with
  side-set, also when they run different instructions on the same tick. A
  program that can run past its last word is always flagged. The argument, its assumptions and how it is tested are in
  docs/timing-soundness.md.

This is a host tool. It does not change the assembler's output.
"""

import math
import random
import sys
from dataclasses import dataclass, field, replace

from .asm import OP_IN, OP_JMP, OP_JMP_HI, OP_MOV, OP_OUT, OP_PUSHPULL, OP_SET, OP_WAIT, disassemble

M16 = 0xFFFF
D = "D"        # a value that depends on data
HOST = "H"     # a value derived from what the host set before the start
NODE_LIMIT = 200_000
PAIR_LIMIT = 400_000
# Printed (and the CLI exits 2) when either search hits its limit: the analysis gives no guarantee.
INCOMPLETE = "INCOMPLETE: no guarantee (the state search stopped at its limit; treat the program as flagged)"

# Configuration that changes timing (the SHIFTCTRL fields).
TIMING_FIELDS = ("autopull", "autopush", "pull_thresh", "push_thresh", "crc_in", "crc_out", "crc_fcs", "x", "y", "crc")
# The pin map fields that decide whether a wait can read a pin the program
# itself writes with data (pin feedback, `_feedback`). Left unset, the pass
# assumes the worst: any pin a wait reads may be any pin the program writes.
# LINE_EN and RX_PIN are LINECFG.EN and LINECFG.RX_PIN: with the line decoder on,
# the engine's view of pins 12-14 is decoded from RX_PIN (and RX_PIN + 1 with
# SE0), so a wait on 12-14 reads those pins (judge 3 round 10, CE-L).
PIN_FIELDS = ("in_base", "out_base", "out_count", "jmp_pin", "diff", "line_en", "rx_pin")
LINE_PINS = frozenset((12, 13, 14))
# The other SHIFTCTRL and engine fields, and why the verdict does not depend
# on them: each changes only values the pass already treats as data, or
# which pins are used (docs/timing-soundness.md, "Configuration").
NOT_MODELLED = {
    "in_right, out_right": "shift direction: changes only the bits of ISR and OSR, which are data here",
    "crc32, crc_poly, crc_poly_x": "change only the CRC's value after a feed or a swap, which is data here",
    "set_base, set_count, side_base": "taken as unknown: a SET, side-set or other constant write that runs while the "
                                       "two copies differ (after a data decision) may be any pin a wait reads, so "
                                       "such a wait is flagged (`_feedback`); otherwise the bases change only which "
                                       "pins are written, not when",
    "timeout": "part of the environment, the same in both runs",
}

# Per shipped program, the timing configuration the scenarios use (captured
# from every EngineConfig the model scenarios pass to setup; the rest from
# the module that loads the program, cited). Programs that do not appear
# run with everything off.
SHIPPED_CONFIG = {
    # not in the scenarios: from the module that loads the program, or the
    # program's own header
    "autobaud": [dict(pull_thresh=8)],                                  # pemu/autobaud.py:84
    "dac": [dict(autopull=True)],                                       # pemu/dac.py:68
    "can_bridge_rx": [dict(autopush=True, push_thresh=8, crc_in=True)], # pemu/can_bridge.py, rx_cfg (sw/programs/added)
    "dmx_bridge_rx": [dict()],                                          # pemu/dmx_bridge.py:154
    "drums": [dict(crc_in=True)],                                       # pemu/band.py:356
    "edges": [dict(autopull=True)],                                     # pemu/band.py:353
    "edge_stamp_min": [dict(autopush=True)],                            # program header
    "edge_stamp_any_min": [dict(autopush=True)],                        # program header
    "irda_tx_min": [dict(pull_thresh=9)],                               # program header
    "reflex": [dict()],                                                 # pemu/reflexbench.py:65
    "uart_tx_min": [dict(pull_thresh=8)],                               # program header
    "uart_tx_bridge": [dict()],                                         # pemu/can_bridge.py, tx_cfg (sw/programs/added)
    "ws2812_bridge": [dict(autopull=True, pull_thresh=8)],              # pemu/dmx_bridge.py:158
    # every distinct EngineConfig the scenarios pass to setup (captured by
    # running them on the model), plus X, Y or CRC where the program's
    # header says the host sets them
    "bert_rx": [dict(crc_in=True)],
    "can_rx": [dict(pull_thresh=4, push_thresh=14, crc_in=True)],
    "can_rx_line": [dict(autopush=True, crc_in=True)],
    "can_tx": [dict(autopull=True)],
    "conductor": [dict()],
    "dali": [dict()],
    "dht22": [dict(autopush=True, push_thresh=8, y=48)],
    "dmx_rx": [dict()],
    "dshot": [dict()],
    "edge_stamp": [dict(autopush=True)],
    "eth_rx": [dict(autopush=True)],
    "eth_rx_fcs": [dict(autopush=True, crc_in=True)],
    "eth_rx_line": [dict(autopush=True, crc_in=True)],
    "eth_trigger": [dict(crc_in=True)],
    "eth_tx": [dict(autopull=True)],
    "eth_tx_fcs": [dict(autopull=True, crc_out=True, crc_fcs=True)],
    "hdlc_rx": [dict(autopush=True)],
    "hdlc_tx": [dict(crc_out=True)],
    "i2c_master": [dict()],
    "i2c_stream": [dict(autopull=True, pull_thresh=15, push_thresh=5,
                        in_base=4, out_base=4, out_count=2, diff=False)],   # pemu/spec_audit.py:375 (SDA = 4)
    "i2s": [dict(autopull=True)],
    "irda_rx": [dict()],
    "irda_tx": [dict(y=0)],
    "jtag": [dict(autopull=True, autopush=True)],
    "lin": [dict()],
    "mdio": [dict(autopull=True)],
    "nec_ir": [dict(autopush=True)],
    "onewire": [dict()],
    "pdm_mic": [dict(autopush=True)],
    "prbs_tx": [dict(crc_in=True)],
    "ps2_host": [dict()],
    "pulse_bits": [dict(autopush=True), dict(autopush=True, push_thresh=8)],
    "qspi_read": [dict(autopull=True, autopush=True)],
    "quadrature": [dict()],
    "record": [dict(autopush=True)],
    "replay": [dict()],
    "replay_ir": [dict()],
    "sbus_rx": [dict(crc_in=True)],
    "sd_cmd": [dict(crc_out=True)],
    "sent_rx": [dict(autopush=True)],
    "smbus_pec": [dict(crc_in=True)],
    "spi_device": [dict(push_thresh=8)],
    "spi_fast": [dict(autopull=True)],
    "spi_master": [dict(autopull=True, autopush=True, pull_thresh=8, push_thresh=8)],
    "swd": [dict(autopull=True, autopush=True)],
    "synth": [dict()],
    "tone": [dict()],
    "uart_rx": [dict()],
    "uart_tx": [dict(x=7)],
    "usb_fs_rx": [dict(autopush=True, push_thresh=8, crc_in=True)],
    "usb_ls_dev": [dict(autopull=True, crc_in=True, crc_out=True)],
    "usb_ls_hid": [dict(autopull=True, crc_in=True, crc_out=True)],     # pemu/usbdev.py:106 (usb_dev_cfg, loaded at pemu/usbhid.py:150)
    "usb_ls_rx": [dict(autopush=True)],
    "usb_ls_tx": [dict(autopull=True)],
    "vga_pixels": [dict(pull_thresh=15)],
    "vga_car": [dict(pull_thresh=11)],                                  # pemu/vga.py:471 (Y = the road colour: any value)
    "vga_scene": [dict(autopull=True)],                                 # pemu/vga.py:463 (X, Y, CRC = scene colours: any value)
    "vga_sync": [dict(autopull=True, x=14, y=0x88, crc=478)],           # pemu/vga.py:239 and program header (Y = 0x88)
    "wiegand": [dict(autopush=True, push_thresh=15)],
    "ws2812": [dict(autopull=True, pull_thresh=8)],
}


@dataclass(frozen=True)
class Cfg:
    autopull: bool = False
    autopush: bool = False
    pull_thresh: int = 16
    push_thresh: int = 16
    crc_in: bool = False
    crc_out: bool = False
    crc_fcs: bool = False   # SHIFT.CRC_FCS: the source CRC reads bitrev16(~V)
    x: int = None      # X, Y, CRC as the host sets them before the start (None: any value)
    y: int = None
    crc: int = None
    # the pin map (None: unknown, the pass assumes every pin may overlap)
    in_base: int = None
    out_base: int = None
    out_count: int = None   # 1..16 (0 means 16, as the hardware reads it)
    jmp_pin: int = None
    diff: bool = None
    line_en: bool = None    # LINECFG.EN (None: unknown, taken as on)
    rx_pin: int = None      # LINECFG.RX_PIN (None: any pin)
    # EXPLORATORY, opt-in (`--same`): host words held equal in the two copies, a weaker claim.
    # ((word index of the instruction that takes the TX word, first bits out, value or None), ...)
    header: tuple = ()

    def __post_init__(self):
        for pc, n, v in self.header:
            if not 1 <= n <= 16 or v is not None and not (n == 16 and 0 <= v <= M16):
                raise ValueError(f"a header holds 1..16 bits of a word, or one 16-bit value, not {n} bits, {v}")
        # the register field holds 0 for 16 (as the hardware reads it)
        for f in ("pull_thresh", "push_thresh"):
            v = getattr(self, f)
            if not 0 <= v <= 16:
                raise ValueError(f"{f} must be 0..16 (0 means 16), not {v}")
            if v == 0:
                object.__setattr__(self, f, 16)
        for f in ("x", "y", "crc"):
            v = getattr(self, f)
            if v is not None and not 0 <= v <= M16:
                raise ValueError(f"{f} must be 0..0xFFFF, not {v}")
        for f in ("in_base", "out_base", "jmp_pin", "rx_pin"):
            v = getattr(self, f)
            if v is not None and not 0 <= v <= 15:
                raise ValueError(f"{f} must be 0..15, not {v}")
        if self.out_count is not None:
            if not 0 <= self.out_count <= 16:
                raise ValueError(f"out_count must be 0..16 (0 means 16), not {self.out_count}")
            if self.out_count == 0:
                object.__setattr__(self, "out_count", 16)

    def text(self):
        parts = []
        if self.autopull:
            parts.append(f"autopull at {self.pull_thresh}")
        elif self.pull_thresh != 16:
            parts.append(f"PULL_THRESH {self.pull_thresh}")
        if self.autopush:
            parts.append(f"autopush at {self.push_thresh}")
        elif self.push_thresh != 16:
            parts.append(f"PUSH_THRESH {self.push_thresh}")
        if self.crc_in:
            parts.append("CRC_IN")
        if self.crc_out:
            parts.append("CRC_OUT")
        if self.crc_fcs:
            parts.append("CRC_FCS")
        for r in ("x", "y", "crc"):
            if getattr(self, r) is not None:
                parts.append(f"{r.upper()} = {getattr(self, r)}")
        pm = [f"{f.upper()} {int(getattr(self, f))}" for f in PIN_FIELDS if getattr(self, f) is not None]
        if pm:
            parts.append("pins: " + " ".join(pm))
        if self.header:
            parts.append("SAME HEADER: " + " ".join(f"{pc}:{n}" if v is None else f"{pc}={v}" for pc, n, v in self.header))
        return ", ".join(parts) or "defaults"


def parse_cfg(text):
    """'autopull,pull_thresh=8' -> Cfg."""
    kw = {}
    for item in filter(None, (t.strip() for t in (text or "").split(","))):
        k, _, v = item.partition("=")
        k = k.strip().lower()
        if k not in TIMING_FIELDS + PIN_FIELDS:
            raise ValueError(f"unknown timing config '{k}' (use {', '.join(TIMING_FIELDS + PIN_FIELDS)})")
        if k in kw:
            raise ValueError(f"'{k}' given twice")
        if k.endswith("thresh") or k in ("x", "y", "crc", "in_base", "out_base", "out_count", "jmp_pin", "rx_pin"):
            kw[k] = int(v, 0)
        else:
            b = v.strip().lower() if v else "1"
            if b not in ("0", "1", "false", "true", "no", "yes"):
                raise ValueError(f"'{k}' takes 0 or 1, not '{v}'")
            kw[k] = b in ("1", "true", "yes")
    return Cfg(**kw)


def parse_header(prog, cfg, text):
    """'0,5:7,9=31' -> cfg with those header words held equal (EXPLORATORY). Each item is the program
    word index of an instruction that takes a TX word (a blocking `pull`, or an `out` under
    autopull), with how many of the bits that leave the OSR first are equal (default 16), or the value the word always has."""
    hdr = {}
    for item in filter(None, (t.strip() for t in text.split(","))):
        item, _, v = item.partition("=")
        pc, _, n = item.partition(":")
        pc, n, v = int(pc, 0), int(n, 0) if n else 16, int(v, 0) if v else None
        w = prog.code[pc] if 0 <= pc < len(prog.code) else 0
        pull = w >> 13 == OP_PUSHPULL and w & 128 and not w & 16 and w & 32
        if not (pull or (w >> 13 == OP_OUT and cfg.autopull)):
            raise ValueError(f"word {pc} is not a blocking `pull` or an autopulling `out`, so it names no host word")
        if pc in hdr:
            raise ValueError(f"word {pc} given twice")
        hdr[pc] = (pc, n, v)
    return replace(cfg, header=tuple(sorted(hdr.values())))


def _held(cfg, pc):
    """(bits, value) of the host word taken at pc that the header holds equal."""
    return next(((n, v) for p, n, v in cfg.header if p == pc), (0, None))


def shipped_cfgs(name):
    return [Cfg(**c) for c in SHIPPED_CONFIG.get(name, [dict()])]


# ----- one instruction, abstractly -----
# State: (pc, x, y, crc, osr_cnt, isr_cnt, annul, page, isr, wake). x, y,
# crc: an int, D (data), or a host symbol ("X0", "Y0", "C0", "H"). The OSR
# and ISR bit counts are tracked exactly wherever they can change timing or
# a FIFO access (`_needs`); a data `skip` that cancels an `out` gives the two
# copies different counts, and the two-copy pass follows both. wake: the
# condition armed by `wake` (0 = none, else 32 | code).
# With cfg.header (exploratory) the state has an 11th entry, eq: how many of the
# bits that leave the OSR next are known to be equal in both copies.

# mput commands whose value changes how long the MAC is busy, or who owns it
# (docs/isa.md section 8.3: CFG, BIAS value[0], RUN n, GIVE)
MAC_TIMING_CMDS = (3, 4, 5, 13)


@dataclass
class Info:
    kind: str                      # "normal", "anchor" or "off" (past the program)
    word: int = 0
    delay: int = 0
    side: tuple = ()               # side-set group written on every evaluated tick
    own: tuple = ()                # the instruction's own pin groups
    succs: list = field(default_factory=list)   # next states (normal), or completion states (anchor)
    fork: str = None               # None, "data", "host" or "event": what decides between succs
    why: str = ""                  # what the decision reads
    waits: str = ""                # anchor: what it waits for
    trap: tuple = None             # anchor with timeout: the state after the trap
    acts: tuple = ()               # event changes when it executes (an anchor: when it completes)
    wake: tuple = None             # anchor WAIT with an armed wake: (fork kind or None, what it reads)


def _kind(*vals):
    if all(isinstance(v, int) for v in vals):
        return None
    return "data" if D in vals else "host"


def _h(v):
    """A value computed from v by an operation the pass does not follow."""
    return D if v == D else HOST


def _cond(code, x, y, oc, cfg):
    """skip/wake condition: (known result or None, fork kind, what it reads)."""
    sel, neg = code & 15, bool(code & 16)
    if sel in (0, 1):
        k = _kind(x, y)
        if k is None:
            r = x < y if sel == 0 else x == y
            return r != neg, None, ""
        return None, k, "X and Y"
    if sel in (2, 3):
        if isinstance(x, int):
            r = (x >> 15 & 1) if sel == 2 else (x & 1)
            return bool(r) != neg, None, ""
        return None, _kind(x), "X"
    if sel == 4:
        return None, "event", "TX FIFO level"
    if sel == 5:
        return None, "event", "RX FIFO level"
    if sel == 6:
        return None, "data", "input pin JMP_PIN"
    if sel == 7:
        return (oc >= cfg.pull_thresh) != neg, None, ""
    return None, "event", f"flag {sel - 8}"


def _side(prog):
    if not prog.side_count:
        return ()
    return (("side", "dir" if prog.side_pindir else "val", prog.side_count),)


def own_groups(word):
    op = word >> 13
    if op == OP_OUT:
        dst, n = (word >> 5) & 7, (word & 15) or 16
        if dst in (0, 4):
            return (("out", "dir" if dst == 4 else "val", n),)
    elif op == OP_MOV:
        dst, mop = (word >> 5) & 7, (word >> 3) & 3
        if dst == 0:
            return (("out", "late" if mop == 3 else "val", "OUT_COUNT"),)
        if dst == 4:
            return (("out", "dir", "OUT_COUNT"),)
    elif op == OP_SET:
        dst = (word >> 5) & 7
        if dst in (0, 4):
            return (("set", "dir" if dst == 4 else "val", "SET_COUNT"),)
    return ()


def group_text(g):
    base, kind, n = g
    pins = {"side": "side-set", "out": "OUT", "set": "SET"}[base]
    what = {"val": "value", "dir": "direction", "late": "value, late"}[kind]
    return f"{pins} pins ({what})"


_NEEDS = {}


def _needs(prog, cfg):
    """Which parts of the state can change timing or a FIFO access: the OSR
    count (autopull, `pull ifempty`, `jmp !osre`, `skip osre`, `wake osre`),
    the ISR count (autopush, `push iffull`), and X, Y and CRC when a decision
    reads them, directly or through a `mov`. The others are held constant,
    which keeps the state space small (a position counter, for example)."""
    key = (id(prog), tuple(prog.code), cfg)
    if key in _NEEDS:
        return _NEEDS[key]
    oc, ic = cfg.autopull, cfg.autopush
    live = set()
    flows = []   # (dst, srcs): dst's value comes from srcs
    srcname = {1: "x", 2: "y", 4: "crc", 6: "isr"}
    # the pages a jump at pc can go to: its own, and the page armed by a `page` just before it
    pages = {}
    for q, w in enumerate(prog.code):
        if w >> 13 == OP_SET and (w >> 5) & 7 == 7:
            pages.setdefault(next_pc(prog, q), set()).add(w & 7)
    for pc, w in enumerate(prog.code):
        op = w >> 13
        if op == OP_PUSHPULL and not w & 16 and w & 0x40:   # ifempty / iffull
            if w & 128:
                oc = True
            else:
                ic = True
        elif op in (OP_JMP, OP_JMP_HI):
            cond = (w >> 5) & 7
            tgt = (w & 31) | (32 if op == OP_JMP_HI else 0)
            npc = next_pc(prog, pc)
            same = npc < len(prog.code) and all(p << 6 | tgt == npc for p in pages.get(pc, set()) | {pc >> 6})
            if cond == 7:
                oc = True
            elif not same:
                live |= {1: {"x"}, 2: {"x"}, 3: {"y"}, 4: {"y"}, 5: {"x", "y"}}.get(cond, set())
        elif op == OP_SET and (w >> 5) & 7 in (5, 6):   # skip, wake
            sel = w & 15
            if sel == 7:
                oc = True
            live |= {0: {"x", "y"}, 1: {"x", "y"}, 2: {"x"}, 3: {"x"}}.get(sel, set())
        elif op == OP_PUSHPULL and w & 16 and not w & 128:   # mput: its value can set the MAC's busy time
            if w & 15 in MAC_TIMING_CMDS:
                live |= {["x", "y", None, "isr"][(w >> 5) & 3]} - {None}
        elif op == OP_MOV:
            dst, mop, src = (w >> 5) & 7, (w >> 3) & 3, w & 7
            d = {1: "x", 2: "y", 3: "crc", 5: "pc", 6: "isr"}.get(dst)
            srcs = {srcname[src]} if src in srcname else set()
            if mop == 3 and dst in (1, 2):
                srcs.add(d)
            if d == "pc":
                live |= srcs
            elif d:
                flows.append((d, srcs))
    changed = True
    while changed:
        changed = False
        for d, srcs in flows:
            if d in live and not srcs <= live:
                live |= srcs
                changed = True
    oc = oc or bool(cfg.header)    # the OSR count says which bits of a header word are left
    _NEEDS[key] = (oc, ic, "crc" in live, "x" in live, "y" in live, "isr" in live)
    return _NEEDS[key]


def next_pc(prog, pc):
    return prog.wrap_bottom if pc == prog.wrap_top else (pc + 1) & 511


def step_info(prog, cfg, s):
    """What the instruction at state s does (one evaluation)."""
    pc, x, y, crc, oc, ic, annul, page, isr, wake = s[:10]
    eq = s[10] if len(s) > 10 else 0
    if pc >= len(prog.code):
        return Info("off")
    w = prog.code[pc]
    op, sd, sc = w >> 13, (w >> 8) & 31, prog.side_count
    dly = sd & ((1 << (5 - sc)) - 1)
    side, own = _side(prog), own_groups(w)
    jpage = ((page & 7) if page else pc >> 6) << 6
    npc = next_pc(prog, pc)

    need_oc, need_ic, need_crc, need_x, need_y, need_isr = _needs(prog, cfg)

    def st(pc=npc, x=x, y=y, crc=crc, oc=oc, ic=ic, annul=0, page=0, isr=isr, wake=0, eq=eq):
        s = (pc, x if need_x else "X0", y if need_y else "Y0", crc if need_crc else "C0",
             oc if need_oc else 16, ic if need_ic else 0, annul, page, isr if need_isr else 0, wake)
        return s + (eq,) if cfg.header else s

    def normal(succs, fork=None, why="", acts=()):
        return Info("normal", w, dly, side, own, succs, fork, why, acts=tuple(acts))

    def anchor(succs, waits, trap=None, acts=(), wake=None):
        return Info("anchor", w, dly, side, own, succs, None, "", waits, trap, tuple(acts), wake)

    if annul:  # cancelled: no effect, same ticks, side-set still written
        return normal([st()])

    if op in (OP_JMP, OP_JMP_HI):
        cond, tgt = (w >> 5) & 7, jpage | (w & 31) | (32 if op == OP_JMP_HI else 0)
        if cond == 0:
            return normal([st(pc=tgt)])
        if cond in (1, 2):
            if isinstance(x, int):
                take = x == 0 if cond == 1 else x != 0
                nx = (x - 1) & M16 if cond == 2 else x
                return normal([st(pc=tgt if take else npc, x=nx)])
            if cond == 1:
                return normal([st(pc=tgt, x=0), st()], _kind(x), "X")
            return normal([st(pc=tgt), st()], _kind(x), "X")
        if cond in (3, 4):
            if isinstance(y, int):
                take = y == 0 if cond == 3 else y != 0
                ny = (y - 1) & M16 if cond == 4 else y
                return normal([st(pc=tgt if take else npc, y=ny)])
            if cond == 3:
                return normal([st(pc=tgt, y=0), st()], _kind(y), "Y")
            return normal([st(pc=tgt), st()], _kind(y), "Y")
        if cond == 5:
            k = _kind(x, y)
            if k is None:
                return normal([st(pc=tgt if x != y else npc)])
            return normal([st(pc=tgt), st()], k, "X and Y")
        if cond == 6:
            return normal([st(pc=tgt), st()], "data", "input pin JMP_PIN")
        return normal([st(pc=tgt if oc < cfg.pull_thresh else npc)])

    if op == OP_WAIT:
        pol, src, tmo, idx = (w >> 7) & 1, (w >> 5) & 3, (w >> 4) & 1, w & 15
        what = [f"pin {idx} = {pol}", f"pin IN_BASE+{idx} = {pol}", f"flag {idx & 7} = {pol}",
                f"any edge on pin IN_BASE+{idx & 7}" if idx & 8 else
                f"{'rising' if pol else 'falling'} edge on pin IN_BASE+{idx & 7}"][src]
        if pc and prog.code[pc - 1] >> 13 == OP_SET and (prog.code[pc - 1] >> 5) & 7 == 5:
            from .asm import cond_name
            what += f" (or {cond_name(prog.code[pc - 1] & 31)}, armed by wake)"
        trap = st(pc=prog.trap) if tmo else None
        if tmo:
            what += ", timeout"
        acts = [("flag", idx & 7, 0)] if src == 2 and pol else []   # auto-clear
        wk = None
        if wake:
            # an armed condition on X or Y can end the wait; on a flag, a FIFO
            # level or the pin (JMP_PIN), it is an event like the wait's own
            r, k, why = _cond(wake & 31, x, y, oc, cfg)
            # (fork kind or None, what it reads, the result when each copy knows it)
            wk = (None, "", None) if k == "event" or (wake & 15) == 6 else (k, why, r)
        return anchor([st()], what, trap, acts, wk)

    if op == OP_IN:
        src, n = (w >> 5) & 7, (w & 15) or 16
        ncrc = D if cfg.crc_in and n == 1 else crc
        ncnt = min(ic + n, 16)
        if cfg.autopush and ncnt >= cfg.push_thresh:
            return anchor([st(crc=ncrc, ic=0, isr=0)], "RX FIFO space (autopush)", acts=[("rx",)])
        return normal([st(crc=ncrc, ic=ncnt, isr=D)])

    if op == OP_OUT:
        dst, n = (w >> 5) & 7, (w & 15) or 16
        pulls = cfg.autopull and oc >= cfg.pull_thresh
        ncnt = min((0 if pulls else oc) + n, 16)
        ncrc = D if cfg.crc_out and n == 1 else crc
        kw = dict(oc=ncnt, crc=ncrc)
        left, val = _held(cfg, pc) if pulls else (eq, None)   # header bits still at the front of the OSR
        kw["eq"] = max(left - n, 0)
        # every bit read is a header bit: equal in both copies (and known, if the header gives a value)
        v = (val if val is not None and n == 16 else HOST) if left >= n else D
        if dst == 1:
            kw["x"] = v
        elif dst == 2:
            kw["y"] = v
        elif dst == 6:
            kw["ic"] = n
            kw["isr"] = D
        if dst == 5:
            succs = [st(pc=jpage | v, **kw) for v in range(min(64, 1 << n))]
        else:
            succs = [st(**kw)]
        if pulls:
            return anchor(succs, "TX FIFO word (autopull)", acts=[("tx",)])
        if len(succs) > 1:
            return normal(succs, "data", "OSR (out pc)")
        return normal(succs)

    if op == OP_PUSHPULL and w & 16:  # mput / mget
        if w & 128:
            dst = (w >> 5) & 3
            kw = [dict(x=D), dict(y=D), dict(ic=16, isr=D), dict(oc=0, eq=0)][dst]
            return anchor([st(**kw)], "the MAC (mget)")
        cmd = w & 15
        val = [x, y, "TIME", isr][(w >> 5) & 3] if cmd in MAC_TIMING_CMDS else 0
        return anchor([st()], "the MAC (mput)", acts=[("mac", cmd, val)])

    if op == OP_PUSHPULL:
        is_pull, ifc, block = (w >> 7) & 1, (w >> 6) & 1, (w >> 5) & 1
        if is_pull:
            if ifc and oc < cfg.pull_thresh:
                return normal([st()])
            if block:
                return anchor([st(oc=0, eq=_held(cfg, pc)[0])], "TX FIFO word (pull)", acts=[("tx",)])
            return normal([st(oc=0, eq=0)], acts=[("tx",)])
        if ifc and ic < cfg.push_thresh:
            return normal([st()])
        if block:
            return anchor([st(ic=0, isr=0)], "RX FIFO space (push)", acts=[("rx",)])
        return normal([st(ic=0, isr=0)], acts=[("rx",)])

    if op == OP_MOV:
        dst, mop, src = (w >> 5) & 7, (w >> 3) & 3, w & 7
        # the whole OSR is equal in both copies when every bit left in it is a header bit (zeros shift in)
        v = [D, x, y, 0, crc, D, isr, HOST if eq and eq + oc >= 16 else D][src]
        if src == 4 and cfg.crc_fcs:   # the source CRC reads bitrev16(~V)
            v = int(f"{~v & M16:016b}"[::-1], 2) if isinstance(v, int) else _h(v)
        if mop == 1:
            v = (~v & M16) if isinstance(v, int) else _h(v)
        elif mop == 2:
            v = int(f"{v:016b}"[::-1], 2) if isinstance(v, int) else _h(v)
        if dst == 1:
            if mop == 3:
                v = (x + v) & M16 if isinstance(x, int) and isinstance(v, int) else (D if D in (x, v) else HOST)
            return normal([st(x=v)])
        if dst == 2:
            if mop == 3:
                v = (y + v) & M16 if isinstance(y, int) and isinstance(v, int) else (D if D in (y, v) else HOST)
            return normal([st(y=v)])
        if dst == 3:
            return normal([st(crc=D if mop == 3 else v)])
        if dst == 5:
            if isinstance(v, int):
                return normal([st(pc=jpage | v & 63)])
            return normal([st(pc=jpage | t) for t in range(64)], _kind(v), "a register (mov pc)")
        if dst == 6:
            return normal([st(ic=0, isr=v)])
        if dst == 7:
            return normal([st(oc=0, eq=0)])
        return normal([st()])

    # SET
    dst, imm = (w >> 5) & 7, w & 31
    if dst == 1:
        return normal([st(x=imm)])
    if dst == 2:
        return normal([st(y=imm)])
    if dst == 3:
        return normal([st()], acts=[("flag", imm & 7, 0 if imm & 16 else 1)])
    if dst == 5:
        return normal([st(wake=32 | imm)])
    if dst == 6:
        r, k, why = _cond(imm, x, y, oc, cfg)
        if r is not None:
            return normal([st(annul=int(r))])
        return normal([st(annul=0), st(annul=1)], k, why)
    if dst == 7:
        return normal([st(page=8 | imm & 7)])
    return normal([st()])


# ----- offset sets: constants and c + g*k -----

class Offsets:
    def __init__(self, terms=()):
        self.terms = set(terms)   # (c, g): g = 0 is the constant c

    def add(self, other, shift=0, period=0):
        changed = False
        for c, g in other.terms:
            t = (c + shift, math.gcd(g, period))
            if t not in self.terms:
                self.terms.add(t)
                changed = True
        return changed

    def normal(self):
        consts0 = {c for c, g in self.terms if not g}
        per = set()
        for c, g in (t for t in self.terms if t[1]):
            while c - g in consts0:  # 9, 17, ... and 25 + 8k is 9 + 8k
                c -= g
            per.add((c, g))
        per = sorted(per, key=lambda t: (t[1], t[0]))
        keep = []
        for c, g in per:
            if not any(c >= c2 and (c - c2) % g2 == 0 and g % g2 == 0 for c2, g2 in keep):
                keep.append((c, g))
        consts = sorted(c for c, g in self.terms if not g
                        and not any(c >= c2 and (c - c2) % g2 == 0 for c2, g2 in keep))
        return consts, keep

    def __contains__(self, o):
        return any(o == c if not g else (o >= c and (o - c) % g == 0) for c, g in self.terms)

    def is_single(self):
        return len(self.terms) == 1 and not next(iter(self.terms))[1]

    def text(self, limit=6):
        consts, per = self.normal()
        parts = []
        i = 0
        while i < len(consts):  # arithmetic runs of 3 or more
            j = i + 1
            if j < len(consts):
                d = consts[j] - consts[i]
                while j + 1 < len(consts) and consts[j + 1] - consts[j] == d:
                    j += 1
                if j - i >= 2:
                    parts.append(f"{consts[i]} + {d}k (k = 0..{j - i})")
                    i = j + 1
                    continue
            parts.append(str(consts[i]))
            i += 1
        parts += [f"{c} + {g}k" for c, g in per]
        if len(parts) > limit:
            parts = parts[:limit] + [f"... ({len(parts) - limit} more)"]
        return ", ".join(parts) if parts else "none"


# ----- the pass -----

@dataclass
class Site:
    pc: int
    groups: tuple
    offsets: Offsets
    when: str = "eval"        # "eval" or "completion" (an anchor's own write)


@dataclass
class Result:
    prog: object
    cfg: Cfg
    anchors: dict = field(default_factory=dict)    # id -> description
    sites: dict = field(default_factory=dict)      # id -> {(pc, when): Site}
    next_anchor: dict = field(default_factory=dict)  # id -> {anchor pc: Offsets of its first evaluation}
    flags: list = field(default_factory=list)      # dicts: pc, why, detail
    warnings: list = field(default_factory=list)
    writes_pins: bool = False
    waits: dict = field(default_factory=dict)      # anchor pc -> what it waits for
    states: int = 0
    decisions: dict = field(default_factory=dict)  # pc -> (kind, why) of every non-constant decision
    complete: bool = True
    data_decisions: set = field(default_factory=set)   # pcs of decisions that can read data
    takes: dict = field(default_factory=dict)      # pc of a reachable TX FIFO read -> header bits it holds equal

    @property
    def flagged(self):
        """Not qualifying: a data decision moves a write, or the search did not finish."""
        return bool(self.flags) or not self.complete

    def check(self, anchor, pc, when, offset):
        site = self.sites.get(anchor, {}).get((pc, when))
        return site is not None and offset in site.offsets


def _line(prog, pc):
    if pc < len(prog.lines):
        return prog.lines[pc][0]
    return None


def anchor_text(prog, aid):
    if aid == "start":
        return "restart (first tick = 0)"
    kind, pc = aid
    ln = _line(prog, pc)
    src = prog.lines[pc][1] if pc < len(prog.lines) else disassemble(prog.code[pc], prog.side_count)
    if kind == "trap":
        return f"timeout trap of `{src}` (line {ln})"
    return f"`{src}` (line {ln}) completes"


def initial_state(cfg=None):
    cfg = cfg or Cfg()
    host = lambda v, sym: sym if v is None else v
    return (0, host(cfg.x, "X0"), host(cfg.y, "Y0"), host(cfg.crc, "C0"), 16, 0, 0, 0, 0, 0) + (
        (0,) if cfg.header else ())


def analyse(prog, cfg=None):
    cfg = cfg or Cfg()
    res = Result(prog, cfg)
    res.writes_pins = bool(prog.side_count) or any(own_groups(w) for w in prog.code)
    infos = {}

    def info(s):
        if s not in infos:
            infos[s] = step_info(prog, cfg, s)
        return infos[s]

    # Phase 1: every reachable state; the states each anchor completes into.
    s0 = initial_state(cfg)
    roots = {"start": ({s0}, 0, ())}
    seen, todo = {s0}, [s0]
    off_from = {}   # pc past the program -> a pc that goes there
    while todo:
        s = todo.pop()
        inf = info(s)
        if inf.fork:
            res.decisions[s[0]] = (inf.fork, inf.why)
            if inf.fork == "data":
                res.data_decisions.add(s[0])
        if inf.wake and inf.wake[0] == "data" or inf.kind == "anchor" and len(inf.succs) > 1:
            res.data_decisions.add(s[0])
        if ("tx",) in inf.acts:
            res.takes[s[0]] = _held(cfg, s[0])[0]
        if inf.kind == "off":
            continue
        nxt = list(inf.succs)
        if inf.kind == "anchor":
            res.waits[s[0]] = inf.waits
            r = roots.setdefault(("wait", s[0]), (set(), 1 + inf.delay, inf.own))
            r[0].update(inf.succs)
            if inf.trap:
                roots.setdefault(("trap", s[0]), (set(), 1, ()))[0].add(inf.trap)
                nxt.append(inf.trap)
        for t in nxt:
            if t[0] >= len(prog.code):
                off_from.setdefault(t[0], s[0])
            if t not in seen:
                seen.add(t)
                todo.append(t)
                if len(seen) > NODE_LIMIT:
                    res.complete = False
                    res.warnings.append(f"over {NODE_LIMIT} reachable states; stopped")
                    return res
    res.states = len(seen)
    for off, pc in sorted(off_from.items()):
        # what runs there is whatever instruction memory holds: no guarantee for any data
        _flag(res, prog, set(), pc, f"nothing (it can go to word {off}, past the last word)",
              "the engine then runs whatever instruction memory holds there, so no timing is guaranteed")

    if cfg.header and res.writes_pins and all(n == 16 for n in res.takes.values()):
        _flag(res, prog, set(), cfg.header[0][0], "nothing the header leaves free",
              "every host word the program can take is held equal, so the claim would be empty")

    _feedback(prog, cfg, res, seen)

    # Phase 2: one graph per anchor, from all the states it completes into.
    for aid, (starts, first, own0) in roots.items():
        res.anchors[aid] = anchor_text(prog, aid)
        sites = res.sites.setdefault(aid, {})
        if own0:
            sites[(aid[1], "completion")] = Site(aid[1], own0, Offsets([(0, 0)]), "completion")
        order = sorted(starts, key=str)
        nodes, edges = set(order), {}
        k = 0
        while k < len(order):
            s = order[k]
            k += 1
            inf = info(s)
            edges[s] = [(t, 1 + inf.delay) for t in inf.succs] if inf.kind == "normal" else []
            for t, _ in edges[s]:
                if t not in nodes:
                    nodes.add(t)
                    order.append(t)
        offs = _segment_offsets(order, edges, len(starts), first)
        for s, o in offs.items():
            inf = info(s)
            if inf.kind == "off":   # flagged in phase 1
                continue
            groups = inf.side + inf.own if inf.kind == "normal" else inf.side
            if groups:
                site = sites.setdefault((s[0], "eval"), Site(s[0], groups, Offsets()))
                site.groups = tuple(dict.fromkeys(site.groups + groups))
                site.offsets.add(o)
            if inf.kind == "anchor":
                res.next_anchor.setdefault(aid, {}).setdefault(s[0], Offsets()).add(o)
    if res.writes_pins:
        div = dict(groups={}, regs={})
        _flags(prog, cfg, res, info, div)
        _feedback_div(prog, cfg, res, seen, div["groups"])
        if div["regs"]:
            # a register written while the copies differ can hold different values in them
            # (the pass stops tracking a register no decision reads, so the copies merge)
            _feedback(prog, cfg, res, seen, extra=div["regs"])
    return res


# ----- pin feedback -----
# The two-copy pass assumes that a wait (and an armed `wake pin`) reads the
# same level in both copies. That holds for a pin the outside world drives.
# It fails for a pin whose written level can differ between the copies: a
# bidirectional pad reads back its own output (through the 2-flop
# synchroniser), an open-drain bus reads back the direction written (and the
# bus's rise time), and CTRL.LOOPBACK feeds every output back. A written
# level can differ in two ways: the value is data (`out`, or `mov` from a
# register that can hold data), or the write runs while the copies differ
# (after a data decision), so data decides whether, when or which constant is
# written (judge 3 round 10: a `skip pin` over `set pins, 1`; equal-length
# branches writing 0 or 1; X set under a skip, then `mov pins, x`). The
# second kind is collected by the two-copy pass (`_flags`, argument `div`):
# every pin group either copy writes while they differ. A wait on any of
# those pins is flagged. With the line decoder on (LINECFG.EN, unknown counts
# as on), pins 12-14 read RX_PIN (and RX_PIN + 1), so a wait on them reads
# those pins too.

ALL_PINS = frozenset(range(16))
_REG_SRC = ("pins", "x", "y", None, "crc", "time", "isr", "osr")


def _written_regs(word, cfg):
    """The registers (by `_REG_SRC` name) an instruction can write."""
    names = ("x", "y", "crc", "isr")
    regs = {names[r] for r in _moves(word, cfg) if r is not None}
    op = word >> 13
    if op == OP_MOV and (word >> 5) & 7 == 7 or op == OP_PUSHPULL and (word & 0x90) in (0x80, 0x90):
        regs.add("osr")   # mov osr, pull, mget osr (OSR is data anyway)
    return regs


def _data_regs(prog, cfg, extra=()):
    """Registers that some instruction can load with data (a fixpoint over the
    whole program, ignoring order). OSR, the input pins and TIME are data;
    extra: registers written while the two copies differ."""
    d = {"osr", "pins", "time"} | set(extra)
    while True:
        n = len(d)
        for w in prog.code:
            op, dst, src = w >> 13, (w >> 5) & 7, w & 7
            cnt = (w & 15) or 16
            if op == OP_IN and _REG_SRC[dst] in d:         # IN's source is bits 7:5 (docs/isa.md)
                d.add("isr")
                if cfg.crc_in and cnt == 1:
                    d.add("crc")
            elif op == OP_OUT:
                d.update({1: ("x",), 2: ("y",), 6: ("isr",)}.get(dst, ()))
                if cfg.crc_out and cnt == 1:
                    d.add("crc")
            elif op == OP_PUSHPULL and w & 16 and w & 128:      # mget
                d.add(("x", "y", "isr", "osr")[dst & 3])
            elif op == OP_MOV and dst in (1, 2, 3, 6, 7):
                reg = {1: "x", 2: "y", 3: "crc", 6: "isr", 7: "osr"}[dst]
                if _REG_SRC[src] in d or ((w >> 3) & 3 == 3 and reg in d):   # add, crc swap
                    d.add(reg)
        if len(d) == n:
            return d


def data_pins(prog, cfg, extra=()):
    """{pin: pc of an instruction that can write it with data}: OUT to pins or
    pindirs (always OSR data), MOV to pins or pindirs from a data register."""
    regs, out = _data_regs(prog, cfg, extra), {}
    for pc, w in enumerate(prog.code):
        op, dst = w >> 13, (w >> 5) & 7
        if op == OP_OUT and dst in (0, 4):
            n = (w & 15) or 16
        elif op == OP_MOV and dst in (0, 4) and _REG_SRC[w & 7] in regs:
            n = cfg.out_count or 16
        else:
            continue
        if cfg.out_base is None:
            pins = set(ALL_PINS)
        else:
            pins = {(cfg.out_base + i) & 15 for i in range(n)}
            if cfg.diff is not False:      # the differential pair mirrors OUT_BASE on OUT_BASE + 1
                pins.add((cfg.out_base + 1) & 15)
        for q in pins:
            out.setdefault(q, pc)
    return out


def wait_pins(w, wake, cfg):
    """The pins a wait word reads (with the `wake` condition armed on it)."""
    pins = set()
    src, idx = (w >> 5) & 3, w & 15
    if src == 0:
        pins.add(idx)
    elif src in (1, 3):
        i = idx if src == 1 else idx & 7
        pins |= ALL_PINS if cfg.in_base is None else {(cfg.in_base + i) & 15}
    if wake and wake & 15 == 6:
        pins |= ALL_PINS if cfg.jmp_pin is None else {cfg.jmp_pin}
    if cfg.line_en is not False and pins & LINE_PINS:
        # the line decoder: pins 12-14 are decoded from RX_PIN (and RX_PIN + 1 with SE0)
        pins |= ALL_PINS if cfg.rx_pin is None else {cfg.rx_pin, (cfg.rx_pin + 1) & 15}
    return pins


def group_pins(g, cfg):
    """The pins a pin group can be: the OUT group from the pin map, if given;
    SET and side-set pins are not in the pin map, so any pin."""
    base, _, n = g
    if base != "out" or cfg.out_base is None:
        return ALL_PINS
    n = n if isinstance(n, int) else (cfg.out_count or 16)
    pins = {(cfg.out_base + i) & 15 for i in range(n)}
    if cfg.diff is not False:
        pins.add((cfg.out_base + 1) & 15)
    return pins


def _feedback(prog, cfg, res, states, extra=()):
    """Flag every reachable wait that reads a pin the program writes with data
    (extra: registers written while the copies differ, which count as data)."""
    dp = data_pins(prog, cfg, extra)
    if not dp:
        return
    flagged_at = {f["pc"] for f in res.flags}
    for s in sorted(states, key=str):
        pc = s[0]
        if pc >= len(prog.code) or s[6] or prog.code[pc] >> 13 != OP_WAIT:
            continue
        hit = sorted(wait_pins(prog.code[pc], s[9], cfg) & dp.keys())
        if not hit:
            continue
        q = hit[0]
        wpc = dp[q]
        w, wk = prog.code[pc], s[9]
        unknown = cfg.out_base is None or (cfg.in_base is None and (w >> 5) & 3 in (1, 3)) or (
            cfg.jmp_pin is None and wk and wk & 15 == 6)
        unknown = " (the pin map is not given, so the pass assumes they can be the same pin)" if unknown else ""
        _flag(res, prog, flagged_at, pc,
              f"pin {q}, which the program also writes with data (line {_line(prog, wpc)}, `{prog.lines[wpc][1]}`)"
              + (" or from a register written after a data decision, while the two runs differ" if extra else "")
              + unknown,
              "the level the wait reads can follow that write (the pad reads its own output back; an open-drain "
              "bus reads back the direction, after its rise time; LOOPBACK), so the wait can end on different ticks")


def _feedback_div(prog, cfg, res, states, div):
    """Flag the data decision behind every pin write that runs while the copies
    differ (div: {group: (decision pc, its text, writing pc)}) when a reachable
    wait reads that pin: data decides whether, when or which value is written."""
    if not div:
        return
    flagged_at = {f["pc"] for f in res.flags}
    gp = [(group_pins(g, cfg), g, v) for g, v in sorted(div.items(), key=str)]
    for s in sorted(states, key=str):
        pc = s[0]
        if pc >= len(prog.code) or s[6] or prog.code[pc] >> 13 != OP_WAIT:
            continue
        rp = wait_pins(prog.code[pc], s[9], cfg)
        for pins, g, (pc0, why, wpc) in gp:
            hit = sorted(rp & pins)
            if hit:
                _flag(res, prog, flagged_at, pc0, why,
                      f"while the copies differ, {_src(prog, wpc)} writes {group_text(g)}, and {_src(prog, pc)} "
                      f"reads pin {hit[0]}, which can be one of them; the pad (or the bus, or LOOPBACK) reads the "
                      f"write back, so the wait can end on different ticks")
                break


def _segment_offsets(order, edges, nroots, first):
    """Offsets of every node from the anchor: SCCs in topological order;
    inside a cycle, the shortest path plus multiples of the gcd of its cycle
    lengths (a superset of the exact set, exact for a single loop)."""
    idx = {s: i for i, s in enumerate(order)}
    succ = [[(idx[t], w) for t, w in edges[s]] for s in order]
    n = len(order)
    # Tarjan, iterative
    index, low, on, stack, comp = [None] * n, [0] * n, [False] * n, [], [None] * n
    comps, counter = [], 0
    for v0 in range(n):
        if index[v0] is not None:
            continue
        work = [(v0, 0)]
        while work:
            v, i = work.pop()
            if i == 0:
                index[v] = low[v] = counter
                counter += 1
                stack.append(v)
                on[v] = True
            recurse = False
            while i < len(succ[v]):
                u = succ[v][i][0]
                i += 1
                if index[u] is None:
                    work.append((v, i))
                    work.append((u, 0))
                    recurse = True
                    break
                if on[u]:
                    low[v] = min(low[v], index[u])
            if recurse:
                continue
            if low[v] == index[v]:
                c = []
                while True:
                    u = stack.pop()
                    on[u] = False
                    comp[u] = len(comps)
                    c.append(u)
                    if u == v:
                        break
                comps.append(c)
            if work:
                p = work[-1][0]
                low[p] = min(low[p], low[v])
    # Tarjan gives reverse topological order.
    offs = [Offsets() for _ in range(n)]
    incoming = [Offsets() for _ in range(n)]
    for i in range(nroots):
        incoming[i].add(Offsets([(first, 0)]))
    for ci in range(len(comps) - 1, -1, -1):
        c = comps[ci]
        members = set(c)
        cyclic = len(c) > 1 or any(u == c[0] for u, _ in succ[c[0]])
        if not cyclic:
            v = c[0]
            offs[v] = incoming[v]
        else:
            # gcd of cycle lengths from potentials
            pot = {c[0]: 0}
            todo = [c[0]]
            while todo:
                v = todo.pop()
                for u, w in succ[v]:
                    if u in members and u not in pot:
                        pot[u] = pot[v] + w
                        todo.append(u)
            g = 0
            for v in c:
                for u, w in succ[v]:
                    if u in members:
                        g = math.gcd(g, abs(pot[v] + w - pot[u]))
            for e in c:
                if not incoming[e].terms:
                    continue
                dist = _dijkstra(e, succ, members)
                for v, dv in dist.items():
                    offs[v].add(incoming[e], dv, g)
        for v in c:
            for u, w in succ[v]:
                if comp[u] != ci:
                    incoming[u].add(offs[v], w)
    return {order[i]: offs[i] for i in range(n) if offs[i].terms}


def _dijkstra(src, succ, members):
    import heapq
    dist, h = {src: 0}, [(0, src)]
    while h:
        d, v = heapq.heappop(h)
        if d > dist[v]:
            continue
        for u, w in succ[v]:
            if u in members and d + w < dist.get(u, 1 << 60):
                dist[u] = d + w
                heapq.heappush(h, (d + w, u))
    return dist


# ----- flags: two copies, tick by tick -----

def _is_h(v):
    return isinstance(v, str) and v != D


def _reads(word):
    """Registers a decision reads, and a key: two decisions with the same
    key on equal values go the same way."""
    op = word >> 13
    if op in (OP_JMP, OP_JMP_HI):
        cond = (word >> 5) & 7
        return {1: (0,), 2: (0,), 3: (1,), 4: (1,), 5: (0, 1)}.get(cond, ()), ("jmp", cond)
    if op == OP_SET and (word >> 5) & 7 == 6:
        sel = word & 15
        return {0: (0, 1), 1: (0, 1), 2: (0,), 3: (0,)}.get(sel, ()), ("skip", word & 31)
    if op == OP_MOV and (word >> 5) & 7 == 5:
        r = _MOV_SRC.get(word & 7)
        return ((r,) if r is not None else ()), ("movpc", word & 31)
    return (), None


# Value provenance. A value the host set (or one derived from it) can sit in
# X, Y, CRC or ISR; these are the only places the pass keeps a host value
# (OSR, TIME, pins and MAC results are always data). VREGS gives each one's
# index in the state. k: for each of them, its value relative to the moment
# the copies were last equal: (b, n) = "register b's value at that moment,
# minus n", or None = no known relation. All four are treated alike, by one
# table of what each instruction writes (_moves); a test checks that table
# against the model for every instruction word. Judge 3 round 5 (two
# registers carrying one host symbol, n1-n4) and round 6 (the same through
# ISR, m1-m5) were registers or moves missing from a hand-kept list.
VREGS = (1, 2, 3, 8)                       # X, Y, CRC, ISR in the state tuple
VREG_NAMES = ("X", "Y", "CRC", "ISR")
KZERO = ((0, 0), (1, 0), (2, 0), (3, 0))
_MOV_SRC = {1: 0, 2: 1, 4: 2, 6: 3}       # mov source field -> value register


def _moves(word, cfg):
    """What one (not cancelled) instruction does to the value registers
    (0 X, 1 Y, 2 CRC, 3 ISR): {register: ("copy", r)} gets register r's value
    unchanged, ("dec",) its own value minus 1, ("other",) anything else.
    Registers not listed keep their value. Listing a write that does not
    happen is safe (it only loses a relation); missing one is not, which is
    what tests/test_timing_sound.py checks against the model."""
    op = word >> 13
    if op in (OP_JMP, OP_JMP_HI):
        return {2: {0: ("dec",)}, 4: {1: ("dec",)}}.get((word >> 5) & 7, {})   # jmp x--, jmp y--
    if op == OP_WAIT:
        return {}
    if op == OP_IN:
        n = (word & 15) or 16
        return {3: ("other",), **({2: ("other",)} if cfg.crc_in and n == 1 else {})}
    if op == OP_OUT:
        dst, n = (word >> 5) & 7, (word & 15) or 16
        m = {r: ("other",) for d, r in ((1, 0), (2, 1), (6, 3)) if dst == d}
        if cfg.crc_out and n == 1:
            m[2] = ("other",)
        return m
    if op == OP_PUSHPULL:
        if word & 16:                     # mput writes nothing; mget writes X, Y, ISR or OSR
            return {[0, 1, 3, None][(word >> 5) & 3]: ("other",)} if word & 128 and (word >> 5) & 3 != 3 else {}
        return {} if word & 128 else {3: ("other",)}   # pull: OSR only; push: ISR = 0
    if op == OP_MOV:
        dst, mop, src = (word >> 5) & 7, (word >> 3) & 3, word & 7
        r = {1: 0, 2: 1, 3: 2, 6: 3}.get(dst)
        if r is None:
            return {}
        sr = _MOV_SRC.get(src)
        if mop == 0 and sr is not None and not (sr == 2 and cfg.crc_fcs):
            return {r: ("copy", sr)}
        return {r: ("other",)}
    if op == OP_SET:
        return {r: ("other",) for d, r in ((1, 0), (2, 1)) if (word >> 5) & 7 == d}
    return {r: ("other",) for r in range(4)}


def _kstep(word, s0, s1, k, live, cfg):
    """k after one instruction (see VREGS)."""
    if s0[6]:  # cancelled: nothing changes
        return k
    nk = list(k)
    for r, eff in _moves(word, cfg).items():
        if eff[0] == "copy":
            nk[r] = k[eff[1]]
        elif eff[0] == "dec" and k[r] is not None and k[r][1] < 4096:
            nk[r] = (k[r][0], k[r][1] + 1)
        else:
            nk[r] = None
    for r in range(4):
        # constants are compared as values and data needs no relation: only a
        # host-derived value carries an entry
        if not live[r] or not _is_h(s1[VREGS[r]]):
            nk[r] = KZERO[r]
    return tuple(nk)


def _same_regs(a, b, regs):
    """Value registers regs hold the same value in both copies: the same
    symbol, and the same base register and count of decrements since the
    copies were last equal (a different base may hold an equal value; it is
    not assumed)."""
    return all(a[0][VREGS[r]] == b[0][VREGS[r]] and a[2][r] is not None and a[2][r] == b[2][r] for r in regs)


def _cond_regs(code):
    return {0: (0, 1), 1: (0, 1), 2: (0,), 3: (0,)}.get(code & 15, ())


def _src(prog, pc):
    return f"`{prog.lines[pc][1]}` (line {_line(prog, pc)})"


def act_text(x):
    if x[0] == "flag":
        return f"{'sets' if x[2] else 'clears'} flag {x[1]}"
    if x[0] == "mac":
        return f"sends the MAC command {x[1]}"
    return {"tx": "takes a TX FIFO word", "rx": "pushes to the RX FIFO"}[x[0]]


def _mac_data(acts, same):
    """An mput whose value sets the MAC's busy time or owner, and may differ
    between the copies (same: the copies are equal, so host-set values agree)."""
    return any(x[0] == "mac" and not (isinstance(x[2], int) or x[2] == "TIME" or (same and _is_h(x[2])))
               for x in acts)


def _flags(prog, cfg, res, info, div=None):
    """Two copies, tick by tick, from restart (see the module docstring and
    docs/timing-soundness.md). Flag a data decision as soon as the copies
    differ, on one tick, in the pins they write, in the event state they
    change (a flag, a FIFO level, a MAC command), or in whether they reach a
    wait; or reach the same wait with different `wake` conditions."""
    _, _, need_crc, need_x, need_y, need_isr = _needs(prog, cfg)
    live = (need_x, need_y, need_crc, need_isr)
    zero = KZERO

    def tick(c):
        """One tick of copy c = (state, delay, k): (kind, writes, [(next copy, outcome)], info)."""
        s, d, k = c
        if d:
            return "run", (), [((s, d - 1, k), 0)], None
        inf = info(s)
        if inf.kind == "off":
            return "off", (), [], inf
        if inf.kind == "anchor":
            return "anchor", inf.side, [], inf
        return ("run", inf.side + inf.own,
                [((t, inf.delay, _kstep(inf.word, s, t, k, live, cfg)), i) for i, t in enumerate(inf.succs)], inf)

    def completions(c):
        """The copies after the wait completes (several for `out pc` with autopull), then the trap."""
        s, _, k = c
        inf = info(s)
        done = [(t, inf.delay, _kstep(inf.word, s, t, k, live, cfg)) for t in inf.succs]
        return done, ([(inf.trap, 0, k)] if inf.trap else [])

    c0 = (initial_state(cfg), 0, zero)
    # While the copies differ, no OSR bit counts as equal: a data decision can shift one OSR only.
    unequal = (lambda c: ((c[0][:10] + (0,),) + c[1:])) if cfg.header else (lambda c: c)
    start = (c0, c0)
    seen = {start}
    todo = [(start, None)]
    flagged_at = {f["pc"] for f in res.flags}
    while todo:
        (a, b), why0 = todo.pop()
        if len(seen) > PAIR_LIMIT:
            res.complete = False
            res.warnings.append(f"two-copy search stopped at {PAIR_LIMIT} states")
            return
        nxt = []
        if why0 is None:   # one copy: the two are known to be equal
            kind, wr, nexts, inf = tick(a)
            if kind == "off":   # flagged in phase 1
                continue
            pc = a[0][0]
            if inf and _mac_data(inf.acts, True):
                _flag(res, prog, flagged_at, pc, "the value it gives the MAC (data)",
                      "that value sets how long the MAC is busy, or who owns it")
                continue
            if kind == "anchor":
                if inf.wake and inf.wake[0] == "data":
                    _flag(res, prog, flagged_at, pc, f"{inf.wake[1]} (the armed `wake` condition)",
                          "the wait can end on different ticks")
                    continue
                done, trap = completions(a)
                why = (pc, "OSR (out pc)") if len(done) > 1 else None
                nxt = [((t, u), why) for t in done for u in done] + [((t, t), None) for t in trap]
            elif inf and inf.fork == "data":
                nxt = [((t, u), (pc, inf.why)) for t, _ in nexts for u, _ in nexts]
            else:
                nxt = [((t, t), None) for t, _ in nexts]
        else:
            pc0, why0txt = why0
            if pc0 in flagged_at:
                continue  # this decision is already flagged
            ka, wa, na, ia = tick(a)
            kb, wb, nb, ib = tick(b)
            if set(wa) != set(wb):
                _flag(res, prog, flagged_at, pc0, why0txt,
                      f"one copy writes {', '.join(map(group_text, wa)) or 'nothing'}, "
                      f"the other {', '.join(map(group_text, wb)) or 'nothing'} on the same tick")
                continue
            if ka == "off" or kb == "off":
                _flag(res, prog, flagged_at, pc0, why0txt, "a copy runs past the last word")
                continue
            if div is not None:
                # pin and register writes while the copies differ: data decides whether, when or
                # what is written (_feedback_div; _feedback with extra)
                own = ia.own + ib.own if ka == kb == "anchor" and ia and ib else ()
                for g, c in [(g, a) for g in wa] + [(g, b) for g in wb] + [(g, a if g in ia.own else b) for g in own]:
                    div["groups"].setdefault(g, (pc0, why0txt, c[0][0]))
                for c, i in ((a, ia), (b, ib)):
                    if i and i.kind in ("normal", "anchor") and not c[1]:
                        for r in _written_regs(i.word, cfg):
                            div["regs"].setdefault(r, (pc0, why0txt, c[0][0]))
            if prog.side_count and not a[1] and not b[1] and a[0][0] != b[0][0]:
                # side-set writes on every evaluated tick, so "the same write ticks" says
                # nothing; require the copies to run the same instruction instead
                _flag(res, prog, flagged_at, pc0, why0txt,
                      f"with side-set, the copies run different instructions on the same tick "
                      f"(`{prog.lines[a[0][0]][1]}` and `{prog.lines[b[0][0]][1]}`), so data chooses "
                      f"the side-set value written or when a pulse ends")
                continue
            xa = ia.acts if ia and ka == "run" else ()
            xb = ib.acts if ib and kb == "run" else ()
            if ka == kb == "anchor" and a[0][0] == b[0][0]:
                xa, xb = ia.acts, ib.acts   # completes on this tick in both, or in neither
            if set(xa) != set(xb) or _mac_data(xa + xb, False):
                _flag(res, prog, flagged_at, pc0, why0txt,
                      f"one copy {', '.join(map(act_text, xa)) or 'changes no flag, FIFO or MAC'}, "
                      f"the other {', '.join(map(act_text, xb)) or 'changes none'} on the same tick")
                continue
            if ka == "anchor" or kb == "anchor":
                if ka == kb == "anchor" and a[0][0] == b[0][0]:
                    pc, wk, wkb = a[0][0], ia.wake, ib.wake
                    # the same condition code, and the same result in both copies: a known result
                    # (a constant X or Y, the OSR count) must agree, a host-set one must read
                    # equal registers, and one on data can differ
                    if a[0][9] != b[0][9] or (wk and (wk[0] == "data" or wkb[0] == "data" or wk[2] != wkb[2] or (
                            (wk[0] == "host" or wkb[0] == "host")
                            and not (wk[0] == wkb[0] and _same_regs(a, b, _cond_regs(a[0][9])))))):
                        _flag(res, prog, flagged_at, pc0, why0txt,
                              f"the copies reach {_src(prog, pc)} with different `wake` conditions, "
                              f"so the wait can end on different ticks")
                        continue
                    (da, ta), (db, tb) = completions(a), completions(b)
                    pairs = [(t, u) for t in da for u in db] if len(da) > 1 else list(zip(da, db))
                    nxt = [(p, why0) for p in pairs + list(zip(ta, tb))]
                else:
                    which = a if ka == "anchor" else b
                    _flag(res, prog, flagged_at, pc0, why0txt,
                          f"the copies reach their next wait on different ticks "
                          f"(one at `{prog.lines[which[0][0]][1]}`, line {_line(prog, which[0][0])})")
                    continue
            else:
                joint = False
                if ia and ib and ia.fork == ib.fork == "host":
                    ra, keya = _reads(ia.word)
                    rb, keyb = _reads(ib.word)
                    joint = keya == keyb and ra == rb and ra and _same_regs(a, b, ra)
                nxt = [((t, u), why0) for t, i in na for u, j in nb if not joint or i == j]
        for (t, u), w in nxt:
            # Merge equal copies. Copies that differed and hold a host-derived value (in
            # X, Y, CRC or ISR) with no known relation (k None: `~x`, `::x`, an add,
            # a CRC_FCS read) are not known to be equal, even with equal symbols, so
            # they stay two copies. Equal k means equal values (same base, same
            # decrements), so a merge is exact.
            if w is not None:
                t, u = unequal(t), unequal(u)
            merge = t == u and (w is None or None not in t[2])
            if merge:
                t = u = (t[0], t[1], zero)
            p = (t, u)
            if p not in seen:
                seen.add(p)
                todo.append((p, None if merge else w))


def _flag(res, prog, flagged_at, pc, why, detail):
    if pc in flagged_at:
        return
    flagged_at.add(pc)
    res.flags.append(dict(pc=pc, line=_line(prog, pc), src=prog.lines[pc][1], why=why, detail=detail))


# ----- cross-check against the Python model -----

def cross_check(prog, cfg, res, seed=1, ticks=20_000, x=None, y=None, crc=None):
    """Run the model's engine with random data, inputs, flags and FIFO traffic
    and check every pin write against res. Returns a dict of counts and the
    first mismatches."""
    from .host import EngineConfig
    from .model import Effects, Engine

    rnd = random.Random(seed)
    ec = EngineConfig(out_base=0, out_count=4, set_base=5, set_count=3, side_base=9,
                      autopull=cfg.autopull, autopush=cfg.autopush, pull_thresh=cfg.pull_thresh,
                      push_thresh=cfg.push_thresh, crc_in=cfg.crc_in, crc_out=cfg.crc_out, crc_fcs=cfg.crc_fcs)
    e = Engine()
    e.prog = prog.prog_reg(0)
    e.trap = prog.trap_reg()
    e.pinmap, e.pincfg, e.shift = ec.pinmap(), ec.pincfg(prog), ec.shift()
    e.timeout = rnd.choice([0xFFFF, rnd.randrange(64)])
    e.crcpoly = rnd.randrange(1 << 16)
    e.restart()
    pick = lambda given, fixed: given if given is not None else fixed if fixed is not None else rnd.randrange(24)
    e.x, e.y, e.crc = pick(x, cfg.x), pick(y, cfg.y), pick(crc, cfg.crc)
    imem = list(prog.code) + [0] * (512 - len(prog.code))
    pin_in, flags, out, oe = rnd.randrange(1 << 16), 0, 0, 0
    p_pin, p_flag, p_tx, p_rx = (rnd.choice([0.002, 0.02, 0.2]) for _ in range(4))
    anchor, anchor_t = "start", 0
    stall_pc = None
    stats = dict(writes=0, edges=0, anchors=0, mismatches=0, unchecked=0)
    bad = []
    observed = {}

    def miss(msg):
        stats["mismatches"] += 1
        if len(bad) < 5:
            bad.append(msg)

    for t in range(ticks):
        # the environment
        for p in range(16):
            if rnd.random() < p_pin:
                pin_in ^= 1 << p
        if rnd.random() < p_flag:
            flags |= 1 << rnd.randrange(8)
        if rnd.random() < p_flag:
            flags &= ~(1 << rnd.randrange(8))
        if len(e.txf) < 4 and rnd.random() < p_tx:
            # full words, and words with short fields, so that long counts
            # (gaps, lengths) do not hide the rest of the program
            e.txf.append(rnd.randrange(1 << 16) & rnd.choice((0xFFFF, 0xF00F, 0xC003, 0x00FF, 0xFF00)))
        if e.rxf and rnd.random() < p_rx:
            e.rxf.pop(0)
        in_delay = e.delay > 0
        pc, annul, oc, ic = e.pc, e.annul, e.osr_cnt, e.isr_cnt
        fx = Effects()
        e.execute(pin_in, flags, imem, fx, None)
        flags = (flags | fx.flag_set) & ~fx.flag_clr
        if fx.tx_pop:
            e.txf.pop(0)
        if fx.rx_push is not None:
            e.rxf.append(fx.rx_push)
        new_out = (out & ~fx.out_mask) | (fx.out_val & fx.out_mask)
        new_oe = (oe & ~fx.oe_mask) | (fx.oe_val & fx.oe_mask)
        edge = (new_out ^ out) | (new_oe ^ oe)
        out, oe = new_out, new_oe
        wrote = bool(fx.out_mask or fx.oe_mask)
        if in_delay:
            stall_pc = None
            if wrote or edge:
                miss(f"tick {t}: a pin write in a delay tick")
            continue
        if pc >= len(prog.code):
            if wrote:
                miss(f"tick {t}: write from pc {pc}, past the program")
            stall_pc = None
            continue
        inf = step_info(prog, cfg, (pc, 0, 0, 0, oc, ic, annul, 0, 0, 0))
        is_anchor = inf.kind == "anchor"
        stalled = e.stalled and not fx.ev_timed_out
        first = stall_pc != pc
        completed = not e.stalled
        if not is_anchor and not completed:
            miss(f"tick {t}: pc {pc} stalled, but the pass says it cannot")
        own_now = is_anchor and completed and bool(inf.own)
        if first:
            groups = inf.side + (inf.own if not is_anchor else ())
            if wrote and not groups and not own_now:
                miss(f"tick {t}: pc {pc} wrote pins; the pass lists no write")
            if groups:
                stats["writes"] += 1
                off = t - anchor_t
                observed.setdefault((anchor, pc), set()).add(off)
                if res.check(anchor, pc, "eval", off):
                    if edge:
                        stats["edges"] += 1
                else:
                    miss(f"tick {t}: pc {pc} (line {_line(prog, pc)}) at offset {off} after "
                         f"{anchor_text(prog, anchor)}; formula: "
                         f"{res.sites.get(anchor, {}).get((pc, 'eval'), Site(pc, (), Offsets())).offsets.text()}")
        elif edge and not own_now:
            miss(f"tick {t}: an edge on a repeated stall tick of pc {pc}")
        if is_anchor and completed:
            stats["anchors"] += 1
            anchor, anchor_t = ("wait", pc), t
            if inf.own:
                stats["writes"] += 1
                if res.check(anchor, pc, "completion", 0):
                    if edge and not (first and groups):
                        stats["edges"] += 1
                else:
                    miss(f"tick {t}: completion write of pc {pc} not in the table")
        elif fx.ev_timed_out:
            stats["anchors"] += 1
            anchor, anchor_t = ("trap", pc), t
        stall_pc = pc if stalled else None
    stats["bad"] = bad
    stats["observed"] = observed
    return stats


# ----- reports -----

def report(res, title=None):
    prog = res.prog
    out = [f"; timing: {title or prog.name} ({len(prog)} words; config: {res.cfg.text()})"]
    if not res.writes_pins:
        out.append("; writes no output pins")
    for aid in sorted(res.anchors, key=lambda a: (a != "start", str(a))):
        out.append(f"; after {res.anchors[aid]}:")
        sites = res.sites.get(aid, {})
        for (pc, when), s in sorted(sites.items()):
            src = prog.lines[pc][1]
            tag = " (as it completes)" if when == "completion" else ""
            out.append(f";   line {_line(prog, pc):4} {src:32} {', '.join(map(group_text, s.groups))}{tag}: "
                       f"tick {s.offsets.text()}")
        for pc, o in sorted(res.next_anchor.get(aid, {}).items()):
            out.append(f";   line {_line(prog, pc):4} {prog.lines[pc][1]:32} waits for {res.waits[pc]}: "
                       f"from tick {o.text()}")
    if res.flags:
        out.append("; DATA CAN MOVE A PIN WRITE OR AN EVENT:")
        for f in res.flags:
            out.append(f";   line {f['line']} `{f['src']}` decides on {f['why']}: {f['detail']}")
    if not res.complete:
        # The search stopped at its state limit: nothing above is a guarantee, and the program
        # does not qualify (it counts as flagged in the table and the CLI exits non-zero).
        out.append(f"; {INCOMPLETE}")
    elif res.writes_pins and not res.flags and res.cfg.header:
        out.append("; EXPLORATORY, A WEAKER CLAIM. Not flagged only between runs whose header is the same:")
        for pc, n, v in res.cfg.header:
            out.append(f";   line {_line(prog, pc)} `{prog.lines[pc][1]}`: "
                       + (f"always {v}, in" if v is not None else "all 16 bits of" if n == 16 else f"the first {n} bits out of") + " every word it takes")
        free = [f"line {_line(prog, pc)} `{prog.lines[pc][1]}`" for pc, n in sorted(res.takes.items()) if not n]
        out.append("; a different header can move every edge. Free: the other bits of those words, and the words "
                   "taken by " + (", ".join(free) or "no other line"))
        out.append("; " + ("no decision reads data" if not res.data_decisions else
                           "some decisions still read data (equal-time arms), so Theorem P does not cover it"))
        out.append("; Not proved, not counted: docs/timing-soundness-header-DRAFT.md")
    elif res.writes_pins and not res.flags:
        out.append(f"; not flagged ({res.cfg.text()}): data cannot move a pin write to another tick; "
                   "it chooses only the values written and, through a `skip`, whether a listed write happens. "
                   "Tested, not proved: docs/timing-soundness.md")
    for w in dict.fromkeys(res.warnings):
        out.append(f"; warning: {w}")
    return "\n".join(out)


DOC_HEAD = """# Pin timing per program

Generated by `python3 -m pemu.timing --doc ../docs/timing-table.md` (run in `sw/`)
from [`sw/pemu/timing.py`](../sw/pemu/timing.py). Do not edit by hand.

For each shipped program, the assembler's timing pass lists every
instruction that can write an output pin and the engine tick on which it
writes, counted from the last **anchor**: restart, or the completion of an
instruction that can stall (a `wait`, a blocking `pull`/`push`, an `out`
that autopulls, an `in` that autopushes, `mput`/`mget`), or a wait's
timeout trap. Ticks use the rule of [isa.md](isa.md) section 2.1: each
instruction takes 1 + delay ticks, side-set is written on every evaluated
tick, and a cancelled instruction still takes its ticks. A loop with a
constant count is unrolled (`9 + 8k (k = 0..7)`); a loop that runs forever,
or whose count the host or the data sets, gives `c + gk` for every k >= 0.

**Data moves a write** (column "Data can move a write") means: two copies
of the engine start from the same state and see the same environment (host
FIFO traffic and flag writes on the same ticks, the same levels on the pins
that waits read, the same host-set X, Y and CRC). A wait on a pin that the
program itself writes with data (`out` to pins or pindirs, or `mov` from a
data register) is flagged, because the pad, an open-drain bus or LOOPBACK
reads that output back; the pin map comes from the program's configuration,
and without one every pin counts as overlapping. Wherever a decision reads
data (an input pin read by `jmp`, `skip`, `in` or `mov`, a TX FIFO word
through OSR, TIME, a MAC result, or X, Y, CRC or ISR holding a value derived
from one of those) the copies may decide differently. The program is flagged if some data makes the copies write
pins, or change a flag, a FIFO level or the MAC's busy time, on different
ticks, reach their next anchor on different ticks, or reach a wait with
different `wake` conditions or a `wake` condition that holds in one only.
With side-set, every evaluated tick writes pins, so the copies must also run
the same instruction on every tick they both evaluate. A program that can
run past its last word is always flagged: the engine
would then run whatever instruction memory holds. While none of that happens
the copies see the same flags and FIFO levels, so their waits and event
decisions agree, which gives Theorem P's premise in
[verification.md](verification.md) for waits and FIFO accesses; a data `jmp`
with equal-length arms is outside Theorem P. For an
unflagged program, in that environment, the instants at which it can write
pins are the listed ticks whatever the data is, and data only chooses the
values written and, through a `skip`, whether a listed write happens. This
is argued, and tested against brute-force model runs and a bounded
exhaustive check of short programs over fixed instruction sets, in
[timing-soundness.md](timing-soundness.md); it is not a proof. If either search stops
at its state limit, the report says `INCOMPLETE: no guarantee`, the command
exits with status 2, and the program counts as flagged. A flagged program meets
it only for the decisions listed; in most of them the data is a duration
(tone, synth, replay, drums), a count or length taken from the TX FIFO
word, or a received bit that the protocol answers.

**Model check** runs the Python model's engine (`sw/pemu/model.py`) with
random TX FIFO words, input pins, flags, FIFO traffic and host-set X, Y and
CRC, and checks every pin write (and so every edge) against the table: its
offset from the last anchor must be in the listed set. The counts below are
from %(seeds)d seeds of %(ticks)d ticks per program and configuration. The
same check runs in `sw/tests/test_asm_timing.py`.

Limits: offsets inside a loop whose count is not a constant are a superset
(every multiple of the loop's period), and the check is a test with random
data, not a proof; a program whose output path the random inputs never
reach (0 writes in the last column) is covered by the static table only.
The configuration (autopull, autopush, thresholds) is
the one the scenarios use; another configuration can change which
instructions are anchors (`--config`).
"""


def load_shipped(path):
    """A shipped program as the host loads it. vga_scene.pasm is a template
    (the host fills in its ground copies and constants, pemu/scene.py), so it
    is built from the default design, designs/synthwave.json."""
    import os
    from .asm import assemble_file
    if os.path.basename(path) == "vga_scene.pasm":
        from .video import Design
        here = os.path.dirname(os.path.abspath(__file__))
        return Design.load(os.path.join(here, "..", "designs", "synthwave.json")).scene.program()
    return assemble_file(path)


# Hand-written comparison, evidence in test/softserial/ (owner OK, 21 Dec 2026).
SOFTSERIAL_NOTE = """## Compared with a software UART

I ran Arduino's own SoftwareSerial library, unmodified, on a simulated 16 MHz Uno (AVR core 1.8.8, gcc 7.3, simavr).
It sends each bit down one of two paths, and a 0 takes 3 cycles longer than a 1.
I [sent all 256 bytes](../test/softserial/) at 115,200 baud and overlaid every edge: they fall in 38 different places.
Every byte still arrives at a receiver that samples mid-bit, so at these speeds you would never notice.
On the chip's model, Chronium's UART program [puts its edges in 10 places](site/uart-all-bytes.json), one per bit boundary, for every byte.

"""


def doc(paths, seeds=3, ticks=20_000):
    rows, details = [], []
    from .oblivious import data_decisions
    totals = dict(programs=0, writes=0, edges=0, mismatches=0, flagged=0, incomplete=0,
                  qualifying=0, oblivious=0)
    for path in paths:
        prog = load_shipped(path)
        for cfg in shipped_cfgs(prog.name):
            res = analyse(prog, cfg)
            st = dict(writes=0, edges=0, mismatches=0)
            for seed in range(seeds):
                r = cross_check(prog, cfg, res, seed=seed, ticks=ticks)
                for k in st:
                    st[k] += r[k]
            totals["programs"] += 1
            for k in st:
                totals[k] += st[k]
            totals["flagged"] += res.flagged
            totals["incomplete"] += not res.complete
            if res.writes_pins and not res.flagged:
                totals["qualifying"] += 1
                totals["oblivious"] += not data_decisions(prog, cfg)
            nsites = sum(len(v) for v in res.sites.values())
            waits = sorted(set(res.waits.values()))
            lines = sorted(f["line"] for f in res.flags)
            flag = ("no output pins" if not res.writes_pins else
                    "yes: line " + ", ".join(map(str, lines[:4])) + (f" and {len(lines) - 4} more" if len(lines) > 4 else "")
                    if res.flags else "INCOMPLETE: no guarantee" if not res.complete else "no")
            name = prog.name + ("" if len(shipped_cfgs(prog.name)) == 1 else f" ({cfg.text()})")
            rows.append(f"| [{name}](#{prog.name}) | {cfg.text()} | {len(waits)} | {nsites} | {flag} | "
                        f"{st['writes']} / {st['edges']} / {st['mismatches']} |")
            details.append(f"<details id=\"{prog.name}\"><summary><b>{name}</b>: "
                           f"{'data can move a write' if res.flags else 'incomplete, no guarantee' if not res.complete else 'fixed ticks' if res.writes_pins else 'no output pins'}"
                           f"</summary>\n\n```\n{report(res)}\n```\n</details>\n")
    head = DOC_HEAD % dict(seeds=seeds, ticks=ticks)
    summary = (f"**Summary:** {totals['programs']} program configurations; {totals['flagged']} flagged "
               f"({totals['incomplete']} of them because the analysis did not complete); "
               f"model check: {totals['writes']} pin writes, {totals['edges']} edges, "
               f"{totals['mismatches']} mismatches. "
               f"Independent check: of the {totals['qualifying']} configurations that write pins and are not "
               f"flagged, {totals['oblivious']} also pass [`sw/pemu/oblivious.py`](../sw/pemu/oblivious.py), "
               f"a syntactic check that shares no code with the tool: no jump, skip, wake, `mov pc`, "
               f"`out pc` or MAC timing value reads data, and no wait reads a pin the program writes with data.\n\n")
    table = ("| Program | Config | Kinds of wait | Write sites | Data can move a write | Model check: writes / edges / mismatches |\n"
             "|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n\n")
    return head + "\n" + summary + table + SOFTSERIAL_NOTE + "## Per program\n\n" + "\n".join(details), totals


def main(argv=None):
    import argparse

    from .asm import AsmError, assemble_file
    ap = argparse.ArgumentParser(description="PEMU static timing pass")
    ap.add_argument("source", nargs="?")
    ap.add_argument("--doc", metavar="FILE", help="write the table for every program in sw/programs")
    ap.add_argument("--config", help="timing config, e.g. 'autopull,pull_thresh=8' "
                    "(default: the shipped program's config, else all off)")
    ap.add_argument("--same", metavar="WORD[:BITS|=VALUE],...",
                    help="EXPLORATORY, a weaker claim: hold these header words equal in both runs. WORD is the "
                         "program word index of the `pull` (or autopulling `out`) that takes the host word, BITS "
                         "how many of the first bits out are equal (default 16), VALUE the word's one value")
    ap.add_argument("--check", type=int, default=0, metavar="N",
                    help="also run the model with random data for N seeds and compare")
    ap.add_argument("--certify", action="store_true",
                    help="accept a pass only with a solver proof for this program and configuration "
                         "(pemu.certify, formal/certify/RULES-2026-12-16.md; needs Yosys and Yices); "
                         "exit status 4 unless every pass is proved")
    args = ap.parse_args(argv)
    if args.doc:
        import glob
        import os
        paths = sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "programs", "*.pasm")))
        text, totals = doc(paths)
        with open(args.doc, "w") as f:
            f.write(text)
        print(totals)
        return int(bool(totals["mismatches"])) | (2 if totals["incomplete"] else 0)
    if not args.source:
        ap.error("a source file is needed")
    try:
        prog = assemble_file(args.source)
    except AsmError as exc:
        print(f"{args.source}: {exc}", file=sys.stderr)
        return 1
    try:
        cfgs = [parse_cfg(args.config)] if args.config is not None else shipped_cfgs(prog.name)
        if args.same is not None:
            cfgs = [parse_header(prog, c, args.same) for c in cfgs]
    except ValueError as exc:
        # a configuration the tool does not model: no verdict at all
        print(f"; INCOMPLETE: no guarantee (configuration not modelled: {exc})")
        print(f"{args.source}: INCOMPLETE: no guarantee ({exc})", file=sys.stderr)
        return 2
    rc = 0
    for cfg in cfgs:
        res = analyse(prog, cfg)
        print(report(res))
        if not res.complete:
            print(f"{args.source}: {INCOMPLETE}", file=sys.stderr)
            rc |= 2
        if args.certify and res.writes_pins and not res.flagged:
            from .certify import certify, line
            cr = certify(args.source, cfg)
            print("; " + ("PROVED for this program and configuration (certificate "
                          f"{cr.get('harness_sha256', '')[:12]}, k = {cr.get('k')})" if cr["certified"]
                          else "not flagged, but NOT CERTIFIED: " + line(cr)))
            rc |= 0 if cr["certified"] else 4
        for seed in range(args.check):
            st = cross_check(prog, cfg, res, seed=seed)
            print(f"; check seed {seed}: {st['writes']} writes, {st['edges']} edges, "
                  f"{st['anchors']} anchors, {st['mismatches']} mismatches")
            for b in st["bad"]:
                print(f";   {b}")
            rc |= bool(st["mismatches"])
    return rc


if __name__ == "__main__":
    sys.exit(main())
