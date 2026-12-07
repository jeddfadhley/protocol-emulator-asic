"""v5-pram (run 3b, measurement build): the packet RAM's 512 extra words at
0x400-0x5FF in the model. The same behaviour runs on the RTL in
test/test.py (test_v5_pram_hi) and, against this model every clock, in
test/test_cosim.py."""

from pemu import EngineConfig, assemble, setup_writes
from pemu.model import (A_CTRL, A_DMA0_ADDR, A_DMA0_COUNT, A_FEATURES, A_RAM_ADDR, A_RAM_DATA,
                        PRAM_WORDS, Core, pram_inc, pram_load)


def _write(c, addr, value):
    c.clock(we=True, addr=addr, wdata=value)


def test_address_parts():
    assert PRAM_WORDS == 1536
    assert [pram_load(a) for a in (0x000, 0x3FF, 0x400, 0x5FF, 0x600, 0x7FF, 0x800)] == \
        [0x000, 0x3FF, 0x400, 0x5FF, 0x400, 0x5FF, 0x000]
    assert [pram_inc(a) for a in (0x000, 0x3FF, 0x400, 0x5FF)] == [0x001, 0x000, 0x401, 0x400]


def test_host_path_and_features():
    c = Core()
    assert c.read(A_FEATURES) >> 6 & 3 == 1
    _write(c, A_RAM_ADDR, 0x7FE)          # alias of 0x5FE
    assert c.read(A_RAM_ADDR) == 0x5FE
    for w in (0xA5FE, 0xA5FF, 0xA400):
        _write(c, A_RAM_DATA, w)
    assert c.read(A_RAM_ADDR) == 0x401
    assert c.ram[0x5FE:0x600] == [0xA5FE, 0xA5FF] and c.ram[0x400] == 0xA400


def test_dma_and_mac_paths():
    c = Core()
    for k, w in enumerate((0xB5FF, 0xB400)):
        c.ram[(0x5FF, 0x400)[k]] = w
    # engine 0 echoes TX to RX; channel 0 TX from 0x5FF, two words (wraps to 0x400)
    for a, v in setup_writes(0, assemble("pull\nmov isr, osr\npush"), 0, EngineConfig()):
        _write(c, a, v)
    _write(c, A_DMA0_ADDR, 0x5FF)
    _write(c, A_DMA0_COUNT, 2)
    _write(c, A_CTRL, 1 | 1 << 4)
    for _ in range(40):
        c.clock()
    assert c.engines[0].rxf == [0xB5FF, 0xB400]
    assert c.read(A_DMA0_ADDR) == 0x401
    # MAC: WR at 0x5FF then (PW wrapped) 0x400, RD 0x5FF into Y
    _write(c, A_CTRL, 0)
    prog = assemble("mput mac.pw, x\nmput mac.wr, y\nmput mac.wr, x\nmput mac.rd, x\n"
                    "mget y, mac.rdq\nloop: jmp loop\n")
    for a, v in setup_writes(0, prog, 0, EngineConfig(x=0x5FF, y=0xCAFE)):
        _write(c, a, v)
    _write(c, 0x7A, 4)
    _write(c, A_CTRL, 1 | 1 << 4)
    for _ in range(60):
        c.clock()
    assert c.engines[0].y == 0xCAFE
    assert c.ram[0x5FF] == 0xCAFE and c.ram[0x400] == 0x05FF
