"""Three protocols at once, and a live swap of one engine (swap3).

Engine 0 sends UART (uart_tx.pasm, CLKDIV 53, 115,741 Bd) and engine 1 SPI
(spi_master.pasm, CLKDIV 12, 961.5 kHz SCK, 16-bit words, autopush off), both
from DMA rings that run forever over packet RAM words 0-127. Engine 2 runs
ws2812.pasm (CLKDIV 5) from a ring over the whole RAM and is swapped, live,
to i2c_master.pasm (CLKDIV 14) and back, K times. The swap touches only
engine 2's own registers: CTRL2, BANK, its DMA channel, FLUSH2, IMEM_SEL = 4
and RESTART2 (and PIN_CLR of engine 2's own WS2812 pin). It never writes
CTRL, PIN_OUT or PIN_OE. The claim: engines 0 and 1 do not move by one clock.

The shipped programs are used unchanged. The register sequences here are
the single source for the simulation (pemu.swap3_sim, test/test_swap3_rtl.py),
the dry run and the board run:

    python3 -m pemu.swap3 --dry                 # model behind the bridge protocol
    python3 -m pemu.swap3 --dry --control imem7    # negative controls (must FAIL)
    python3 -m pemu.swap3 --dry --control freeze1
    python3 -m pemu.swap3 --port /dev/cu.usbserial-XXXX1 --checker /dev/cu.usbmodemXXXX
                                                # the board run (Basys 3 + XIAO checker)

Swap order (the design plan's, with one deviation):
the plan stops engine 2 (CTRL2 = 0) first, then its DMA. Here the DMA is
stopped first and the host waits until engine 2 has sent its last queued
byte and is stalled at the line-low `out` (TX level 0, STALLED), so every
WS2812 bit on the wire is complete and the checker can judge all of them.
The registers written are the same. From I2C the host first takes all 13
result words, so the bus is free (both lines released) when it swaps.
"""

import argparse
import hashlib
import json
import os
import sys
import time

from .host import EngineConfig, config_writes, load_writes, reset_writes, start_writes
from .model import (A_BANK, A_CTRL2, A_DMA0, A_DMA1, A_DMA0_ADDR, A_DMA0_COUNT, A_FLAGS,
                    A_IMEM_SEL, A_PIN_CLR, A_RAM_ADDR, A_RAM_DATA, DMA_FOREVER, R_FIFO,
                    R_STATUS, dma_word)
from .scenarios import i2c_word, program

CLOCK = 50_000_000

# ----------------------------------------------------------------- pins (Chronium pin numbers)
MOSI, SCK, CS, MISO = 8, 9, 10, 11      # MISO: in_base only; nothing is read (autopush off)
UART_PIN, WS_PIN = 12, 13
SDA, SCL = 4, 5
E01_PINS = (MOSI, SCK, CS, UART_PIN)
E01_MASK = sum(1 << p for p in E01_PINS)
PMOD = {MOSI: "JB1", SCK: "JB2", CS: "JB3", UART_PIN: "JB7", WS_PIN: "JB8",
        SDA: "JA7", SCL: "JA8", 15: "JC4"}

# ----------------------------------------------------------------- timing
E0_DIV, E1_DIV, WS_DIV, I2C_DIV = 53, 12, 5, 14
UART_BIT = 8 * (E0_DIV + 1)              # 432 clocks: 115,741 Bd
UART_FRAME = 10 * UART_BIT               # 4,320 clocks start to start
SCK_PERIOD = 4 * (E1_DIV + 1)            # 52 clocks: 961.5 kHz
SPI_WORD = 16 * SCK_PERIOD               # 832 clocks
WS_TICK = WS_DIV + 1                     # 120 ns ticks: 0 = 3 + 8, 1 = 6 + 5 ticks
I2C_TICK = I2C_DIV + 1                   # 300 ns: SCL low >= 5 ticks (1.5 us), high >= 4 (1.2 us)

# ----------------------------------------------------------------- packet RAM
RING = 128                               # channels 0 and 1: short form, words 0-127, forever
WS_BASE = 128                            # channel 2 (WS2812): wide form from 128, forever
I2C_BASE = 1000                          # channel 2 (I2C): wide form, 13 words
I2C_ADDR = 0x50                          # the XIAO's I2C target address (7-bit)
I2C_REG = 0x10


def ring_word(k):
    """Word k of the ring (0-127): the UART sends the low byte k (a 0..127
    counter), the SPI the whole word, high byte a bijection of k."""
    return ((k * 167 + 59) & 0xFF) << 8 | k


def target_byte(i):
    """The XIAO I2C target's memory: byte i (read-only pattern)."""
    return (i * 73 + 0x5A) & 0xFF


def i2c_words():
    """One I2C phase: write 4 bytes (each equal to the target's pattern, which
    the target checks) at I2C_REG, then read them back with a repeated START
    (ACK, ACK, ACK, NAK + STOP)."""
    w = I2C_ADDR << 1
    data = [target_byte(I2C_REG + i) for i in range(4)]
    return ([i2c_word(w, start=True), i2c_word(I2C_REG)]
            + [i2c_word(d, stop=(i == 3)) for i, d in enumerate(data)]
            + [i2c_word(w, start=True), i2c_word(I2C_REG), i2c_word(w | 1, start=True)]
            + [i2c_word(ack=True)] * 3 + [i2c_word(ack=False, stop=True)])


def i2c_expect():
    """The 13 result words of one I2C phase: [8:1] SDA byte, [0] ACK (0 = ACK)."""
    w = I2C_ADDR << 1
    data = [target_byte(I2C_REG + i) for i in range(4)]
    sent = [w, I2C_REG] + data + [w, I2C_REG, w | 1]
    return [b << 1 for b in sent] + [d << 1 for d in data[:3]] + [data[3] << 1 | 1]


I2C_N = len(i2c_words())                 # 13


def ram_image():
    """All 1,024 words, written once before anything starts."""
    img = [ring_word(k) for k in range(RING)]
    img += [((k * 29 + 7) & 0xFF) << 8 | (k & 0xFF) for k in range(RING, 1024)]
    img[I2C_BASE:I2C_BASE + I2C_N] = i2c_words()
    return img


def ws_bytes(start=WS_BASE):
    """The WS2812 byte stream of one phase, cyclic: high bytes from `start`."""
    img = ram_image()
    k = start
    while True:
        yield img[k] >> 8
        k = (k + 1) % 1024


# ----------------------------------------------------------------- configuration
def uart_cfg():
    return EngineConfig(clkdiv=E0_DIV, out_base=UART_PIN, set_base=UART_PIN, set_count=1,
                        out_right=True, x=7)


def spi_cfg():
    return EngineConfig(clkdiv=E1_DIV, out_base=MOSI, in_base=MISO, side_base=SCK,
                        autopull=True, pull_thresh=16, autopush=False)


def ws_cfg():
    return EngineConfig(clkdiv=WS_DIV, out_base=WS_PIN, autopull=True, pull_thresh=8)


def i2c_cfg():
    return EngineConfig(clkdiv=I2C_DIV, out_base=SDA, set_base=SDA, set_count=1,
                        side_base=SCL, in_base=SDA, timeout=4000)


PROGRAMS = {"ws2812": (ws_cfg, WS_BASE, DMA_FOREVER), "i2c_master": (i2c_cfg, I2C_BASE, I2C_N)}


def setup_writes():
    """Everything before the start: the reset prelude (UART idle high; CS,
    SCK, MOSI and the WS2812 line low), the RAM image, three programs, their
    configuration and DMA channels. Engines stay disabled until start."""
    w = reset_writes(pin_out=1 << UART_PIN)
    w += [(A_RAM_ADDR, 0)] + [(A_RAM_DATA, v) for v in ram_image()]
    for e, name, cfg in ((0, "uart_tx", uart_cfg()), (1, "spi_master", spi_cfg()),
                         (2, "ws2812", ws_cfg())):
        p = program(name)
        w += load_writes(e, p) + config_writes(e, p, 0, cfg)
    w += [(A_DMA0, dma_word(0, 255, False)), (A_DMA1, dma_word(0, 255, False))]
    w += dma2_writes(WS_BASE, DMA_FOREVER)
    return w


def start():
    """One CTRL write restarts all three and enables 0, 1; CTRL2 enables 2."""
    return start_writes(7)


def dma2_writes(addr, count):
    return [(A_BANK, 1), (A_DMA0_ADDR, addr), (A_DMA0_COUNT, count), (A_BANK, 0)]


def stop_dma2():
    """Swap step 2 (done first here, see the module notes)."""
    return [(A_BANK, 1), (A_DMA0_COUNT, 0), (A_BANK, 0)]


CONTROLS = (None, "imem7", "freeze1")


def swap_writes(name, control=None):
    """Swap engine 2 to `name` (plan steps 1, 3-6). Negative controls, each
    must be caught: "imem7" loads the program with IMEM_SEL = 7 (engines 0
    and 1 get it too); "freeze1" adds one host write of engine 0's own first
    instruction word, unchanged, to its memory: engine 0 stands still for one
    clock (isa.md 2.1), so every later UART edge is 20 ns late."""
    assert control in CONTROLS
    cfgf, base, count = PROGRAMS[name]
    p = program(name)
    load = load_writes(2, p)
    assert load[0] == (A_IMEM_SEL, 4)
    imem_sel = 7 if control == "imem7" else 4
    extra = ([(A_IMEM_SEL, 1), (0, program("uart_tx").code[0])]
             if control == "freeze1" else [])
    return ([(A_CTRL2, 0)]                                   # 1. engine 2 off
            + stop_dma2()                                    # 2. (again: harmless)
            + [(A_CTRL2, 0x100), (A_PIN_CLR, 1 << WS_PIN)]   # 3. FLUSH2; WS2812 line low
            + extra
            + [(A_IMEM_SEL, imem_sel)] + load[1:]            # 4. engine 2's memory only
            + config_writes(2, p, 0, cfgf())                 # 5. BANK 1, 0x40-0x4A, BANK 0
            + dma2_writes(base, count)
            + [(A_CTRL2, 0x10), (A_CTRL2, 1)])               # 6. RESTART2, enable


def forbidden(writes):
    """Writes a swap must never make (CTRL, PIN_OUT, PIN_OE, RAM_DATA)."""
    return [(a, v) for a, v in writes if a in (0x60, 0x63, 0x64, A_RAM_DATA)]


# ----------------------------------------------------------------- the host program
class Swap3Host:
    """The run, over any `io` with write(addr, v), read(addr) -> int,
    wait(clocks) and now() -> seconds. The same code drives the model
    (pemu.swap3_sim), the dry run (bridge protocol to the model) and the
    board. Every step is logged with its time."""

    def __init__(self, io, control=None, log=None):
        self.io, self.control = io, control
        self.events = []
        self.i2c = []          # per I2C phase: the 13 result words
        self.e2 = "ws2812"
        self.log = log

    def _ev(self, what, **kw):
        e = {"t": round(self.io.now(), 6), "what": what, **kw}
        self.events.append(e)
        if self.log:
            self.log(json.dumps(e))

    def apply(self, writes):
        """The writes in order. An io with burst(addr, words) gets runs of
        RAM_DATA writes as bursts of 32 (the same bus writes, sooner)."""
        burst = getattr(self.io, "burst", None)
        i = 0
        while i < len(writes):
            a, v = writes[i]
            if burst and a == A_RAM_DATA:
                j = i
                while j < len(writes) and j - i < 32 and writes[j][0] == A_RAM_DATA:
                    j += 1
                burst(a, [w for _, w in writes[i:j]])
                i = j
                continue
            self.io.write(a, v)
            i += 1

    def e2_status(self):
        self.io.write(A_BANK, 1)
        st = self.io.read(0x40 + R_STATUS)
        self.io.write(A_BANK, 0)
        return st

    def setup(self, arm=None):
        """Setup writes; then `arm()` (the checker starts watching, every
        line at its idle level); then the start."""
        self.apply(setup_writes())
        self._ev("setup", writes=len(setup_writes()))
        if arm:
            self._ev("armed", reply=arm())
        self.apply(start())
        self._ev("start")

    def wait_e2_drained(self, limit=2000):
        """Until engine 2 has an empty TX FIFO and is stalled (WS2812: at the
        line-low autopull; I2C: at the idle pull, bus free)."""
        for _ in range(limit):
            st = self.e2_status()
            if (st >> 5) & 7 == 0 and st >> 11 & 1:
                return st
            self.io.wait(2000)
        raise TimeoutError("engine 2 did not drain")

    def drain_i2c(self, limit=4000):
        got = []
        self.io.write(A_BANK, 1)
        try:
            for _ in range(limit):
                if len(got) == I2C_N:
                    break
                n = (self.io.read(0x40 + R_STATUS) >> 8) & 7
                for _ in range(n):
                    got.append(self.io.read(0x40 + R_FIFO))
                if not n:
                    self.io.wait(2000)
        finally:
            self.io.write(A_BANK, 0)
        return got

    def swap(self, to):
        w = swap_writes(to, self.control)
        assert not forbidden(w)
        self._ev("swap_begin", to=to)
        self.apply(w)
        self.e2 = to
        self._ev("swap_end", to=to)

    def run(self, swaps, ws_clocks, after_clocks=0, arm=None):
        """`swaps` swaps, starting and (for an even count) ending on WS2812.
        A WS2812 phase lasts ws_clocks; an I2C phase lasts until its 13
        results are in."""
        self.setup(arm)
        for k in range(swaps):
            if self.e2 == "ws2812":
                self.io.wait(ws_clocks)
                self.apply(stop_dma2())
                self.wait_e2_drained()
                self.swap("i2c_master")
            else:
                got = self.drain_i2c()
                self.i2c.append(got)
                self._ev("i2c_results", ok=got == i2c_expect(), words=[hex(g) for g in got])
                self.wait_e2_drained()
                self.swap("ws2812")
        if self.e2 == "i2c_master":
            self.i2c.append(self.drain_i2c())
        self.io.wait(after_clocks or ws_clocks)
        self.apply(stop_dma2())          # a clean end: the last WS2812 byte completes
        self.wait_e2_drained()
        return self.finish()

    def finish(self):
        """End-of-run reads: sticky bits of every engine and FLAGS."""
        st = [self.io.read(0x40 + R_STATUS), self.io.read(0x50 + R_STATUS), self.e2_status()]
        flags = self.io.read(A_FLAGS)
        res = {"status": [hex(s) for s in st], "sticky": [s >> 12 & 7 for s in st],
               "flags": flags, "i2c_phases": len(self.i2c),
               "i2c_ok": all(g == i2c_expect() for g in self.i2c)}
        self._ev("finish", **res)
        return res


# ----------------------------------------------------------------- reference checkers
# The XIAO firmware implements the same rules (pico/swap3_checker); these run
# on the model's pins and define what "pass" means.

def runs(trace, pin):
    """[(level, start clock, length)] of one pin in a per-clock trace."""
    out, lvl, t0 = [], None, 0
    for t, v in enumerate(trace):
        b = v >> pin & 1
        if b != lvl:
            if lvl is not None:
                out.append((lvl, t0, t - t0))
            lvl, t0 = b, t
    if lvl is not None:
        out.append((lvl, t0, len(trace) - t0))
    return out


def check_uart(trace, pin=UART_PIN, bit=UART_BIT):
    """8N1 frames: bytes, framing errors, start-to-start intervals."""
    res = {"bytes": [], "framing": 0, "starts": []}
    t, n = 0, len(trace)
    while t < n:
        if trace[t] >> pin & 1:
            t += 1
            continue
        if t + 10 * bit > n:
            break
        mid = lambda i: trace[t + i * bit + bit // 2] >> pin & 1  # noqa: E731
        if mid(0) != 0:
            t += 1
            continue
        v = sum(mid(1 + i) << i for i in range(8))
        if mid(9) != 1:
            res["framing"] += 1
        res["bytes"].append(v)
        res["starts"].append(t)
        t += 9 * bit + bit // 2
        while t < n and not trace[t] >> pin & 1:
            t += 1
    return res


def check_spi(trace, sck=SCK, mosi=MOSI, cs=CS):
    """Mode 0, 16-bit words sampled at SCK rises while CS is low."""
    words, cur, nb, rises, cs_high = [], 0, 0, [], 0
    prev = 0
    for t, v in enumerate(trace):
        s = v >> sck & 1
        if v >> cs & 1:
            cs_high += 1
        if s and not prev:
            rises.append(t)
            cur = cur << 1 | (v >> mosi & 1)
            nb += 1
            if nb == 16:
                words.append(cur)
                cur, nb = 0, 0
        prev = s
    return {"words": words, "rises": rises, "cs_high_clocks": cs_high}


def check_ws(trace, pin=WS_PIN, tick=WS_TICK):
    """Bits per phase. A phase ends at a low gap longer than 50 ticks."""
    phases, cur, bad = [], [], []
    for lvl, t0, n in runs(trace, pin):
        if lvl == 1:
            if n == 3 * tick:
                cur.append(0)
            elif n == 6 * tick:
                cur.append(1)
            else:
                bad.append((t0, n))
        elif n > 50 * tick and cur:
            phases.append(cur)
            cur = []
    if cur:
        phases.append(cur)
    out = []
    for bits in phases:
        out.append(bytes(int("".join(map(str, bits[i:i + 8])), 2)
                         for i in range(0, len(bits) - len(bits) % 8, 8)))
    return {"phases": out, "bad_widths": bad, "partial_bits": [len(b) % 8 for b in phases]}


def judge(trace, host_res, swaps):
    """The GO rule on a simulated run's pins and the host's results."""
    u, s, w = check_uart(trace), check_spi(trace), check_ws(trace)
    nb = len(u["bytes"])
    exp_u = [k % RING for k in range(nb)]
    starts = u["starts"]
    iv = [b - a for a, b in zip(starts, starts[1:])]
    rises = s["rises"]
    sck_iv = {b - a for a, b in zip(rises, rises[1:])}
    exp_s = [ring_word(k % RING) for k in range(len(s["words"]))]
    ws_ok = []
    for ph in w["phases"]:
        g = ws_bytes()
        ws_ok.append(ph == bytes(next(g) for _ in range(len(ph))))
    r = {"uart_bytes": nb, "uart_seq_ok": u["bytes"] == exp_u, "uart_framing": u["framing"],
         "uart_intervals": sorted(set(iv)), "spi_words": len(s["words"]),
         "spi_ok": s["words"] == exp_s, "sck_intervals": sorted(sck_iv),
         "cs_high_clocks": s["cs_high_clocks"],
         "ws_phases": len(w["phases"]), "ws_ok": all(ws_ok) and len(ws_ok) > 0,
         "ws_bad_widths": len(w["bad_widths"]), "ws_partial": sum(w["partial_bits"]),
         "host": host_res}
    # SCK: 52 clocks within a word; a word boundary adds nothing (autopull, no stall)
    r["sck_ok"] = r["sck_intervals"] == [SCK_PERIOD]
    r["uart_iv_ok"] = r["uart_intervals"] == [UART_FRAME]
    r["go"] = bool(r["uart_seq_ok"] and not r["uart_framing"] and r["uart_iv_ok"]
                   and r["spi_ok"] and r["sck_ok"] and r["cs_high_clocks"] == 0
                   and r["ws_ok"] and not r["ws_bad_widths"] and not r["ws_partial"]
                   and r["ws_phases"] == swaps // 2 + 1
                   and host_res["i2c_ok"] and not any(host_res["sticky"])
                   and not host_res["flags"] & 2)
    return r


# ----------------------------------------------------------------- the checker's tables
def c_header():
    """pico/swap3_checker/swap3_tables.h: what the XIAO compares against."""
    img = ram_image()
    rows = lambda vals, n: ",\n".join("    " + ", ".join(f"0x{v:0{n}x}" for v in vals[i:i + 12])  # noqa: E731
                                      for i in range(0, len(vals), 12))
    return (f"// Generated by sw/pemu/swap3.py c_header(): do not edit.\n"
            f"// sha256(ram image) = {hashlib.sha256(bytes(b for w in img for b in (w >> 8, w & 255))).hexdigest()}\n"
            f"#pragma once\n#include <stdint.h>\n\n"
            f"#define SWAP3_RING {RING}\n#define SWAP3_WS_BASE {WS_BASE}\n"
            f"#define SWAP3_I2C_ADDR 0x{I2C_ADDR:02x}\n"
            f"#define SWAP3_UART_FRAME_NS {UART_FRAME * 20}\n#define SWAP3_UART_BIT_NS {UART_BIT * 20}\n"
            f"#define SWAP3_SCK_NS {SCK_PERIOD * 20}\n\n"
            f"// engines 0/1 ring: UART sends the low byte, SPI the word\n"
            f"static const uint16_t swap3_ring[{RING}] = {{\n{rows(img[:RING], 4)}\n}};\n\n"
            f"// WS2812: the high byte of every RAM word (channel 2 runs from WS_BASE, cyclic)\n"
            f"static const uint8_t swap3_ws_hi[1024] = {{\n{rows([w >> 8 for w in img], 2)}\n}};\n\n"
            f"// the I2C target's memory\n"
            f"static const uint8_t swap3_target[256] = {{\n{rows([target_byte(i) for i in range(256)], 2)}\n}};\n")


# ----------------------------------------------------------------- the GO rule
def _ivs(vals):
    if not vals:
        return {"iv_n": 0, "iv_min": 0, "iv_max": 0, "iv_sum": 0, "iv_dev": 0xFFFFFFFF}
    n, s = len(vals), sum(vals)
    d = max(max(vals) * n - s, s - min(vals) * n)
    return {"iv_n": n, "iv_min": min(vals), "iv_max": max(vals), "iv_sum": s,
            "iv_dev": -(-d // n)}


def reference_report(trace, i2c_log=()):
    """The XIAO checker's report (main.c's schema, 5 ns cycles = 1/4 clock),
    computed exactly from the chip's pins every clock from the arm on: what a
    perfect checker would say. The dry run uses it in place of the XIAO."""
    u, s, w = check_uart(trace), check_spi(trace), check_ws(trace)
    seq = sum(1 for a, b in zip(u["bytes"], u["bytes"][1:]) if b != (a + 1) & 0x7F)
    exp = [ring_word(k % RING) for k in range(len(s["words"]))]
    bad = [k for k, (g, e) in enumerate(zip(s["words"], exp)) if g != e]
    hs = [n for lvl, _, n in runs(trace, WS_PIN) if lvl == 1]
    los = [n for lvl, t0, n in runs(trace, WS_PIN)[1:-1] if lvl == 0 and n <= 50 * WS_TICK * 20]
    ns = lambda c: c * 20  # noqa: E731
    h0 = [ns(h) for h in hs if 220 <= ns(h) <= 380]
    h1 = [ns(h) for h in hs if 580 <= ns(h) <= 1000]
    byte_err = 0
    for ph in w["phases"]:
        g = ws_bytes()
        byte_err += sum(1 for b in ph if b != next(g))
    wr_ok = wr_bad = rd = 0
    state, ptr = None, None
    for e in i2c_log:
        if e in ("start", "stop"):
            state, ptr = ("addr" if e == "start" else None), None
        elif state == "addr":
            state = "read" if e[1] & 1 else "write"
        elif state == "write":
            if ptr is None:
                ptr = e[1]
            else:
                wr_ok += e[1] == target_byte(ptr & 255)
                wr_bad += e[1] != target_byte(ptr & 255)
                ptr += 1
        elif state == "read":
            rd += 1
    return {
        "checker": "swap3-reference", "version": 1, "sys_hz": 200_000_000, "cycle_ns": 5,
        "overrun": 0,
        "uart": {"frames": len(u["bytes"]), "seq_err": seq, "framing": u["framing"],
                 "first_byte": u["bytes"][0] if u["bytes"] else 0,
                 **_ivs([4 * (b - a) for a, b in zip(u["starts"], u["starts"][1:])])},
        "sck": {"rises": len(s["rises"]),
                **_ivs([4 * (b - a) for a, b in zip(s["rises"], s["rises"][1:])])},
        "spi": {"words": len(s["words"]), "err": len(bad), "first_bad": bad[0] if bad else 0},
        "ws": {"phases": len(w["phases"]), "bits": sum(len(p) * 8 for p in w["phases"]),
               "bytes": sum(len(p) for p in w["phases"]), "byte_err": byte_err,
               "partial": sum(1 for p in w["partial_bits"] if p), "high_bad": len(w["bad_widths"]),
               "low_bad": sum(1 for n in los if not 580 <= ns(n) <= 1000),
               "h0_ns": [min(h0, default=0), max(h0, default=0)],
               "h1_ns": [min(h1, default=0), max(h1, default=0)],
               "lo_ns": [ns(min(los, default=0)), ns(max(los, default=0))]},
        "i2c": {"wr_ok": wr_ok, "wr_bad": wr_bad, "rd": rd},
    }


def go_rule(rep, host, swaps, tee=None):
    """The GO rule (test/board/declarations/DRAFT-swap3.md). `rep` is the
    checker's report, `host` Swap3Host's finish() result, `tee` the CP2102's
    second judge (or None when it was not wired). Returns (go, [(check, ok, value)])."""
    i2c_phases, ws_phases = (swaps + 1) // 2, swaps // 2 + 1
    c = [
        ("checker kept up (no ring overrun)", not rep["overrun"], rep["overrun"]),
        ("UART: frames received", rep["uart"]["frames"] > 0, rep["uart"]["frames"]),
        ("UART: first byte 0 (ring starts at word 0)", rep["uart"]["first_byte"] == 0,
         rep["uart"]["first_byte"]),
        ("UART: 0 sequence gaps", rep["uart"]["seq_err"] == 0, rep["uart"]["seq_err"]),
        ("UART: 0 framing errors", rep["uart"]["framing"] == 0, rep["uart"]["framing"]),
        ("UART: every start-to-start interval within 1 PIO sample (10 ns) of the mean",
         rep["uart"]["iv_dev"] <= 2, f"{rep['uart']['iv_dev'] * 5} ns"),
        ("SCK: every period within 1 PIO sample (10 ns) of the mean",
         rep["sck"]["rises"] > 0 and rep["sck"]["iv_dev"] <= 2, f"{rep['sck']['iv_dev'] * 5} ns"),
        ("SPI: every word equals the ring", rep["spi"]["words"] > 0 and rep["spi"]["err"] == 0,
         f"{rep['spi']['err']} of {rep['spi']['words']}"),
        ("WS2812: one phase per WS2812 period", rep["ws"]["phases"] == ws_phases,
         rep["ws"]["phases"]),
        ("WS2812: highs in the V5 windows (0: 220-380 ns, 1: 580-1000 ns)",
         rep["ws"]["high_bad"] == 0, rep["ws"]["high_bad"]),
        ("WS2812: lows inside a phase in 580-1000 ns", rep["ws"]["low_bad"] == 0,
         rep["ws"]["low_bad"]),
        ("WS2812: every byte equals the RAM", rep["ws"]["bytes"] > 0 and rep["ws"]["byte_err"] == 0,
         f"{rep['ws']['byte_err']} of {rep['ws']['bytes']}"),
        ("WS2812: every phase ends on a whole byte", rep["ws"]["partial"] == 0, rep["ws"]["partial"]),
        ("I2C: every written byte ACKed and right (target)",
         rep["i2c"]["wr_ok"] == 4 * i2c_phases and rep["i2c"]["wr_bad"] == 0,
         f"{rep['i2c']['wr_ok']} ok, {rep['i2c']['wr_bad']} bad"),
        ("I2C: every result word right (chip: ACKs and read data)",
         host["i2c_phases"] == i2c_phases and host["i2c_ok"], host["i2c_phases"]),
        ("STATUS sticky bits clear, no I2C bus error flag",
         not any(host["sticky"]) and not host["flags"] & 2, host["status"]),
    ]
    if tee is not None:
        c.append(("CP2102 tee: same byte count, 0 gaps",
                  tee["bytes"] == rep["uart"]["frames"] and tee["seq_err"] == 0,
                  f"{tee['bytes']} bytes, {tee['seq_err']} gaps, sha256 {tee['sha256'][:16]}"))
    return all(ok for _, ok, _ in c), c


def tee_check(data):
    """The CP2102's bytes: a 0..127 counter from 0; SHA-256 of the stream."""
    seq = sum(1 for a, b in zip(data, data[1:]) if b != (a + 1) & 0x7F)
    return {"bytes": len(data), "seq_err": seq + (1 if data and data[0] != 0 else 0),
            "sha256": hashlib.sha256(bytes(data)).hexdigest(),
            "expected_sha256": hashlib.sha256(bytes(k % RING for k in range(len(data)))).hexdigest()}


# ----------------------------------------------------------------- links
class LinkIO:
    """Swap3Host's io on pemu_board.Pemu over pemu.fpga.SerialLink (the
    Basys 3's bridge, or DrySerial behind the same SerialLink)."""

    def __init__(self, chip, link):
        self.chip, self.link = chip, link
        self.writes = self.reads = 0

    def write(self, addr, value):
        self.writes += 1
        self.chip.write(addr, value)

    def burst(self, addr, words):
        self.writes += len(words)
        self.chip.write(addr, *words)

    def read(self, addr):
        self.reads += 1
        return self.chip.read(addr)

    def wait(self, n):
        self.link.sleep(n / CLOCK)

    def now(self):
        return self.link.clock()


class DrySerial:
    """A serial port with the Basys 3's UART-to-SPI bridge and the reference
    model behind it ('I', 'C', 'R', 'S'), every byte costing its wire time
    at 1,000,000 Bd and every read reply 1 ms (the USB round trip). The
    model has the XIAO's I2C target on pins 4/5 and the reset strap high."""

    BYTE_CLOCKS = 500
    READ_LATENCY = 50_000

    def __init__(self, cap=200_000_000):
        from .bench import ModelBench
        from .periph import I2cTarget
        from .swap3_sim import RecCore
        self.core = RecCore(strap=1, record=False)
        self.b = ModelBench(self.core)
        self.b.ui_drive = 0x80
        self.tgt = self.b.gpio(I2cTarget(SDA, SCL, address=I2C_ADDR, stretch=11))
        self.tgt.mem = [target_byte(i) for i in range(256)]
        self.rx = bytearray()
        self.cap = cap
        self.timeout = 1.0

    def _run(self, n):
        from .swap3_sim import _now
        if self.b.cycles + n > self.cap:
            raise TimeoutError(f"dry run: over {self.cap} clocks")
        _now(self.b.run(n))

    def reset_input_buffer(self):
        self.rx.clear()

    def write(self, data):
        from .model import is_port
        from .swap3_sim import _now
        data, i = bytes(data), 0
        while i < len(data):
            c = data[i:i + 1]
            if c in b"ICR":
                self._run(self.BYTE_CLOCKS)
                if c == b"I":
                    self.rx += b"PEMU"
                elif c == b"C":
                    self.rx += CLOCK.to_bytes(4, "big")
                else:
                    self.core.reset(0x80)
                    self.rx += b"R"
                i += 1
                continue
            if c != b"S":
                raise ValueError(f"bridge: unknown command byte {c!r}")
            k = int.from_bytes(data[i + 1:i + 3], "big")
            payload = data[i + 3:i + 3 + k]
            self._run((3 + k) * self.BYTE_CLOCKS)
            addr, rd = payload[0] & 0x7F, payload[0] & 0x80
            reply = bytearray(1)
            for j in range(1, len(payload) - 1, 2):
                if rd:
                    v = _now(self.b.read(addr))
                    reply += bytes([v >> 8 & 0xFF, v & 0xFF])
                else:
                    _now(self.b.write(addr, payload[j] << 8 | payload[j + 1]))
                    reply += b"\0\0"
                if not is_port(addr, self.core.bank):
                    addr = (addr + 1) & 0x7F
            reply += bytes(len(payload) - len(reply))
            if rd:
                self._run(self.READ_LATENCY)
            self.rx += reply
            i += 3 + k
        return len(data)

    def read(self, n):
        out, self.rx = bytes(self.rx[:n]), self.rx[n:]
        return out

    def sleep(self, seconds):
        self._run(int(round(seconds * CLOCK)))

    def clock(self):
        return self.b.cycles / CLOCK

    def close(self):
        pass


class DryChecker:
    """The XIAO's place in the dry run: reference_report on the model's
    pins from the arm on (a perfect checker; the firmware's own logic is
    tested against the same waveforms in sw/tests/test_swap3_checker.py)."""

    def __init__(self, ser):
        self.ser, self.arm_at = ser, None

    def identify(self):
        return "SWAP3-CHECKER dry (reference_report)"

    def arm(self):
        self.arm_at = len(self.ser.core.trace)
        self.log_at = len(self.ser.tgt.log)
        v = self.ser.core.pin_out
        return f"ARMED uart={v >> UART_PIN & 1} sck={v >> SCK & 1} mosi={v >> MOSI & 1} ws={v >> WS_PIN & 1}"

    def report(self):
        return reference_report(self.ser.core.trace[self.arm_at:], self.ser.tgt.log[self.log_at:])


class XiaoChecker:
    """The XIAO RP2040 running pico/swap3_checker, over USB CDC."""

    def __init__(self, port):
        import serial
        self.s = serial.Serial(port, 115200, timeout=3)

    def _cmd(self, c, prefix):
        # A line left over from an earlier command (or session) may still be in
        # flight: drain until the line is quiet, then take the first reply
        # line that starts with `prefix`.
        self.s.reset_input_buffer()
        old = self.s.timeout
        self.s.timeout = 0.2
        while self.s.read(4096):
            pass
        self.s.timeout = old
        self.s.write(c.encode())
        self.s.flush()
        deadline = time.time() + 5
        line = ""
        while time.time() < deadline:
            line = self.s.readline().decode(errors="replace").strip()
            if line.startswith(prefix):
                return line
        raise RuntimeError(f"checker: no reply to {c!r} (last line {line!r})")

    def identify(self):
        r = self._cmd("i", "SWAP3-CHECKER")
        if not r.startswith("SWAP3-CHECKER"):
            raise RuntimeError(f"checker: unexpected reply {r!r}: is swap3_checker.uf2 on the XIAO?")
        return r

    def arm(self):
        r = self._cmd("a", "ARMED")
        want = "ARMED uart=1 sck=0 mosi=0 ws=0 sda=1 scl=1"
        if r != want:
            raise RuntimeError(f"checker armed with lines {r!r}, expected {want!r}: check the wiring")
        return r

    def report(self):
        return json.loads(self._cmd("r", "{"))


class Tee:
    """The CP2102 on the UART line (second judge): every byte, in a thread."""

    def __init__(self, port):
        import serial
        import threading
        self.s = serial.Serial(port, 115200, timeout=0.1)
        self.s.reset_input_buffer()
        self.data = bytearray()
        self.stop = False
        self.t = threading.Thread(target=self._loop, daemon=True)
        self.t.start()

    def _loop(self):
        while not self.stop:
            self.data += self.s.read(4096)

    def finish(self):
        time.sleep(0.2)
        self.stop = True
        self.t.join()
        return bytes(self.data)


# ----------------------------------------------------------------- the command
def _git(*args):
    import subprocess
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True,
                              cwd=os.path.dirname(os.path.abspath(__file__))).stdout.strip()
    except OSError:
        return ""


def _sha(path):
    if not path:
        return None
    return {"file": os.path.basename(path), "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest()}


def write_witness(folder, a, host, rep, verdict, checks, tee_res, tee_bytes, link_info):
    from . import witness
    title = "swap3: three protocols at once, engine 2 swapped live" + (" (dry run, model)" if a.dry else "")
    w = witness.Witness(
        folder, title,
        f"Engine 0 UART and engine 1 SPI from DMA rings; engine 2 WS2812 swapped to I2C and back "
        f"{a.swaps} times with CTRL2/BANK/DMA2/FLUSH2/IMEM_SEL=4/RESTART2 only"
        + (f"; negative control {a.control}" if a.control else "") + ". Verdict by the GO rule "
        "(test/board/declarations/DRAFT-swap3.md).",
        {"date": time.strftime("%Y-%m-%d"), "board": "model (DrySerial)" if a.dry else "Digilent Basys 3",
         "bitstream": _sha(a.bit), "checker_firmware": _sha(a.uf2) if not a.dry else "reference_report",
         "host_tool_commit": _git("rev-parse", "HEAD") + (" (tree not clean)" if _git("status", "--porcelain") else ""),
         "link": link_info, "control": a.control},
        ["cd sw", "python3 -m pemu.swap3 " + " ".join(sys.argv[1:])])
    w.add_text("checker.json", json.dumps(rep, indent=1) + "\n")
    w.add_text("host.json", json.dumps({"events": host.events, "i2c_results": host.i2c,
                                        "expected_i2c": i2c_expect()}, indent=1) + "\n")
    w.add_text("verdict.json", json.dumps({"go": verdict, "checks": [
        {"check": n, "ok": ok, "value": str(v)} for n, ok, v in checks]}, indent=1) + "\n")
    if tee_bytes is not None:
        w.add_text("tee.json", json.dumps(tee_res, indent=1) + "\n")
        with open(w.path("captures/tee_uart.bin"), "wb") as f:
            f.write(tee_bytes)
    J = lambda f, *p: {"kind": "json_values", "file": f, "path": list(p)}  # noqa: E731
    w.limit("UART sequence gaps", 0, 0, "", "GO rule", J("checker.json", "uart", "seq_err"))
    w.limit("UART framing errors", 0, 0, "", "GO rule", J("checker.json", "uart", "framing"))
    w.limit("UART interval max deviation from mean", 0, 2, "5 ns cycles", "GO rule: 1 PIO sample",
            J("checker.json", "uart", "iv_dev"))
    w.limit("SCK period max deviation from mean", 0, 2, "5 ns cycles", "GO rule: 1 PIO sample",
            J("checker.json", "sck", "iv_dev"))
    w.limit("SPI word errors", 0, 0, "", "GO rule", J("checker.json", "spi", "err"))
    w.limit("WS2812 T0H", 220, 380, "ns", "WS2812B V5 datasheet", J("checker.json", "ws", "h0_ns"))
    w.limit("WS2812 T1H", 580, 1000, "ns", "WS2812B V5 datasheet", J("checker.json", "ws", "h1_ns"))
    w.limit("WS2812 TL inside a phase", 580, 1000, "ns", "WS2812B V5 datasheet", J("checker.json", "ws", "lo_ns"))
    w.limit("WS2812 byte errors", 0, 0, "", "GO rule", J("checker.json", "ws", "byte_err"))
    w.limit("I2C target: wrong written bytes", 0, 0, "", "GO rule", J("checker.json", "i2c", "wr_bad"))
    w.limit("GO (all checks)", 1, 1, "", "GO rule", J("verdict.json", "go"))
    return w.finish()


def main(argv=None):
    ap = argparse.ArgumentParser(description="swap3: three protocols at once, engine 2 swapped live")
    ap.add_argument("--dry", action="store_true", help="the model behind the bridge protocol, no hardware")
    ap.add_argument("--port", help="the Basys 3's serial port (default: auto-detect)")
    ap.add_argument("--checker", help="the XIAO checker's USB serial port (required on the board)")
    ap.add_argument("--tee", help="the CP2102's serial port on the UART line (optional second judge)")
    ap.add_argument("--swaps", type=int, default=None, help="swaps (default 20; dry 4)")
    ap.add_argument("--ws-ms", type=float, default=None,
                    help="length of each WS2812 phase in ms (default 5000; dry 2)")
    ap.add_argument("--control", choices=["imem7", "freeze1"], help="a negative control: must be NO-GO")
    ap.add_argument("--out", help="witness folder (test/board/<date>-swap3...)")
    ap.add_argument("--bit", help="the bitstream file, to hash into the witness")
    ap.add_argument("--uf2", help="the checker's .uf2, to hash into the witness")
    a = ap.parse_args(argv)
    a.swaps = a.swaps if a.swaps is not None else (4 if a.dry else 20)
    a.ws_ms = a.ws_ms if a.ws_ms is not None else (2.0 if a.dry else 5000.0)
    if not a.dry and not a.checker:
        ap.error("the board run needs --checker PORT (the XIAO); or use --dry")

    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board"))
    import pemu_board
    from .fpga import SerialLink
    if a.dry:
        ser = DrySerial()
        link = SerialLink(ser=ser)
        checker = DryChecker(ser)
    else:
        link = SerialLink(a.port)
        checker = XiaoChecker(a.checker)
        hz = link.clock_hz()
        if hz is not None and hz != CLOCK:
            raise SystemExit(f"the bridge says Chronium runs at {hz} Hz; swap3 assumes {CLOCK}")
    chip = pemu_board.Pemu(link)
    io = LinkIO(chip, link)
    print(f"checker: {checker.identify()}", flush=True)
    link.reset()
    chip.check()
    tee = Tee(a.tee) if a.tee else None
    host = Swap3Host(io, control=a.control, log=lambda s: print(s, flush=True))
    res = host.run(a.swaps, int(a.ws_ms * 1e-3 * CLOCK), arm=checker.arm)
    link.sleep(0.0002 if a.dry else 0.05)    # the checker drains its last edges
    rep = checker.report()
    tee_bytes = tee.finish() if tee else None
    tee_res = tee_check(tee_bytes) if tee else None
    go, checks = go_rule(rep, res, a.swaps, tee_res)
    for n, ok, v in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {n}: {v}")
    print(f"swap3: {'GO' if go else 'NO-GO'} ({a.swaps} swaps, {io.writes} writes, {io.reads} reads"
          + (f", control {a.control}" if a.control else "") + ")")
    if a.out:
        info = {"port": getattr(link, "port", None), "writes": io.writes, "reads": io.reads}
        print("witness:", write_witness(a.out, a, host, rep, go, checks, tee_res, tee_bytes, info),
              a.out)
    return 0 if go == (a.control is None) else 1


if __name__ == "__main__":
    raise SystemExit(main())
