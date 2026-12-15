# SPDX-License-Identifier: Apache-2.0
"""spi_device.pasm on the RTL: deselect with the RX FIFO full releases MISO
(review 14 Dec 2026), SCK at clk / 16, and the published scenarios; the
same checks as sw/tests/test_spi_device_rx_full.py on the model.
Run: make COCOTB_TEST_MODULES=test_spi_device_rtl (not part of the default run)."""

import cocotb

from pemu.scenarios_ext import spi_device, spi_device_abort, spi_device_fast, spi_device_rx_full
from rtl_bench import RtlBench


async def _bench(dut):
    b = RtlBench(dut)
    await b.start_clock()
    return b


@cocotb.test()
async def test_spi_device_rx_full_releases_miso(dut):
    driven, st, words = await spi_device_rx_full(await _bench(dut))
    dut._log.info(f"MISO driven {driven}, STATUS {st:#06x}, RX {words}")
    assert not driven and st >> 13 & 1 and words == [0x11, 0x22, 0x33, 0x44]


@cocotb.test()
async def test_spi_device_old_autopush_holds_miso(dut):
    driven, st, words = await spi_device_rx_full(await _bench(dut), autopush=True)
    assert driven and words == [0x11, 0x22, 0x33, 0x44]


@cocotb.test()
async def test_spi_device_fast_rtl(dut):
    await spi_device_fast(await _bench(dut))


@cocotb.test()
async def test_spi_device_rtl(dut):
    await spi_device(await _bench(dut))


@cocotb.test()
async def test_spi_device_abort_rtl(dut):
    await spi_device_abort(await _bench(dut))
