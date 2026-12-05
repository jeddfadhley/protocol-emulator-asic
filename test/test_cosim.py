# SPDX-License-Identifier: Apache-2.0
"""Lockstep co-simulation: RTL core vs the Python reference model.

Random programs, random configuration, random pin activity and random host
bus traffic. Every clock, the RTL's outputs, bus read data and architectural
state are compared against sw/pemu/model.py.
"""

import os
import random
from collections import Counter

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer

from pemu.model import PRAM_WORDS, RAM_WORDS, Core, dma_word, engine_base

SEEDS = int(os.environ.get("COSIM_SEEDS", "40"))
CYCLES = int(os.environ.get("COSIM_CYCLES", "3000"))
SEED0 = int(os.environ.get("COSIM_SEED0", "1"))

ENGINE_FIELDS = [
    # (model attribute, RTL signal)
    ("pc", "pc"), ("delay", "delay"), ("x", "x"), ("y", "y"), ("isr", "isr"),
    ("isr_cnt", "isr_cnt"), ("osr", "osr"), ("osr_cnt", "osr_cnt"),
    ("crc", "crc"), ("armed", "armed"), ("edge_lvl", "edge_lvl"), ("to_cnt", "to_cnt"),
    ("time", "time_cnt"), ("divcnt", "divcnt"), ("stalled", "stalled"),
    ("timed_out", "timed_out"), ("rx_ovf", "rx_ovf"), ("tx_ovf", "tx_ovf"),
    ("pop_armed", "pop_armed"), ("wake", "wake"), ("annul", "annul"), ("page", "page"),
    ("crc_x", "crc_x"), ("crcpoly_x", "crcpoly_x"), ("shift", "shiftcfg"),  # v5 S2
]


LINE_FIELDS = [  # v5 S5: pe_line u_l0/u_l1 vs model Line
    ("cfg", "cfg"), ("bitinc", "bitinc"), ("sample_at", "sample_at"), ("stat", "stat"),
    ("phase", "phase"), ("prev_in", "prev_in"), ("prev_lvl", "prev_lvl"), ("seen", "seen"),
    ("unlocked", "unlocked"), ("quiet", "quiet"), ("run_val", "run_val"), ("run_len", "run_len"),
    ("stuff_pend", "stuff_pend"), ("hold", "hold"), ("rx_bit", "rx_bit"), ("rx_clk", "rx_clk"),
    ("rx_evt", "rx_evt"),
]


PROFILES = {
    # opcode weights:  JMP WAIT IN OUT P/P MOV JMP_HI SET
    "mixed":          [8, 10, 12, 12, 8, 14, 8, 14],
    "datapath":       [4, 2, 22, 22, 18, 14, 4, 8],
    "control":        [12, 16, 6, 6, 4, 14, 12, 20],
}


def random_instr(rng, profile="mixed"):
    """A random instruction, biased toward ones that keep things moving."""
    op = rng.choices(range(8), weights=PROFILES[profile])[0]
    sd = rng.choice([0, 0, 0, rng.randrange(32), rng.randrange(4)])
    operands = rng.randrange(256)
    if op in (2, 3) and rng.random() < 0.6:
        # small bit counts make shift-count/threshold boundaries common
        operands = (operands & 0xF0) | rng.choice([1, 1, 2, 2, 4, 8])
    if op == 1 and rng.random() < 0.7:
        operands |= 0x10  # most waits can time out, so engines don't hang forever
    if op == 7 and operands >> 5 == 7:
        operands &= 0xE1  # v5 1b: `page 0` or `page 1`, the pages the bring-up fills
    return (op << 13) | (sd << 8) | operands


def random_shift(rng):
    """SHIFT register: thresholds are usually small powers of two."""
    v = rng.randrange(1 << 16) & rng.choice([0xFFFF, 0xFFF3, 0xFFF3])
    if rng.random() < 0.7:
        v = (v & ~0xFF0) | rng.choice([1, 2, 4, 8, 0]) << 4 | rng.choice([1, 2, 4, 8, 0]) << 8
    return v


def random_engine_config(rng, e):
    b = engine_base(e)
    regs = {
        0: rng.choice([0, 0, 0, 1, 2, 3, rng.randrange(8)]),         # CLKDIV
        1: rng.randrange(1 << 16),                                    # PROG
        2: rng.randrange(1 << 16),                                    # PINMAP
        3: rng.randrange(1 << 16),                                    # PINCFG
        4: random_shift(rng),                                         # SHIFT
        5: rng.choice([0, 1, 3, 7, 20, rng.randrange(64)]),           # TIMEOUT
        6: rng.choice([rng.randrange(64), rng.randrange(1 << 15)]),  # TRAP (v5: +page, wrap bits)
        7: rng.randrange(1 << 16),                                    # CRCPOLY
        8: rng.randrange(1 << 16),                                    # CRC
        9: rng.choice([0, 1, 5, rng.randrange(1 << 16)]),             # X
        10: rng.choice([0, 1, 5, rng.randrange(1 << 16)]),            # Y
    }
    return [(b + k, v) for k, v in regs.items()]


def random_dma(rng):
    """A DMA register value: short transfers, either direction."""
    return dma_word(rng.randrange(128), rng.choice([0, 1, 2, 4, 9, 255, rng.randrange(256)]),
                    rng.random() < 0.5)


def random_bus_op(rng):
    """(we, re, rc, addr, wdata) for one clock. Loads and commits are issued
    independently, so aborted reads and FIFO changes in between are covered.
    run_lockstep puts the SPI slave's pre-read before every load (v5)."""
    r = rng.random()
    if r < 0.66:
        return 0, 0, 0, rng.randrange(128), 0
    if r < 0.88:  # read load or commit, often at a FIFO port, RAM or status
        addr = rng.choice([0x4F, 0x5F, 0x4F, 0x5F, 0x4D, 0x5D, 0x62, 0x69, 0x69,
                           0x6A, 0x6B, rng.randrange(128)])
        load = rng.random() < 0.5
        return 0, int(load), int(not load), addr, 0
    addr = rng.choice([0x4F, 0x5F] * 6 + [0x60, 0x61, 0x63, 0x64, 0x66, 0x67,
                       0x4D, 0x5D, 0x49, 0x4A, 0x59, 0x5A, rng.randrange(128)]
                      + [0x68, 0x69, 0x69, 0x6A, 0x6B, 0x6A, 0x6B, 0x6C, 0x6D, 0x70, 0x71]
                      + [0x72, 0x73, 0x74, 0x75, 0x78, 0x68]
                      + [0x47, 0x48, 0x57, 0x58, 0x44, 0x54]  # v5 S2: CRC_X/CRCPOLY_X, SHIFT
                      + [0x40, 0x41, 0x42, 0x43, 0x50, 0x51, 0x52, 0x53])  # v5 S5 (with BANK.EXT)
    wdata = rng.randrange(1 << 16)
    if addr == 0x60:
        # Mostly keep both engines enabled; occasionally pulse restart/step/flush
        wdata = rng.choice([0x3, 0x7, 0x3, 0x7, wdata & 0x3FF])
    if addr in (0x6A, 0x6B):
        wdata = random_dma(rng)
    if addr == 0x71:  # v5 IMEM_PAGE: mostly page 0, where the engines fetch
        wdata = rng.choice([0, 0, 0, rng.randrange(8)])
    if addr == 0x68:  # RAM_ADDR: v5 1b reaches all 1,024 words
        wdata = rng.choice([rng.randrange(128), rng.randrange(1024)])
    if addr in (0x72, 0x74):  # v5 1b DMAn_ADDR: [9:0] ADDR, [15] DIR
        wdata = rng.randrange(1024) | rng.randrange(2) << 15
    if addr in (0x73, 0x75):  # DMAn_COUNT: short, or forever
        wdata = rng.choice([0, 1, 3, 9, 0x7FF, rng.randrange(2048)])
    if addr == 0x78:  # BANK: back to 0 most of the time
        wdata = rng.choice([0, 0, 0, 1, 2, 2, 3])
    return 1, 0, 0, addr, wdata


def sig(dut, path):
    obj = dut
    for p in path.split("."):
        obj = getattr(obj, p)
    return int(obj.value)


async def run_seed(dut, seed, coverage):
    rng = random.Random(seed)
    # Bring-up sequence: program, configure, start; then random traffic.
    script = [(0x60, 0)]
    profile = rng.choice(list(PROFILES))
    coverage[f"profile_{profile}"] += 1
    if rng.random() < 0.5:  # one program into both memories (IMEM_SEL = 3 from reset)
        script += [(a, random_instr(rng, profile)) for a in range(64)]
    else:                   # a different program for each engine
        for e in (0, 1):
            script += [(0x70, 1 << e)] + [(a, random_instr(rng, profile)) for a in range(64)]
    # v5 1b: page 1 too (both engines), for far jumps and wraps
    script += [(0x70, 3), (0x71, 1)] + [(a, random_instr(rng, profile)) for a in range(64)] + [(0x71, 0)]
    script += random_engine_config(rng, 0) + random_engine_config(rng, 1)
    script += [(0x63, rng.randrange(1 << 16)), (0x64, rng.randrange(1 << 16))]
    script += [(0x68, 0)] + [(0x69, rng.randrange(1 << 16)) for _ in range(RAM_WORDS)]
    script += [(0x6A, random_dma(rng)), (0x6B, random_dma(rng))]
    script += [(0x60, rng.choice([0x33, 0x37]))]  # restart + enable both
    await run_lockstep(dut, rng, script, CYCLES, coverage, f"seed {seed}")


def ram_word(dut, k):
    """Packet RAM word k, from the SRAM's simulation model (pe_sram).
    (v5: tb_core.v clears every SRAM word when reset is asserted, since
    the model starts at zero and the SRAMs keep their contents.)"""
    return int(dut.dut.u_pram.mem[k].value)


async def run_lockstep(dut, rng, script, cycles, coverage, name, toggle=None, quiet_bus=False,
                       ops=None):
    """Apply `script` (register writes), then random traffic, comparing the
    RTL with the model every clock. `toggle` = (pin mask, probability) makes
    those input pins change often; `quiet_bus` keeps the host idle; `ops`
    gives the bus traffic after the script instead (writes only)."""
    # Strap (v4): ui_in[7] (pin 15) during reset sets uo_out's starting level
    strap = int(rng.random() < 0.3)
    model = Core(strap)
    coverage[f"strap{strap}"] += 1

    dut.rst_n.value = 0
    dut.bus_we.value = 0
    dut.bus_re.value = 0
    dut.bus_pre.value = 0
    dut.bus_rc.value = 0
    dut.bus_addr.value = 0
    dut.bus_wdata.value = 0
    dut.pins_ext.value = strap << 15
    await ClockCycles(dut.clk, 2)
    # Inputs change 1 ns before each falling edge, not on it. On the chip the
    # bus comes from rising-edge registers and is steady by then, and the
    # latch memories (pe_ram) capture write requests on the falling edge.
    await Timer(9, unit="ns")
    dut.rst_n.value = 1

    pins = rng.randrange(1 << 16)
    toggle_p = rng.choice([0.01, 0.05, 0.2])

    pending = None  # a load whose pre-read went out last clock
    hist = []
    for cyc in range(len(script) + cycles):
        # Inputs for this clock
        pre = 0
        if cyc < len(script):
            we, re, rc, addr, wdata = 1, 0, 0, *script[cyc]
        elif ops is not None:
            we, re, rc, addr, wdata = ops[cyc - len(script)]
        elif pending:
            (we, re, rc, addr, wdata), pending = pending, None
        elif quiet_bus:
            we, re, rc, addr, wdata = 0, 0, 0, rng.randrange(128), 0
        else:
            we, re, rc, addr, wdata = random_bus_op(rng)
            if re:  # v5: the SPI slave pre-reads the clock before each load
                pending = (we, re, rc, addr, wdata)
                we, re, rc, pre, wdata = 0, 0, 0, 1, 0
            elif not (we or rc) and rng.random() < 0.02:
                pre = 1  # a pre-read whose load never comes (CS_N rose)
        if rng.random() < toggle_p:
            pins ^= 1 << rng.randrange(16)
        if toggle and rng.random() < toggle[1]:
            pins ^= toggle[0] & rng.randrange(1 << 16)
        hist = (hist + [(cyc, we, re, rc, pre, hex(addr), hex(wdata), model.dch[1].addr, model.dch[1].count, len(model.engines[1].rxf))])[-6:]
        dut.bus_we.value = we
        dut.bus_re.value = re
        dut.bus_pre.value = pre
        dut.bus_rc.value = rc
        dut.bus_addr.value = addr
        dut.bus_wdata.value = wdata
        dut.pins_ext.value = pins
        await FallingEdge(dut.clk)
        await cocotb.triggers.ReadOnly()

        # Compare the state the clock edge will act on
        ctx = f"{name} cycle {cyc}"
        exp_rdata = model.read(addr)
        # v5: RAM_DATA shows the packet RAM's output register, the last word
        # read (pre-read or TX DMA); unknown until the first read after reset
        assert (addr == 0x69 and model.pram_dout is None) or int(dut.bus_rdata.value) == exp_rdata, \
            f"{ctx}: rdata[{addr:#x}] {int(dut.bus_rdata.value):#06x} != {exp_rdata:#06x}"
        assert int(dut.pin_out.value) == model.pin_out, f"{ctx}: pin_out"
        assert sig(dut, "dut.pin_late") == model.pin_late, f"{ctx}: pin_late"
        assert int(dut.pin_pad.value) == model.pin_out, f"{ctx}: pad (second half)"
        assert int(dut.pin_oe.value) == model.pin_oe, f"{ctx}: pin_oe"
        assert sig(dut, "dut.flags") == model.flags, f"{ctx}: flags"
        assert sig(dut, "dut.ram_addr") == model.ram_addr, f"{ctx}: ram_addr"
        assert sig(dut, "dut.dma0") == model.dma[0], f"{ctx}: dma0 {sig(dut, 'dut.dma0'):#x} {model.dma[0]:#x} {model.dch[0]}"
        assert sig(dut, "dut.dma1") == model.dma[1], f"{ctx}: dma1 {sig(dut, 'dut.dma1'):#x} {model.dma[1]:#x} {model.dch[1]} {hist}"
        for c, ch in enumerate(model.dch):  # v5 1b: the whole channel state
            assert sig(dut, f"dut.u_dma.ch{c}") == (ch.legacy << 22 | ch.rx << 21 | ch.count << 10
                                                   | ch.addr), f"{ctx}: dma channel {c}"
        k = cyc % PRAM_WORDS
        assert ram_word(dut, k) == model.ram[k], f"{ctx}: pram[{k}]"
        for i, e in enumerate(model.engines):
            rtl = getattr(dut.dut, f"u_e{i}")
            for attr, sname in ENGINE_FIELDS:
                got = int(getattr(rtl, sname).value)
                assert got == getattr(e, attr), \
                    f"{ctx}: engine {i} {attr} rtl={got:#x} model={getattr(e, attr):#x}"
            ln, lrtl = model.lines[i], getattr(dut.dut, f"u_l{i}")
            for attr, sname in LINE_FIELDS:
                got = int(getattr(lrtl, sname).value)
                assert got == getattr(ln, attr), \
                    f"{ctx}: line {i} {attr} rtl={got:#x} model={getattr(ln, attr):#x}"
            if ln.en:
                coverage["line_en"] += 1
            assert int(rtl.tx_count.value) == len(e.txf), f"{ctx}: engine {i} tx level"
            assert int(rtl.rx_count.value) == len(e.rxf), f"{ctx}: engine {i} rx level"
            if (model.ctrl >> i) & 1 and e.delay == 0 and e.divcnt >= e.clkdiv:
                ins = model.imem[i][e.fetch_index()]
                coverage[f"op{ins >> 13}"] += 1
                if ins >> 13 == 1 and (ins >> 5) & 3 == 3:
                    coverage["wait_any_edge" if ins & 8 else "wait_edge"] += 1
                if e.diff and ins >> 13 in (0b011, 0b101, 0b111):
                    coverage["diff_pin_ops"] += 1
                # v4: skip, wake, add
                pin_now = model.pin_in()
                if ins >> 13 == 7 and (ins >> 5) & 7 == 6:
                    taken = e.cond(ins & 31, pin_now, model.flags)
                    coverage["skip_taken" if taken else "skip_not_taken"] += 1
                if ins >> 13 == 7 and (ins >> 5) & 7 == 5:
                    coverage["wake_armed"] += 1
                if ins >> 13 == 1 and e.wake and e.cond(e.wake, pin_now, model.flags):
                    coverage["wait_woken"] += 1
                if ins >> 13 == 5 and (ins >> 3) & 3 == 3 and (ins >> 5) & 7 in (1, 2):
                    coverage["add"] += 1
                if ins >> 13 == 5 and (ins >> 3) & 3 == 3 and (ins >> 5) & 7 == 3:
                    coverage["crc_swap"] += 1
                if (ins >> 13 in (2, 3) and ins & 15 == 1 and e.shift >> 14 & 1
                        and e.shift >> (12 if ins >> 13 == 2 else 13) & 1):
                    coverage["crc32_step"] += 1

        before = [(e.pc, e.stalled, e.timed_out) for e in model.engines]
        line_clk = [ln.rx_clk for ln in model.lines]
        sticky = [(e.timed_out, e.rx_ovf) for e in model.engines]
        dma_before = list(model.dma)
        for i, e in enumerate(model.engines):
            coverage["freeze"] += model.freeze[i] and (model.ctrl >> i) & 1
        coverage["pre_ram"] += pre and addr == 0x69
        model.clock(pins >> 8, pins & 0xFF, we=bool(we), re=bool(re), addr=addr,
                    wdata=wdata, rc=bool(rc), pre=bool(pre))
        for (pc, st, to), e in zip(before, model.engines):
            coverage["stall_ticks"] += e.stalled and not st
            coverage["traps"] += e.timed_out and not to
        for c, ln in enumerate(model.lines):
            if ln.rx_clk != line_clk[c]:
                coverage["line_event" if ln.rx_evt else "line_bit"] += 1
        # v5 S2: a write-1 clear met the engine's event in the same clock
        if we and addr in (0x4D, 0x5D) and not model.bank:
            e = model.engines[(addr >> 4) & 1]
            coverage["race_timed_out"] += bool(wdata >> 12 & 1 and e.timed_out)
            coverage["race_rx_ovf"] += bool(wdata >> 13 & 1 and e.rx_ovf)
        for c in range(2):
            moved = (model.dma[c] >> 7) & 255 == ((dma_before[c] >> 7) & 255) - 1
            coverage["page_jump"] += model.engines[c].pc >> 6 != before[c][0] >> 6
            if moved and not (we and addr == 0x6A + c):
                coverage[f"dma{c}_{'rx' if dma_before[c] >> 15 else 'tx'}"] += 1
        await RisingEdge(dut.clk)
        await cocotb.triggers.ReadOnly()
        assert int(dut.pin_pad.value) == model.pad_early(), f"{ctx}: pad (first half)"
        coverage["late_pins"] += bool(model.pin_late & (model.pin_out ^ model.pin_prev))
        await Timer(9, unit="ns")

    for e in model.engines:
        coverage["rx_ovf"] += e.rx_ovf
        coverage["tx_ovf"] += e.tx_ovf
    for k in range(PRAM_WORDS):
        assert ram_word(dut, k) == model.ram[k], f"{name} end: pram[{k}]"


@cocotb.test()
async def test_lockstep_random(dut):
    """RTL == model, every clock, over many random programs."""
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    coverage = Counter()
    for k in range(SEEDS):
        await run_seed(dut, SEED0 + k, coverage)
    dut._log.info(f"{SEEDS} seeds x {CYCLES} cycles, coverage: {dict(sorted(coverage.items()))}")
    for op in (0, 1, 2, 3, 4, 5, 7):
        assert coverage[f"op{op}"] > 0, f"opcode {op} never executed"
    for item in ("wait_any_edge", "wait_edge", "diff_pin_ops", "dma0_tx", "dma0_rx",
                 "dma1_tx", "dma1_rx", "late_pins", "skip_taken", "skip_not_taken",
                 "wake_armed", "wait_woken", "add", "strap0", "strap1",
                 "freeze", "pre_ram", "page_jump", "crc_swap", "crc32_step"):
        assert coverage[item] > 0, f"{item} never exercised"


# Directed programs: small loops that sweep every bit count against every
# threshold, so shift-count and FIFO boundary cases are hit exhaustively.
DIRECTED = [
    ("in pins, {n}\npush iffull noblock", "push_thresh"),
    ("in pins, {n}\npush iffull block", "push_thresh"),
    ("in x, {n}", "push_thresh"),                      # autopush
    ("out x, {n}\npull ifempty noblock", "pull_thresh"),
    ("out y, {n}\njmp !osre, 0\npull noblock", "pull_thresh"),
    ("out isr, {n}\npush iffull noblock", "push_thresh"),
    ("out pins, {n}", "pull_thresh"),                  # autopull
]


@cocotb.test()
async def test_lockstep_directed(dut):
    """Every IN/OUT bit count against every push/pull threshold."""
    from pemu.asm import assemble
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    coverage = Counter()
    rng = random.Random(1234)
    counts = (1, 2, 3, 5, 8, 15, 16)
    for k, (src, which) in enumerate(DIRECTED):
        auto = (0x4 if "push" in which else 0x8) if k in (2, 6) else 0
        for n in counts:
            code = assemble(src.format(n=n)).code
            for t in counts:
                # Engine 0 uses threshold t; engine 1 uses threshold n, so the
                # count == threshold case is always covered.
                script = [(0x60, 0)] + list(enumerate(code))
                for e, thr in ((0, t), (1, n)):
                    b = 0x40 + 16 * e
                    f = thr & 15
                    script += [(b + 1, (len(code) - 1) << 10),
                               (b + 4, f << 4 | f << 8 | auto | rng.randrange(4)),
                               (b + 9, rng.randrange(1 << 16))]
                script += [(0x60, 0x33)]
                await run_lockstep(dut, rng, script, 300, coverage,
                                   f"directed {k} n={n} t={t}")
    dut._log.info(f"directed coverage: {dict(sorted(coverage.items()))}")


# Directed programs for the v2 features: edge waits on busy pins, and every
# kind of pin write with a differential pair.
FEATURES = [
    ("edge", "wait any edge {k}\nin pins, 4\npush noblock\nwait any edge {k} timeout\njmp x--, 0"),
    ("edge", "wait 1 edge {k}\nin pins, 1\nwait 0 edge {k} timeout\nin time, 3\npush noblock"),
    ("diff", "set pindirs, 1\nmov pins, ~x\nout pindirs, 1\nset pins, 0\nmov pindirs, ~y\n"
             "out pins, 2\nset pindirs, 0\nmov pins, x"),
    ("late", "mov pins, x late\nmov pins, ~y [1]\nmov pins, osr late\nout pins, 1\n"
             "mov pins, isr late [2]\nset pins, 3\nmov pins, ~x"),
    ("late_side", ".side_set 1\nmov pins, x late side 1\nmov pins, y late side 0\n"
                  "mov pins, ~x side 1 [1]\nmov pins, x late side 0"),
    ("diff_side", ".side_set 2 pindirs\nset pins, 1 side 1\nmov pins, ~x side 2\nout pindirs, 1 side 3\n"
                  "set pindirs, 0 side 0\nout pins, 1 side 1"),
    # v4: wake (every condition kind), skip across the wrap, add
    ("wake", "wake pin\nwait 1 pin {k}\nin pins, 2\nwake !flag {k}\nwait 0 edge {k} timeout\n"
             "set flag, {k}\nwake txdata\nwait any edge {k}\nwake x<y [1]\nwait 1 gpio {k} timeout\n"
             "push noblock\nwake rxfull\nwait 0 flag {k}\npull noblock\nwake osre\nwait 1 pin 0\n"
             "clr flag, {k}\njmp y--, 0"),
    ("skip", "skip x<y\nmov x, x + y\nskip xodd\nskip !pin\nmov y, y + time\nskip x==y\n"
             "set x, {k}\nskip xneg [1]\nmov y, y + pins\nskip !flag {k}\nskip osre\nout x, 3\n"
             "skip txdata\nmov x, ~x\nskip rxfull\nin y, 4"),
    # comparisons at their boundaries: X == Y, X = Y +- 1
    ("compare", "set x, {k}\nset y, {k}\nskip x<y\nmov x, ~x\nset x, {k}\nskip x>=y\nmov y, ~y\n"
                "set y, {k}\nskip x==y\nmov x, ~x\nmov x, ~x\nmov x, x + y\nskip x<y\nset y, 0\n"
                "mov y, x\nmov x, ~null\nmov x, x + y\nskip x<y\nmov y, ~y\nskip x!=y\nin x, 1"),
    # a SKIP that cancels a WAKE: the wait after it must not be woken
    ("skipwake", "skip x!=y\nwake pin\nwait 1 gpio {k} timeout\nin pins, 2\nskip x<y\nwake !pin\n"
                 "wait 0 gpio {k} timeout\npush noblock\nskip !flag {k}\nwake txdata\nwait any edge {k}"),
    ("add", "mov x, x + y\nmov y, y + x\nmov x, x + time\nmov y, ~y\nmov y, y + isr\n"
            "mov x, x + osr\nmov y, y + crc\nmov x, x + pins\nmov y, y + null\nin x, 5\nout y, 3"),
]


@cocotb.test()
async def test_lockstep_features(dut):
    """Any-edge and polarity edge waits, differential pins with every write path."""
    from pemu.asm import assemble
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    coverage = Counter()
    rng = random.Random(4321)
    for kind, src in FEATURES:
        for trial in range(10):
            k = rng.randrange(8)
            prog = assemble(src.format(k=k))
            script = [(0x60, 0)] + list(enumerate(prog.code))
            for e in range(2):
                b = 0x40 + 16 * e
                ob = rng.randrange(16)
                pincfg = (rng.choice([1, 2, 3]) | rng.choice([1, 2]) << 4
                          | prog.side_count << 7 | int(prog.side_pindir) << 9
                          | int(kind.startswith("diff") or rng.random() < 0.5) << 10
                          | rng.randrange(16) << 12)
                pinmap = ob | ob << 4 | rng.choice([ob, rng.randrange(16)]) << 8 | rng.randrange(16) << 12
                script += [(b + 1, (len(prog.code) - 1) << 10), (b + 2, pinmap), (b + 3, pincfg),
                           (b + 4, 0x3 | rng.choice([0, 0xC])), (b + 5, rng.choice([3, 8, 30])),
                           (b + 0, rng.choice([0, 0, 1, 2])),
                           (b + 9, rng.randrange(1 << 16)), (b + 10, rng.randrange(1 << 16))]
            script += [(0x64, rng.randrange(1 << 16)), (0x60, 0x33)]
            await run_lockstep(dut, rng, script, 400, coverage, f"feature {kind} {trial}",
                               toggle=(0xFFFF, 0.3), quiet_bus=(trial % 2 == 0))
    assert coverage["late_pins"] > 100, coverage["late_pins"]
    dut._log.info(f"feature coverage: {dict(sorted(coverage.items()))}")
    for item in ("wait_any_edge", "wait_edge", "diff_pin_ops", "skip_taken",
                 "skip_not_taken", "wait_woken", "add"):
        assert coverage[item] > 0, item


@cocotb.test()
async def test_lockstep_race(dut):
    """v5 S2: write-1 clears of TIMED_OUT and RX_OVERFLOW on every clock
    offset against engines that raise them often: the new event wins, and
    the RTL matches the model on every clock."""
    from pemu.asm import assemble
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    coverage = Counter()
    rng = random.Random(77)
    progs = ["wait 1 flag 7 timeout\npush noblock\npush noblock",
             "push noblock [1]\nwait 0 flag 6 timeout\npush noblock"]
    for trial in range(24):
        script = [(0x60, 0)]
        for e in range(2):
            prog = assemble(progs[(trial + e) % 2])
            script += [(0x70, 1 << e)] + list(enumerate(prog.code))
            b = 0x40 + 16 * e
            script += [(b + 1, (len(prog.code) - 1) << 10), (b + 5, rng.choice([0, 1, 2, 3])),
                       (b + 0, rng.choice([0, 0, 1]))]
        script += [(0x61, 0x40), (0x60, 0x33)]
        period = 3 + trial % 7
        ops = []
        for k in range(600):
            if k % period == trial % period:
                ops.append((1, 0, 0, rng.choice([0x4D, 0x5D]), rng.choice([0x1000, 0x2000, 0x3000, 0x7000])))
            elif k % 50 == 7:
                ops.append((1, 0, 0, 0x60, 0x0303))  # flush: the RX FIFOs fill again
            else:
                ops.append((0, 0, 0, rng.randrange(128), 0))
        await run_lockstep(dut, rng, script, len(ops), coverage, f"race {trial}", ops=ops)
    dut._log.info(f"race coverage: {dict(sorted(coverage.items()))}")
    assert coverage["race_timed_out"] > 0 and coverage["race_rx_ovf"] > 0, coverage


@cocotb.test()
async def test_lockstep_line(dut):
    """v5 S5: both engines read pe_line (every code, stuffing, SE0, sync on
    falling edges, inversion) from busy random pins; the host pokes the line
    registers and LINESTAT. RTL == model every clock."""
    from pemu.asm import assemble
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    coverage = Counter()
    rng = random.Random(555)
    prog = assemble("wake pin\nwait any edge 1\nin pins, 1\njmp pin, 0\nin pins, 3\npush noblock")
    for trial in range(40):
        script = [(0x60, 0)] + list(enumerate(prog.code))
        for e in range(2):
            b = 0x40 + 16 * e
            script += [(b + 1, (len(prog.code) - 1) << 10), (b + 2, 12 << 12), (b + 3, 14 << 12),
                       (b + 4, 0x4 | rng.choice([0, 1]) | rng.choice([0, 0x1000]))]
        script += [(0x78, 2)]
        for e in range(2):
            b = 0x40 + 16 * e
            cfg = (rng.randrange(12) | 1 << 4 | rng.randrange(4) << 5 | rng.randrange(2) << 7
                   | rng.choice([0, 0, 5, 6, rng.randrange(8)]) << 8 | rng.randrange(8) << 11)
            script += [(b + 1, rng.choice([4096, 6554, 13107, 15729, rng.randrange(1 << 16)])),
                       (b + 2, rng.choice([0x80, 0xC0, 0x60, rng.randrange(256)])),
                       (b + 0, cfg & ~0x10), (b + 0, cfg)]
        script += [(0x78, 0), (0x60, 0x33)]
        ops = []
        for k in range(800):
            r = rng.random()
            if r < 0.01:
                ops.append((1, 0, 0, 0x78, rng.choice([0, 2])))
            elif r < 0.03:
                ops.append((1, 0, 0, rng.choice([0x43, 0x53, 0x40, 0x50, 0x41]), rng.randrange(1 << 16)))
            else:
                ops.append((0, 0, 0, rng.choice([0x43, 0x53, 0x62, rng.randrange(128)]), 0))
        await run_lockstep(dut, rng, script, len(ops), coverage, f"line {trial}",
                           toggle=(0x0FFF, rng.choice([0.05, 0.15, 0.4])), ops=ops)
    dut._log.info(f"line coverage: {dict(sorted(coverage.items()))}")
    assert coverage["line_bit"] > 1000 and coverage["line_event"] > 100, coverage
