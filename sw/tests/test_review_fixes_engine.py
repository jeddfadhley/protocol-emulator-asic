"""Directed ISA checks shared by the model and the core RTL testbench."""

import asyncio
from typing import NamedTuple

import pytest

from pemu import assemble
from pemu.model import A_BANK, A_CTRL, R_PINMAP, R_TIMEOUT, R_TRAP, Core, engine_base


class Outputs(NamedTuple):
    rx: int  # {RX_EVT, RX_CLK, RX_BIT} of engine 0
    pc: int
    timed_out: int


def model_clock():
    core = Core()

    async def clock(pins=0, write=None):
        addr, value = write or (0, 0)
        core.clock(uio_in=pins, we=write is not None, addr=addr, wdata=value)
        engine = core.engines[0]
        return Outputs(core.lines[0].view(0) >> 12, engine.pc, engine.timed_out)

    return clock


async def write_line_config(clock, cfg, sample, pins, bitinc):
    base = engine_base(0)
    for write in [(A_BANK, 2), (base + 1, bitinc), (base + 2, sample),
                  (base, cfg & ~0x10)]:
        await clock(pins, write)
    return (await clock(pins, (base, cfg))).rx


async def configure_line(clock, cfg, sample, pins=0, bitinc=0x1000):
    await write_line_config(clock, cfg, sample, pins, bitinc)
    return (await clock(pins)).rx


async def check_manchester_early_sample(clock):
    rx = await configure_line(clock, 0x0050, 0x20)
    # Repeated low/high halves exercise acquisition. Changing data then
    # distinguishes the mid-bit level from the next bit's first half.
    data = [1] * 8 + [0, 1, 1, 0, 0, 1]
    pins = [level for bit in data for level in [1 - bit] * 8 + [bit] * 8]
    deliveries = []
    for t, level in enumerate(pins + [0] * 4):
        current = (await clock(level)).rx
        if (rx ^ current) & 2 and t >= 16:  # omit the acquisition violation
            deliveries.append((t, current >> 2, current & 1))
        rx = current
    # First mid-bit edge at clock 8, two synchronizer clocks, ten phase
    # increments from 0x8000 through wrap to 0x2000 (first on that edge).
    assert deliveries == [(19 + 16 * i, 0, bit) for i, bit in enumerate(data)]


def test_manchester_early_sample():
    asyncio.run(check_manchester_early_sample(model_clock()))


async def check_fractional_manchester(clock, sample):
    rx = await configure_line(clock, 0x0050, sample, bitinc=0x1800)
    deliveries = []
    for t in range(640):
        current = (await clock((3 * t // 16) & 1)).rx
        if (rx ^ current) & 2 and t >= 320:
            deliveries.append((t, current >> 2, current & 1))
        rx = current
    # Each 32-clock period has three low-to-high mid-bit edges.
    assert [(event, bit) for _, event, bit in deliveries] == [(0, 1)] * 30, deliveries

    # Change data while locked. The first mid-edge after t=640 is at 646,
    # then the spacing repeats every 32 clocks. The pin synchronizer adds
    # two clocks. At FE the sixth increment after resync crosses the target.
    bits = [0, 1, 1, 0, 0, 1]
    expected = [(642, 0, 1)] if sample == 0xFE else []  # last preamble bit in flight
    for i, bit in enumerate(bits):
        mid = 640 + (16 * (2 * i + 1) + 2) // 3
        expected.append((mid + 2 + (5 if sample == 0xFE else 0), 0, bit))
    deliveries = []
    for t in range(640, expected[-1][0] + 1):
        half = 3 * (t - 640) // 16
        bit = bits[min(half // 2, len(bits) - 1)]
        current = (await clock(bit if half & 1 else 1 - bit)).rx
        if (rx ^ current) & 2:
            deliveries.append((t, current >> 2, current & 1))
        rx = current
    assert deliveries == expected


@pytest.mark.parametrize("sample", [0x80, 0xFE])
def test_fractional_manchester(sample):
    asyncio.run(check_fractional_manchester(model_clock(), sample))


async def check_manchester_resync(clock, sample):
    if sample == 0x7F:
        bitinc, edges = 0x1800, (6, 16, 27, 38, 48, 59, 80, 91)  # omit 70
        expected = [(69, 0), (80, "violation"), (90, 1), (101, 0)]
    else:
        bitinc, edges = 0x1000, (8, 24, 40, 56, 75)
        expected = [(57, 0), (75, 1), (94, "violation")]
    rx = await configure_line(clock, 0x0050, sample, bitinc=bitinc)
    deliveries = []
    pins = 0
    # configure_line returned at decoder clock 0. Drive each edge two
    # clocks early to account for the core input synchronizer.
    for t in range(1, expected[-1][0] + 1):
        if t + 2 in edges:
            pins ^= 1
        current = (await clock(pins)).rx
        if (rx ^ current) & 2 and t >= expected[0][0]:
            deliveries.append((t, "violation" if current & 4 else current & 1))
        rx = current
    assert deliveries == expected


@pytest.mark.parametrize("sample", [0x7F, 0xA0])
def test_manchester_resync(sample):
    asyncio.run(check_manchester_resync(model_clock(), sample))


async def check_manchester_pending(clock, live_write):
    # Here t=1 is the first enabled decoder clock. The core synchronizer
    # delays the input by two clocks. The line-register write lands at t=12.
    if live_write:
        inc, sample, edges = 0x1000, 0x20, ()
        expected = [(2, "miss"), (26, "miss"), (28, "miss"), (44, "miss")]
    else:
        inc, sample, edges = 0x6000, 0xE0, (3, 8)
        expected = [(3, "miss"), (4, 1), (6, "miss"), (8, 0), (11, "miss")]
    rx = await write_line_config(clock, 0x50, sample, 0, inc)
    deliveries = []
    pins = 0
    for t in range(1, expected[-1][0] + 1):
        if t + 2 in edges:
            pins ^= 1
        write = (engine_base(0) + 2, 0xA0) if live_write and t == 12 else None
        current = (await clock(pins, write)).rx
        if (rx ^ current) & 2:
            if live_write:
                assert current & 4, f"data without a transition at {t}"
            deliveries.append((t, "miss" if current & 4 else current & 1))
        rx = current
    assert deliveries == expected


@pytest.mark.parametrize("live_write", [False, True])
def test_manchester_pending(live_write):
    asyncio.run(check_manchester_pending(model_clock(), live_write))


async def check_manchester_rate_resume(clock):
    rx = await write_line_config(clock, 0x50, 0, 0, 0)
    deliveries = []
    for t in range(1, 6):
        # The rising edge is seen at t=3 at zero rate. The falling edge
        # at t=4 sees the new rate. Its first wrap is at t=5.
        write = (engine_base(0) + 1, 0x6000) if t == 3 else None
        current = (await clock(int(t == 1), write)).rx
        if (rx ^ current) & 2:
            deliveries.append((t, current >> 2, current & 1))
        rx = current
    assert deliveries == [(5, 0, 0)]


def test_manchester_rate_resume():
    asyncio.run(check_manchester_rate_resume(model_clock()))


async def check_manchester_stuff_restart(clock):
    pins = 1
    rx = await write_line_config(clock, 0x250, 0x80, pins, 0x1000)
    deliveries = []
    for t in range(1, 57):
        if t + 2 in (8, 16, 40, 48, 56):
            pins ^= 1
        current = (await clock(pins)).rx
        if (rx ^ current) & 2:
            deliveries.append((t, "miss" if current & 4 else current & 1))
        rx = current
    # The miss ends the first run of zeros. Both zeros after it are data.
    assert deliveries == [(8, 0), (27, "miss"), (40, 0), (56, 0)]


def test_manchester_stuff_restart():
    asyncio.run(check_manchester_stuff_restart(model_clock()))


async def check_replaced_edge_wait(clock):
    old, new = assemble("wait any edge 0\nwait any edge 1").code
    for write in [(0, old), (1, assemble("jmp 1").code[0]), (A_CTRL, 1)]:
        await clock(2, write)
    for _ in range(4):
        assert (await clock(2)).pc == 0  # pin 0 low, pin 1 already high
    await clock(2, (0, new))
    for _ in range(4):  # freeze and refill TRAP, WRAP_BOTTOM and IQ
        assert (await clock(2)).pc == 0
    assert (await clock(2)).pc == 0      # first evaluation records high
    assert (await clock(2)).pc == 0
    # Patching a different slot while pin 1 falls must preserve the baseline.
    assert (await clock(0, (2, old))).pc == 0
    for _ in range(4):
        assert (await clock(0)).pc == 0
    assert (await clock(0)).pc == 1      # W+5, first evaluation after patch


def test_replaced_edge_wait():
    asyncio.run(check_replaced_edge_wait(model_clock()))


async def check_remapped_edge_wait(clock, polarity):
    wait = assemble(f"wait {polarity} edge 0").code[0]
    pins = 1 if polarity == "0" else 2  # old pin opposite the destination level
    for write in [(0, wait), (1, assemble("jmp 1").code[0]), (A_CTRL, 1)]:
        await clock(pins, write)
    for _ in range(4):
        assert (await clock(pins)).pc == 0
    pinmap = engine_base(0) + R_PINMAP
    assert (await clock(pins, (pinmap, 0x1000))).pc == 0
    for _ in range(4):
        assert (await clock(pins)).pc == 0  # both pins stayed still across the remap
    if polarity != "any":
        for _ in range(3):
            assert (await clock(pins ^ 2)).pc == 0  # observe the opposite level on pin 1
    else:
        pins ^= 2
    # A change confined to OUT_BASE must preserve the new pin's observation.
    assert (await clock(pins)).pc == 0
    assert (await clock(pins, (pinmap, 0x1001))).pc == 0
    assert (await clock(pins)).pc == 1


@pytest.mark.parametrize("polarity", ["any", "1", "0"])
def test_remapped_edge_wait(polarity):
    asyncio.run(check_remapped_edge_wait(model_clock(), polarity))


async def check_nrzi_after_se0(clock):
    for inv in (0, 1):
        rx = await configure_line(clock, 0x1030 | (inv << 7), 0x80, pins=1)
        samples = []
        for t, pins in enumerate([1] * 16 + [0] * 32 + [1] * 32):
            current = (await clock(pins)).rx
            if (rx ^ current) & 2 and t >= 18:
                samples.append((t, "SE0" if current & 4 else current & 1))
            rx = current
        assert samples == [(25, "SE0"), (41, "SE0"), (57, 1), (73, 1)], (inv, samples)


def test_nrzi_after_se0():
    asyncio.run(check_nrzi_after_se0(model_clock()))


async def check_live_timeout_equality(clock):
    base = engine_base(0)
    wait = assemble("wait 1 gpio 0 timeout").code[0]
    for write in [(0, wait), (5, assemble("jmp 5").code[0]), (base + R_TRAP, 5),
                  (base + R_TIMEOUT, 0xFFFF)]:
        await clock(write=write)
    for _ in range(3):
        await clock()  # fill both targets and IQ while disabled
    await clock(write=(A_CTRL, 1))
    for _ in range(10):
        await clock()
    state = await clock(write=(base + R_TIMEOUT, 3))  # count 10 -> 11
    assert (state.pc, state.timed_out) == (0, 0)
    for count in range(11, 0x10000 + 3):
        state = await clock()
        assert (state.pc, state.timed_out) == (0, 0), count & 0xFFFF
    state = await clock()  # first stall tick whose starting count equals 3
    assert (state.pc, state.timed_out) == (5, 1)


def test_live_timeout_equality():
    asyncio.run(check_live_timeout_equality(model_clock()))


async def check_nrz_stuff_restart(clock):
    rx = await write_line_config(clock, 0x0210, 0x80, 0, 0x8000)
    for t in range(17):
        # Samples at t=0,2,4,...; every third zero is the error.
        if t % 2 == 0:
            rx = ((rx ^ 2) & 2) | (4 if t % 6 == 4 else 0)
        assert (await clock()).rx == rx, t


def test_nrz_stuff_restart():
    asyncio.run(check_nrz_stuff_restart(model_clock()))


async def check_live_line_code(clock, new_cfg):
    rx = await write_line_config(clock, 0x50, 0x80, 0, 0x1000)
    # At t=3 the synchronized rising edge delivers a Manchester one on the
    # CODE write. Hold the pads steady through the next two sample points.
    for t in range(1, 28):
        write = (engine_base(0), new_cfg) if t == 3 else None
        if t == 3:
            rx = 3
        elif t in (11, 27):
            # Biphase has no boundary edge. NRZI sees the same level as
            # at the switch. NRZ reads the selected level directly.
            event = (new_cfg >> 5 & 3) == 3
            bit = 0 if new_cfg == 0x11 else 1  # pin 1 stays low
            rx = (int(event) << 2) | ((rx ^ 2) & 2) | bit
        assert (await clock(1, write)).rx == rx, (new_cfg, t)


@pytest.mark.parametrize("new_cfg", [0x70, 0x11, 0xB0])
def test_live_line_code(new_cfg):
    asyncio.run(check_live_line_code(model_clock(), new_cfg))
