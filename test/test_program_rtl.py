# SPDX-License-Identifier: Apache-2.0
"""Directed core lockstep for shipped programs without a chip-level scenario."""

import random
from collections import Counter
from itertools import groupby

import cocotb
from cocotb.clock import Clock

from pemu import EngineConfig
from pemu import band, dac
from pemu.host import banked, setup_writes, start_writes
from pemu.model import (A_DMA0_ADDR, A_DMA0_COUNT, A_PIN_OE, A_PIN_SET, A_RAM_ADDR,
                        A_RAM_DATA, PRAM_WORDS, R_FIFO, engine_base)
from pemu.scenarios import EDGE_PIN, UART_TX_PIN, program
from test_cosim import ram_word, run_lockstep


async def run_program(dut, name, cfg, writes, cycles, *, engine=0, inputs=None, idle=0):
    """Return the RTL output trace after startup. Count every checked edge, including setup."""
    script = setup_writes(engine, program(name), 0, cfg) + writes + start_writes(1 << engine)
    pins = [idle] * len(script) + ([idle] * cycles if inputs is None else inputs)
    assert len(pins) == len(script) + cycles
    memory = [dut.dut.u_pram.mem[k] for k in range(PRAM_WORDS)]
    trace = []
    compared = 0

    def after_clock(cyc, model):
        nonlocal compared
        ctx = f"{name} clock {cyc}"
        out = int(dut.pin_out.value)
        assert out == model.pin_out, f"{ctx}: pin_out {out:#06x} != {model.pin_out:#06x}"
        assert int(dut.pin_oe.value) == model.pin_oe, f"{ctx}: pin_oe"
        assert int(dut.dut.flags.value) == model.flags, f"{ctx}: flags"
        for k, (word, expected) in enumerate(zip(memory, model.ram, strict=True)):
            got = int(word.value)
            assert got == expected, f"{ctx}: pram[{k}] {got:#06x} != {expected:#06x}"
        if cyc >= len(script):
            trace.append(out)
        compared += 1

    cocotb.start_soon(Clock(dut.clk, 20, unit="ns").start())
    await run_lockstep(dut, random.Random(1), script, cycles, Counter(), name, strap=0,
                       quiet_bus=True, pin_inputs=pins, after_clock=after_clock)
    assert compared == len(script) + cycles
    dut._log.info("%s compared %d clocks (%d setup + %d execution)", name, compared, len(script), cycles)
    return trace


def fifo(engine, words):
    return banked(engine, [(engine_base(engine) + R_FIFO, w) for w in words])


@cocotb.test()
async def test_dac(dut):
    """Stream three different MSB-first words by DMA across the packet RAM wrap."""
    words = [0xA553, 0x3CC3, 0xF00F]
    writes = [(A_PIN_OE, 1 << dac.SPEAKER_PIN), (A_RAM_ADDR, PRAM_WORDS - 1)]
    writes += [(A_RAM_DATA, w) for w in words]
    writes += [(A_DMA0_ADDR, PRAM_WORDS - 1), (A_DMA0_COUNT, len(words))]
    trace = await run_program(dut, "dac", dac.config(clkdiv=0), writes, 64)
    actual = [out >> dac.SPEAKER_PIN & 1 for out in trace]
    expected = [w >> bit & 1 for w in words for bit in reversed(range(16))]
    first = actual.index(1)
    assert actual[first:first + len(expected)] == expected
    assert actual[first + len(expected):] == [1] * (len(actual) - first - len(expected))


@cocotb.test()
async def test_edges(dut):
    """Play simultaneous chord changes, including the minimum three-tick stretch."""
    stretches = [(0x9, 3), (0xF, 8), (0x6, 11), (0, 4)]
    words = [(levels << 12) | (ticks - 3) for levels, ticks in stretches]
    trace = await run_program(dut, "edges", band.configs()[0],
                              [(A_PIN_OE, 0xF)] + fifo(0, words), 40)
    actual = [out & 0xF for out in trace]
    first = actual.index(0x9)
    expected = [levels for levels, ticks in stretches for _ in range(ticks)]
    assert actual[first:first + len(expected)] == expected
    assert all(level == 0 for level in actual[first + len(expected):])


@cocotb.test()
async def test_drums(dut):
    """A zero-gap kick on banked engine 2 reaches its second half-period setting."""
    trace = await run_program(dut, "drums", band.configs()[2], fifo(2, [band.KICK << 14]),
                              4300, engine=2)
    runs = [(level, len(list(group))) for level, group in
            groupby(out >> band.KICK_PIN & 1 for out in trace)]
    assert [level for level, _ in runs] == [0, 1, 0, 1], runs
    assert runs[1][1] == 2048 + 3, runs  # 2049 decrement ticks, MOV X, SET pins
    assert all((out >> band.NOISE_PIN & 1) == 0 for out in trace)


async def check_stamps(dut, name, first_fall):
    # Start high. Only the any-edge variant should capture the first fall.
    edges = [10, 17, 29, 35, 48, 57]
    inputs = [(1 ^ (sum(t <= clock for t in edges) % 2)) << EDGE_PIN for clock in range(70)]
    base = 0x1A8
    writes = [(A_DMA0_ADDR, 0x8000 | base), (A_DMA0_COUNT, len(edges) + 1)]
    await run_program(dut, name, EngineConfig(in_base=EDGE_PIN, autopush=True), writes,
                      len(inputs), inputs=inputs, idle=1 << EDGE_PIN)
    expected = edges if first_fall else edges[1:]
    count = int(dut.dut.u_dma.chs.value) & 0x3FF
    assert count - base == len(expected), (name, count - base)
    stamps = [ram_word(dut, base + i) for i in range(len(expected))]
    assert [stamp - t for stamp, t in zip(stamps, expected)] == [stamps[0] - expected[0]] * len(stamps)


@cocotb.test()
async def test_edge_stamp_any_min(dut):
    await check_stamps(dut, "edge_stamp_any_min", first_fall=True)


@cocotb.test()
async def test_edge_stamp_min(dut):
    await check_stamps(dut, "edge_stamp_min", first_fall=False)


def frame_bits(byte):
    return [0] + [byte >> k & 1 for k in range(8)] + [1]


@cocotb.test()
async def test_uart_tx_min(dut):
    """Two back-to-back 8N1 frames, eight ticks per bit, then idle high."""
    data = [0xA6, 0x59]
    cfg = EngineConfig(out_base=UART_TX_PIN, set_base=UART_TX_PIN, set_count=1,
                       out_right=True, pull_thresh=8)
    writes = [(A_PIN_SET, 1 << UART_TX_PIN)] + fifo(0, data)
    trace = await run_program(dut, "uart_tx_min", cfg, writes, 176)
    actual = [out >> UART_TX_PIN & 1 for out in trace]
    start = actual.index(0)
    expected = [bit for byte in data for bit in frame_bits(byte) for _ in range(8)]
    assert actual[start:start + len(expected)] == expected
    assert all(actual[start + len(expected):])


@cocotb.test()
async def test_irda_tx_min(dut):
    """Two SIR frames, including three-tick flashes and dark stop slots."""
    from pemu.more.irda import LED, tx_cfg

    data = [0xA6, 0x59]
    cfg = tx_cfg(clkdiv=0)
    cfg.pull_thresh = 9
    trace = await run_program(dut, "irda_tx_min", cfg, fifo(0, data), 336)
    actual = [out >> LED & 1 for out in trace]
    start = actual.index(1)
    expected = [int(bit == 0 and tick < 3) for byte in data
                for bit in frame_bits(byte) for tick in range(16)]
    assert actual[start:start + len(expected)] == expected
    assert not any(actual[start + len(expected):])
