#!/usr/bin/env python3
"""Differential fuzzing of the static timing pass (docs/fuzz-timing.md).

For each seeded case (one to three engines, random but valid programs, random
configuration, host traffic over SPI, DMA channels, input pins):

  (a) the timing pass (`pemu.timing.analyse`, what `python3 -m pemu.asm
      --timing` prints) gives, per engine, the ticks after each anchor on
      which each instruction can write a pin, and whether data can move a
      write (fixed / flagged / no output pins);
  (b) the Python model (pemu.model.Core) runs the case clock by clock; every
      pin edge is attributed to the engine that wrote the pin and checked
      against that engine's table;
  (c) the chip (RTL, or the gate-level netlist) runs the same input rows in
      Icarus (tb_fuzz.v); its pads must equal the model's in both halves of
      every clock;
  (d) pair runs: the case again with different data (TX FIFO words, packet
      RAM words, input pins that no WAIT reads) and the same events. Until
      the first clock where the event state (flags, FIFO levels, MAC busy)
      differs, every engine the pass marks fixed must write the same pins on
      the same clocks and complete its waits on the same clocks.

    python3 test/fuzz_timing/fuzz_timing.py --first 1 --count 50 --out res     # model only
    python3 test/fuzz_timing/fuzz_timing.py --first 1 --count 50 --out res --sim rtl
    python3 test/fuzz_timing/fuzz_timing.py --replay res/fail-17.json --sim rtl
"""

import argparse
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "sw"))

from pemu import asm, host, model as m, timing  # noqa: E402

RESET_ROWS = 4
FRAME = 208           # clocks per single-word SPI frame (test/fuzz_programs.py)
CS, SCK, MOSI = 12, 13, 14   # input pin numbers of the SPI host (ui_in[4:6])
FREE_PINS = [p for p in range(16) if p not in (CS, SCK, MOSI)]
COND_TEXT = ["x<y", "x==y", "xneg", "xodd", "txdata", "rxfull", "pin", "osre"]
COND_TEXT += [f"flag {i}" for i in range(8)]


# ----------------------------------------------------------------- programs

def side(rng, sc):
    return f" side {rng.randrange(1 << sc)}" if sc else ""


def delay(rng, sc):
    mx = (1 << (5 - sc)) - 1
    r = rng.random()
    if r < 0.55:
        return ""
    if r < 0.85:
        return f" [{rng.randrange(1, min(mx, 3) + 1)}]"
    return f" [{rng.randrange(mx + 1)}]"


def cond(rng):
    c = rng.choice(COND_TEXT)
    return ("!" if rng.random() < 0.3 else "") + c


def plain(rng, n_labels, padded, mac):
    """One instruction, every kind the ISA has (no jump: jumps take labels)."""
    k = rng.choice(["wait", "wait", "in", "out", "out", "push", "pull", "pull", "mov", "mov",
                    "set", "set", "flag", "skip", "wake", "nop", "mac", "mac", "page"])
    if k == "wait":
        src = rng.choice(["gpio", "pin", "flag", "edge"])
        idx = rng.randrange(8 if src in ("flag", "edge") else 16)
        pol = rng.choice(["0", "1"] + (["any"] if src == "edge" else []))
        return f"wait {pol} {src} {idx}" + (" timeout" if rng.random() < 0.35 else "")
    if k == "in":
        return f"in {rng.choice(list(asm.SOURCES))}, {rng.randrange(1, 17)}"
    if k == "out":
        dsts = ["pins", "pins", "x", "y", "null", "pindirs", "isr"] + (["pc"] if padded else [])
        d = rng.choice(dsts)
        return f"out {d}, {rng.randrange(1, 7) if d == 'pc' else rng.randrange(1, 17)}"
    if k == "push":
        return "push" + rng.choice(["", " iffull", " noblock", " iffull noblock"])
    if k == "pull":
        return "pull" + rng.choice(["", " ifempty", " noblock", " ifempty noblock"])
    if k == "mov":
        dst = rng.choice(["pins", "pins", "x", "y", "crc", "pindirs", "isr", "osr"] + (["pc"] if padded else []))
        src = rng.choice(list(asm.SOURCES))
        r = rng.random()
        if dst == "pins" and r < 0.2:
            return f"mov pins, {src} late"
        if dst in ("x", "y") and r < 0.35:
            return f"mov {dst}, {dst} + {src}"
        if dst == "crc" and r < 0.1:
            return "mov crc, crcswap"
        return f"mov {dst}, {rng.choice(['', '', '~', '::'])}{src}"
    if k == "set":
        return f"set {rng.choice(['pins', 'pins', 'x', 'y', 'pindirs'])}, {rng.randrange(32)}"
    if k == "flag":
        return f"{rng.choice(['set', 'clr'])} flag, {rng.randrange(8)}"
    if k == "skip":
        return f"skip {cond(rng)}"
    if k == "wake":
        return f"wake {cond(rng)}"
    if k == "mac" and mac:
        if rng.random() < 0.6:
            return f"mput mac.{rng.choice(list(asm.MAC_CMDS))}, {rng.choice(list(asm.MPUT_SRCS))}"
        return f"mget {rng.choice(list(asm.MGET_DSTS))}, mac.{rng.choice(list(asm.MAC_RESULTS))}"
    if k == "page":
        return "page 0"
    return "nop"


def gen_program(rng, style):
    """A program as a list of [label or None, instruction text] (no side/delay
    yet: decorate() adds them). style 'const' keeps loops and decisions on
    constants and events; 'data' reads data freely; 'mixed' both."""
    sc = rng.choice([0, 0, 1, 1, 2, 3])
    mac = rng.random() < 0.4
    padded = style != "const" and rng.random() < 0.15   # computed jumps: fill the page
    body = []
    nlab = [0]

    def lab():
        nlab[0] += 1
        return f"L{nlab[0]}"

    def block():
        r = rng.random()
        if r < 0.22:   # constant loop: set x|y, k / body / jmp x--|y--
            reg = rng.choice(["x", "y"])
            k = rng.randrange(0, 6)
            L = lab()
            inner = [plain_c(rng) for _ in range(rng.randrange(1, 4))]
            return [[None, f"set {reg}, {k}"], [L, inner[0]]] + [[None, i] for i in inner[1:]] + \
                   [[None, f"jmp {reg}--, {L}"]]
        if r < 0.32 and style != "const":   # data-set loop count
            reg = rng.choice(["x", "y"])
            L = lab()
            src = rng.choice([f"out {reg}, {rng.randrange(1, 4)}", f"mov {reg}, pins", f"in pins, 2\nmov {reg}, isr"])
            pre = [[None, s] for s in src.split("\n")]
            return pre + [[L, plain_c(rng)], [None, f"jmp {reg}--, {L}"]]
        if r < 0.42:   # forward branch over a few instructions
            c = rng.choice(["", "!x", "x--", "!y", "y--", "x!=y", "pin", "!osre"] if style != "const"
                           else ["", "!x", "x--", "!y", "y--", "x!=y", "!osre"])
            L = lab()
            skipped = [[None, plain_c(rng)] for _ in range(rng.randrange(1, 3))]
            return [[None, f"jmp {c + ', ' if c else ''}{L}"]] + skipped + [[L, plain_c(rng)]]
        if r < 0.5:    # skip + one instruction
            return [[None, f"skip {cond(rng) if style != 'const' else rng.choice(COND_TEXT[4:6] + COND_TEXT[7:])}"],
                    [None, plain_c(rng)]]
        if r < 0.56:   # FIFO: pull / out pins
            return [[None, rng.choice(["pull", "pull noblock", "pull ifempty"])],
                    [None, f"out pins, {rng.randrange(1, 5)}"]]
        if r < 0.62:
            return [[None, f"in pins, {rng.randrange(1, 9)}"], [None, rng.choice(["push", "push iffull", "push noblock"])]]
        return [[None, plain_c(rng)]]

    def plain_c(rng):
        while True:
            t = plain(rng, nlab[0], padded, mac)
            if style == "const" and re.search(r"(mov|out) (x|y|pc)|mov (x|y), .*\+|out pc|mov pc|skip !?(x|pin)|"
                                              r"wake !?(x|pin)", t):
                continue
            return t

    for _ in range(rng.randrange(2, 9)):
        body += block()
    # back edges and jumps anywhere, so loops on data, constants and events appear
    labels = [i for i, (l, _) in enumerate(body) if l]
    for _ in range(rng.randrange(0, 3)):
        i = rng.randrange(len(body))
        if body[i][0] is None:
            body[i][0] = lab()
        c = rng.choice(["", "", "", "!osre", "!osre", "x--", "y--"] + (["pin", "!x", "x!=y"] if style != "const" else []))
        body.insert(rng.randrange(len(body) + 1), [None, f"jmp {c + ', ' if c else ''}{body[i][0]}"])
    labels = [l for l, _ in body if l]
    trap = rng.choice(labels) if labels and rng.random() < 0.7 else None
    if padded:
        while len(body) < 64:
            body.append([None, "jmp 0" if rng.random() < 0.5 else plain(rng, 0, False, False)])
        body = body[:64]
    decorated = []
    for l, t in body:
        decorated.append([l, t + delay(rng, sc) + side(rng, sc)])
    wrap = None
    if rng.random() < 0.3 and len(decorated) > 2:
        a = rng.randrange(len(decorated) - 1)
        wrap = (a, rng.randrange(a, len(decorated)))
        if wrap[1] < len(decorated) - 1 and len(decorated) < 64:
            # the words after .wrap must not fall off the end of the program
            decorated.append([None, "jmp 0" + delay(rng, sc) + side(rng, sc)])
    return dict(side=sc, pindirs=rng.random() < 0.25, lines=decorated, trap=trap, wrap=wrap)


def source(p):
    out = [".program fuzz", f".side_set {p['side']}" + (" pindirs" if p["pindirs"] else "")]
    if p.get("trap"):
        out.append(f".trap {p['trap']}")
    for i, (l, t) in enumerate(p["lines"]):
        if p.get("wrap") and i == p["wrap"][0]:
            out.append(".wrap_target")
        out.append((f"{l}: " if l else "") + t)
        if p.get("wrap") and i == p["wrap"][1]:
            out.append(".wrap")
    return "\n".join(out) + "\n"


def assemble(p):
    return asm.assemble(source(p), name="fuzz")


# ----------------------------------------------------------------- cases

def gen_case(seed, clocks):
    rng = random.Random(f"fuzz-timing-{seed}")
    n = rng.choice([1, 1, 2, 3, 3])
    which = sorted(rng.sample(range(m.ENGINES), n))
    style = rng.choice(["const", "const", "mixed", "data"])
    engines = {}
    for i in which:
        while True:
            p = gen_program(rng, style if rng.random() < 0.8 else rng.choice(["const", "data"]))
            try:
                prog = assemble(p)
            except asm.AsmError:
                continue
            if 0 < len(prog) <= 64:
                break
        b = 5 * i
        ob = rng.randrange(5)
        sb = rng.randrange(5)
        db = rng.randrange(5 - min(p["side"], 4)) if p["side"] else rng.randrange(5)
        cfg = dict(
            clkdiv=rng.choice([0, 0, 0, 0, 1, 2, 3]),
            out_base=b + ob, out_count=rng.randrange(1, 6 - ob),
            set_base=b + sb, set_count=rng.randrange(0, 6 - sb),
            side_base=b + db, in_base=rng.randrange(16), jmp_pin=rng.randrange(16),
            in_right=rng.random() < 0.5, out_right=rng.random() < 0.5,
            autopush=rng.random() < 0.35, autopull=rng.random() < 0.35,
            push_thresh=rng.choice([16, 16, rng.randrange(1, 17)]),
            pull_thresh=rng.choice([16, 16, rng.randrange(1, 17)]),
            crc_in=rng.random() < 0.2, crc_out=rng.random() < 0.2,
            crc_poly=rng.getrandbits(16), crc_init=rng.getrandbits(16),
            timeout=rng.choice([0xFFFF, rng.randrange(1, 64)]),
            x=rng.randrange(12), y=rng.randrange(12))
        engines[str(i)] = dict(prog=p, cfg=cfg, tell=rng.random() < 0.5)  # tell: give the pass X, Y, CRC
    # host traffic after the start: TX words, RX reads, flag set/clear
    traffic = []
    t = 0
    p_gap = rng.choice([0, 50, 400])
    while t < clocks - FRAME:
        t += rng.randrange(0, p_gap + 1) if p_gap else 0
        r = rng.random()
        e = rng.choice(which)
        if r < 0.55:
            traffic.append(["tx", e])
        elif r < 0.8:
            traffic.append(["rx", e])
        elif r < 0.9:
            traffic.append(["flag_set", rng.getrandbits(8) & rng.getrandbits(8)])
        else:
            traffic.append(["flag_clr", rng.getrandbits(8)])
        traffic[-1].append(t)
        t += FRAME + (8 if traffic[-1][0] == "tx" and e == 2 else 0)
    dma = {}
    for i in which:
        if rng.random() < 0.3:
            dma[str(i)] = dict(addr=rng.randrange(0, 900), count=rng.choice([rng.randrange(1, 40), m.DMA_FOREVER]),
                               rx=rng.random() < 0.4)
    return dict(seed=seed, clocks=clocks, engines=engines, traffic=traffic, dma=dma,
                mac_owner=rng.choice(which), loopback=rng.random() < 0.1,
                p_pin=rng.choice([0.0005, 0.005, 0.05]), ram_words=48)


def engine_config(e):
    c = dict(e["cfg"])
    return host.EngineConfig(**c)


def tool_cfg(e):
    c = e["cfg"]
    kw = dict(autopull=c["autopull"], autopush=c["autopush"], pull_thresh=c["pull_thresh"],
              push_thresh=c["push_thresh"], crc_in=c["crc_in"], crc_out=c["crc_out"])
    if e["tell"]:
        kw.update(x=c["x"], y=c["y"], crc=c["crc_init"])
    return timing.Cfg(**kw)


def setup_writes(case, variant):
    rd = random.Random(f"data-{case['seed']}-{variant}")
    writes = []
    for k, e in sorted(case["engines"].items()):
        i = int(k)
        p = assemble(e["prog"])
        writes += host.load_writes(i, p)
        writes += host.banked(i, host._config_writes(i, p, 0, engine_config(e)))
    # packet RAM: the words the DMA channels reach, data (differs per variant)
    for k, d in sorted(case["dma"].items()):
        if not d["rx"]:
            writes += [(m.A_RAM_ADDR, d["addr"])] + [(m.A_RAM_DATA, rd.getrandbits(16)) for _ in range(case["ram_words"])]
    for k, d in sorted(case["dma"].items()):
        i = int(k)
        reg = m.A_DMA0_ADDR + 2 * (i % 2)
        cnt = d["count"] if d["count"] == m.DMA_FOREVER else min(d["count"], case["ram_words"])
        writes += host.banked(i, [(reg, int(d["rx"]) << 15 | d["addr"]), (reg + 1, cnt)])
    writes += [(m.A_MAC_CTRL, 4 | case["mac_owner"])]
    mask = sum(1 << int(k) for k in case["engines"])
    return writes + host.start_writes(mask, case["loopback"])


def runtime_frames(case, variant):
    """(start offset after the start writes, addr, data, read) of every host frame."""
    rd = random.Random(f"tx-{case['seed']}-{variant}")
    out = []
    for item in case["traffic"]:
        kind, arg, t = item
        if kind == "tx":
            e = int(arg)
            word = rd.getrandbits(16) & rd.choice((0xFFFF, 0x00FF, 0x0F0F, 0x0003, 0x8001))
            if e >= 2:
                out += [(t, m.A_BANK, 1, False), (t + FRAME, 0x4F, word, False), (t + 2 * FRAME, m.A_BANK, 0, False)]
            else:
                out.append((t, 0x40 + 16 * e + m.R_FIFO, word, False))
        elif kind == "rx":
            e = int(arg)
            if e >= 2:
                out += [(t, m.A_BANK, 1, False), (t + FRAME, 0x4F, 0, True), (t + 2 * FRAME, m.A_BANK, 0, False)]
            else:
                out.append((t, 0x40 + 16 * e + m.R_FIFO, 0, True))
        elif kind == "flag_set":
            out.append((t, m.A_FLAG_SET, arg, False))
        else:
            out.append((t, m.A_FLAG_CLR, arg, False))
    # frames must not overlap (the BANK triples are longer): push later ones on
    fixed, nxt = [], 0
    for t, a, d, r in out:
        t = max(t, nxt)
        fixed.append((t, a, d, r))
        nxt = t + FRAME
    return fixed


def event_pins(case):
    """Input pins a WAIT (or a WAKE on `pin`) reads: kept equal in pair runs
    (the SPI pins carry the host's data words, so a wait on MOSI can differ)."""
    pins = set()
    for e in case["engines"].values():
        c = e["cfg"]
        for w in assemble(e["prog"]).code:
            op = w >> 13
            if op == asm.OP_WAIT:
                src, idx = (w >> 5) & 3, w & 15
                if src == 0:
                    pins.add(idx)
                elif src == 1:
                    pins.add((c["in_base"] + idx) & 15)
                elif src == 3:
                    pins.add((c["in_base"] + (idx & 7)) & 15)
            elif op == asm.OP_SET and (w >> 5) & 7 == asm.SET_WAKE and w & 15 == 6:
                pins.add(c["jmp_pin"])
    if case["loopback"]:
        pins |= set(range(8))
    return pins


def stimulus(case, variant=0):
    """Per-clock input rows (rst_n, ui_in, uio_in) and the host bus events
    (the SPI slave's strobes, timed as test/fuzz_programs.py does)."""
    frames = [(None, a, d, False) for a, d in setup_writes(case, variant)]
    setup_n = len(frames)
    run = runtime_frames(case, variant)
    keep = event_pins(case)
    rows = [(0, 1 << CS)] * RESET_ROWS
    events = {}
    spi = []    # per clock: (cs, sck, mosi) bits as pins 12..14

    def frame(addr, data, read):
        base = len(spi)
        bits = [1 << CS] * 8
        word = (int(read) << 23) | (addr << 16) | data
        for bit in range(23, -1, -1):
            v = ((word >> bit) & 1) << MOSI
            bits += [v] * 4 + [v | 1 << SCK] * 4
        bits += [0] * 4 + [1 << CS] * 4
        spi.extend(bits)
        b = RESET_ROWS + base
        events[b + 196 + (2 if read else 3)] = (4 if read else 1, addr, data, False)
        if read:
            for off, trailing in ((72, False), (200, True)):
                events[b + off + 1] = (8, addr, 0, trailing)
                events[b + off + 2] = (2, addr, 0, trailing)

    for _, a, d, r in frames:
        frame(a, d, r)
    start = RESET_ROWS + len(spi)
    for t, a, d, r in run:
        while len(spi) - (start - RESET_ROWS) < t:
            spi.append(1 << CS)
        frame(a, d, r)
    total = start + case["clocks"]
    while RESET_ROWS + len(spi) < total:
        spi.append(1 << CS)
    # input pins: the same random stream for event pins in both variants,
    # a per-variant stream for the others (data)
    ev = random.Random(f"pins-{case['seed']}")
    da = random.Random(f"pins-{case['seed']}-{variant}")
    pins = ev.getrandbits(16)
    dpins = da.getrandbits(16)
    p = case["p_pin"]
    for t in range(RESET_ROWS, RESET_ROWS + len(spi)):
        for q in FREE_PINS:
            if ev.random() < p:
                pins ^= 1 << q
            if da.random() < p:
                dpins ^= 1 << q
        v = 0
        for q in FREE_PINS:
            src = pins if q in keep else dpins
            v |= src & (1 << q)
        v |= spi[t - RESET_ROWS]
        rows.append((1, v))
    return rows, events, start, setup_n


# ----------------------------------------------------------------- model

class Tracker:
    """Per engine: the timing pass's table against what the engine does,
    tick by tick (the logic of pemu.timing.cross_check, on the full chip)."""

    def __init__(self, idx, prog, cfg, res, kind):
        self.i, self.prog, self.cfg, self.res = idx, prog, cfg, res
        # the pass makes no claim for these: its table stops at its warning
        self.checked = kind not in ("incomplete", "past end")
        self.anchor, self.anchor_t, self.tick = "start", 0, 0
        self.stall_pc = None
        self.started = False
        self.st = Counter()
        self.bad = []
        self.writes = []     # (clock, pc, out_mask, oe_mask) of every tick that writes pins
        self.anchors = []    # (clock, pc, kind) of every anchor completion

    def miss(self, kind, msg):
        self.st[kind] += 1
        if len(self.bad) < 4:
            self.bad.append(dict(kind=kind, engine=self.i, msg=msg))

    def restart(self):
        self.anchor, self.anchor_t, self.tick, self.stall_pc = "start", 0, 0, None
        self.started = True

    def step(self, clock, pre, e, fx, edge, foreign=0):
        """One tick of this engine: pre = (in_delay, pc, annul, osr_cnt, isr_cnt).
        edge: the pins this tick changed; foreign: of those, pins another
        engine wrote since this engine last did (pins can be shared: an
        `out pins, n` writes n pins from OUT_BASE)."""
        in_delay, pc, annul, oc, ic = pre
        t = self.tick
        self.tick += 1
        wrote = bool(fx.out_mask or fx.oe_mask)
        if wrote:
            self.writes.append((clock, pc, fx.out_mask, fx.oe_mask))
        if edge:
            self.st["edges"] += 1
        res, prog = self.res, self.prog
        if not self.checked:
            return
        if not res.writes_pins:
            if wrote or edge:
                self.miss("edge" if edge else "write", f"clock {clock}: pc {pc} wrote pins; the pass says none")
            return
        if in_delay:
            self.stall_pc = None
            if wrote or edge:
                self.miss("edge" if edge else "write", f"clock {clock}: a pin write in a delay tick")
            return
        if pc >= len(prog.code):
            if wrote:
                self.miss("edge" if edge else "write", f"clock {clock}: write from pc {pc}, past the program")
            self.stall_pc = None
            return
        inf = timing.step_info(prog, self.cfg, (pc, 0, 0, 0, oc, ic, annul, 0, 0))
        is_anchor = inf.kind == "anchor"
        stalled = e.stalled and not fx.ev_timed_out
        first = self.stall_pc != pc
        completed = not e.stalled
        if not is_anchor and not completed:
            self.miss("stall", f"clock {clock}: pc {pc} stalled, but the pass says it cannot")
        own_now = is_anchor and completed and bool(inf.own)
        groups = ()
        if first:
            groups = inf.side + (inf.own if not is_anchor else ())
            if wrote and not groups and not own_now:
                self.miss("edge" if edge else "write", f"clock {clock}: pc {pc} wrote pins; the pass lists no write")
            if groups:
                self.st["writes"] += 1
                off = t - self.anchor_t
                if res.check(self.anchor, pc, "eval", off):
                    if edge:
                        self.st["edges_checked"] += 1
                else:
                    site = res.sites.get(self.anchor, {}).get((pc, "eval"))
                    self.miss("edge" if edge else "write",
                              f"clock {clock}: pc {pc} (line {timing._line(prog, pc)}) writes at offset {off} after "
                              f"{timing.anchor_text(prog, self.anchor)}; table: "
                              f"{site.offsets.text() if site else 'no entry'}")
        elif edge & ~foreign and not own_now:
            self.miss("edge", f"clock {clock}: an edge on a repeated stall tick of pc {pc}")
        if is_anchor and completed:
            self.anchor, self.anchor_t = ("wait", pc), t
            self.anchors.append((clock, pc, "wait"))
            if inf.own:
                self.st["writes"] += 1
                if res.check(self.anchor, pc, "completion", 0):
                    if edge and not (first and groups):
                        self.st["edges_checked"] += 1
                else:
                    self.miss("edge" if edge else "write", f"clock {clock}: completion write of pc {pc} not in the table")
        elif fx.ev_timed_out:
            self.anchor, self.anchor_t = ("trap", pc), t
            self.anchors.append((clock, pc, "trap"))
        self.stall_pc = pc if stalled else None


def cli_config(cfg):
    """The --config text for a timing.Cfg."""
    parts = [f"autopull={int(cfg.autopull)}", f"autopush={int(cfg.autopush)}",
             f"pull_thresh={cfg.pull_thresh}", f"push_thresh={cfg.push_thresh}",
             f"crc_in={int(cfg.crc_in)}", f"crc_out={int(cfg.crc_out)}"]
    parts += [f"{r}={getattr(cfg, r)}" for r in ("x", "y", "crc") if getattr(cfg, r) is not None]
    return ",".join(parts)


def cli_check(case, tools):
    """`python3 -m pemu.asm --timing` prints what analyse_case used."""
    bad = []
    with tempfile.TemporaryDirectory() as d:
        for k, inf in tools.items():
            f = Path(d) / f"e{k}.pasm"
            f.write_text(source(case["engines"][k]["prog"]))
            r = subprocess.run([sys.executable, "-m", "pemu.asm", "--timing", str(f), "--config", cli_config(inf["cfg"])],
                               cwd=ROOT / "sw", capture_output=True, text=True)
            if r.stdout.strip() != timing.report(inf["res"]).strip():
                bad.append(dict(kind="cli", engine=int(k), msg="the --timing output differs from analyse()"))
    return bad


def analyse_case(case):
    out = {}
    for k, e in case["engines"].items():
        prog = assemble(e["prog"])
        cfg = tool_cfg(e)
        t0 = time.monotonic()
        res = timing.analyse(prog, cfg)
        kind = ("incomplete" if not res.complete else
                "past end" if any("past the last word" in w for w in res.warnings) else
                "no pin" if not res.writes_pins else "flagged" if res.flagged else "fixed")
        out[k] = dict(prog=prog, cfg=cfg, res=res, kind=kind, secs=time.monotonic() - t0)
    return out


def run_model(case, rows, events, tools):
    """Clock the model through the rows. Returns the per-clock pad samples
    (from the end of reset), the trackers and the per-clock event state."""
    core = m.Core()
    trackers = {}
    pending = {}

    def hook(i, e):
        orig_exec, orig_restart = e.execute, e.restart

        def execute(pin_in, flags, imem, fx, mac=None):
            pre = (e.delay > 0, e.pc, e.annul, e.osr_cnt, e.isr_cnt)
            orig_exec(pin_in, flags, imem, fx, mac)
            pending[i] = (pre, fx)

        def restart():
            orig_restart()
            if i in trackers:
                trackers[i].restart()
        e.execute, e.restart = execute, restart

    samples = []
    estate = []
    keep = sum(1 << p for p in event_pins(case))
    own_o = {i: 0 for i in range(m.ENGINES)}   # pins whose last writer is engine i
    own_e = {i: 0 for i in range(m.ENGINES)}
    hooked = False
    read_word = 0
    for t, (rst, pins) in enumerate(rows):
        if not rst:
            core.clock(pins >> 8, pins & 255, rst_n=False)
            continue
        if not hooked:
            for k, info in tools.items():
                trackers[int(k)] = Tracker(int(k), info["prog"], info["cfg"], info["res"], info["kind"])
            for i, e in enumerate(core.engines):
                hook(i, e)
            hooked = True
        strobe, addr, wd, trailing = events.get(t, (0, 0, 0, False))
        if trailing and not m.is_port(addr, core.bank):
            addr = (addr + 1) & 127
        if strobe == 8 and addr != m.A_RAM_DATA:
            strobe = 0
        out0, oe0, late0 = core.pin_out, core.pin_oe, core.pin_late
        pending.clear()
        core.clock(pins >> 8, pins & 255, we=strobe & 1, re=strobe & 2, rc=strobe & 4, pre=strobe & 8,
                   addr=addr, wdata=wd)
        dout, doe = core.pin_out ^ out0, core.pin_oe ^ oe0
        # attribute each edge to the last engine that wrote the pin
        later_o = later_e = 0
        owned = {}
        for i in sorted(pending, reverse=True):
            _, fx = pending[i]
            mo = fx.out_mask & ~later_o
            me = fx.oe_mask & ~later_e
            owned[i] = (dout & mo) | (doe & me)
            later_o |= fx.out_mask
            later_e |= fx.oe_mask
        stray = (dout & ~later_o) | (doe & ~later_e)
        foreign = {i: (dout & ~own_o[i]) | (doe & ~own_e[i]) for i in pending}
        for i in sorted(pending):
            _, fx = pending[i]
            for j in own_o:
                if j != i:
                    own_o[j] &= ~fx.out_mask
                    own_e[j] &= ~fx.oe_mask
            own_o[i] |= fx.out_mask
            own_e[i] |= fx.oe_mask
        if stray:
            for tr in trackers.values():
                tr.miss("stray", f"clock {t}: pin edge 0x{stray:04x} that no engine wrote")
                break
        for i, (pre, fx) in pending.items():
            if i in trackers:
                trackers[i].step(t, pre, core.engines[i], fx, owned.get(i, 0), foreign[i])
        # docs/isa.md (pad release): on the rising edge where a GPIO's OE
        # goes 1 -> 0 the chip's two pad data controls keep their old code
        # (pe_core.v hold_pad); they resume on the next rising edge. The
        # driver is off, so this raw uio_out value is not seen at the pad,
        # and the model keeps only the architectural PIN_OUT. Rebuild the
        # raw value as test/test_cosim.py does: first half the old PIN_OUT,
        # second half the old code with this clock's falling-edge sample.
        rel = oe0 & ~core.pin_oe & 0xFF
        early = (out0 & rel) | (core.pad_early() & ~rel)
        late = (((out0 & ~late0) | (core.pin_out & late0)) & rel) | (core.pin_out & ~rel)
        samples.append((t, early & 0x7FFF, late & 0x7FFF, core.pin_oe & 0xFF))
        estate.append((core.flags, tuple((len(e.txf), len(e.rxf)) for e in core.engines), core.mac.busy,
                       core.mac.owner, core.pin_in() & keep))
    return samples, trackers, estate


def expected_trace(samples):
    out, last = [], None
    for t, early, late, oe in samples:
        for half, pad in ((0, early), (1, late)):
            if (pad, oe) != last:
                out.append((t, half, pad, oe))
                last = (pad, oe)
    return out


# ----------------------------------------------------------------- simulator

class Sim:
    def __init__(self, kind, netlist=None, cells=None, udp=None, workdir=None):
        self.kind = kind
        self.dir = Path(workdir or tempfile.mkdtemp(prefix="fuzzt-"))
        self.vvp = self.dir / "tb.vvp"
        src = ROOT / "src"
        if kind == "rtl":
            files = [src / f for f in ("project.v", "pe_spi.v", "pe_core.v", "pe_engine.v", "pe_fifo.v",
                                       "pe_dma.v", "pe_mac.v", "pe_line.v", "pe_sram.v")]
            defs = []
        else:
            macro = ROOT / "macro"
            func = self.dir / "stdcell_func.v"   # as test/Makefile: no specify blocks
            txt = Path(cells).read_text()
            txt = re.sub(r"\bspecify\b.*?\bendspecify\b", "", txt, flags=re.S)
            func.write_text(re.sub(r"\bdelayed_(\w+)", r"\1", txt))
            files = [func, Path(udp), Path(netlist),
                     macro / "RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v",
                     macro / "RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v",
                     macro / "RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v"]
            defs = ["-DGL_TEST", "-DFUNCTIONAL", "-DSIM", f"-I{self.dir}"]
            self._sram_zero(Path(netlist))
        cmd = ["iverilog", "-g2012", "-o", str(self.vvp), "-s", "tb_fuzz", f"-I{src}", *defs,
               *map(str, files), str(HERE / "tb_fuzz.v")]
        subprocess.run(cmd, check=True)

    def _sram_zero(self, netlist):
        """Gate level: the SRAM macros' behavioural arrays start at zero, as
        the RTL's pe_sram and the model do."""
        names = re.findall(r"RM_IHPSG13_1P_(\d+)x16_c2_bm_bist\s+(\\\S+|\w+)\s*\(", netlist.read_text())
        lines = ["integer zk;", "initial begin"]
        for words, inst in names:
            ref = f"user_project.{inst} .i_SRAM_1P_behavioral_bm_bist" if inst.startswith("\\") else \
                f"user_project.{inst}.i_SRAM_1P_behavioral_bm_bist"
            lines.append(f"  for (zk = 0; zk < {words}; zk = zk + 1) {ref}.memory[zk] = 16'h0000;")
        lines.append("end")
        (self.dir / "sram_zero.vh").write_text("\n".join(lines) + "\n")
        if not names:
            raise RuntimeError("no SRAM macros found in the netlist")

    def run(self, rows, tag="case"):
        stim = self.dir / f"{tag}.hex"
        out = self.dir / f"{tag}.out"
        stim.write_text("".join(f"{r << 16 | v:05x}\n" for r, v in rows))
        subprocess.run(["vvp", "-n", str(self.vvp), f"+stim={stim}", f"+out={out}", f"+n={len(rows)}"],
                       check=True, stdout=subprocess.DEVNULL)
        trace = []
        for line in out.read_text().split("\n"):
            if line:
                t, h, pad, oe = line.split()
                trace.append((int(t), int(h), pad, oe))
        return trace


def compare_trace(rtl, model, first):
    """First difference between the chip's pad trace and the model's, from
    clock `first` on (None: equal). Both are change lists; each is rebuilt
    to start with the level at (first, 0)."""
    def norm(tr):
        init = None
        rest = []
        for e in tr:
            if (e[0], e[1]) <= (first, 0):
                init = e[2:]
            else:
                rest.append(tuple(e))
        return [(first, 0) + tuple(init or ("none",))] + rest
    a = norm(rtl)
    b = norm([(t, h, f"{p:04x}", f"{o:02x}") for t, h, p, o in model])
    for x, y in zip(a, b):
        if x != y:
            return dict(rtl=list(x), model=list(y))
    if len(a) != len(b):
        return dict(rtl=list(a[len(b)]) if len(a) > len(b) else None,
                    model=list(b[len(a)]) if len(b) > len(a) else None)
    return None


# ----------------------------------------------------------------- one case

def pair_check(case, tools, a, b):
    """a, b: (trackers, estate) of the two variants. Returns (failures, info)."""
    tra, esa = a
    trb, esb = b
    first = len(esa)
    for t, (x, y) in enumerate(zip(esa, esb)):
        if x != y:
            first = t
            break
    # clock index of samples starts after reset
    limit = RESET_ROWS + first   # writes on clocks <= limit can still be compared
    fails, info = [], Counter()
    info["pair_clocks"] = first
    if first < len(esa):
        info["pairs_events_diverged"] += 1
    for k, inf in tools.items():
        i = int(k)
        wa = [w for w in tra[i].writes if w[0] <= limit]
        wb = [w for w in trb[i].writes if w[0] <= limit]
        aa = [w for w in tra[i].anchors if w[0] <= limit]
        ab = [w for w in trb[i].anchors if w[0] <= limit]
        same = wa == wb and aa == ab
        info[f"pair_{inf['kind']}"] += 1
        if not same:
            info[f"pair_{inf['kind']}_moved"] += 1
        if inf["kind"] == "fixed" and not same:
            d = next(((x, y) for x, y in zip(wa, wb) if x != y), None)
            da = next(((x, y) for x, y in zip(aa, ab) if x != y), None)
            what = "write" if d or len(wa) != len(wb) else "anchor"
            fails.append(dict(kind="pair", engine=i,
                              msg=f"engine {i} (fixed): data moved a {what}: "
                                  f"first writes differ {d}, first anchor completions differ {da}, "
                                  f"writes {len(wa)}/{len(wb)}, anchors {len(aa)}/{len(ab)} "
                                  f"up to clock {limit}"))
    return fails, info


def run_case(case, sim=None, pair=True):
    """Everything for one case. Returns (failures, stats)."""
    stats = Counter()
    fails = []
    tools = analyse_case(case)
    for k, inf in tools.items():
        stats[f"programs_{inf['kind']}"] += 1
        stats["programs"] += 1
        stats["tool_ms"] += int(inf["secs"] * 1000)
    if case["seed"] % 20 == 0:
        fails += cli_check(case, tools)
        stats["cli_checked_programs"] += len(tools)
    rows, events, start, _ = stimulus(case, 0)
    samples, trackers, estate = run_model(case, rows, events, tools)
    stats["clocks"] += len(rows)
    for tr in trackers.values():
        for kk, v in tr.st.items():
            stats[kk] += v
        fails += [b for b in tr.bad if b["kind"] in ("edge", "write", "stall", "stray")]
    if sim is not None:
        trace = sim.run(rows)
        d = compare_trace(trace, expected_trace(samples), RESET_ROWS)
        stats["sim_runs"] += 1
        stats["sim_clocks"] += len(rows)
        stats["sim_edges"] += max(0, len([r for r in trace if r[0] >= RESET_ROWS]) - 1)
        if d:
            fails.append(dict(kind="model-vs-" + sim.kind, engine=None, msg=f"pads differ: {d}"))
    if pair:
        rows2, events2, start2, _ = stimulus(case, 1)
        assert start2 == start and sorted(events2) == sorted(events)
        samples2, trackers2, estate2 = run_model(case, rows2, events2, tools)
        for tr in trackers2.values():
            fails += [b for b in tr.bad if b["kind"] in ("edge", "write", "stall", "stray")]
            for kk, v in tr.st.items():
                stats[kk] += v
        pf, info = pair_check(case, tools, (trackers, estate), (trackers2, estate2))
        stats.update(info)
        stats["pairs"] += 1
        fails += pf
        if sim is not None:
            trace2 = sim.run(rows2, "case_b")
            d = compare_trace(trace2, expected_trace(samples2), RESET_ROWS)
            stats["sim_runs"] += 1
            stats["sim_clocks"] += len(rows2)
            if d:
                fails.append(dict(kind="model-vs-" + sim.kind, engine=None, msg=f"pair run b: pads differ: {d}"))
    # coverage: instruction kinds, conditions, side-set, delays
    for k, inf in tools.items():
        p = inf["prog"]
        for w, (_, text) in zip(p.code, p.lines):
            stats["cov_" + cover_key(w, text)] += 1
            if (w >> 8) & 31 & ((1 << (5 - p.side_count)) - 1):
                stats["cov_delay"] += 1
        stats[f"cov_side_set_{p.side_count}"] += 1
    stats["cases"] += 1
    stats[f"cases_{len(tools)}_engines"] += 1
    if case["dma"]:
        stats["cases_with_dma"] += 1
    return fails, stats


def cover_key(w, text):
    op = w >> 13
    t = text.split()[0].lower()
    if op in (asm.OP_JMP, asm.OP_JMP_HI):
        return "jmp_" + ["always", "!x", "x--", "!y", "y--", "x!=y", "pin", "!osre"][(w >> 5) & 7]
    if op == asm.OP_WAIT:
        return "wait_" + ["gpio", "pin", "flag", "edge"][(w >> 5) & 3] + ("_timeout" if w & 16 else "")
    if t in ("skip", "wake"):
        return t + ("_data" if (w & 15) in (0, 1, 2, 3, 6) else "_event")
    if t == "mov" and " late" in text:
        return "mov_late"
    return t


# ----------------------------------------------------------------- shrink

def remove_line(case, k, idx):
    e = case["engines"][k]
    p = e["prog"]
    lines = [list(x) for x in p["lines"]]
    lab = lines[idx][0]
    del lines[idx]
    if not lines:
        return None
    if lab:
        j = min(idx, len(lines) - 1)
        if lines[j][0] is None:
            lines[j][0] = lab
        else:   # rename references to the neighbour's label
            new = lines[j][0]
            lines = [[l, re.sub(rf"\b{lab}\b", new, t)] for l, t in lines]
            p = dict(p, trap=new if p.get("trap") == lab else p.get("trap"))
    wrap = p.get("wrap")
    if wrap:
        a, b = wrap
        a -= a > idx
        b -= b >= idx
        wrap = (a, b) if 0 <= a <= b < len(lines) else None
    np = dict(p, lines=lines, wrap=wrap)
    ne = dict(case["engines"])
    ne[k] = dict(e, prog=np)
    try:
        assemble(np)
    except asm.AsmError:
        return None
    return dict(case, engines=ne)


def drop_engine(case, k):
    if len(case["engines"]) == 1:
        return None
    ne = {a: b for a, b in case["engines"].items() if a != k}
    tr = [x for x in case["traffic"] if not (x[0] in ("tx", "rx") and str(x[1]) == k)]
    owner = case["mac_owner"] if str(case["mac_owner"]) in ne else int(next(iter(ne)))
    return dict(case, engines=ne, traffic=tr, dma={a: b for a, b in case["dma"].items() if a != k},
                mac_owner=owner)


def signature(f):
    return (f["kind"], f.get("engine"))


def shrink(case, fail, sim=None, budget=300):
    """Remove engines, traffic and program lines while the same kind of
    failure (on the same engine) remains."""
    sig = signature(fail)
    tries = [0]

    def still(c):
        if c is None or tries[0] >= budget:
            return False
        tries[0] += 1
        try:
            fs, _ = run_case(c, sim if fail["kind"].startswith("model-vs") else None,
                             pair=fail["kind"] == "pair" or fail["kind"].startswith("model-vs"))
        except Exception:
            return False
        return any(signature(f) == sig for f in fs)

    for k in list(case["engines"]):
        if sig[1] is not None and k == str(sig[1]):
            continue
        c = drop_engine(case, k)
        if still(c):
            case = c
    # traffic: halves, then single frames
    n = len(case["traffic"])
    size = max(1, n // 2)
    while size and case["traffic"]:
        i = 0
        while i < len(case["traffic"]):
            c = dict(case, traffic=case["traffic"][:i] + case["traffic"][i + size:])
            if still(c):
                case = c
            else:
                i += size
        size //= 2
    if case["dma"]:
        c = dict(case, dma={})
        if still(c):
            case = c
    changed = True
    while changed and tries[0] < budget:
        changed = False
        for k in list(case["engines"]):
            i = len(case["engines"][k]["prog"]["lines"]) - 1
            while i >= 0:
                c = remove_line(case, k, i)
                if still(c):
                    case = c
                    changed = True
                i -= 1
    # shorter run
    while case["clocks"] > 500:
        c = dict(case, clocks=case["clocks"] // 2, traffic=[x for x in case["traffic"] if x[2] < case["clocks"] // 2 - FRAME])
        if still(c):
            case = c
        else:
            break
    return case, tries[0]


# ----------------------------------------------------------------- merge

KIND_ORDER = ("fixed", "flagged", "no pin", "incomplete", "past end")


def merge(res_dir, md_path, run_id=None):
    """All shard summaries -> one table (markdown) and a verdict."""
    camp = {}
    fails = []
    for f in sorted(Path(res_dir).rglob("summary-*.json")):
        d = json.loads(f.read_text())
        c = camp.setdefault(d["sim"], dict(totals=Counter(), shards=0, seeds=set(), seconds=0, clocks=d["clocks"]))
        c["totals"].update(d["totals"])
        c["shards"] += 1
        c["seconds"] += d["seconds"]
        c["seeds"].update(d["first"] + n * d["stride"] for n in range(d["count"]))
        for x in d["failures"]:
            fails.append(dict(x, sim=d["sim"]))
    out = []
    for sim, c in camp.items():
        t = c["totals"]
        seeds = sorted(c["seeds"])
        name = {"rtl": "RTL", "gl": "gate-level netlist", "none": "model only"}[sim]
        out.append(f"### Campaign: model and timing pass, chip = {name}\n")
        out.append(f"Seeds {seeds[0]}-{seeds[-1]} ({len(seeds)} cases, {c['shards']} shards, "
                   f"{c['clocks']} clocks of traffic after the start writes per case).\n")
        out.append("| Measure | Count |\n|---|---|")
        rows = [("cases (1 / 2 / 3 engines)", f"{t['cases']} ({t['cases_1_engines']} / {t['cases_2_engines']} / {t['cases_3_engines']})"),
                ("cases with a DMA channel", t["cases_with_dma"]),
                ("engine programs", t["programs"])]
        rows += [(f"programs the pass calls {k}", t[f"programs_{k}"]) for k in KIND_ORDER]
        rows += [("model clocks (both runs of each pair)", t["clocks"]),
                 ("pin-writing ticks checked against the table (both runs)", t["writes"]),
                 ("pin edges attributed to an engine (both runs)", t["edges"]),
                 ("of those, on a tick the table lists (complete analyses)", t["edges_checked"]),
                 ("pair runs", t["pairs"]),
                 ("pair runs whose event state diverged (compared up to that clock)", t["pairs_events_diverged"]),
                 ("clocks compared in pairs (to the end, or to the event divergence)", t["pair_clocks"]),
                 ("fixed programs compared in pairs", t["pair_fixed"]),
                 ("fixed programs that moved in a pair", t["pair_fixed_moved"]),
                 ("flagged programs compared in pairs / that moved", f"{t['pair_flagged']} / {t['pair_flagged_moved']}")]
        if sim != "none":
            rows += [(f"{name} runs", t["sim_runs"]), (f"{name} clocks", t["sim_clocks"]),
                     (f"{name} pad changes compared (first run of each case)", t["sim_edges"])]
        rows += [("programs whose `python3 -m pemu.asm --timing` output was compared with the pass used here",
                  t["cli_checked_programs"]),
                 ("timing pass time, total ms", t["tool_ms"])]
        for k in sorted(t):
            if k.startswith("fail_"):
                rows.append((f"failures: {k[5:]}", t[k]))
        out += [f"| {a} | {b} |" for a, b in rows]
        cov = sorted((k[4:], v) for k, v in t.items() if k.startswith("cov_"))
        out.append("\nInstruction coverage (words in the generated programs): " +
                   ", ".join(f"{k} {v}" for k, v in cov) + "\n")
    out.append(f"### Failures: {len(fails)}\n")
    for x in fails:
        out.append(f"- {x['sim']} seed {x['seed']}: {x['kind']} (engine {x.get('engine')}): "
                   f"{x['msg'][:400]} -> `{x.get('file')}`")
    text = "\n".join(out) + "\n"
    Path(md_path).write_text(text)
    print(text)
    return int(bool(fails) or not camp)


# ----------------------------------------------------------------- main

def save_failure(out, case, fail, sim):
    small, tries = shrink(case, fail, sim)
    fs, _ = run_case(small, sim if fail["kind"].startswith("model-vs") else None,
                     pair=fail["kind"] == "pair" or fail["kind"].startswith("model-vs"))
    again = [f for f in fs if signature(f) == signature(fail)]
    tools = analyse_case(small)
    rec = dict(seed=case["seed"], failure=fail, minimized=small, minimized_failure=again[0] if again else None,
               shrink_runs=tries, replays=bool(again),
               programs={k: source(e["prog"]) for k, e in small["engines"].items()},
               timing={k: timing.report(v["res"]) for k, v in tools.items()},
               config={k: v["cfg"].text() for k, v in tools.items()})
    name = f"fail-{case['seed']}-{fail['kind']}-{fail.get('engine')}.json"
    (out / name).write_text(json.dumps(rec, indent=1, default=str) + "\n")
    for k, src in rec["programs"].items():
        (out / name.replace(".json", f"-e{k}.pasm")).write_text(src)
    return name


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--count", type=int, default=10)
    ap.add_argument("--stride", type=int, default=1, help="seed step (shards: --first i --stride n)")
    ap.add_argument("--clocks", type=int, default=3000, help="clocks after the start writes")
    ap.add_argument("--sim", choices=["none", "rtl", "gl"], default="none")
    ap.add_argument("--netlist"), ap.add_argument("--cells"), ap.add_argument("--udp")
    ap.add_argument("--no-pair", action="store_true")
    ap.add_argument("--out", type=Path, default=Path("fuzz-timing-out"))
    ap.add_argument("--replay", type=Path)
    ap.add_argument("--merge", type=Path, metavar="DIR", help="merge shard summaries under DIR")
    ap.add_argument("--md", type=Path, default=Path("fuzz-timing.md"))
    args = ap.parse_args(argv)
    if args.merge:
        return merge(args.merge, args.md)
    sim = None
    if args.sim != "none":
        sim = Sim(args.sim, args.netlist, args.cells, args.udp)
    if args.replay:
        rec = json.loads(args.replay.read_text())
        fs, st = run_case(rec["minimized"], sim)
        print(json.dumps(dict(failures=fs), indent=1))
        return int(bool(fs))
    args.out.mkdir(parents=True, exist_ok=True)
    total = Counter()
    failures = []
    t0 = time.monotonic()
    for n in range(args.count):
        seed = args.first + n * args.stride
        case = gen_case(seed, args.clocks)
        try:
            fs, st = run_case(case, sim, pair=not args.no_pair)
        except Exception as exc:   # a crash of the harness or the tool is a finding too
            fs, st = [dict(kind="crash", engine=None, msg=f"{type(exc).__name__}: {exc}")], Counter(cases=1)
        total.update(st)
        seen = set()
        for f in fs:
            if signature(f) in seen:
                continue
            seen.add(signature(f))
            total[f"fail_{f['kind']}"] += 1
            name = save_failure(args.out, case, f, sim) if f["kind"] != "crash" else None
            failures.append(dict(seed=seed, file=name, **f))
            print(f"seed {seed}: {f['kind']} engine {f.get('engine')}: {f['msg'][:300]}", flush=True)
        if n % 25 == 0:
            print(f"[{n + 1}/{args.count}] seed {seed} {time.monotonic() - t0:.0f}s "
                  f"programs {total['programs']} edges {total['edges']} failures {len(failures)}", flush=True)
    summary = dict(first=args.first, count=args.count, stride=args.stride, clocks=args.clocks, sim=args.sim,
                   seconds=round(time.monotonic() - t0, 1), totals=dict(sorted(total.items())), failures=failures)
    (args.out / f"summary-{args.sim}-{args.first}.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "totals"} | dict(
        programs=total["programs"], edges=total["edges"], failures=len(failures))))
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
