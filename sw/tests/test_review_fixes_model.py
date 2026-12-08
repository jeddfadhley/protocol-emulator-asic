"""Regressions for the model and ISA manual from design review A4 and A6."""

import pytest

from pemu import Core, assemble, ctrl
from pemu.host import ModelHost, ctrl2
from pemu.model import A_CTRL, A_CTRL2, A_FLAGS, A_IMEM_SEL, A_RAM_ADDR, A_RAM_DATA
from pemu.model import A_DMA0, A_MAC_CTRL, R_X, dma_word, engine_base
from pemu.model import MAC_CFG, MAC_MACC, MAC_MUL, MAC_MULA, Mac


def test_a4_warm_reset_retains_srams():
    core = Core()
    host = ModelHost(core)
    for engine in range(3):
        host.write(A_IMEM_SEL, 1 << engine)
        host.write(0, assemble(f"set flag, {engine}").code[0])
    host.write(A_RAM_ADDR, 900)
    host.write(A_RAM_DATA, 0xBEEF)
    host.write(A_RAM_ADDR, 900)
    assert host.read(A_RAM_DATA) == 0xBEEF
    host.write(A_FLAGS, 0x80)

    core.reset()
    assert host.read(A_FLAGS) == 0
    assert host.read(A_RAM_ADDR) == 0
    latched_word = core.read(A_RAM_DATA)  # before any new packet RAM read
    host.write(A_CTRL, ctrl(step=3))
    host.write(A_CTRL2, ctrl2(step=4))
    host.idle()
    host.write(A_RAM_ADDR, 900)
    assert (host.read(A_FLAGS), host.read(A_RAM_DATA), latched_word) == (7, 0xBEEF, 0xBEEF)


@pytest.mark.parametrize("tx_dma, expected", [(True, 0x2222), (False, 0x3333)])
def test_a4_reset_edge_reads_packet_ram(tx_dma, expected):
    core = Core()
    host = ModelHost(core)
    host.write(A_RAM_ADDR, 0)
    for word in (0x1111, 0x2222, 0x3333):
        host.write(A_RAM_DATA, word)
    host.write(A_RAM_ADDR, 0)
    assert host.read(A_RAM_DATA) == 0x1111

    host.write(0, assemble("mput mac.rd, x").code[0])
    host.write(engine_base(0) + R_X, 2)
    host.write(A_MAC_CTRL, 4)
    host.idle(2)  # complete the post-IMEM refill before stepping
    host.write(A_CTRL, ctrl(step=1))
    # The engine issues its MAC read on the clock that sets up the DMA.
    host.write(A_DMA0, dma_word(1, int(tx_dma), rx=False))
    assert core.mac.busy and core.read(A_RAM_DATA) == 0x1111
    core.reset()
    assert core.pram_raw == expected  # macro samples the granted address
    assert core.read(A_RAM_DATA) == 0x1111  # retained host snapshot
    assert core.read(A_DMA0) == core.read(A_MAC_CTRL) == 0
    host.idle()
    assert core.pram_rdata == expected
    assert not core.engines[0].txf


def test_a6_scalar_mac_operand_width():
    mac = Mac()
    mac.step(True, [], cmd=(MAC_CFG, 0x60))  # A8 and B8, signed A and B
    mac.step(True, [], cmd=(MAC_MULA, 0x0102))
    results = []
    for command, word in ((MAC_MUL, 0x0103), (MAC_MACC, 0xFF03)):
        mac.step(True, [], cmd=(command, word))
        mac.step(True, [])
        mac.step(True, [])
        results.append(mac.acc)
    assert results == [258 * 259, 258 * 259 + 258 * (-253)]
