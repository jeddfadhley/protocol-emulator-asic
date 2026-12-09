# SPDX-License-Identifier: Apache-2.0
"""Data microscope: one pair of netlist copies, one program, different data.

tb_pair.v holds two copies (a, b) of the routed gate-level netlist on one
clock and reset. This drives the same host SPI accesses into both, at the
same clocks; the copies differ only in data:
  - the packet-RAM words the program's DMA channel reads (written straight
    into each copy's SRAM model before reset, as a host would have),
  - the TX FIFO words the host pushes (MOSI differs during those bytes),
  - input-pin levels the program samples.
Nothing the host does depends on what it reads back, so the host's access
pattern is the same in both copies whatever the data.

Environment: PAIR_PROGRAM (a name in PROGRAMS), PAIR_SEED, PAIR_CLOCKS
(clocks to run after the program starts), PAIR_OUT (result JSON path).
"""
import json
import os
import random
import sys

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, Timer

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from rtl_bench import _sram_memory, fill_srams  # noqa: E402

from pemu import vga  # noqa: E402
from pemu.host import EngineConfig  # noqa: E402
from pemu.hostapi import HostApi  # noqa: E402
from pemu.model import (A_DMA0, A_FLAG_CLR, A_PIN_CLR, A_PIN_OE, A_PIN_SET, R_FIFO,  # noqa: E402
                        dma_word, engine_base)
from pemu.scenarios import program  # noqa: E402
from pemu.timing import own_groups  # noqa: E402

CS_BIT, SCK_BIT, MOSI_BIT = 4, 5, 6
PINS = [f"uo_out[{k}]" for k in range(8)] + [f"uio_out[{k}]" for k in range(8)] + \
       [f"uio_oe[{k}]" for k in range(8)]


class Pair(HostApi):
    """The host for both copies. write() sends the same word to both;
    write2() sends a different word to each in the same SPI frame timing."""

    def __init__(self, dut, half=4):
        self.d = dut
        self.half = half
        self.cs, self.sck, self.mosi = 1, 0, (0, 0)
        self.ins = [[0, 0], [0, 0]]    # [ui_in, uio_in] non-host input levels, per copy
        self.cycles = 0

    def _drive(self):
        host = self.cs << CS_BIT | self.sck << SCK_BIT
        for k, (ui, uio, name) in enumerate(((*self.ins[0], "a"), (*self.ins[1], "b"))):
            m = self.mosi[k] << MOSI_BIT
            getattr(self.d, f"ui_in_{name}").value = (ui & 0x8F) | host | m
            getattr(self.d, f"uio_in_{name}").value = uio & 0xFF

    def set_input(self, copy, ui=None, uio=None):
        if ui is not None:
            self.ins[copy][0] = ui
        if uio is not None:
            self.ins[copy][1] = uio
        self._drive()

    async def run(self, n):
        await ClockCycles(self.d.clk, n, rising=False)
        self.cycles += n

    async def run_until(self, cond, limit=1_000_000):
        raise NotImplementedError("the pair never waits on what it sees")

    async def transfer2(self, tx_a, tx_b):
        assert len(tx_a) == len(tx_b)
        self.cs = 0
        self._drive()
        await self.run(self.half)
        for ba, bb in zip(tx_a, tx_b):
            for i in range(7, -1, -1):
                self.mosi = ((ba >> i) & 1, (bb >> i) & 1)
                self.sck = 0
                self._drive()
                await self.run(self.half)
                self.sck = 1
                self._drive()
                await self.run(self.half)
        self.sck = 0
        self._drive()
        await self.run(self.half)
        self.cs = 1
        self._drive()
        await self.run(self.half)

    async def write2(self, addr, va, vb):
        await self.transfer2([addr & 0x7F, va >> 8 & 0xFF, va & 0xFF], [addr & 0x7F, vb >> 8 & 0xFF, vb & 0xFF])

    async def write(self, addr, value):
        await self.write2(addr, value, value)

    async def write_burst(self, addr, values):
        tx = [addr & 0x7F]
        for v in values:
            tx += [v >> 8 & 0xFF, v & 0xFF]
        await self.transfer2(tx, tx)

    async def read(self, addr, pop=True):
        await self.transfer2([0x80 | addr & 0x7F, 0, 0], [0x80 | addr & 0x7F, 0, 0])
        return None     # never looked at: the host must not depend on the data

    async def apply(self, writes):
        """Consecutive instruction-memory writes go as one burst."""
        writes = list(writes)
        i = 0
        while i < len(writes):
            a, v = writes[i]
            j = i + 1
            if a < 0x40:
                while j < len(writes) and writes[j][0] == a + (j - i) and writes[j][0] < 0x40:
                    j += 1
            if j - i > 1:
                await self.write_burst(a, [w for _, w in writes[i:j]])
            else:
                await self.write(a, v)
            i = j

    async def setup(self, engine, prog, cfg, origin=0):
        await HostApi.setup(self, engine, prog, origin, cfg)

    async def push2(self, engine, va, vb):
        await self.write2(engine_base(engine) + R_FIFO, va, vb)


def ram_load(dut, words_a, words_b, base=0):
    """Packet-RAM words, different per copy, put in place before reset (the
    host could have written them; the SRAM keeps them through reset)."""
    for top, words in ((dut.a, words_a), (dut.b, words_b)):
        mem, _ = _sram_memory(top, "u_core.u_pram", "g1024")
        for k, w in enumerate(words):
            mem[base + k].value = w


# ---------------------------------------------------------------- programs ----
# Each: (prepare(dut, rng_a, rng_b) before reset, start(p, rng_a, rng_b),
# during(p, rng_a, rng_b, end) host activity on a fixed schedule).

UART_PIN, LED_PIN = 12, 13
SCK, MOSI, MISO, CS = 0, 1, 2, 3


UART_CFG = EngineConfig(clkdiv=3, out_base=UART_PIN, set_base=UART_PIN, set_count=1, out_right=True, x=7)
SPI_CFG = EngineConfig(clkdiv=3, out_base=MOSI, in_base=MISO, side_base=SCK, autopull=True, autopush=True,
                       push_thresh=8, pull_thresh=8)
WS_CFG = EngineConfig(clkdiv=0, side_base=LED_PIN, autopull=True, pull_thresh=8)
VGA_SYNC_CFG, VGA_PIX_CFG = vga.configs()
HDLC_DATA, HDLC_CLK = 12, 13
HDLC_CFG = EngineConfig(clkdiv=0, out_base=HDLC_DATA, out_count=1, set_base=HDLC_DATA, set_count=1,
                        side_base=HDLC_CLK, out_right=True, pull_thresh=16, crc_out=True,
                        crc_poly=0x1021, x=0x7E7E)
REPLAY_PIN = 12
REPLAY_CFG = EngineConfig(clkdiv=0, out_base=REPLAY_PIN, out_count=1, out_right=True)


async def uart_tx_start(p, ra, rb):
    await p.setup(0, program("uart_tx"), UART_CFG)
    await p.write(A_PIN_SET, 1 << UART_PIN)
    await p.start(1)


async def uart_tx_during(p, ra, rb, end):
    # one byte every 400 clocks (a byte takes 320), pushed over SPI
    while p.cycles + 400 <= end:
        t0 = p.cycles
        await p.push2(0, ra.randrange(256), rb.randrange(256))
        await p.run(400 - (p.cycles - t0))


def ram_bytes_hi(dut, ra, rb, n=128):
    ram_load(dut, [ra.randrange(256) << 8 for _ in range(n)], [rb.randrange(256) << 8 for _ in range(n)])


async def spi_start(p, ra, rb):
    await p.setup(0, program("spi_master"), SPI_CFG)
    await p.write(A_PIN_SET, 1 << CS)
    await p.write(A_PIN_OE, (1 << SCK) | (1 << MOSI) | (1 << CS))
    await p.write(A_DMA0, dma_word(0, 255, False))      # TX ring over words 0-127
    await p.start(1)
    await p.write(A_PIN_CLR, 1 << CS)


async def spi_during(p, ra, rb, end):
    async def miso():
        # the device's MISO: a new random bit per copy every 16 clocks
        while True:
            p.ins[0][1] = ra.randrange(2) << MISO
            p.ins[1][1] = rb.randrange(2) << MISO
            p._drive()
            await ClockCycles(p.d.clk, 16, rising=False)
    task = cocotb.start_soon(miso())
    # the host pops the RX FIFO on a fixed schedule (the reads are not used)
    while p.cycles + 300 <= end:
        t0 = p.cycles
        await p.pop(0)
        await p.run(300 - (p.cycles - t0))
    task.cancel()


async def ws2812_start(p, ra, rb):
    await p.setup(0, program("ws2812"), WS_CFG)
    await p.write(A_DMA0, dma_word(0, 255, False))
    await p.start(1)


def vga_prepare(dut, ra, rb):
    def image(r):
        pic = [r.randrange(1 << 16) for _ in range(128)]
        lines = [vga.line_byte(r.randrange(4), r.randrange(2), r.randrange(4)) for _ in range(vga.V_VISIBLE)]
        return vga.ram_image(pic, lines)
    ram_load(dut, image(ra), image(rb))


async def vga_start(p, ra, rb):
    await p.write(A_PIN_CLR, 0xFF)
    await p.write(A_PIN_OE, 0xFF)
    await p.setup(0, program("vga_sync"), VGA_SYNC_CFG)
    await p.dma_wide(0, vga.TABLE_ADDR, 0x7FF)
    await p.write(A_FLAG_CLR, 0xFF)
    await p.setup(1, program("vga_pixels"), VGA_PIX_CFG)
    await p.dma(1, 0, 255)
    await p.flag_set(1 << 1)
    await p.start(3)


async def hdlc_start(p, ra, rb):
    await p.setup(0, program("hdlc_tx"), HDLC_CFG)
    await p.start(1)


async def hdlc_during(p, ra, rb, end):
    # a 6-byte frame every 2,600 clocks: point DMA at the next 6 RAM words,
    # then clear DONE; never looks at the flags (a frame takes about 1,700)
    k = 0
    while p.cycles + 2600 <= end:
        t0 = p.cycles
        await p.write(A_DMA0, dma_word((6 * k) % 120, 6, False))
        await p.flag_clr(1 << 1)
        k += 1
        await p.run(2600 - (p.cycles - t0))


def replay_prepare(dut, ra, rb):
    # word 0: bit 0 is the first level and, when the ring comes round, an
    # interval of 65 ticks; then 127 random intervals of 8-200 ticks
    ram_load(dut, [0x41] + [ra.randrange(8, 201) for _ in range(127)],
             [0x41] + [rb.randrange(8, 201) for _ in range(127)])


async def replay_start(p, ra, rb):
    await p.setup(0, program("replay"), REPLAY_CFG)
    await p.write(A_DMA0, dma_word(0, 255, False))
    await p.start(1)


async def idle(p, ra, rb, end):
    await p.run(end - p.cycles)


PROGRAMS = {
    #  name: (control, {engine: (program, config)}, prepare, start, during)
    "uart_tx": (False, {0: ("uart_tx", UART_CFG)}, None, uart_tx_start, uart_tx_during),
    "spi_master": (False, {0: ("spi_master", SPI_CFG)}, ram_bytes_hi, spi_start, spi_during),
    "ws2812": (False, {0: ("ws2812", WS_CFG)}, ram_bytes_hi, ws2812_start, idle),
    "vga": (False, {0: ("vga_sync", VGA_SYNC_CFG), 1: ("vga_pixels", VGA_PIX_CFG)}, vga_prepare, vga_start,
            idle),
    "hdlc_tx": (True, {0: ("hdlc_tx", HDLC_CFG)}, ram_bytes_hi, hdlc_start, hdlc_during),
    "replay": (True, {0: ("replay", REPLAY_CFG)}, replay_prepare, replay_start, idle),
}


def pin_mask(base, count, kind):
    """24-bit mask in tb_pair.v's pin order (uo_out[0..7], uio_out[0..7],
    uio_oe[0..7]) of `count` chip pins from `base` (pins wrap at 16). Chip
    pins 0-7 are uio (value: uio_out, direction: uio_oe), 8-14 uo_out[0..6]."""
    m = 0
    for k in range(count):
        pin = (base + k) % 16
        if kind == "dir":
            if pin < 8:
                m |= 1 << (16 + pin)
        elif pin < 8:
            m |= 1 << (8 + pin)
        elif pin < 15:
            m |= 1 << (pin - 8)
    return m


def write_masks(prog, cfg):
    """(side-set mask, {word: mask}): the pins each instruction word of the
    program writes (sw/pemu/timing.py's own_groups) and the side-set pins,
    written on every evaluation."""
    side = pin_mask(cfg.side_base, prog.side_count, "dir" if prog.side_pindir else "val") \
        if prog.side_count else 0
    words = {}
    for w in set(prog.code):
        m = 0
        for base, kind, n in own_groups(w):
            b = cfg.out_base if base == "out" else cfg.set_base
            n = cfg.out_count if n == "OUT_COUNT" else cfg.set_count if n == "SET_COUNT" else n
            m |= pin_mask(b, n, kind)
        if m:
            words[w] = m
    return side, words


def write_tables(dut, engines):
    for e, (name, cfg) in engines.items():
        side, words = write_masks(program(name), cfg)
        getattr(dut, f"side{e}").value = side
        tab = getattr(dut, f"wt{e}")
        for w, m in words.items():
            tab[w].value = m


@cocotb.test()
async def pair(dut):
    name = os.environ.get("PAIR_PROGRAM", "uart_tx")
    seed = int(os.environ.get("PAIR_SEED", "1"))
    clocks = int(os.environ.get("PAIR_CLOCKS", "40000"))
    control, engines, prepare, start, during = PROGRAMS[name]
    ra = random.Random(f"microscope:{name}:{seed}:a")
    rb = random.Random(f"microscope:{name}:{seed}:b")

    p = Pair(dut)
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.ena.value = 1
    dut.rst_n.value = 0
    p._drive()
    fill_srams(dut, top=dut.a)
    fill_srams(dut, top=dut.b)
    if prepare:
        prepare(dut, ra, rb)
    await ClockCycles(dut.clk, 10)
    write_tables(dut, engines)       # after tb_pair.v's initial clear
    dut.rst_n.value = 1
    await ClockCycles(dut.clk, 2, rising=False)
    dut.sampling.value = 1
    await start(p, ra, rb)
    started = p.cycles
    await during(p, ra, rb, p.cycles + clocks)
    await p.run(max(0, started + clocks - p.cycles))
    dut.sampling.value = 0
    await Timer(30, unit="ns")
    dut.dump.value = 1
    await Timer(1, unit="ns")

    res = dict(program=name, control=control, seed=seed, setup_clocks=started, run_clocks=clocks)
    pins = {}
    with open("pair_out.txt") as fh:
        lines = fh.read().splitlines()
    for line in lines:
        f = line.split()
        if f[0] == "pin":
            pins[PINS[int(f[1])]] = dict(zip(("edges_a", "edges_b", "same_clock", "one_side", "value_diff",
                                              "moved", "unexplained"), map(int, f[2:9])))
        elif f[0] == "ever":
            res["ever"] = f[1][::-1].lower()          # flop 0 first
        else:
            res[f[0]] = int(f[1])
    res["clocks"] = res["samples"] // 2
    if res["first_timing_diff"] >= 0:
        res["first_timing_diff"] //= 2
    res["pins"] = pins
    out = os.environ.get("PAIR_OUT", f"pair_{name}_{seed}.json")
    with open(out, "w") as fh:
        json.dump(res, fh)
    reached = sum(c != "0" for c in res["ever"])
    active = {k: v for k, v in pins.items() if v["edges_a"] + v["edges_b"]}
    dut._log.info(f"{name} seed {seed}: {res['clocks']} clocks, {reached} flip-flops reached, "
                  f"timing state differed on {res['timing_diff_samples']} half clocks")
    for k, v in active.items():
        dut._log.info(f"  {k}: {v}")
    dut._log.info(f"  write opportunities differ on {res['opp_diff_clocks']} clocks")
    assert active, "no pin ever moved: the program did not run"
