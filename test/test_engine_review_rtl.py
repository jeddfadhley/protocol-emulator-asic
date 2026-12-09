"""Run the directed engine and line ISA checks through the RTL core bus."""

import cocotb
from cocotb.triggers import Timer

from test_review_fixes_engine import (
    Outputs, check_fractional_manchester, check_live_line_code, check_live_timeout_equality,
    check_manchester_early_sample, check_nrz_stuff_restart,
    check_manchester_pending, check_manchester_rate_resume, check_manchester_resync,
    check_manchester_stuff_restart, check_nrzi_after_se0, check_remapped_edge_wait, check_replaced_edge_wait,
)


async def rtl_clock(dut):
    dut.clk.value = 0
    dut.bus_re.value = dut.bus_pre.value = dut.bus_rc.value = 0
    dut.rst_n.value = 0

    async def clock(pins=0, write=None):
        dut.pins_ext.value = pins
        dut.bus_we.value = int(write is not None)
        dut.bus_addr.value, dut.bus_wdata.value = write or (0, 0)
        await Timer(10, unit="ns")
        dut.clk.value = 1
        await Timer(10, unit="ns")
        dut.clk.value = 0
        core = dut.dut
        return Outputs(int(core.lrx0.value), int(core.pc0.value), int(core.u_e0.timed_out.value))

    await clock()
    dut.rst_n.value = 1
    return clock


@cocotb.test()
async def test_manchester_early_sample(dut):
    await check_manchester_early_sample(await rtl_clock(dut))


@cocotb.test()
@cocotb.parametrize(sample=[0x80, 0xFE])
async def test_fractional_manchester(dut, sample):
    await check_fractional_manchester(await rtl_clock(dut), sample)


@cocotb.test()
@cocotb.parametrize(sample=[0x7F, 0xA0])
async def test_manchester_resync(dut, sample):
    await check_manchester_resync(await rtl_clock(dut), sample)


@cocotb.test()
@cocotb.parametrize(live_write=[False, True])
async def test_manchester_pending(dut, live_write):
    await check_manchester_pending(await rtl_clock(dut), live_write)


@cocotb.test()
async def test_manchester_rate_resume(dut):
    await check_manchester_rate_resume(await rtl_clock(dut))


@cocotb.test()
async def test_manchester_stuff_restart(dut):
    await check_manchester_stuff_restart(await rtl_clock(dut))


@cocotb.test()
async def test_replaced_edge_wait(dut):
    await check_replaced_edge_wait(await rtl_clock(dut))


@cocotb.test()
@cocotb.parametrize(polarity=["any", "1", "0"])
async def test_remapped_edge_wait(dut, polarity):
    await check_remapped_edge_wait(await rtl_clock(dut), polarity)


@cocotb.test()
async def test_nrzi_after_se0(dut):
    await check_nrzi_after_se0(await rtl_clock(dut))


@cocotb.test()
async def test_live_timeout_equality(dut):
    await check_live_timeout_equality(await rtl_clock(dut))


@cocotb.test()
async def test_nrz_stuff_restart(dut):
    await check_nrz_stuff_restart(await rtl_clock(dut))


@cocotb.test()
@cocotb.parametrize(new_cfg=[0x70, 0x11, 0xB0])
async def test_live_line_code(dut, new_cfg):
    await check_live_line_code(await rtl_clock(dut), new_cfg)
