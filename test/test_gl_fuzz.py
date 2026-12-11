# SPDX-License-Identifier: Apache-2.0
"""Random three-engine programs on the chip pins, compared with the Python
model edge for edge (RTL, gate level, timed gate level).

The cases are test/fuzz_programs.py's (make_case: three random programs,
random configuration, DMA, MAC, random host traffic). Here everything goes
through the real pins: the setup writes are SPI frames, the run drives
random levels on every input pin and the case's SPI reads and writes.
The model is clocked with the same pin levels and bus events
(fuzz_programs.stimulus's frame timing). Every clock the bench samples, just
before each clock edge:

  - before the rising edge: MISO (checked on the clocks a host samples it)
    and the pads and output enables after the previous falling edge;
  - before the falling edge: the pads after the rising edge.

The pins are uio_out and uo_out[6:0] (pins 0-14), the enables uio_oe.
Each enable and each driven pin (0-7 while enabled, 8-14 always) must equal
the model's (pin_oe, pad_early, pin_out), with no X on any pad or enable.

  GLFUZZ_SEED0, GLFUZZ_COUNT   cases seeds SEED0 .. SEED0+COUNT-1 (default 1, 1)
  GLFUZZ_CLOCKS                run clocks after the setup (default 2080)
  GLFUZZ_OUT                   JSON file for the per-case results (optional)
  GLFUZZ_TRACE_DIR             directory for each case's sampled pins (optional;
                               the merge step compares gate level with RTL)

Run: make -f sdf.mk ... COCOTB_TEST_MODULES=test_gl_fuzz (timed gate level),
or make COCOTB_TEST_MODULES=test_gl_fuzz (RTL).
"""

import gzip
import json
import os
import random
import time

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import FallingEdge, RisingEdge, Timer
from cocotb.types import LogicArray

import fuzz_programs as F
from pemu import model as m
from rtl_bench import SRAMS, _sram_memory

PERIOD_PS = round(float(os.environ.get("PEMU_CLK_NS", "20")) * 1000)
HALF_PS = PERIOD_PS // 2
LOOK_PS = HALF_PS - 300          # sample 0.3 ns before the next edge
RESET_CLOCKS = 10
PAD_MASK = 0x7FFF
IDLE = 1 << 12                   # CS_N high (pins_ext[12] = ui_in[4])


def spi_frames(frames, start):
    """SPI pin levels, one per clock, for (addr, data, read) frames
    starting at row `start`, with the bus events and MISO sample rows the
    chip produces (same frame and latency as fuzz_programs.stimulus).
    Values: bit 0 CS_N, bit 1 SCK, bit 2 MOSI (pins_ext[12..14])."""
    bits, events, samples = [], {}, {}
    for addr, data, read in frames:
        frame = len(bits)
        bits += [1] * 8
        word = (int(read) << 23) | (addr << 16) | data
        for bit in range(23, -1, -1):
            value = ((word >> bit) & 1) << 2
            bits += [value] * 4
            if read and bit < 16:
                samples[start + len(bits)] = bit
            bits += [value | 2] * 4
        base = start + frame
        events[base + 196 + (2 if read else 3)] = (4 if read else 1, addr, data, False)
        if read:
            for offset, trailing in ((72, False), (200, True)):
                events[base + offset + 1] = (8, addr, 0, trailing)
                events[base + offset + 2] = (2, addr, 0, trailing)
        bits += [0] * 4 + [1] * 4
    return bits, events, samples


def build_case(seed, clocks):
    """Rows (pins_ext, rst_n), bus events and MISO samples for one case."""
    case = F.make_case(seed, clocks)
    rows = [(IDLE, 0)] * RESET_CLOCKS
    setup = [(a, d, False) for a, d in F.setup(case)]
    sbits, events, samples = spi_frames(setup, len(rows))
    rows += [(b << 12, 1) for b in sbits]
    start = len(rows)
    rbits, ev2, sm2 = spi_frames([tuple(f) for f in case["spi"]], start)
    events.update(ev2)
    samples.update(sm2)
    rng = random.Random(f"pins-{seed}")
    for t in range(clocks):
        spi = rbits[t] if t < len(rbits) else 1
        rows.append((rng.getrandbits(16) & 0x8FFF | spi << 12, 1))
    return case, rows, start, events, samples


def model_trace(rows, events, samples):
    """Per row: (expected MISO or None, pad after rise, pad after fall, oe)."""
    core = m.Core()
    read_word = 0
    out = []
    for t, (pins, rst_n) in enumerate(rows):
        strobe, addr, wd, trailing = events.get(t, (0, 0, 0, False))
        if trailing and not m.is_port(addr, core.bank):
            addr = (addr + 1) & 127
        if strobe == 8 and addr != m.A_RAM_DATA:
            strobe = 0
        miso = (read_word >> samples[t]) & 1 if t in samples else None
        result = core.clock(pins >> 8, pins & 255, we=strobe & 1, re=strobe & 2,
                            rc=strobe & 4, pre=strobe & 8, addr=addr, wdata=wd,
                            rst_n=bool(rst_n))
        if strobe & 2:
            read_word = result
        out.append((miso, core.pad_early() & PAD_MASK, core.pin_out & PAD_MASK,
                    core.pin_oe & 0xFF))
    return out


def clear_srams(dut):
    """Every SRAM word and output register 0: each case is a power-up with
    the zero contents the model (and fuzz_programs's Verilator run) assume."""
    for inst, gen, words in SRAMS:
        mem, q = _sram_memory(dut.user_project, inst, gen)
        for k in range(words):
            mem[k].value = 0
        q.value = LogicArray("0" * 16)


def pads(dut):
    """(pins 0-14, uio_oe) as ints, or None if any bit is X/Z."""
    uo, uio, oe = dut.uo_out.value, dut.uio_out.value, dut.uio_oe.value
    if not (uo.is_resolvable and uio.is_resolvable and oe.is_resolvable):
        return None
    return int(uio) | (int(uo) & 0x7F) << 8, int(oe)


def miso_bit(dut):
    b = str(dut.uo_out.value)[0]      # uo_out[7], the MSB
    return int(b) if b in "01" else None


async def run_case(dut, seed, clocks):
    case, rows, start, events, samples = build_case(seed, clocks)
    want = model_trace(rows, events, samples)
    got = []
    clear_srams(dut)
    await FallingEdge(dut.clk)
    for t, (pins, rst_n) in enumerate(rows):
        dut.ui_in.value = pins >> 8
        dut.uio_in.value = pins & 255
        dut.rst_n.value = rst_n
        await Timer(LOOK_PS, unit="ps")
        if t:
            got[t - 1][2] = pads(dut)            # after the falling edge of t-1
        miso = miso_bit(dut) if t in samples else None
        await RisingEdge(dut.clk)
        await Timer(LOOK_PS, unit="ps")
        got.append([miso, pads(dut), None])     # after the rising edge of t
        await FallingEdge(dut.clk)
    await Timer(LOOK_PS, unit="ps")
    got[-1][2] = pads(dut)

    mism = []
    hidden = 0
    xs = 0
    for t in range(RESET_CLOCKS, len(rows)):
        w_miso, w_early, w_late, w_oe = want[t]
        g_miso, g_early, g_late = got[t]
        if g_early is None or g_late is None:
            xs += 1
            mism.append((t, "X on a pad or enable", None, None))
            continue
        if w_miso is not None and g_miso != w_miso:
            mism.append((t, "miso", w_miso, g_miso))
        if g_early[1] != w_oe or g_late[1] != w_oe:
            mism.append((t, "oe", hex(w_oe), hex(g_early[1]), hex(g_late[1])))
        # A pin shows its pad value only while driven: pins 8-14 always,
        # pins 0-7 while their enable is on. Pad bits under an enable
        # that is off reach no pin; they are counted apart.
        seen = 0x7F00 | w_oe
        for name, w, g in (("pin after rise", w_early, g_early[0]),
                           ("pin after fall", w_late, g_late[0])):
            if (w ^ g) & seen:
                mism.append((t, name, hex(w & seen), hex(g & seen)))
            elif w != g:
                hidden += 1
    changes = sum(want[t][1] != want[t - 1][2] or want[t][2] != want[t][1]
                  for t in range(start, len(rows)))
    trace_dir = os.environ.get("GLFUZZ_TRACE_DIR")
    if trace_dir:
        os.makedirs(trace_dir, exist_ok=True)
        with gzip.open(os.path.join(trace_dir, f"trace-{seed}.json.gz"), "wt") as f:
            json.dump(got, f, separators=(",", ":"))
    return dict(seed=seed, clocks=len(rows), run_clocks=len(rows) - start,
                setup_writes=len(F.setup(case)), spi_frames=len(case["spi"]),
                miso_checks=sum(1 for t in samples if t >= RESET_CLOCKS),
                pad_changes=changes, x_samples=xs, mismatches=len(mism),
                hidden_pad_diffs=hidden,
                first=[list(map(str, x)) for x in mism[:5]])


@cocotb.test()
async def test_gl_fuzz(dut):
    seed0 = int(os.environ.get("GLFUZZ_SEED0", "1"))
    count = int(os.environ.get("GLFUZZ_COUNT", "1"))
    clocks = int(os.environ.get("GLFUZZ_CLOCKS", "2080"))
    out = os.environ.get("GLFUZZ_OUT")
    cocotb.start_soon(Clock(dut.clk, PERIOD_PS, unit="ps", period_high=PERIOD_PS // 2).start())
    dut.ena.value = 1
    dut.ui_in.value = IDLE >> 8
    dut.uio_in.value = 0
    dut.rst_n.value = 0
    results = []
    for seed in range(seed0, seed0 + count):
        t0 = time.monotonic()
        r = await run_case(dut, seed, clocks)
        r["wall_s"] = round(time.monotonic() - t0, 1)
        results.append(r)
        dut._log.info(f"glfuzz {json.dumps(r)}")
        if out:
            with open(out, "w") as f:
                json.dump(dict(clk_ps=PERIOD_PS, cases=results), f, indent=1)
    bad = [r["seed"] for r in results if r["mismatches"]]
    assert not bad, f"seeds with a pin or MISO mismatch: {bad}"
