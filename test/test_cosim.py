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
from cocotb.triggers import ClockCycles, FallingEdge, RisingEdge, Timer, ValueChange
from cocotb.utils import get_sim_time

from pemu.model import PRAM_WORDS, RAM_WORDS, Core, dma_word, engine_base
from rtl_bench import fill_srams, meminit_mode

SEEDS = int(os.environ.get("COSIM_SEEDS", "40"))
CYCLES = int(os.environ.get("COSIM_CYCLES", "3000"))
SEED0 = int(os.environ.get("COSIM_SEED0", "1"))


async def review_bus(dut, model=None):
    """One register-bus operation per rising edge, with pre-edge readback."""
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    dut.rst_n.value = 0
    for s in ("bus_we", "bus_re", "bus_pre", "bus_rc", "bus_addr", "bus_wdata", "pins_ext"):
        getattr(dut, s).value = 0
    await ClockCycles(dut.clk, 2)
    await Timer(1, unit="ns")
    dut.rst_n.value = 1

    async def cycle(addr=0, write=None, load=False, commit=False, pre=False):
        dut.bus_addr.value = addr
        dut.bus_we.value = int(write is not None)
        dut.bus_wdata.value = write or 0
        dut.bus_re.value = int(load)
        dut.bus_rc.value = int(commit)
        dut.bus_pre.value = int(pre)
        await FallingEdge(dut.clk)
        data = int(dut.bus_rdata.value) if load else None
        await RisingEdge(dut.clk)
        await Timer(1, unit="ns")
        if model is not None:
            expected = model.clock(addr=addr, we=write is not None, wdata=write or 0,
                                   re=load, rc=commit, pre=pre)
            if load:
                assert data == expected, (hex(addr), data, expected)
        return data

    return cycle


@cocotb.test()
async def test_pc_wrap_511_to_zero(dut):
    from pemu import assemble
    from pemu.model import A_CTRL, A_IMEM_PAGE, A_PC0, R_Y

    cycle = await review_bus(dut, Core())
    for addr, word in enumerate(assemble("page 7\njmp 63").code):
        await cycle(addr, write=word)
    await cycle(A_IMEM_PAGE, write=7)
    await cycle(63, write=assemble("set y, 29").code[0])
    # Reset WRAP_TOP is 63. At 511 the ordinary 9-bit increment must wrap.
    await cycle(A_CTRL, write=1)
    for pc in (0, 1, 511, 0, 1):
        assert await cycle(A_PC0, load=True) == pc
    assert await cycle(engine_base(0) + R_Y, load=True) == 29


@cocotb.test()
async def test_legacy_dma_wrap_no_stalls(dut):
    from pemu import assemble
    from pemu.model import (A_CTRL, A_DMA0, A_DMA0_ADDR, A_DMA0_COUNT, A_RAM_ADDR,
                            A_RAM_DATA, R_PROG, R_STATUS)

    model = Core()
    cycle = await review_bus(dut, model)
    program = assemble("pull block [14]\nout null, 16")
    for addr, word in enumerate(program.code):
        await cycle(addr, write=word)
    await cycle(engine_base(0) + R_PROG, write=program.prog_reg(0))
    words = [0xA001, 0xB002, 0xC003, 0xD004, 0xE005, 0xF006]
    # Sealed test_47 writes all six in one burst. The host's 10-bit RAM_ADDR
    # continues at 128, but legacy DMA fetches its third word from 0.
    for addr, chunk in ((126, words[:2]), (0, words[2:])):
        await cycle(A_RAM_ADDR, write=addr)
        for word in chunk:
            await cycle(A_RAM_DATA, write=word)
    await cycle(A_DMA0, write=dma_word(126, len(words), False))
    for addr in (126, 127, 0, 1, 2):
        assert await cycle(A_DMA0_ADDR, load=True) == addr
    assert sig(dut, "dut.txl0") == len(model.engines[0].txf) == 4
    await cycle(A_CTRL, write=1)
    for word in words:
        for tick in range(16):
            await cycle()
            assert sig(dut, "dut.u_e0.stalled") == model.engines[0].stalled == 0
            if tick == 0:  # PULL accepted this word on schedule
                assert sig(dut, "dut.u_e0.osr") == model.engines[0].osr == word
    assert await cycle(A_DMA0, load=True) == dma_word(4, 0, False)
    # The next PULL, after all six words, is the first stall.
    assert await cycle(engine_base(0) + R_STATUS, load=True) == 1 << 11
    # With RX empty the count stays put. The legacy view reserves 255
    # for forever, even when the wide COUNT holds a large finite value.
    await cycle(A_DMA0, write=dma_word(0, 255, True))
    assert await cycle(A_DMA0_COUNT, load=True) == 0x7FF
    assert await cycle(A_DMA0, load=True) == dma_word(0, 255, True)
    await cycle(A_DMA0_COUNT, write=511)
    assert await cycle(A_DMA0, load=True) == dma_word(0, 254, True)


@cocotb.test()
async def test_host_write_on_dma_landing(dut):
    from pemu.model import A_DMA0, A_RAM_DATA, R_FIFO, R_STATUS

    model = Core()
    cycle = await review_bus(dut, model)
    await cycle(A_RAM_DATA, write=0xD00D)
    await cycle(A_DMA0, write=dma_word(0, 1, False))
    status = engine_base(0) + R_STATUS
    assert await cycle(status, load=True) == 0  # grant, still empty
    assert sig(dut, "dut.dpush0") == 1
    await cycle(engine_base(0) + R_FIFO, write=0xBAD0)
    assert await cycle(status, load=True) == (1 << 14) | (1 << 5)
    assert sig(dut, "dut.u_e0.tx_head") == model.engines[0].txf[0] == 0xD00D


@cocotb.test()
async def test_mac_busy_and_mget_stalls(dut):
    from pemu import assemble, ctrl
    from pemu.model import A_CTRL, A_MAC_CTRL, A_RAM_DATA, R_X

    model = Core()
    cycle = await review_bus(dut, model)
    for i in range(64):  # initialize every word reached by the RAM commands
        await cycle(A_RAM_DATA, write=0x4000 + i)
    # (command, operand, uncontended BUSY clocks). Include both BIAS forms,
    # empty and nonempty RUNs, and the two reserved no-op commands.
    cases = [
        ("pa", 0, 0), ("pb", 0, 0), ("pw", 0, 0), ("cfg", 0, 0),
        ("bias", 0, 3), ("bias", 1, 1), ("run", 0, 3), ("run", 1, 5),
        ("run", 4, 11), ("wr", 5, 2), ("inc", 5, 3), ("rd", 5, 2),
        ("mula", 3, 0), ("mul", 7, 2), ("macc", 11, 2), ("log", 16, 1),
        ("give", 0, 0), ("14", 0, 0), ("15", 0, 0),
    ]
    for command, operand, busy in cases:
        for delay in sorted({0, busy, busy + 1}):
            case = (command, operand, delay)
            program = assemble(f"mput {command}, x [{delay}]\nmget y, res\nhold: jmp hold")
            for addr, word in enumerate(program.code):
                await cycle(addr, write=word)
            await cycle(engine_base(0) + R_X, write=operand)
            await cycle(A_MAC_CTRL, write=4)  # enabled, owned by engine 0
            await cycle(A_CTRL, write=ctrl(enable=1, restart=1))
            await cycle()  # restart
            await cycle()  # mput accepted
            assert sig(dut, "dut.pc0") == model.engines[0].pc == 1, case

            reads = 0
            for t in range(max(busy, delay) + 1):
                assert sig(dut, "dut.mac_busy") == model.mac.busy == (t < busy), (case, t)
                if sig(dut, "dut.mac_gnt") and not sig(dut, "dut.mac_we"):
                    reads += 1
                await cycle()
                assert sig(dut, "dut.u_e0.stalled") == model.engines[0].stalled == (
                    delay <= t < busy), (case, t)
                pc = 2 if t == max(busy, delay) else 1
                assert sig(dut, "dut.pc0") == model.engines[0].pc == pc, (case, t)
            if command == "run":
                assert reads == 2 * operand, case
            await cycle(A_CTRL, write=0)


@cocotb.test()
async def test_a1_fifo_commit_after_rx_dma(dut):
    from pemu import assemble

    cycle = await review_bus(dut)
    for addr, word in enumerate(assemble("mov isr, x\npush\nmov isr, y\npush\nhold: jmp hold").code):
        await cycle(addr, write=word)
    await cycle(0x49, write=0x1111)
    await cycle(0x4A, write=0x2222)
    await cycle(0x60, write=1)
    for _ in range(6):
        await cycle()
    await cycle(0x6A, write=0x8080)
    assert await cycle(0x4F, load=True) == 0x1111  # DMA pops on this clock
    await cycle(0x4F, commit=True)
    assert ram_word(dut, 0) == 0x1111
    assert await cycle(0x4F, load=True) == 0x2222


@cocotb.test()
async def test_rx_dma_channel_word(dut):
    """A channel 2 grant must store engine 2's FIFO head when engine 1 also has data."""
    from pemu import assemble
    from pemu.host import load_writes, start_writes
    from pemu.model import A_BANK, A_DMA0_ADDR, A_DMA0_COUNT, R_FIFO, R_X, bank_of

    cycle = await review_bus(dut)
    program = assemble("mov isr, x\npush\nhold: jmp hold")
    for addr, data in load_writes([1, 2], program):
        await cycle(addr, write=data)
    for engine, word in ((1, 0x1111), (2, 0x2222)):
        await cycle(A_BANK, write=bank_of(engine))
        await cycle(engine_base(engine) + R_X, write=word)
    for addr, data in start_writes(0b110):
        await cycle(addr, write=data)
    for _ in range(4):
        await cycle()
    await cycle(A_DMA0_ADDR, write=0x8000)  # bank 1: RX channel 2, destination word 0
    await cycle(A_DMA0_COUNT, write=1)
    await cycle()  # grant
    assert ram_word(dut, 0) == 0x2222
    await cycle(A_BANK, write=bank_of(1))
    assert await cycle(engine_base(1) + R_FIFO, load=True) == 0x1111


@cocotb.test()
async def test_engine2_flag_priority(dut):
    """Engine 2 clears a flag on the same clock engine 0 sets it."""
    from pemu import assemble
    from pemu.host import ctrl, ctrl2, load_writes
    from pemu.model import A_BANK, A_CTRL, A_CTRL2, A_FLAGS, R_PROG, bank_of

    cycle = await review_bus(dut)
    for engine, instr in ((0, "set flag, 3"), (2, "clr flag, 3")):
        for addr, data in load_writes(engine, assemble(instr)):
            await cycle(addr, write=data)
        await cycle(A_BANK, write=bank_of(engine))
        await cycle(engine_base(engine) + R_PROG, write=0)  # repeat this instruction every tick
    await cycle(A_CTRL, write=ctrl(enable=1))
    await cycle()
    assert await cycle(A_FLAGS, load=True) == 8
    await cycle(A_CTRL2, write=ctrl2(enable=4))
    await cycle()
    assert await cycle(A_FLAGS, load=True) == 0


@cocotb.test()
async def test_absent_engine_write(dut):
    """A write to the absent engine 3 block leaves engine 2's register intact."""
    from pemu.model import A_BANK, R_X, bank_of

    cycle = await review_bus(dut)
    await cycle(A_BANK, write=bank_of(2))
    await cycle(engine_base(2) + R_X, write=0x2222)
    await cycle(engine_base(3) + R_X, write=0x3333)
    assert await cycle(engine_base(2) + R_X, load=True) == 0x2222


@cocotb.test()
async def test_a7_pad_edges_and_readback(dut):
    from pemu import assemble, ctrl
    from pemu.model import A_CTRL, A_PIN_IN, A_PIN_OE, A_PIN_OUT, R_X

    # (source, late, expected PIN_OUT). Include both transition directions,
    # mode changes without a data change, and back-to-back late writes.
    writes = [("x", True, 1), ("y", True, 0), ("y", False, 0),
              ("x", False, 1), ("y", True, 0), ("x", False, 1)]
    program = [f"mov pins, {src}" + (" late" if late else "") for src, late, _ in writes]
    cycle = await review_bus(dut)
    for addr, word in enumerate(assemble("\n".join([*program, "hold: jmp hold"])).code):
        await cycle(addr, write=word)
    await cycle(engine_base(0) + R_X, write=1)
    await cycle(A_PIN_OE, write=1)
    await cycle(A_CTRL, write=ctrl(enable=1, loopback=True))
    dut.bus_we.value = 0
    dut.bus_addr.value = A_PIN_OUT

    edges = []

    async def watch_pad():
        while True:
            await ValueChange(dut.pin_pad)
            edges.append((get_sim_time(unit="ns"), int(dut.pin_pad.value)))

    monitor = cocotb.start_soon(watch_pad())
    expected = []
    previous = 0
    for _, late, value in writes:
        await RisingEdge(dut.clk)
        rise = get_sim_time(unit="ns")
        await Timer(1, unit="ns")
        assert int(dut.bus_rdata.value) == value
        assert int(dut.pin_pad.value) == (previous if late else value)
        dut.bus_addr.value = A_PIN_IN
        await Timer(1, unit="ns")
        assert int(dut.bus_rdata.value) & 1 == value
        await FallingEdge(dut.clk)
        fall = get_sim_time(unit="ns")
        await Timer(1, unit="ns")
        assert int(dut.pin_pad.value) == value
        if value != previous:
            expected.append((fall if late else rise, value))
        previous = value
        dut.bus_addr.value = A_PIN_OUT
    monitor.cancel()
    assert edges == expected


@cocotb.test()
async def test_a13_flush_on_tx_dma_grant(dut):
    cycle = await review_bus(dut)
    await cycle(0x69, write=0x1111)
    await cycle(0x69, write=0x2222)
    await cycle(0x4F, write=0x3333)
    await cycle(0x6A, write=2 << 7)
    await cycle(0x60, write=1 << 8)  # grant the first word, schedule FLUSH
    await cycle()  # first word lands, FLUSH clears it, second word is granted
    assert sig(dut, "dut.u_e0.tx_count") == 0
    assert sig(dut, "dut.dma0") == 2
    await cycle()
    assert sig(dut, "dut.u_e0.tx_count") == 1
    assert sig(dut, "dut.u_e0.tx_head") == 0x2222

ENGINE_FIELDS = [
    # (model attribute, RTL signal)
    ("pc", "pc"), ("delay", "delay"), ("x", "x"), ("y", "y"), ("isr", "isr"),
    ("isr_cnt", "isr_cnt"), ("osr", "osr"), ("osr_cnt", "osr_cnt"),
    ("crc", "crc"), ("armed", "armed"), ("edge_lvl", "edge_lvl"), ("to_cnt", "to_cnt"),
    ("edge_sel", "edge_sel"),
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
    ("man_lvl", "man_lvl"), ("man_pending", "man_pending"), ("man_due", "man_due"),
    ("man_valid", "man_valid"), ("man_start", "man_start"), ("man_hunt", "man_hunt"),
]

# v5 stage 3: the MAC's state (model attribute = RTL signal, width)
MAC_FIELDS = [("owner", 2), ("en", 1), ("pa", 10), ("pb", 10), ("pw", 10), ("ta", 10), ("cfg", 10),
              ("acc", 40), ("opa", 17), ("opb", 17), ("prod", 34), ("tmp", 16), ("rdq", 16),
              ("lgq", 16), ("resq", 16), ("cmd", 4), ("ph", 2), ("tl", 2), ("cnt", 10), ("slot", 1),
              ("ab", 1), ("bb", 1), ("rv", 1), ("rtag", 3), ("rbyte", 1), ("mv", 1), ("macc", 1),
              ("pv", 1), ("pacc", 1)]


def random_mac_ctrl(rng):
    """MAC_CTRL: mostly enabled, owned by engine 0, 1 or 2 (stage 4)."""
    return rng.choice([4, 5, 6, 4, 5, 6, 0, rng.randrange(8)])


PROFILES = {
    # opcode weights:  JMP WAIT IN OUT P/P MOV JMP_HI SET
    "mixed":          [8, 10, 12, 12, 8, 14, 8, 14],
    "datapath":       [4, 2, 22, 22, 18, 14, 4, 8],
    "control":        [12, 16, 6, 6, 4, 14, 12, 20],
    "mac":            [6, 3, 8, 6, 40, 14, 4, 10],   # v5 stage 3: mostly mput / mget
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
    if op == 4 and profile == "mac" and rng.random() < 0.85:
        operands |= 16
        if not operands & 128 and rng.random() < 0.5:
            operands = (operands & ~0xF) | rng.choice([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13])
    if op == 4 and operands & 16 and not operands & 128 and operands & 15 == 5 and rng.random() < 0.7:
        operands = (operands & ~0x60) | 0x20  # v5 stage 3: mput mac.run takes Y (short runs)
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
        10: rng.choice([0, 1, 5, rng.randrange(1 << 16), rng.randrange(8)]),  # Y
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
                      + [0x72, 0x73, 0x74, 0x75, 0x78, 0x78, 0x68, 0x79, 0x76, 0x77, 0x7A]
                      + [0x47, 0x48, 0x57, 0x58, 0x44, 0x54]  # v5 S2: CRC_X/CRCPOLY_X, SHIFT
                      + [0x40, 0x41, 0x42, 0x43, 0x50, 0x51, 0x52, 0x53])  # v5 S5 (with BANK.EXT)
    wdata = rng.randrange(1 << 16)
    if addr == 0x60:
        # Mostly keep both engines enabled; occasionally pulse restart/step/flush
        # (v5 stage 4: [10] restarts engine 2 too)
        wdata = rng.choice([0x3, 0x7, 0x3, 0x7, wdata & 0x3FF, wdata & 0xFFF])
    if addr == 0x79:
        # CTRL2 (stage 4): mostly keep engine 2 enabled; sometimes pulses
        wdata = rng.choice([0x1, 0x1, 0x1, 0x11, wdata & 0x3FF, 0])
    if addr == 0x70:  # IMEM_SEL: any of the three memories
        wdata = rng.randrange(8)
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
    if addr == 0x78:  # BANK: 0 most of the time; ENG (engine 2), EXT (S2/S5) or both
        wdata = rng.choice([0, 0, 0, 1, 1, 2, 2, 3])
    if addr == 0x7A:  # v5 stage 3 MAC_CTRL
        wdata = random_mac_ctrl(rng)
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
    # v5 stage 4: engine 2 gets its own program, or engine 0's or 1's again
    if rng.random() < 0.5:
        script += [(0x70, 4)] + [(a, random_instr(rng, profile)) for a in range(64)]
    # v5 1b: page 1 too (every engine), for far jumps and wraps
    script += [(0x70, 7), (0x71, 1)] + [(a, random_instr(rng, profile)) for a in range(64)] + [(0x71, 0)]
    script += random_engine_config(rng, 0) + random_engine_config(rng, 1)
    script += [(0x78, 1)] + random_engine_config(rng, 2)  # engine 2 behind BANK.ENG
    script += [(0x72, rng.randrange(1024) | rng.randrange(2) << 15),
               (0x73, rng.choice([0, 3, 9, 0x7FF, rng.randrange(2048)])), (0x78, 0)]
    script += [(0x63, rng.randrange(1 << 16)), (0x64, rng.randrange(1 << 16))]
    script += [(0x68, 0)] + [(0x69, rng.randrange(1 << 16)) for _ in range(RAM_WORDS)]
    script += [(0x6A, random_dma(rng)), (0x6B, random_dma(rng))]
    script += [(0x79, rng.choice([0x11, 0x11, 0x10]))]          # engine 2: enable + restart
    script += [(0x7A, random_mac_ctrl(rng))]
    script += [(0x60, rng.choice([0x433, 0x437, 0x33]))]        # restart + enable all
    await run_lockstep(dut, rng, script, CYCLES, coverage, f"seed {seed}")


def ram_word(dut, k):
    """Packet RAM word k, from the SRAM's simulation model (pe_sram)."""
    return int(dut.dut.u_pram.mem[k].value)


CORE_SRAMS = (("u_imem0", "g512", 512), ("u_imem1", "g512", 512), ("u_imem2", "g512", 512),
              ("u_pram", "g1024", 1024))


def power_up(dut, model):
    """v5: the SRAMs keep their contents through reset. At every reset the
    bench sets them as power-up would (PEMU_MEMINIT, test/rtl_bench.py:
    zero by default, or seeded random) and gives the model the same words,
    so RTL and model are compared from identical, arbitrary contents."""
    if meminit_mode()[0] not in ("zero", "random"):
        raise ValueError("co-simulation needs PEMU_MEMINIT zero or random:<seed>")
    words = fill_srams(dut, top=dut.dut, srams=CORE_SRAMS)
    model.imem = [list(words[f"u_imem{e}"]) for e in range(len(model.imem))]
    model.ram = list(words["u_pram"])


@cocotb.test()
async def test_a4_packet_ram_on_reset_edge(dut):
    """Sample RAM_DATA just after reset, with a one-word TX DMA ready to read."""
    from pemu.model import A_DMA0, A_RAM_ADDR, A_RAM_DATA

    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    model = Core()
    dut.pins_ext.value = 0
    dut.bus_re.value = dut.bus_rc.value = 0

    async def edge(addr=0, data=None, pre=False, rst_n=True):
        await FallingEdge(dut.clk)
        dut.rst_n.value = rst_n
        dut.bus_we.value = data is not None
        dut.bus_pre.value = pre
        dut.bus_addr.value = addr
        dut.bus_wdata.value = data or 0
        await RisingEdge(dut.clk)
        model.clock(addr=addr, we=data is not None, wdata=data or 0, pre=pre, rst_n=rst_n)
        await Timer(1, unit="ns")

    await edge(rst_n=False)
    for expected, pre, write in ((0x2222, False, None), (0x3333, True, None),
                                 (0x1111, False, 0x4444)):
        await edge(A_RAM_ADDR, 0)
        for word in (0x1111, 0x2222, 0x3333):
            await edge(A_RAM_DATA, word)
        await edge(A_RAM_ADDR, 0)
        await edge(A_RAM_DATA, pre=True)
        assert int(dut.bus_rdata.value) == model.read(A_RAM_DATA) == 0x1111
        await edge(A_RAM_ADDR, 2)
        await edge(A_DMA0, dma_word(1, 1, rx=False))
        await edge(A_RAM_DATA, data=write, pre=pre, rst_n=False)
        assert int(dut.bus_rdata.value) == model.read(A_RAM_DATA) == expected
        assert ram_word(dut, 2) == model.ram[2] == 0x3333
        assert sig(dut, "dut.dma0") == model.read(A_DMA0) == 0


async def run_lockstep(dut, rng, script, cycles, coverage, name, toggle=None, quiet_bus=False,
                       ops=None, strap=None):
    """Apply `script` (register writes), then random traffic, comparing the
    RTL with the model every clock. `toggle` = (pin mask, probability) makes
    those input pins change often; `quiet_bus` keeps the host idle; `ops`
    gives the bus traffic after the script instead (writes only)."""
    # Strap (v4): ui_in[7] (pin 15) during reset sets uo_out's starting level
    if strap is None:
        strap = int(rng.random() < 0.3)
    model = Core(strap)
    coverage[f"strap{strap}"] += 1

    dut.rst_n.value = 0
    power_up(dut, model)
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

    released = previous_out = previous_late = 0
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
        # Released pins retain the old pad code. Its late input still
        # samples the architectural PIN_OUT on the falling edge.
        expected_pad = (previous_out & ~previous_late) | (model.pin_out & previous_late)
        expected_pad = (expected_pad & released) | (model.pin_out & ~released)
        assert int(dut.pin_pad.value) == expected_pad, f"{ctx}: pad (second half)"
        assert int(dut.pin_oe.value) == model.pin_oe, f"{ctx}: pin_oe"
        assert sig(dut, "dut.flags") == model.flags, f"{ctx}: flags"
        assert sig(dut, "dut.ram_addr") == model.ram_addr, f"{ctx}: ram_addr"
        assert sig(dut, "dut.dma0") == model.dma[0], f"{ctx}: dma0 {sig(dut, 'dut.dma0'):#x} {model.dma[0]:#x} {model.dch[0]}"
        assert sig(dut, "dut.dma1") == model.dma[1], f"{ctx}: dma1 {sig(dut, 'dut.dma1'):#x} {model.dma[1]:#x} {model.dch[1]} {hist}"
        chs = sig(dut, "dut.u_dma.chs")
        for c, ch in enumerate(model.dch):  # v5 1b: the whole channel state
            assert (chs >> (23 * c)) & ((1 << 23) - 1) == (ch.legacy << 22 | ch.rx << 21 | ch.count << 10
                                                          | ch.addr), f"{ctx}: dma channel {c}"
        k = cyc % PRAM_WORDS
        assert ram_word(dut, k) == model.ram[k], f"{ctx}: pram[{k}]"
        for attr, w in MAC_FIELDS:  # v5 stage 3
            got = sig(dut, f"dut.u_mac.{attr}")
            assert got == getattr(model.mac, attr) & ((1 << w) - 1), \
                f"{ctx}: mac {attr} rtl={got:#x} model={getattr(model.mac, attr):#x}"
        coverage["mac_busy"] += model.mac.busy
        coverage["mac_busy2"] += model.mac.busy and model.mac.en and model.mac.owner == 2
        coverage[f"mac_cmd{model.mac.cmd}"] += model.mac.busy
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
            if model.enabled(i) and e.delay == 0 and e.divcnt >= e.clkdiv:
                ins = model.imem[i][e.fetch_index()]
                coverage[f"op{ins >> 13}"] += 1
                coverage[f"eng{i}_ticks"] += 1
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
        owner_before = model.mac.owner
        line_clk = [ln.rx_clk for ln in model.lines]
        dma_before = [(ch.addr, ch.count, ch.rx) for ch in model.dch]
        for i, e in enumerate(model.engines):
            coverage["freeze"] += model.freeze[i] and model.enabled(i)
            coverage[f"freeze{i}"] += model.freeze[i] and model.enabled(i)
        coverage["pre_ram"] += pre and addr == 0x69
        previous_oe, previous_out, previous_late = model.pin_oe, model.pin_out, model.pin_late
        model.clock(pins >> 8, pins & 0xFF, we=bool(we), re=bool(re), addr=addr,
                    wdata=wdata, rc=bool(rc), pre=bool(pre))
        if model.mac.owner != owner_before and not (we and addr == 0x7A):
            coverage["mac_give"] += 1   # an owner's GIVE handed the unit on
        for (pc, st, to), e in zip(before, model.engines):
            coverage["stall_ticks"] += e.stalled and not st
            coverage["traps"] += e.timed_out and not to
        for c, ln in enumerate(model.lines):
            if ln.rx_clk != line_clk[c]:
                coverage["line_event" if ln.rx_evt else "line_bit"] += 1
                coverage[f"line{c}"] += 1
        # v5 S2: a write-1 clear met the engine's event in the same clock
        if we and 0x40 <= addr < 0x60 and addr & 15 == 0xD and not model.bank & 2:
            i = model.reg_engine(addr)
            if i is not None:
                e = model.engines[i]
                coverage["race_timed_out"] += bool(wdata >> 12 & 1 and e.timed_out)
                coverage["race_rx_ovf"] += bool(wdata >> 13 & 1 and e.rx_ovf)
        for c in range(len(model.dch)):
            a0, n0, rx0 = dma_before[c]
            ch = model.dch[c]
            moved = n0 and (ch.addr, ch.rx) != (a0, rx0) or ch.count == n0 - 1
            coverage["page_jump"] += model.engines[c].pc >> 6 != before[c][0] >> 6
            if moved and not we:
                coverage[f"dma{c}_{'rx' if rx0 else 'tx'}"] += 1
        await RisingEdge(dut.clk)
        await cocotb.triggers.ReadOnly()
        released = previous_oe & ~model.pin_oe & 0xff
        expected_pad = (previous_out & released) | (model.pad_early() & ~released)
        assert int(dut.pin_pad.value) == expected_pad, f"{ctx}: pad (first half)"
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
    from pemu.asm import assemble
    from pemu.host import load_writes, start_writes
    from pemu.model import A_MAC_CTRL

    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    coverage = Counter()
    for k in range(SEEDS):
        await run_seed(dut, SEED0 + k, coverage)
    # Rare items, directed, so every shard has them (lockstep-long runs
    # 50-seed shards, which sometimes missed an owner's GIVE, a WAIT ended
    # by its WAKE or a MAC command): engine 0 gives the MAC to engine 1, which gives it back,
    # and engine 0 waits on a flag nobody sets with `wake pin` armed while
    # the pins toggle. Before its GIVE, engine 0 also issues one of each MAC
    # command that keeps the unit busy (bias, run, wr, inc, rd, mul, log:
    # mac_cmd4..12; each MPUT waits until the previous command is done), as
    # 50-seed shards sometimes drew a program with no such command. Same
    # lockstep comparison every clock.
    p0 = assemble("set x, 1\nmput mac.bias, x\nmput mac.run, x\nmput mac.wr, x\nmput mac.inc, x\n"
                  "mput mac.rd, x\nmput mac.mul, x\nmput mac.log, x\n"
                  "mput mac.give, x\nwake pin\nwait 1 flag, 3").code
    p1 = assemble("set x, 0\nmput mac.give, x").code
    script = ([(0x60, 0), (0x70, 1)] + list(enumerate(p0)) + [(0x70, 2)] + list(enumerate(p1))
              + [(0x70, 3), (0x41, (len(p0) - 1) << 10), (0x51, (len(p1) - 1) << 10), (0x7A, 4), (0x60, 0x33)])
    await run_lockstep(dut, random.Random(SEED0 + 999_983), script, 400, coverage, "rare items",
                       toggle=(0xFFFF, 0.2), quiet_bus=True)
    # The short mutation run can miss the high reset strap and a busy MAC
    # owned by engine 2. Exercise both straps while engine 2 issues a MAC read.
    p2 = assemble("mput mac.rd, x\nhold: jmp hold")
    script = load_writes(2, p2) + [(A_MAC_CTRL, 6)] + start_writes(4)
    for strap in (0, 1):
        await run_lockstep(dut, random.Random(0), script, 16, coverage, f"engine 2 MAC strap {strap}",
                           quiet_bus=True, strap=strap)
    dut._log.info(f"{SEEDS} seeds x {CYCLES} cycles + rare items, coverage: {dict(sorted(coverage.items()))}")
    for op in (0, 1, 2, 3, 4, 5, 7):
        assert coverage[f"op{op}"] > 0, f"opcode {op} never executed"
    for item in ("wait_any_edge", "wait_edge", "diff_pin_ops", "dma0_tx", "dma0_rx",
                 "dma1_tx", "dma1_rx", "dma2_tx", "dma2_rx", "late_pins", "skip_taken",
                 "skip_not_taken", "wake_armed", "wait_woken", "add", "strap0", "strap1",
                 "freeze", "freeze2", "eng2_ticks", "pre_ram", "page_jump", "mac_busy",
                 "mac_cmd4", "mac_cmd5", "mac_cmd6", "mac_cmd7", "mac_cmd8", "mac_cmd10", "mac_cmd12",
                 "mac_give", "mac_busy2", "crc_swap", "crc32_step"):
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
            script = [(0x60, 0), (0x70, 7)] + list(enumerate(prog.code))
            for e in range(3):  # v5 stage 4: engine 2 too, behind BANK.ENG
                b = 0x40 + 16 * (e & 1)
                script += [(0x78, e >> 1)]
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
            script += [(0x78, 0), (0x64, rng.randrange(1 << 16)), (0x79, 0x11), (0x60, 0x433)]
            await run_lockstep(dut, rng, script, 400, coverage, f"feature {kind} {trial}",
                               toggle=(0xFFFF, 0.3), quiet_bus=(trial % 2 == 0))
    assert coverage["late_pins"] > 100, coverage["late_pins"]
    dut._log.info(f"feature coverage: {dict(sorted(coverage.items()))}")
    for item in ("wait_any_edge", "wait_edge", "diff_pin_ops", "skip_taken",
                 "skip_not_taken", "wait_woken", "add"):
        assert coverage[item] > 0, item


# ---------------------------------------------------------------------------
# v5 stage 3.4: the recogniser firmware (sw/pemu/nn/firmware.py), RTL against
# the model clock for clock, on the artefact's test vectors. With contention,
# engine 1 runs a TX DMA stream over the whole packet RAM (reads only), so
# the MAC, the RAM's last user, waits for the port; the answers are unchanged.

def recogniser_ops(vectors, contention, chip=False, start=None):
    """Every clock's bus inputs of a model run of the host driver (the host's
    polling reads are combinational and take no clock). `start`: a model
    whose power-up memory contents (power_up) this run starts from too."""
    import json
    from pemu.nn import firmware as F
    from pemu.nn import onchip as O
    model = Core()
    if start is not None:
        model.imem = [list(m) for m in start.imem]
        model.ram = list(start.ram)
    ops = []

    def write(a, d):
        ops.append((1, a, d))
        model.clock(we=True, addr=a, wdata=d)

    def run(n):
        for _ in range(n):
            ops.append((0, 0, 0))
            model.clock()
    # chip: 0 host mode; 2 chip mode with engine 2 emulated on engine 0;
    # 3 chip mode on three engines (v5 stage 4), each program in its own
    h = F.ChipHost(write, model.read, run, engines=chip) if chip else F.Host(write, model.read, run)
    if contention:
        from pemu.asm import assemble
        code = assemble("pull").code
        for a, v in [(0x70, 2), (0, code[0]), (0x70, 3), (0x50, 3), (0x51, 0), (0x74, 0), (0x75, 0x7FF),
                     (0x60, 2 | 1 << 5)]:
            write(a, v)
    h.load_model(O.load_ram())
    for v in vectors:
        h.window_from_stamps(v["L"], v["stamps"])
    return ops, model


@cocotb.test()
async def test_recogniser_lockstep(dut):
    """The recogniser's four phases on the RTL == the model, every clock."""
    import json
    from pemu.nn import onchip as O
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    vec = json.load(open(O.ART_VECTORS))["windows"]
    picks = [int(k) for k in os.environ.get("REC_PICK", "0,3,21").split(",")]
    for contention, chip in ((False, 0), (True, 0), (False, 2), (False, 3)):
        sel = [vec[k] for k in picks]
        model = Core()
        dut.rst_n.value = 0
        power_up(dut, model)
        ops, ref = recogniser_ops(sel, contention, chip, start=model)
        for s in ("bus_we", "bus_re", "bus_pre", "bus_rc", "bus_addr", "bus_wdata", "pins_ext"):
            getattr(dut, s).value = 0
        await ClockCycles(dut.clk, 2)
        await Timer(9, unit="ns")
        dut.rst_n.value = 1
        for cyc, (we, addr, wdata) in enumerate(ops):
            dut.bus_we.value = we
            dut.bus_addr.value = addr
            dut.bus_wdata.value = wdata
            await FallingEdge(dut.clk)
            await cocotb.triggers.ReadOnly()
            if cyc % 7 == 0 or model.mac.busy:
                ctx = f"recogniser{' contention' if contention else ''}{f' chip{chip}' if chip else ''} cycle {cyc}"
                for attr, w in MAC_FIELDS:
                    got = sig(dut, f"dut.u_mac.{attr}")
                    assert got == getattr(model.mac, attr) & ((1 << w) - 1), f"{ctx}: mac {attr}"
                for i in range(len(model.engines)):
                    for attr, sname in ENGINE_FIELDS:
                        assert int(getattr(getattr(dut.dut, f"u_e{i}"), sname).value) == \
                            getattr(model.engines[i], attr), f"{ctx}: engine {i} {attr}"
                assert sig(dut, "dut.flags") == model.flags, f"{ctx}: flags"
            model.clock(we=bool(we), addr=addr, wdata=wdata)
            await RisingEdge(dut.clk)
            await Timer(9, unit="ns")
        for k in range(PRAM_WORDS):
            assert ram_word(dut, k) == model.ram[k] == ref.ram[k], f"end: pram[{k}]"
        # the last window's answers, as the reference
        last = sel[-1]
        assert model.ram[O.HID:O.HID + O.NHID] == last["hidden"]
        dut._log.info(f"recogniser lockstep ({f'chip mode ({chip} engines), ' if chip else ''}{'with' if contention else 'no'} contention): "
                      f"{len(sel)} windows, {len(ops)} clocks, RTL == model, hidden layer == onchip.py")


@cocotb.test()
async def test_recogniser_vote_l1(dut):
    """Round 7's L1 vote on the RTL: five windows where two agree on NRZ and
    three abstain (the old majority vote said "not sure"), in host mode and in
    chip mode on three engines; RTL == model at the end (RAM, flags, the result
    word in the RX FIFO) and the word is NRZ with 2 votes of 5."""
    import json
    from pemu.nn import onchip as O
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    vec = json.load(open(O.ART_VECTORS))["windows"]
    sel = [vec[k] for k in (3, 5, 0, 1, 2)]
    for chip in (0, 3):
        start = Core()
        dut.rst_n.value = 0
        power_up(dut, start)                    # v5-meminit: the SRAMs as power-up leaves them
        ops, ref = recogniser_ops(sel, False, chip, start=start)
        port = 0x5F if chip else 0x4F           # the vote runs on engine 1 in chip mode
        assert ref.flags & 0x80 and ref.read(port) == O.result_word(0, 2, 5)
        for s in ("bus_we", "bus_re", "bus_pre", "bus_rc", "bus_addr", "bus_wdata", "pins_ext"):
            getattr(dut, s).value = 0
        await ClockCycles(dut.clk, 2)
        await Timer(9, unit="ns")
        dut.rst_n.value = 1
        for we, addr, wdata in ops:
            dut.bus_we.value = we
            dut.bus_addr.value = addr
            dut.bus_wdata.value = wdata
            await RisingEdge(dut.clk)
            await Timer(9, unit="ns")
        dut.bus_we.value = 0
        dut.bus_addr.value = port
        await FallingEdge(dut.clk)
        await cocotb.triggers.ReadOnly()
        assert sig(dut, "dut.flags") == ref.flags, f"chip{chip}: flags"
        assert int(dut.bus_rdata.value) == ref.read(port), f"chip{chip}: result word"
        await RisingEdge(dut.clk)
        await Timer(9, unit="ns")
        for k in range(PRAM_WORDS):
            assert ram_word(dut, k) == ref.ram[k], f"chip{chip}: pram[{k}]"
        dut._log.info(f"L1 vote on the RTL ({'chip mode, 3 engines' if chip else 'host mode'}): "
                      f"{len(ops)} clocks, result {ref.read(port):#x} == model")


@cocotb.test()
async def test_recogniser_vote_v9(dut):
    """Round 9's vote V9 on the RTL: one window answers NRZ and the other four
    are abandoned (a recording that ends; round 8's rule said "not sure"), in
    host mode and in chip mode on three engines; RTL == model at the end (RAM,
    flags, the result word) and the word is NRZ with 1 vote of 5."""
    import json
    from pemu.nn import onchip as O
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    vec = json.load(open(O.ART_VECTORS))["windows"]
    sel = [vec[3]] + [dict(L=0, stamps=[0])] * 4     # stamps [0]: N - 1 = 0xFFFF, abandoned
    for chip in (0, 3):
        start = Core()
        dut.rst_n.value = 0
        power_up(dut, start)                    # v5-meminit: the SRAMs as power-up leaves them
        ops, ref = recogniser_ops(sel, False, chip, start=start)
        port = 0x5F if chip else 0x4F           # the vote runs on engine 1 in chip mode
        assert ref.flags & 0x80 and ref.read(port) == O.result_word(0, 1, 5)
        for s in ("bus_we", "bus_re", "bus_pre", "bus_rc", "bus_addr", "bus_wdata", "pins_ext"):
            getattr(dut, s).value = 0
        await ClockCycles(dut.clk, 2)
        await Timer(9, unit="ns")
        dut.rst_n.value = 1
        for we, addr, wdata in ops:
            dut.bus_we.value = we
            dut.bus_addr.value = addr
            dut.bus_wdata.value = wdata
            await RisingEdge(dut.clk)
            await Timer(9, unit="ns")
        dut.bus_we.value = 0
        dut.bus_addr.value = port
        await FallingEdge(dut.clk)
        await cocotb.triggers.ReadOnly()
        assert sig(dut, "dut.flags") == ref.flags, f"chip{chip}: flags"
        assert int(dut.bus_rdata.value) == ref.read(port), f"chip{chip}: result word"
        await RisingEdge(dut.clk)
        await Timer(9, unit="ns")
        for k in range(PRAM_WORDS):
            assert ram_word(dut, k) == ref.ram[k], f"chip{chip}: pram[{k}]"
        dut._log.info(f"V9 vote on the RTL ({'chip mode, 3 engines' if chip else 'host mode'}): "
                      f"{len(ops)} clocks, result {ref.read(port):#x} == model")


@cocotb.test()
async def test_recogniser_vectors(dut):
    """Every vector of recogniser_vectors.json on the RTL (REC_VECTORS limits
    them): hidden layer, int32 logits and the window's answer == onchip.py."""
    import json
    from pemu.nn import onchip as O
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    vec = json.load(open(O.ART_VECTORS))["windows"]
    vec = vec[:int(os.environ.get("REC_VECTORS", "4"))]
    clocks = []
    for k, v in enumerate(vec):
        dut.rst_n.value = 0
        start = Core()
        power_up(dut, start)
        ops, _ = recogniser_ops([v], False, start=start)
        for s in ("bus_we", "bus_re", "bus_pre", "bus_rc", "bus_addr", "bus_wdata", "pins_ext"):
            getattr(dut, s).value = 0
        await ClockCycles(dut.clk, 2)
        await Timer(9, unit="ns")
        dut.rst_n.value = 1
        for we, addr, wdata in ops:
            dut.bus_we.value = we
            dut.bus_addr.value = addr
            dut.bus_wdata.value = wdata
            await RisingEdge(dut.clk)
            await Timer(9, unit="ns")
        ram = [ram_word(dut, a) for a in range(PRAM_WORDS)]
        assert ram[O.HID:O.HID + O.NHID] == v["hidden"], f"vector {k}: hidden"
        z = [ram[O.LOGIT + 2 * c] | ram[O.LOGIT + 2 * c + 1] << 16 for c in range(O.NOUT)]
        assert [x - (1 << 32) if x >> 31 else x for x in z] == v["logits"], f"vector {k}: logits"
        assert ram[O.VOTES] == (7 if v["answer"] is None else v["answer"]), f"vector {k}: answer"
        clocks.append(len(ops))
    dut._log.info(f"{len(vec)} vectors on the RTL == onchip.py; clocks per window (incl. host loads): "
                  f"min {min(clocks)}, max {max(clocks)}")


@cocotb.test()
async def test_recogniser_end_to_end(dut):
    """sw/pemu/nn/scenario.py ("uart"): the UART line, the host's phase loads,
    the vote, the decoder load and its reads, replayed on the RTL clock for
    clock; the RTL ends in the model's state (RAM, flags, engine 1's FIFO)."""
    from pemu.nn import scenario as S
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    r = S.run("uart", seed=1, ram=S.r5_ram())   # the model that recognises this line (see sw/tests)
    assert r["verdict"].startswith("confirmed") and r["word"] == r["ref_word"]
    model = Core()
    dut.rst_n.value = 0
    power_up(dut, model)
    for s in ("bus_we", "bus_re", "bus_pre", "bus_rc", "bus_addr", "bus_wdata", "pins_ext"):
        getattr(dut, s).value = 0
    await ClockCycles(dut.clk, 2)
    await Timer(9, unit="ns")
    dut.rst_n.value = 1
    for cyc, (we, re, rc, addr, wdata, pins, pre) in enumerate(r["ops"]):
        dut.bus_we.value, dut.bus_re.value, dut.bus_rc.value = we, re, rc
        dut.bus_pre.value, dut.bus_addr.value, dut.bus_wdata.value = pre, addr, wdata
        dut.pins_ext.value = pins
        if re or cyc % 4096 == 0:
            await FallingEdge(dut.clk)
            await cocotb.triggers.ReadOnly()
            assert int(dut.bus_rdata.value) == model.read(addr), f"cycle {cyc}: rdata[{addr:#x}]"
            assert sig(dut, "dut.flags") == model.flags, f"cycle {cyc}: flags"
        model.clock(ui_in=pins >> 8, uio_in=pins & 255, we=bool(we), re=bool(re), rc=bool(rc),
                    addr=addr, wdata=wdata, pre=bool(pre))
        await RisingEdge(dut.clk)
        await Timer(9, unit="ns")
    for k in range(PRAM_WORDS):
        assert ram_word(dut, k) == model.ram[k], f"end: pram[{k}]"
    dut._log.info(f"end to end on the RTL: {len(r['ops'])} clocks, class {r['cls']} "
                  f"({r['votes']}/{r['windows']} votes), decoded {r['decoded']!r}: {r['verdict']}")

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
    """v5 S5: every engine reads pe_line (every code, stuffing, SE0, sync on
    falling edges, inversion) from busy random pins; the host pokes the line
    registers and LINESTAT (engine 2's through BANK.ENG + EXT, stage 4).
    RTL == model every clock."""
    from pemu.asm import assemble
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    coverage = Counter()
    rng = random.Random(555)
    prog = assemble("wake pin\nwait any edge 1\nin pins, 1\njmp pin, 0\nin pins, 3\npush noblock")
    for trial in range(40):
        script = [(0x60, 0), (0x79, 0), (0x70, 7)] + list(enumerate(prog.code)) + [(0x70, 3)]
        for e in range(3):
            b = 0x40 + 16 * (e & 1)
            script += [(0x78, e >> 1)]
            script += [(b + 1, (len(prog.code) - 1) << 10), (b + 2, 12 << 12), (b + 3, 14 << 12),
                       (b + 4, 0x4 | rng.choice([0, 1]) | rng.choice([0, 0x1000]))]
        for e in range(3):
            b = 0x40 + 16 * (e & 1)
            script += [(0x78, 2 | e >> 1)]
            cfg = (rng.randrange(12) | 1 << 4 | rng.randrange(4) << 5 | rng.randrange(2) << 7
                   | rng.choice([0, 0, 5, 6, rng.randrange(8)]) << 8 | rng.randrange(8) << 11)
            script += [(b + 1, rng.choice([4096, 6554, 13107, 15729, rng.randrange(1 << 16)])),
                       (b + 2, rng.choice([0x80, 0xC0, 0x60, rng.randrange(256)])),
                       (b + 0, cfg & ~0x10), (b + 0, cfg)]
        # restart all three on one clock, then enable engine 2 (stage 4)
        script += [(0x78, 0), (0x60, 0x433), (0x79, 0x1)]
        ops = []
        for k in range(800):
            r = rng.random()
            if r < 0.01:
                ops.append((1, 0, 0, 0x78, rng.choice([0, 2, 3])))
            elif r < 0.03:
                ops.append((1, 0, 0, rng.choice([0x43, 0x53, 0x40, 0x50, 0x41]), rng.randrange(1 << 16)))
            else:
                ops.append((0, 0, 0, rng.choice([0x43, 0x53, 0x62, rng.randrange(128)]), 0))
        await run_lockstep(dut, rng, script, len(ops), coverage, f"line {trial}",
                           toggle=(0x0FFF, rng.choice([0.05, 0.15, 0.4])), ops=ops)
    dut._log.info(f"line coverage: {dict(sorted(coverage.items()))}")
    assert coverage["line_bit"] > 1000 and coverage["line_event"] > 100, coverage
    assert min(coverage["line0"], coverage["line1"], coverage["line2"]) > 100, coverage


@cocotb.test()
async def test_mac_inc_saturates_at_ram_end(dut):
    """Increment twice from 0xfffe, with adjacent sentinels across address wrap."""
    from pemu import assemble
    from pemu.host import load_writes, start_writes
    from pemu.model import A_MAC_CTRL, A_RAM_ADDR, A_RAM_DATA, R_X

    code = assemble("mput mac.inc, x\nmput mac.inc, x\nmput mac.rd, x\n"
                    "mget y, mac.rdq\nhold: jmp hold")
    script = ([(A_RAM_ADDR, 1022), (A_RAM_DATA, 0x1234), (A_RAM_DATA, 0xfffe),
               (A_RAM_DATA, 0xabcd), (engine_base(0) + R_X, 1023), (A_MAC_CTRL, 4)]
              + load_writes(0, code) + start_writes(1))
    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    await run_lockstep(dut, random.Random(0), script, 24, Counter(), "MAC INC saturation",
                       quiet_bus=True)
    assert [ram_word(dut, i) for i in (1022, 1023, 0)] == [0x1234, 0xffff, 0xabcd]
    assert int(dut.dut.u_e0.y.value) == 0xffff


@cocotb.test()
async def test_max_divider_and_wait_timeout(dut):
    """At 0xffff both comparators fire on tick 65536, including TIME rollover."""
    from pemu import assemble
    from pemu.host import load_writes, start_writes
    from pemu.model import R_CLKDIV, R_TIMEOUT, R_TRAP

    cycle = await review_bus(dut)
    model = Core()
    script = (load_writes(0, assemble("set x, 21"))
              + load_writes(1, assemble("wait 1 flag 3 timeout\nset y, 19"))
              + [(engine_base(0) + R_CLKDIV, 0xffff),
                 (engine_base(1) + R_TIMEOUT, 0xffff), (engine_base(1) + R_TRAP, 1)]
              + start_writes(3))
    for addr, data in script:
        await cycle(addr, write=data)
        model.clock(we=True, addr=addr, wdata=data)
    await cycle()  # consume both restart pulses
    model.clock()

    elapsed = 0
    for target in (32768, 65534, 65535, 65536, 65537):
        clocks = target - elapsed
        await ClockCycles(dut.clk, clocks)
        await Timer(1, unit="ns")
        for _ in range(clocks):
            model.clock()
        e0, e1 = model.engines[:2]
        assert (int(dut.dut.u_e0.divcnt.value), int(dut.dut.u_e0.x.value)) == (e0.divcnt, e0.x)
        observed = tuple(int(getattr(dut.dut.u_e1, name).value)
                         for name in ("to_cnt", "time_cnt", "timed_out", "pc", "y"))
        assert observed == (e1.to_cnt, e1.time, e1.timed_out, e1.pc, e1.y), target
        assert e0.x == (21 if target >= 65536 else 0)
        assert e1.timed_out == (target >= 65536)
        assert e1.y == (19 if target == 65537 else 0)
        elapsed = target
