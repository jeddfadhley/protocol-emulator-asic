# SPDX-License-Identifier: Apache-2.0
"""Host-interface review regressions at the model's register bus."""

import asyncio
from pathlib import Path

import pytest

from pemu.model import A_DMA0, A_ID, A_PIN_OUT, A_RAM_ADDR, A_RAM_DATA, CHIP_ID, Core


@pytest.mark.parametrize("dma_on_load", [True, False])
def test_a1_commit_only_pops_the_loaded_head(dma_on_load):
    core = Core()
    core.engines[0].rxf = [0x1111, 0x2222]
    if dma_on_load:
        core.clock(we=True, addr=A_DMA0, wdata=0x8080)
    assert core.clock(re=True, addr=0x4F) == 0x1111
    if not dma_on_load:
        core.clock(we=True, addr=A_DMA0, wdata=0x8080)
    core.clock()
    assert core.ram[0] == 0x1111
    core.clock(rc=True, addr=0x4F)
    assert core.engines[0].rxf == [0x2222]


def test_a2_ram_snapshot_after_each_pre_read():
    core = Core()
    core.ram[:3] = [0x1357, 0xA55A, 0x3CC3]
    for addr, expected in enumerate(core.ram[:3]):
        core.clock(addr=A_RAM_DATA, pre=True)
        core.clock()  # capture the registered SRAM response
        assert core.clock(addr=A_RAM_DATA, re=True) == expected
        assert core.read(A_RAM_ADDR) == addr
        core.clock(addr=A_RAM_DATA, rc=True)
    assert core.read(A_RAM_ADDR) == 3


def test_a3_aborted_write_emits_no_bus_strobe():
    core = Core()
    core.clock(we=True, addr=A_PIN_OUT, wdata=0x4321)
    # The bus model receives only complete words from the SPI deserializer.
    core.clock(addr=A_PIN_OUT, wdata=0x1200)
    assert core.clock(addr=A_ID, re=True) == CHIP_ID
    core.clock(addr=A_ID, rc=True)
    assert core.read(A_PIN_OUT) == 0x4321


@pytest.mark.parametrize("bank", [2, 1, 3])
def test_a10_burst_crosses_reserved_fifo_offset(bank):
    from test_board_driver import ModelLink, pemu_board

    chip = pemu_board.Pemu(ModelLink(idle_clocks=0))
    chip.write(0x78, bank)
    chip.write(0x60, 4)
    assert chip.read(0x5F, 2) == [0, 4]
    chip.write(0x5F, 0xFFFF, 0)
    assert chip.read(0x60) == 0


@pytest.mark.parametrize("burst", ["read", "write"])
def test_a10_sealed_burst_crosses_reserved_fifo_offset(monkeypatch, burst):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]))
    from sealed.harness.shim import model_bench

    async def check():
        bench = model_bench()
        await bench.write(0x60, 4)
        # The same address is engine 1's FIFO in bank 0 and reserved in bank 2.
        if burst == "read":
            assert await bench.read_burst(0x5F, 2) == [0, 0]
            await bench.write(0x78, 2)
            assert await bench.read_burst(0x5F, 2) == [0, 4]
        else:
            await bench.write_burst(0x5F, [0x1111, 0x2222])
            assert (await bench.read(0x5D) >> 5) & 7 == 2  # both words reached TX
            await bench.write(0x60, 0)
            await bench.write(0x78, 2)
            await bench.write_burst(0x5F, [0, 4])
            assert await bench.read(0x60) == 4

    asyncio.run(check())


def test_a13_flush_on_tx_dma_grant():
    core = Core()
    core.ram[:2] = [0x1111, 0x2222]
    core.clock(we=True, addr=0x4F, wdata=0x3333)
    core.clock(we=True, addr=A_DMA0, wdata=2 << 7)
    core.clock(we=True, addr=0x60, wdata=1 << 8)  # first grant
    core.clock()  # FLUSH and second grant, before either return
    assert core.engines[0].txf == []
    assert core.read(A_DMA0) == 2  # address advanced twice, count is zero
    core.clock()
    assert core.engines[0].txf == [0x1111]
    core.clock()
    assert core.engines[0].txf == [0x1111, 0x2222]


def test_a14_only_pre_read_owns_the_sram_slot():
    core = Core()
    core.ram[:2] = [0x1234, 0xBEEF]
    core.clock(we=True, addr=A_DMA0, wdata=(1 << 7) | 1)
    core.clock(addr=A_RAM_DATA, pre=True)
    assert core.dch[0].count == 1
    core.clock()  # DMA can use the capture clock
    assert core.clock(addr=A_RAM_DATA, re=True) == 0x1234
    assert core.dch[0].count == 0
    core.clock()
    assert core.engines[0].txf == [0xBEEF]
