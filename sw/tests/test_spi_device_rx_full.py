"""spi_device.pasm with a full RX FIFO (review 14 Dec 2026, D1): the
controller deselects while nothing drains the FIFO. The program pushes with
`push iffull noblock`, so it drops the extra bytes (RX_OVERFLOW) and still
releases MISO; the old blocking autopush stalled with MISO driven. The same
scenarios run on the RTL in test/test_spi_device_rtl.py."""

import asyncio

from pemu.bench import ModelBench
from pemu.scenarios_ext import spi_device, spi_device_abort, spi_device_fast, spi_device_rx_full


def test_rx_full_then_deselect_releases_miso():
    driven, st, words = asyncio.run(spi_device_rx_full(ModelBench()))
    assert not driven
    assert st >> 13 & 1                       # RX_OVERFLOW: bytes 5 and 6 dropped
    assert words == [0x11, 0x22, 0x33, 0x44]


def test_old_blocking_autopush_held_miso():
    """The control: the pre-14-Dec setting (autopush at 8) stalls in `in`."""
    driven, st, words = asyncio.run(spi_device_rx_full(ModelBench(), autopush=True))
    assert driven and st >> 11 & 1            # STALLED, MISO still driven
    assert words == [0x11, 0x22, 0x33, 0x44]


def test_sck_at_clk_over_16():
    asyncio.run(spi_device_fast(ModelBench()))


def test_published_scenarios_unchanged():
    for s in (spi_device, spi_device_abort):
        asyncio.run(s(ModelBench()))
