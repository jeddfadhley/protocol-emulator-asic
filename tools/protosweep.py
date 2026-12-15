#!/usr/bin/env python3
"""Coverage sweep of the instruction set (sw/tests/SWEEP-PROTOCOLS.md).

Differential testing of generated transmit firmware: each variant is a
point in a declared parameter space of serial wire formats (line code, bit
rate, framing, bit order, word size, parity, check, preamble, stuffing,
pin count and roles). A deterministic generator (this file, `Gen`) writes
Chronium firmware for it, the firmware runs on the reference model (and,
for a declared sample, on the RTL in lockstep with the model), and an
independent per-family decoder (`decode`, written from the parameters, not
from the firmware) must recover exactly the frames that were sent, with
every timing inside the declared tolerance. This is a coverage test of the
instruction set ("the ISA covers this space"), not a blind test and not a
protocol test: the same author wrote the generator and the decoders.

    python3 tools/protosweep.py run --beacon WORD --count N --out DIR [-j 4] [--first K]
    python3 tools/protosweep.py one --beacon WORD --index I [--show]   # one variant, verbose
    python3 tools/protosweep.py report DIR                              # coverage report
    python3 tools/protosweep.py controls --beacon WORD --out DIR [--count N]
    python3 tools/protosweep.py rtl-sample --beacon WORD --dir DIR --k K  # attempts for test/wire_rtl.py

Architecture of the generated firmware (two engines, so that every bit slot
has the same length whatever the framing logic does):
  engine 0 "framer" (CLKDIV 0): takes the frame's words from the TX FIFO,
    computes the bit stream (preamble, start/stop, parity, data in the
    variant's bit order, CRC from the CRC unit, bit stuffing) and hands it
    over one bit at a time on chip pin 7 with a flag handshake.
  engine 1 "line coder" (CLKDIV d): one bit slot of exactly T ticks per bit;
    reads the bit, drives the wire(s) with the variant's line code (and the
    clock by side-set, the select by set), and returns the line to idle at
    the end of a frame.
The host writes a frame's words and raises flag 3; nothing else.
"""
import argparse
import asyncio
import collections
import hashlib
import json
import math
import os
import random
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "sw"))

CLK = 50_000_000
FRAMES = 3                    # frames per variant
RATE_MIN, RATE_MAX = 50e3, 12.5e6
GEN_RATE_ERR = 0.01           # the generator's bit time must be within 1 % of nominal
DEC_RATE_TOL = 0.015          # the decoder accepts 1.5 % accumulated, plus...
DEC_UNIT_TOL = 0.15           # ...15 % of a unit per run, plus 2 clocks
GAP_BITS = 4                  # idle bit times the line coder holds after a frame (at least)
A_MARGIN = 24                 # clocks the framer needs between two bits, at most
T_MAX = 64
CODES_ASYNC = ["nrz", "nrzinv", "nrzi", "nrzs", "manch_ieee", "manch_thomas", "fm0", "fm1", "rz", "pwm"]
UNITS = {"nrz": 1, "nrzinv": 1, "nrzi": 1, "nrzs": 1, "manch_ieee": 2, "manch_thomas": 2,
         "fm0": 2, "fm1": 2, "rz": 2, "pwm": 3}
DIMENSIONS = ["topology", "code", "framing", "rate_band", "W", "N", "order", "parity", "stop",
              "preamble", "sync", "crc", "stuff", "idle", "cpol", "cpha"]


class Infeasible(Exception):
    pass


# ------------------------------------------------------------------ the space

def variant(beacon, i):
    """Variant i of the sweep, from sha256 of the beacon and i (declared in
    SWEEP-PROTOCOLS.md, "Parameter space")."""
    r = random.Random(hashlib.sha256(f"protosweep:{beacon}:{i}".encode()).hexdigest())
    v = {"index": i}
    v["topology"] = r.choice(["async1", "async1", "sync2", "sync3"])
    v["rate"] = round(math.exp(r.uniform(math.log(RATE_MIN), math.log(RATE_MAX))), 1)
    v["W"] = r.randint(5, 16)
    v["N"] = r.randint(1, 4)
    v["order"] = r.choice(["lsb", "msb"])
    if v["topology"] == "async1":
        v["code"] = r.choice(CODES_ASYNC)
        v["framing"] = r.choice(["word", "frame"]) if v["code"] in ("nrz", "nrzinv") else "frame"
    else:
        v["code"] = "clocked"
        v["framing"] = "frame"
        v["cpol"], v["cpha"] = r.randint(0, 1), r.randint(0, 1)
    if v["framing"] == "word":
        v["parity"] = r.choice(["none", "even", "odd"])
        v["stop"] = r.randint(1, 2)
        v["idle"] = 1 if v["code"] == "nrz" else 0          # the line's idle level
    else:
        v["idle"] = 0 if v["code"] in ("rz", "pwm") else r.randint(0, 1)
        min_pre = 4 if v["topology"] == "async1" else 0
        v["preamble"] = r.randint(max(min_pre, 0), 16) if r.random() < 0.8 or min_pre else 0
        v["sync"] = r.choice([0, 0, 4, 5, 6, 7, 8])
        v["sync_word"] = r.getrandbits(v["sync"]) if v["sync"] else 0
        if v["preamble"] + v["sync"] < min_pre:
            v["preamble"] = min_pre
        if r.random() < 0.6:
            w = r.randint(3, 16)
            v["crc"] = {"w": w, "poly": r.getrandbits(w) | 1, "init": r.choice(["zeros", "ones"])}
        else:
            v["crc"] = None
        if v["topology"] == "async1" and r.random() < 0.5:
            v["stuff"] = {"R": r.randint(3, 8), "s": r.randint(0, 1)}
        else:
            v["stuff"] = None
    return v


def first_bit(v):
    """The first frame bit is chosen so that the line leaves idle at the start
    of the frame, for every code (SWEEP-PROTOCOLS.md)."""
    c, idle = v["code"], v["idle"]
    return {"nrz": 1 - idle, "nrzinv": idle, "nrzi": 1, "nrzs": 0, "manch_ieee": idle,
            "manch_thomas": 1 - idle, "fm0": 0, "fm1": 0, "rz": 1, "pwm": 0, "clocked": 1}[c]


def header_bits(v):
    """Preamble (alternating, from first_bit) then the sync word, MSB first."""
    b0 = first_bit(v)
    bits = [(b0 + k) % 2 for k in range(v.get("preamble", 0))]
    bits += [(v["sync_word"] >> (v["sync"] - 1 - k)) & 1 for k in range(v.get("sync", 0))]
    if bits and v["topology"] == "async1":
        bits[0] = b0
    return bits


def word_bits(v, x):
    W = v["W"]
    return [(x >> k) & 1 for k in range(W)] if v["order"] == "lsb" else \
        [(x >> (W - 1 - k)) & 1 for k in range(W)]


def crc_bits(v, bits):
    c = v["crc"]
    w, poly = c["w"], c["poly"]
    mask = (1 << w) - 1
    reg = mask if c["init"] == "ones" else 0
    for b in bits:
        fb = ((reg >> (w - 1)) & 1) ^ b
        reg = ((reg << 1) & mask) ^ (poly if fb else 0)
    return [(reg >> (w - 1 - k)) & 1 for k in range(w)]


def stuff(v, bits):
    if not v.get("stuff"):
        return list(bits)
    R, s = v["stuff"]["R"], v["stuff"]["s"]
    out, run = [], 0
    for b in bits:
        out.append(b)
        run = run + 1 if b == s else 0
        if run == R:
            out.append(1 - s)
            run = 0
    return out


def frame_bits(v, words):
    """The bit stream of one frame (what the framer hands the line coder)."""
    if v["framing"] == "word":
        out = []
        for x in words:
            d = word_bits(v, x)
            out += [0] + d
            if v["parity"] != "none":
                p = sum(d) & 1
                out.append(p if v["parity"] == "even" else 1 - p)
            out += [1] * v["stop"]
        return out
    payload = [b for x in words for b in word_bits(v, x)]
    if v["crc"]:
        payload += crc_bits(v, payload)
    return header_bits(v) + stuff(v, payload)


# ------------------------------------------------------------------ timing choice

def min_ticks(v):
    """Ticks per bit the line coder needs at least (its 6-tick slot overhead
    plus the code's instructions), and what T must divide."""
    c = v["code"]
    if c == "clocked":
        return 16, 2
    return {"nrz": (8, 1), "nrzinv": (8, 1), "nrzi": (10, 1), "nrzs": (10, 1),
            "manch_ieee": (16, 2), "manch_thomas": (16, 2), "fm0": (18, 2), "fm1": (18, 2),
            "rz": (16, 2), "pwm": (24, 3)}[c]


def choose_timing(v):
    C = CLK / v["rate"]
    tmin, div = min_ticks(v)
    best = None
    for T in range(tmin, T_MAX + 1):
        if T % div:
            continue
        d = max(0, round(C / T) - 1)
        if d > 0xFFFF:
            continue
        err = abs(T * (d + 1) - C) / C
        if err > GEN_RATE_ERR:
            continue
        if (T - 5) * (d + 1) < A_MARGIN:
            continue
        if best is None or err < best[2] - 1e-12:
            best = (T, d, err)
    if best is None:
        if T_MAX * 1 < C and C / tmin < 1:
            raise Infeasible("too fast")
        why = ("too fast: under %d clocks per bit for this code and the framer handshake"
               % max(tmin, A_MARGIN // 1 + 5)) if C < max(tmin, A_MARGIN + 5) else \
            "no (ticks, divider) pair within 1 % of the rate"
        raise Infeasible(why)
    return best


# ------------------------------------------------------------------ generator

class Gen:
    """Writes the two programs, their configuration and the host plan for one
    variant. Deterministic: the same variant gives the same text."""

    def __init__(self, v):
        self.v = v
        self.T, self.d, self.err = choose_timing(v)
        self.lab = 0

    def label(self, s):
        self.lab += 1
        return f"{s}{self.lab}"

    # ---- engine 0: framer
    def sendbit(self, a):
        a += ["    mov pins, x", "    set flag, 0", "    wait 1 flag 1"]

    def stuff_check(self, a):
        st = self.v.get("stuff")
        if not st:
            return
        R, s = st["R"], st["s"]
        rl, ok = self.label("rl"), self.label("ok")
        if s == 1:
            a += [f"    ljmp !x, {rl}", f"    ljmp y--, {ok}", "    set x, 0"]
        else:
            sb = self.label("sb")
            a += [f"    ljmp !x, {sb}", f"    ljmp {rl}", f"{sb}:", f"    ljmp y--, {ok}", "    set x, 1"]
        self.sendbit(a)
        a += [f"{rl}:", f"    set y, {R - 1}", f"{ok}:"]

    def framer(self):
        v = self.v
        a = [".program framer", ".wrap_target", "frame:", "    wait 1 flag 3"]
        crc = v.get("crc")
        if crc:
            w = crc["w"]
            if crc["init"] == "ones":
                a.append("    mov x, ~null")
                a += ["    mov x, x + x"] * (16 - w)
                a.append("    mov crc, x")
            else:
                a.append("    mov crc, null")
        a.append("    set flag, 4")
        for b in header_bits(v) if v["framing"] == "frame" else []:
            a.append(f"    set x, {b}")
            self.sendbit(a)
        W, msb = v["W"], v["order"] == "msb"
        if v.get("stuff"):
            a.append(f"    set y, {v['stuff']['R'] - 1}")
        for i in range(v["N"]):
            a.append("    pull block")
            if v["framing"] == "word":
                a.append("    set x, 0")
                self.sendbit(a)
                if v["parity"] != "none":
                    a.append("    set y, 0")
            lp = self.label("w")
            a.append(f"{lp}:")
            a.append("    out x, 1")
            if v["framing"] == "word" and v["parity"] != "none":
                a.append("    mov y, y + x")
            self.sendbit(a)
            self.stuff_check(a)
            a.append(f"    ljmp !osre, {lp}")
            if v["framing"] == "word":
                if v["parity"] != "none":
                    a.append("    mov x, y" if v["parity"] == "even" else "    mov x, ~y")
                    self.sendbit(a)
                for _ in range(v["stop"]):
                    a.append("    set x, 1")
                    self.sendbit(a)
        if crc:
            a.append("    mov osr, crc" if msb else "    mov osr, ::crc")
            for _ in range(crc["w"]):
                a.append("    out x, 1")
                self.sendbit(a)
                self.stuff_check(a)
        a += ["    set flag, 2", ".wrap"]
        return "\n".join(a) + "\n"

    # ---- engine 1: line coder
    def pad(self, ins, ticks, side=None):
        """ins taking exactly `ticks` ticks (>= 1): delay field, then nops."""
        mx = 15 if side is not None else 31
        sd = f" side {side}" if side is not None else ""
        out = [f"    {ins}{sd} [{min(ticks - 1, mx)}]"]
        left = ticks - 1 - min(ticks - 1, mx)
        while left > 0:
            k = min(left, mx + 1)
            out.append(f"    nop{sd} [{k - 1}]")
            left -= k
        return out

    def coder(self):
        v, T = self.v, self.T
        c = v["code"]
        idle = v["idle"]
        if c == "clocked":
            return self.coder_clocked()
        a = [".program coder", "start:", f"    set pins, {idle}", f"    set y, {idle}",
             "idle:", "    wait 1 flag 4", ".wrap_target", "slot:", "    wake flag 2",
             "    wait 1 flag 0", "    skip !flag 2", "    jmp endf", "    mov x, pins",
             "    set flag, 1"]
        rest = T - 6
        h = T // 2
        if c in ("nrz", "nrzinv"):
            a += self.pad("mov pins, x" if c == "nrz" else "mov pins, ~x", rest)
        elif c in ("nrzi", "nrzs"):
            a += ["    skip !xodd" if c == "nrzi" else "    skip xodd", "    mov y, ~y"]
            a += self.pad("mov pins, y", rest - 2)
        elif c in ("manch_ieee", "manch_thomas"):
            first, second = ("mov pins, ~x", "mov pins, x") if c == "manch_ieee" else \
                ("mov pins, x", "mov pins, ~x")
            a += self.pad(first, h) + self.pad(second, rest - h)
        elif c in ("fm0", "fm1"):
            # event 1 at slot tick 7, event 2 h later
            a += ["    mov y, ~y"] + self.pad("mov pins, y", h - 2)
            a += ["    skip !xodd" if c == "fm0" else "    skip xodd", "    mov y, ~y"]
            a += self.pad("mov pins, y", rest - 1 - (h - 2) - 2)
        elif c == "rz":
            a += self.pad("mov pins, x", h) + self.pad("set pins, 0", rest - h)
        elif c == "pwm":
            u = T // 3
            a += self.pad("set pins, 1", u) + self.pad("mov pins, x", u) + self.pad("set pins, 0", rest - 2 * u)
        # the return to idle lands at the same slot tick as a bit's first pin
        # write, so the last bit is as long as every other bit
        body = a[a.index("slot:") + 1:]
        p = next(k for k, ln in enumerate(body, 1) if ln.split()[0] in ("mov", "set") and "pins" in ln.split()[1]
                 and k > 6)
        a += [".wrap", "endf:", f"    clr flag, 2 [{p - 6}]" if p > 6 else "    clr flag, 2",
              f"    set pins, {idle}", f"    set y, {idle}"]
        a += self.gap(None)
        a.append("    jmp idle")
        return "\n".join(a) + "\n"

    def gap(self, side):
        """Hold the line idle for GAP_BITS bit times (at least)."""
        n = GAP_BITS * self.T
        sd = f" side {side}" if side is not None else ""
        if n <= 64:
            return self.pad("nop", n, side)
        lp = self.label("g")
        k = max(1, n // 16)
        return [f"    set x, {min(31, (n // 16))}{sd}", f"{lp}:", f"    jmp x--, {lp}{sd} [15]"]

    def coder_clocked(self):
        v, T = self.v, self.T
        h = T // 2
        ci = v["cpol"]
        ca = 1 - ci
        sync3 = v["topology"] == "sync3"
        a = [".program coder", ".side_set 1", "start:"]
        a.append(f"    set pins, 1 side {ci}" if sync3 else f"    nop side {ci}")
        a += ["idle:", f"    wait 1 flag 4 side {ci}"]
        if sync3:
            a += self.pad("set pins, 0", h, ci)
        a += [".wrap_target", "slot:", f"    wake flag 2 side {ci}", f"    wait 1 flag 0 side {ci}",
              f"    skip !flag 2 side {ci}", f"    jmp endf side {ci}", f"    mov x, pins side {ci}",
              f"    set flag, 1 side {ci}"]
        rest = T - 6
        if v["cpha"] == 0:
            a += self.pad("mov pins, x", h, ci) + self.pad("nop", rest - h, ca)
        else:
            a += self.pad("mov pins, x", h, ca) + self.pad("nop", rest - h, ci)
        a += [".wrap", "endf:", f"    clr flag, 2 side {ci}"]
        if sync3:
            a += self.pad("nop", h, ci) + [f"    set pins, 1 side {ci}"]
        a += self.gap(ci)
        a.append(f"    jmp idle side {ci}")
        return "\n".join(a) + "\n"

    # ---- configuration and host
    def build(self):
        from pemu import assemble
        from pemu.host import EngineConfig
        v = self.v
        self.src_a, self.src_b = self.framer(), self.coder()
        self.prog_a, self.prog_b = assemble(self.src_a), assemble(self.src_b)
        if len(self.prog_a.code) > 512 or len(self.prog_b.code) > 64:
            raise Infeasible(f"program too long ({len(self.prog_a.code)} / {len(self.prog_b.code)} words)")
        msb = v["order"] == "msb"
        crc = v.get("crc")
        self.cfg_a = EngineConfig(clkdiv=0, out_base=7, out_count=1, set_base=7, set_count=1,
                                  out_right=not msb, pull_thresh=v["W"] % 16,
                                  crc_out=bool(crc),
                                  crc_poly=((crc["poly"] << (16 - crc["w"])) & 0xFFFF) if crc else 0)
        if v["topology"] == "async1":
            self.cfg_b = EngineConfig(clkdiv=self.d, out_base=0, out_count=1, set_base=0, set_count=1,
                                      in_base=7)
            self.oe = 0x81
            self.idle_pins = v["idle"]
        else:
            self.cfg_b = EngineConfig(clkdiv=self.d, out_base=0, out_count=1, side_base=1,
                                      set_base=2, set_count=1, in_base=7)
            self.oe = 0x87 if v["topology"] == "sync3" else 0x83
            self.idle_pins = (v["cpol"] << 1) | (4 if v["topology"] == "sync3" else 0)
        return self

    async def setup(self, bench):
        await bench.write(0x6D, 0xFF)                       # FLAG_CLR
        await bench.setup(0, self.prog_a, 0, self.cfg_a)
        await bench.setup(1, self.prog_b, 0, self.cfg_b)
        await bench.write(0x63, self.idle_pins)             # PIN_OUT
        await bench.write(0x64, self.oe)                    # PIN_OE
        await bench.start(3)

    async def send(self, bench, words, nbits):
        """Host plan for one frame: push its words, raise flag 3, then wait
        the frame's nominal duration plus the gap (no polling)."""
        sh = 16 - self.v["W"] if self.v["order"] == "msb" else 0
        for x in words:                                     # MSB first: the word left-justified
            await bench.push(0, (x << sh) & 0xFFFF)
        await bench.write(0x6C, 1 << 3)                     # FLAG_SET: frame ready
        await bench.run(self.frame_clocks(nbits))

    def frame_clocks(self, nbits):
        return int((nbits + GAP_BITS + 3) * CLK / self.v["rate"]) + 200


# ------------------------------------------------------------------ decoder
# Written from the parameters only; it imports nothing from the generator
# above except the parameter helpers that define the wire format
# (frame_bits' parts: header, word order, CRC, stuffing), which are the
# declared format itself.

def _runs(samples, bit):
    out, prev, n = [], None, 0
    for s in samples:
        b = (s >> bit) & 1
        if b == prev:
            n += 1
        else:
            if prev is not None:
                out.append([prev, n])
            prev, n = b, 1
    if prev is not None:
        out.append([prev, n])
    return out


def _q(L, u, k_hint=None):
    k = max(1, int(round(L / u)))
    ok = abs(L - k * u) <= DEC_UNIT_TOL * u + DEC_RATE_TOL * k * u + 2
    return k, ok


def decode(v, samples):
    """(frames, problems): frames as lists of words."""
    if v["topology"] == "async1":
        return _dec_word(v, samples) if v["framing"] == "word" else _dec_frame(v, samples)
    return _dec_clocked(v, samples)


def _bits_from_units(v, units):
    """units: a callable giving the level of unit k (or None past the end)."""
    c = v["code"]
    n = UNITS[c]
    k = 0
    prev_level = v["idle"]

    def bit(problems):
        nonlocal k, prev_level
        us = [units(k + j) for j in range(n)]
        if any(u is None for u in us):
            problems.append("frame cut off")
            return None
        k += n
        if c == "nrz":
            return us[0]
        if c == "nrzinv":
            return 1 - us[0]
        if c in ("nrzi", "nrzs"):
            t = us[0] != prev_level
            prev_level = us[0]
            return int(t) if c == "nrzi" else int(not t)
        if c in ("manch_ieee", "manch_thomas"):
            if us[0] == us[1]:
                problems.append(f"code violation at unit {k - 2}")
            return us[1] if c == "manch_ieee" else us[0]
        if c in ("fm0", "fm1"):
            if us[0] == prev_level:
                problems.append(f"no transition at bit start (unit {k - 2})")
            prev_level = us[1]
            mid = us[0] != us[1]
            return int(mid) if c == "fm0" else int(not mid)
        if c == "rz":
            if us[1] != 0:
                problems.append(f"RZ second half high (unit {k - 2})")
            return us[0]
        if c == "pwm":
            if us[0] != 1 or us[2] != 0:
                problems.append(f"PWM shape wrong (unit {k - 3})")
            return us[1]
    return bit, (lambda: k)


def _dec_frame(v, samples):
    """Frame-mode decoder. A frame starts at the first edge that leaves the
    idle level; its units are read at unit centres, re-synchronised on every
    edge that falls within 25 % of a unit (plus 2 clocks) of a unit boundary;
    an edge anywhere else inside a frame is an error. After the frame the
    line must return to idle within one bit time and stay idle for at least
    three bit times (the gap)."""
    import bisect
    C = CLK / v["rate"]
    u = C / UNITS[v["code"]]
    tol = 0.25 * u + 2
    line = [s & 1 for s in samples]
    n = len(line)
    idle = v["idle"]
    edges = [k for k in range(1, n) if line[k] != line[k - 1]]
    frames, problems = [], []
    if line and line[0] != idle:
        problems.append("capture does not start idle")
    ei = 0
    while ei < len(edges):
        s0 = edges[ei]
        if line[s0] == idle:              # a return to idle, not a frame start
            ei += 1
            continue
        pos = float(s0)
        fp = []
        cnt = [0]

        def unit(k, _st={"k": 0}):
            nonlocal pos
            c = pos + u / 2
            if c >= n:
                return None
            lvl = line[int(c)]
            nom = pos + u
            a = bisect.bisect_left(edges, pos + 0.5)
            b = bisect.bisect_right(edges, pos + 1.5 * u)
            near = [e for e in edges[a:b] if abs(e - nom) <= tol]
            off = [e for e in edges[a:b] if e < nom - tol]
            if off:
                fp.append(f"edge off the unit grid at clock {off[0]}")
            cnt[0] += 1
            if near:
                K = cnt[0]                    # cumulative: the rate, not only each run
                if abs(near[0] - (s0 + K * u)) > DEC_RATE_TOL * K * u + tol:
                    fp.append(f"edge at unit {K} is {near[0] - s0} clocks from the frame start, "
                              f"nominal {K * u:.0f}: rate off")
            pos = float(near[0]) if near else nom
            return lvl
        bitf, used = _bits_from_units(v, unit)
        hdr = header_bits(v)
        got = [bitf(fp) for _ in hdr]
        first_resync = [None]
        if got != hdr:
            fp.append(f"header {got} != {hdr}")
        st = v.get("stuff")
        nbits = v["N"] * v["W"] + (v["crc"]["w"] if v.get("crc") else 0)
        data, run = [], 0
        while len(data) < nbits and not fp:
            b = bitf(fp)
            if b is None:
                break
            data.append(b)
            if st:
                run = run + 1 if b == st["s"] else 0
                if run == st["R"]:
                    sb = bitf(fp)
                    if sb != 1 - st["s"]:
                        fp.append("missing stuff bit")
                    run = 0
        if len(data) == nbits and not fp:
            W = v["W"]
            words = []
            for k in range(v["N"]):
                wb = data[k * W:(k + 1) * W]
                words.append(sum(b << q for q, b in enumerate(wb)) if v["order"] == "lsb"
                             else sum(b << (W - 1 - q) for q, b in enumerate(wb)))
            if v.get("crc") and crc_bits(v, data[:v["N"] * W]) != data[v["N"] * W:]:
                fp.append("CRC mismatch")
            frames.append(words)
        # the end: idle within one bit time of the frame's end, then a gap
        end = pos
        k = bisect.bisect_left(edges, end - tol)
        while k < len(edges) and edges[k] <= end + C and line[edges[k]] != idle:
            k += 1
        back = edges[k] if k < len(edges) and edges[k] <= end + C + tol else None
        if line[min(n - 1, int(end + C + tol))] != idle:
            fp.append("line does not return to idle after the frame")
        nxt = bisect.bisect_right(edges, (back or end) + 0.5)
        if nxt < len(edges) and edges[nxt] - max(back or end, end) < 3 * C - tol:
            fp.append("gap after the frame shorter than three bit times")
        problems += fp
        ei = max(nxt, ei + 1)
    return frames, problems


def _dec_word(v, samples):
    C = CLK / v["rate"]
    line = [(s & 1) if v["code"] == "nrz" else 1 - (s & 1) for s in samples]
    n = len(line)
    words, starts, problems = [], [], []
    if line and line[0] != 1:
        problems.append("capture does not start idle")
    nb = 1 + v["W"] + (v["parity"] != "none") + v["stop"]
    i = 0
    while i < n:
        if line[i]:
            i += 1
            continue
        s = i
        if s + (nb - 0.5) * C >= n:
            problems.append("word cut off")
            break
        bits = [line[int(s + (k + 0.5) * C)] for k in range(nb)]
        for j in range(s + 1, int(s + (nb - 0.5) * C)):
            if line[j] != line[j - 1]:
                p = (j - s) / C
                if abs(p - round(p)) > 0.2:
                    problems.append(f"edge off the bit grid at {j}")
                    break
        if bits[0] != 0:
            problems.append("bad start bit")
        d = bits[1:1 + v["W"]]
        if v["parity"] != "none":
            p = bits[1 + v["W"]]
            want = sum(d) & 1 if v["parity"] == "even" else 1 - (sum(d) & 1)
            if p != want:
                problems.append("parity error")
        if any(b != 1 for b in bits[nb - v["stop"]:]):
            problems.append("stop bit error")
        W = v["W"]
        words.append(sum(b << k for k, b in enumerate(d)) if v["order"] == "lsb"
                     else sum(b << (W - 1 - k) for k, b in enumerate(d)))
        starts.append(s)
        i = int(s + (nb - 0.5) * C)
        while i < n and not line[i]:
            i += 1
    # group words into frames: a gap of >= 3 bit times between words ends a frame
    frames, cur, last_end = [], [], None
    for wd, s in zip(words, starts):
        if cur and s - last_end >= 3 * C:
            frames.append(cur)
            cur = []
        cur.append(wd)
        last_end = s + nb * C
    if cur:
        frames.append(cur)
    return frames, problems


def _dec_clocked(v, samples):
    C = CLK / v["rate"]
    ci = v["cpol"]
    sync3 = v["topology"] == "sync3"
    problems = []
    if samples and (((samples[0] >> 1) & 1) != ci or (sync3 and not (samples[0] >> 2) & 1)):
        problems.append("capture does not start idle")
    # sampling edges: leading (from idle level) for CPHA 0, trailing for CPHA 1
    want_to = (1 - ci) if v["cpha"] == 0 else ci
    edges, dedges = [], []
    for i in range(1, len(samples)):
        a, b = samples[i - 1], samples[i]
        if ((a ^ b) >> 1) & 1 and ((b >> 1) & 1) == want_to:
            edges.append(i)
        if (a ^ b) & 1:
            dedges.append(i)
    # frames: by select (sync3) or by gaps of >= 3 bit times between sampling edges
    groups = []
    if sync3:
        sel = [(s >> 2) & 1 for s in samples]
        k, i = 0, 0
        while i < len(sel):
            if sel[i] == 0:
                j = i
                while j < len(sel) and sel[j] == 0:
                    j += 1
                g = [e for e in edges if i <= e < j]
                stray = [e for e in edges if e >= j and (not groups and False)]
                groups.append(g)
                i = j
            else:
                i += 1
        inside = {e for g in groups for e in g}
        if any(e not in inside for e in edges):
            problems.append("clock edge outside select")
    else:
        cur = []
        for e in edges:
            if cur and e - cur[-1] >= 3 * C:
                groups.append(cur)
                cur = []
            cur.append(e)
        if cur:
            groups.append(cur)
    import bisect
    frames = []
    nbits = len(header_bits(v)) + v["N"] * v["W"] + (v["crc"]["w"] if v.get("crc") else 0)
    for g in groups:
        for a, b in zip(g, g[1:]):
            if abs((b - a) - C) > 0.02 * C + 2:
                problems.append(f"clock period {b - a} clocks, nominal {C:.1f}")
                break
        if len(g) > 4 and abs((g[-1] - g[0]) - (len(g) - 1) * C) > DEC_RATE_TOL * (len(g) - 1) * C + 2:
            problems.append(f"clock rate off: {len(g) - 1} periods in {g[-1] - g[0]} clocks")
        for e in g:
            k = bisect.bisect_left(dedges, e - 2)
            if k < len(dedges) and dedges[k] <= e + 2:
                problems.append(f"data changes within 2 clocks of the sampling edge at {e}")
                break
        bits = [samples[e] & 1 for e in g]
        if len(bits) != nbits:
            problems.append(f"frame of {len(bits)} bits, expected {nbits}")
            continue
        hdr = header_bits(v)
        if bits[:len(hdr)] != hdr:
            problems.append("header wrong")
        data = bits[len(hdr):]
        W = v["W"]
        words = []
        for n in range(v["N"]):
            wb = data[n * W:(n + 1) * W]
            words.append(sum(b << k for k, b in enumerate(wb)) if v["order"] == "lsb"
                         else sum(b << (W - 1 - k) for k, b in enumerate(wb)))
        if v.get("crc") and crc_bits(v, data[:v["N"] * W]) != data[v["N"] * W:]:
            problems.append("CRC mismatch")
        frames.append(words)
    return frames, problems


# ------------------------------------------------------------------ ideal waveform (decoder self-check)

def ideal(v, frames, rng=None):
    """An ideal capture of frames, built from the format alone (no firmware):
    the decoder must accept it, or the decoder is wrong (a harness fault)."""
    C = CLK / v["rate"]
    out = []
    lead = int(10 * C) + 100

    def put(level, dur):
        out.extend([level] * int(round(dur)))
    if v["topology"] != "async1":
        ci = v["cpol"]
        sync3 = v["topology"] == "sync3"
        base = (ci << 1) | (4 if sync3 else 0)
        out.extend([base] * lead)
        for fr in frames:
            bits = frame_bits(v, fr)
            sel = 0 if sync3 else 0
            h = C / 2
            out.extend([(ci << 1)] * int(h)) if sync3 else None
            for b in bits:
                if v["cpha"] == 0:
                    out.extend([b | (ci << 1)] * int(round(h)))
                    out.extend([b | ((1 - ci) << 1)] * int(round(C - h)))
                else:
                    out.extend([b | ((1 - ci) << 1)] * int(round(h)))
                    out.extend([b | (ci << 1)] * int(round(C - h)))
            if sync3:
                out.extend([(ci << 1) | (bits[-1] if bits else 0)] * int(h))
            out.extend([base] * int(6 * C))
        return out
    idle = v["idle"]
    put(idle, lead)
    for fr in frames:
        bits = frame_bits(v, fr)
        c = v["code"]
        if v["framing"] == "word":
            for b in bits:
                put(b if c == "nrz" else 1 - b, C)
            put(idle, 6 * C)
            continue
        lvl = idle
        for b in bits:
            if c == "nrz":
                put(b, C)
            elif c == "nrzinv":
                put(1 - b, C)
            elif c in ("nrzi", "nrzs"):
                if (b == 1) == (c == "nrzi"):
                    lvl = 1 - lvl
                put(lvl, C)
            elif c == "manch_ieee":
                put(1 - b, C / 2)
                put(b, C / 2)
            elif c == "manch_thomas":
                put(b, C / 2)
                put(1 - b, C / 2)
            elif c in ("fm0", "fm1"):
                lvl = 1 - lvl
                put(lvl, C / 2)
                if (b == 1) == (c == "fm0"):
                    lvl = 1 - lvl
                put(lvl, C / 2)
            elif c == "rz":
                put(b, C / 2)
                put(0, C / 2)
            elif c == "pwm":
                put(1, C / 3)
                put(b, C / 3)
                put(0, C / 3)
        put(idle, 6 * C)
    return out


# ------------------------------------------------------------------ running

def frames_for(v):
    r = random.Random(hashlib.sha256(f"protosweep-data:{v['index']}:{json.dumps(v, sort_keys=True)}".encode()).hexdigest())
    return [[r.getrandbits(v["W"]) for _ in range(v["N"])] for _ in range(FRAMES)]


class _Rec:
    def __init__(self):
        self.samples = []

    def step(self, wires):
        self.samples.append(wires & 7)


async def run_variant(bench, v, mutate=None):
    """Generate, run, decode. Returns a result dict (outcome PASS / FAIL /
    INFEASIBLE / HARNESS)."""
    res = {"index": v["index"], "variant": v}
    try:
        g = Gen(v).build()
    except Infeasible as e:
        res.update(outcome="INFEASIBLE", why=str(e))
        return res
    if mutate:
        mutate(g)
    res.update(T=g.T, clkdiv=g.d, rate_err=round(g.err, 6), words_a=len(g.prog_a.code),
               words_b=len(g.prog_b.code), enc=encodings(g))
    frames = frames_for(v)
    # the decoder must accept the ideal capture first; else the decoder is wrong
    ifr, ip = decode(v, ideal(v, frames))
    if ifr != frames or ip:
        res.update(outcome="HARNESS", why=f"decoder rejects the ideal capture: {ip[:3]} {ifr[:2]} != {frames[:2]}")
        return res
    rec = _Rec()
    bench.monitor(rec)
    first = bench.cycles
    await g.setup(bench)
    start = bench.cycles - first
    for fr in frames:
        await g.send(bench, fr, len(frame_bits(v, fr)))
    await bench.run(int(4 * CLK / v["rate"]) + 200)
    wire = rec.samples[start:]
    got, probs = decode(v, wire)
    ok = got == frames and not probs
    res.update(outcome="PASS" if ok else "FAIL", clocks=bench.cycles, frames=len(frames),
               why=None if ok else f"{probs[:4]} got {got[:3]} want {frames[:3]}")
    res["_wire"] = wire
    res["_frames"] = frames
    return res


def encodings(g):
    """Instruction encodings the two programs use: opcode plus the operand
    form that selects behaviour (source/destination, condition, op)."""
    names = collections.Counter()
    for src in (g.src_a, g.src_b):
        for ln in src.splitlines():
            t = ln.split(";")[0].strip()
            if not t or t.startswith(".") or t.endswith(":"):
                continue
            t = t.split(" side ")[0].split("[")[0].strip()
            parts = t.replace(",", " ").split()
            op = parts[0]
            if op in ("mov",):
                key = f"mov {parts[1]}, {parts[2] if len(parts) > 2 else ''}"
                key = key.replace("~", "~").strip()
                if len(parts) > 3:
                    key += " + " + parts[-1]
            elif op in ("jmp", "ljmp"):
                key = f"{op} {parts[1]}" if len(parts) > 2 else f"{op} (always)"
            elif op in ("set", "skip", "wait", "out", "in", "clr"):
                key = f"{op} {' '.join(parts[1:3])}" if op == "wait" else f"{op} {parts[1]}"
                if op == "wait":
                    key = f"wait {parts[1]} {parts[2]}"
                if op == "skip":
                    key = f"skip {parts[1]}"
            else:
                key = op + (" " + parts[1] if len(parts) > 1 and op in ("pull", "push") else "")
            names[key] += 1
    return dict(names)


def _one(args):
    beacon, i = args
    from pemu.bench import ModelBench
    v = variant(beacon, i)
    t0 = time.time()
    try:
        r = asyncio.run(run_variant(ModelBench(), v))
    except Exception as e:                       # noqa: BLE001 - a harness fault
        r = {"index": i, "variant": v, "outcome": "HARNESS", "why": repr(e),
             "trace": traceback.format_exc()[-1500:]}
    r.pop("_wire", None)
    r.pop("_frames", None)
    r["wall_s"] = round(time.time() - t0, 2)
    return r


def run(beacon, count, out, jobs, first=0):
    import concurrent.futures as cf
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "results.jsonl")
    done = set()
    if os.path.exists(path):
        for ln in open(path):
            done.add(json.loads(ln)["index"])
    todo = [(beacon, i) for i in range(first, first + count) if i not in done]
    t0 = time.time()
    with cf.ProcessPoolExecutor(jobs) as ex, open(path, "a") as f:
        for n, r in enumerate(ex.map(_one, todo, chunksize=1)):
            f.write(json.dumps(r, sort_keys=True) + "\n")
            f.flush()
            if n % 50 == 0:
                print(f"{n + 1}/{len(todo)} {time.time() - t0:.0f}s last {r['index']} {r['outcome']}", flush=True)
    return path


# ------------------------------------------------------------------ report

def rate_band(rate):
    for b in (100e3, 300e3, 1e6, 3e6, 12.5e6 + 1):
        if rate < b:
            return {100e3: "<100k", 300e3: "100k-300k", 1e6: "300k-1M", 3e6: "1M-3M"}.get(b, ">=3M")


def dims(v):
    st = v.get("stuff")
    crc = v.get("crc")
    return {"topology": v["topology"], "code": v["code"], "framing": v["framing"],
            "rate_band": rate_band(v["rate"]), "W": v["W"], "N": v["N"], "order": v["order"],
            "parity": v.get("parity", "-"), "stop": v.get("stop", "-"),
            "preamble": ("-" if v["framing"] == "word" else
                         "0" if not v.get("preamble") else "1-7" if v["preamble"] < 8 else "8-16"),
            "sync": v.get("sync", "-"), "crc": ("-" if v["framing"] == "word" else
                                               "none" if not crc else f"w{crc['w']}/{crc['init']}"),
            "stuff": ("-" if v["framing"] == "word" else "none" if not st else f"R{st['R']}/s{st['s']}"),
            "idle": v["idle"], "cpol": v.get("cpol", "-"), "cpha": v.get("cpha", "-")}


def report(out):
    rs = [json.loads(ln) for ln in open(os.path.join(out, "results.jsonl"))]
    rs.sort(key=lambda r: r["index"])
    cnt = collections.Counter(r["outcome"] for r in rs)
    L = [f"# Coverage sweep: report ({os.path.basename(os.path.abspath(out))})", "",
         f"Variants: {len(rs)}. " + ", ".join(f"{k} {cnt[k]}" for k in ("PASS", "FAIL", "INFEASIBLE", "HARNESS")), ""]
    feas = [r for r in rs if r["outcome"] in ("PASS", "FAIL")]
    L += ["## Per dimension (feasible variants: pass / run; infeasible)", ""]
    for d in DIMENSIONS:
        c = collections.defaultdict(lambda: [0, 0, 0])
        for r in rs:
            k = str(dims(r["variant"])[d])
            if r["outcome"] == "PASS":
                c[k][0] += 1
            if r["outcome"] in ("PASS", "FAIL"):
                c[k][1] += 1
            if r["outcome"] == "INFEASIBLE":
                c[k][2] += 1
        items = sorted(c.items(), key=lambda kv: (len(kv[0]), kv[0]))
        L.append(f"- **{d}**: " + "; ".join(f"{k}: {a}/{b}" + (f" (+{x} inf.)" if x else "")
                                            for k, (a, b, x) in items))
    L += ["", "## Pairwise coverage (feasible variants)", ""]
    pairs_seen, pairs_total = 0, 0
    values = {d: sorted({str(dims(r["variant"])[d]) for r in rs}) for d in DIMENSIONS}
    seen = collections.defaultdict(set)
    for r in feas:
        dd = dims(r["variant"])
        for a in range(len(DIMENSIONS)):
            for b in range(a + 1, len(DIMENSIONS)):
                seen[(DIMENSIONS[a], DIMENSIONS[b])].add((str(dd[DIMENSIONS[a]]), str(dd[DIMENSIONS[b]])))
    possible = collections.defaultdict(set)      # value pairs that occur in the space at all (all variants)
    for r in rs:
        dd = dims(r["variant"])
        for a in range(len(DIMENSIONS)):
            for b in range(a + 1, len(DIMENSIONS)):
                possible[(DIMENSIONS[a], DIMENSIONS[b])].add((str(dd[DIMENSIONS[a]]), str(dd[DIMENSIONS[b]])))
    for key in sorted(possible):
        pairs_total += len(possible[key])
        pairs_seen += len(seen[key])
    L.append(f"Value pairs drawn in this run (any outcome): {pairs_total}; exercised on a feasible "
             f"variant: {pairs_seen} ({100 * pairs_seen / max(1, pairs_total):.1f} %). Pairs drawn only "
             "on infeasible variants are listed under the infeasible region.")
    L += ["", "## Instruction encodings used (feasible variants)", ""]
    enc = collections.Counter()
    for r in feas:
        for k in r.get("enc", {}):
            enc[k] += 1
    L.append("; ".join(f"`{k}` {n}" for k, n in sorted(enc.items())))
    L += ["", "## Infeasible region", ""]
    why = collections.Counter(r["why"].split(":")[0] for r in rs if r["outcome"] == "INFEASIBLE")
    for k, n in why.most_common():
        L.append(f"- {k}: {n}")
    inf = [r for r in rs if r["outcome"] == "INFEASIBLE"]
    if inf:
        by = collections.defaultdict(list)
        for r in inf:
            by[r["variant"]["code"]].append(r["variant"]["rate"])
        L.append("")
        L.append("Lowest infeasible rate per code (bit/s): " + "; ".join(
            f"{c} {min(x):,.0f}" for c, x in sorted(by.items())))
        okr = collections.defaultdict(list)
        for r in feas:
            okr[r["variant"]["code"]].append(r["variant"]["rate"])
        L.append("Highest feasible rate per code (bit/s): " + "; ".join(
            f"{c} {max(x):,.0f}" for c, x in sorted(okr.items())))
    fails = [r for r in rs if r["outcome"] in ("FAIL", "HARNESS")]
    L += ["", "## Failures and harness faults", ""]
    for r in fails[:200]:
        L.append(f"- {r['index']} {r['outcome']}: {json.dumps(dims(r['variant']))} rate {r['variant']['rate']}: {str(r.get('why'))[:300]}")
    if not fails:
        L.append("None.")
    text = "\n".join(L) + "\n"
    with open(os.path.join(out, "REPORT.md"), "w") as f:
        f.write(text)
    print(text[:3000])


# ------------------------------------------------------------------ controls

def controls(beacon, out, count):
    """Negative controls (SWEEP-PROTOCOLS.md, "Controls"), on the first
    `count` feasible variants: each must FAIL the decoder."""
    from pemu.bench import ModelBench
    os.makedirs(out, exist_ok=True)
    tot = collections.Counter()
    rej = collections.Counter()
    lines = []
    i = 0
    n = 0
    while n < count:
        v = variant(beacon, i)
        i += 1
        try:
            Gen(v).build()
        except Infeasible:
            continue
        n += 1
        r = asyncio.run(run_variant(ModelBench(), v))
        if r["outcome"] != "PASS":
            lines.append(f"{v['index']}: not a pass ({r['outcome']}); controls skipped")
            continue
        wire, frames = r["_wire"], r["_frames"]
        prng = random.Random(f"ctl:{v['index']}")
        cases = {}
        # 1. one data bit wrong: the first frame's first word changed
        bad = [list(f) for f in frames]
        bad[0][0] ^= 1 << prng.randrange(v["W"])
        cases["wrong_word"] = (wire, bad)
        # 2. an edge moved by 40 % of a unit, mid-capture
        C = CLK / v["rate"]
        u = C / UNITS.get(v["code"], 2)
        bit = 0 if v["topology"] == "async1" else 1        # clocked: move a sampling clock edge
        edges = [k for k in range(1, len(wire)) if (wire[k] >> bit) & 1 != (wire[k - 1] >> bit) & 1]
        if bit:
            want = (1 - v["cpol"]) if v["cpha"] == 0 else v["cpol"]
            edges = [k for k in edges if (wire[k] >> 1) & 1 == want]
        if edges:
            e = edges[len(edges) // 2]
            sh = max(3, int(0.4 * (u if bit == 0 else C)))
            w2 = list(wire)
            m = 1 << bit
            for k in range(e, min(len(w2), e + sh)):
                w2[k] = (w2[k] & ~m) | (w2[e - 1] & m)
            cases["edge_moved"] = (w2, frames)
        # 3. capture cut in the middle of the last frame
        if edges:
            edges0 = [k for k in range(1, len(wire)) if wire[k] & 1 != wire[k - 1] & 1] or edges
            cut = edges0[int(len(edges0) * 0.9)]
            idle = wire[0]
            cases["cut"] = (wire[:cut] + [idle] * int(20 * C), frames)
        # 4. decoded with the other bit order
        v2 = dict(v, order="msb" if v["order"] == "lsb" else "lsb")
        cases["wrong_order_decoder"] = ("V2", frames)
        # 5. rate 3 % off (decoder told the wrong rate)
        v3 = dict(v, rate=v["rate"] * 1.03)
        cases["rate_3pct_decoder"] = ("V3", frames)
        # 6. a firmware mutant: the line coder's divider 3 % (at least 1) slower
        def slow(g):
            g.d = max(g.d + 1, round((g.d + 1) * 1.03) - 1)
            g.cfg_b.clkdiv = g.d
        rm = asyncio.run(run_variant(ModelBench(), v, mutate=slow))
        tot["firmware_clkdiv_mutant"] += 1
        rej["firmware_clkdiv_mutant"] += rm["outcome"] != "PASS"
        lines.append(f"{v['index']} firmware_clkdiv_mutant: {'rejected' if rm['outcome'] != 'PASS' else 'ACCEPTED'}")
        for name, (w, fr) in cases.items():
            if w == "V2":
                got, p = decode(v2, wire)
            elif w == "V3":
                got, p = decode(v3, wire)
            else:
                got, p = decode(v, w)
            ok = got == fr and not p
            # a word whose bits read the same both ways is not a control
            if name == "wrong_order_decoder" and all(
                    word_bits(v, x) == word_bits(v2, x) for f in frames for x in f):
                continue
            tot[name] += 1
            rej[name] += not ok
            lines.append(f"{v['index']} {name}: {'rejected' if not ok else 'ACCEPTED'}")
    summary = [f"{k}: {rej[k]} of {tot[k]} rejected" for k in sorted(tot)]
    with open(os.path.join(out, "controls.txt"), "w") as f:
        f.write("\n".join(summary + [""] + lines) + "\n")
    print("\n".join(summary))
    return tot, rej


# ------------------------------------------------------------------ RTL sample

ATTEMPT = '''"""Coverage sweep variant {index} as a wire-judged attempt (test/test_wire_rtl.py).
Generated by tools/protosweep.py rtl-sample (not committed); do not edit."""
import os
import sys

sys.path.insert(0, {tools!r})
import protosweep as _P                     # noqa: E402

SEED_KEY = "sweep"
BEACON = {beacon!r}
INDEX = {index}


async def scenario(b, rng):
    r = await _P.run_variant(b, _P.variant(BEACON, INDEX))
    r.pop("_wire", None)
    r.pop("_frames", None)
    if r["outcome"] != "PASS":
        raise AssertionError(f"variant {{INDEX}}: {{r['outcome']}}: {{r.get('why')}}")
    r["verdict"] = "PASS"
    return r
'''


def rtl_sample(beacon, d, k, results):
    """k variants drawn from the feasible ones (by sha256 of the beacon)."""
    rs = [json.loads(ln) for ln in open(results)]
    feas = sorted([r["index"] for r in rs if r["outcome"] in ("PASS", "FAIL")],
                  key=lambda i: hashlib.sha256(f"rtl-sample:{beacon}:{i}".encode()).hexdigest())[:k]
    os.makedirs(d, exist_ok=True)
    for i in sorted(feas):
        p = os.path.join(d, f"v{i:05d}")
        os.makedirs(p, exist_ok=True)
        with open(os.path.join(p, "attempt.py"), "w") as f:
            f.write(ATTEMPT.format(index=i, beacon=beacon, tools=HERE))
    with open(os.path.join(d, "SAMPLE.txt"), "w") as f:
        f.write("\n".join(f"v{i:05d}" for i in sorted(feas)) + "\n")
    print(" ".join(f"v{i:05d}" for i in sorted(feas)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd")
    ap.add_argument("dir", nargs="?")
    ap.add_argument("--beacon")
    ap.add_argument("--count", type=int, default=200)
    ap.add_argument("--first", type=int, default=0)
    ap.add_argument("--index", type=int)
    ap.add_argument("--out")
    ap.add_argument("-j", type=int, default=4)
    ap.add_argument("--k", type=int, default=20)
    ap.add_argument("--results")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args()
    if a.cmd == "run":
        run(a.beacon, a.count, a.out, a.j, a.first)
    elif a.cmd == "one":
        from pemu.bench import ModelBench
        v = variant(a.beacon, a.index)
        print(json.dumps(v))
        try:
            g = Gen(v).build()
            if a.show:
                print(f"T={g.T} clkdiv={g.d} err={g.err:.5f}\n--- framer\n{g.src_a}--- coder\n{g.src_b}")
        except Infeasible as e:
            print("INFEASIBLE", e)
            return
        r = asyncio.run(run_variant(ModelBench(), v))
        r.pop("_wire", None)
        r.pop("_frames", None)
        print(json.dumps(r, indent=1, default=str)[:3000])
    elif a.cmd == "report":
        report(a.dir)
    elif a.cmd == "controls":
        controls(a.beacon, a.out, a.count)
    elif a.cmd == "rtl-sample":
        rtl_sample(a.beacon, a.dir, a.k, a.results)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
