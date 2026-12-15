# SPDX-License-Identifier: Apache-2.0
"""The engine-to-engine RAM pipe (sw/pemu/scenarios_bridge.py) on the RTL:
a few frames, same checks as sw/tests/test_bridge.py on the model.
Run: make COCOTB_TEST_MODULES=test_bridge_rtl (not part of the default run)."""

import os
import random

import cocotb

from pemu.scenarios_bridge import B_TURN, bridge, check, latency_window, make_frames
from rtl_bench import RtlBench


async def _run(dut, da, db, seed, frames_n, gaps=None, base=0, mid=False):
    b = RtlBench(dut)
    await b.start_clock()
    rng = random.Random(seed)
    if mid:
        frames = [[rng.randrange(256) for _ in range(12 if k % 2 == 0 else 6)]
                  for k in range(frames_n)]
    else:
        frames = make_frames(rng, frames_n, 8, min_len=0)
    gaps = gaps or [100] + [rng.choice([0, rng.randint(0, 600)]) for _ in frames[1:]]
    # junk over the ring, so a stale read shows as a wrong word; with
    # BRIDGE_NO_JUNK=1 and PEMU_MEMINIT=x the ring is left X instead, so a
    # read of a word A has not written shows as X
    junk = 0 if os.environ.get("BRIDGE_NO_JUNK") else sum(len(f) + 5 for f in frames) + 8
    try:
        src, sink = await bridge(b, frames, gaps, clkdiv_a=da, clkdiv_b=db, base=base,
                                 junk_words=junk, rng=rng)
    except TimeoutError:
        from pemu.model import A_DMA0_ADDR, A_DMA1_ADDR, A_FLAGS, A_PC0, A_PC1
        sink, src = b.monitors[-1], b.gpio_devs[-1]
        st = [hex(await b.read(a, pop=False)) for a in (A_PC0, A_PC1, A_FLAGS,
                                                         A_DMA0_ADDR, A_DMA1_ADDR)]
        dut._log.error(f"timeout: lens {[len(f) for f in frames]} want "
                       f"{[w for f in frames for w in f]} got {sink.words} src t {src.t} "
                       f"end {src.end} k {src.k}; PC0 PC1 FLAGS DMA0 DMA1 {st}")
        ram = await b.ram_read(base, 60)
        dut._log.error(f"RAM from base: {[hex(w) for w in ram]}")
        raise
    lat = check(src, sink, frames)
    lo, hi = latency_window(da, db)
    starts, i = [], 0
    for f in frames:
        starts.append(i)
        i += len(f)
    busy = 0
    for k, t in enumerate(lat):
        if t is None:
            continue
        assert t >= lo, (k, t, lo)
        if t > hi:
            assert sink.times[starts[k]] - sink.times[starts[k] - 1] == B_TURN * (db + 1), (k, t)
            busy += 1
    dut._log.info(f"bridge clkdiv {da}/{db} base {base}: {len(frames)} frames, "
                  f"{sum(map(len, frames))} words, window {lo}-{hi}, latencies {lat}, busy {busy}")
    return busy


@cocotb.test()
async def test_bridge_rtl_basic(dut):
    """Random lengths 0-8, CLKDIV 1/0, the ring across the top of the RAM."""
    await _run(dut, 1, 0, 1, 10, base=1016)


@cocotb.test()
async def test_bridge_rtl_slow_b(dut):
    """CLKDIV 0/2: both quantisation windows."""
    await _run(dut, 0, 2, 2, 8, base=300)


@cocotb.test()
async def test_bridge_rtl_mid_frame(dut):
    """Long and short frames back to back: B is still sending when the next
    doorbell comes."""
    busy = await _run(dut, 0, 0, 3, 8, gaps=[100] + [0] * 7, mid=True)
    assert busy >= 1


async def _dmx(dut, seed, n):
    from pemu import dmx_bridge as D
    b = RtlBench(dut)
    await b.start_clock()
    lat, matched = await D.case_on(b, seed, n)
    dut._log.info(f"dmx bridge case {seed}: latencies {lat} (window {D.latency_window()}), "
                  f"same WS2812 line as the model to the clock: {matched}")
    assert matched


@cocotb.test()
async def test_dmx_bridge_rtl_a(dut):
    """DMX512 -> WS2812 through the packet RAM, 3 frames: data, latency
    window, and the WS2812 line equal to the model's to the clock."""
    await _dmx(dut, 101, 3)


@cocotb.test()
async def test_dmx_bridge_rtl_b(dut):
    await _dmx(dut, 102, 3)


async def _can(dut, seed, n, rate):
    from pemu import can_bridge as C
    b = RtlBench(dut)
    await b.start_clock()
    rate, lat, matched = await C.case_on(b, seed, n, rate)
    dut._log.info(f"can->uart bridge case {seed} at {rate} bit/s: latencies {lat} "
                  f"(window {C.latency_window(rate)}), same UART and TXD lines as the model "
                  f"to the clock: {matched}")
    assert matched


@cocotb.test()
async def test_can_uart_bridge_rtl(dut):
    """CAN -> UART through the packet RAM (sw/pemu/can_bridge.py), 6 random
    standard and extended frames at 1 Mbit/s: every frame acknowledged, its
    UART record byte for byte, the latency window, and the UART and TXD
    lines equal to the model's to the clock."""
    await _can(dut, 201, 6, 1_000_000)


@cocotb.test()
async def test_can_uart_bridge_rtl_500k(dut):
    """The same at 500 kbit/s (receiver CLKDIV 1), 4 frames."""
    await _can(dut, 202, 4, 500_000)
