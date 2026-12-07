"""v5 stage 2: the 32-bit CRC unit and the sticky-bit race fix (model).

The RTL is checked against the same model clock for clock (test/test_cosim.py),
and the Ethernet scenarios run the on-chip FCS on both benches."""

import random
import zlib

import pytest

from pemu import eth
from pemu.asm import assemble
from pemu.model import (A_BANK, A_CTRL, Core, Engine, R_CRC, R_CRCPOLY, R_SHIFT, R_STATUS,
                        crc_step, crc_step32, engine_base)

SH_CRC_IN, SH_CRC_OUT, SH_CRC32, SH_CRC_FCS = 1 << 12, 1 << 13, 1 << 14, 1 << 15


def bitrev32(v):
    return int(f"{v:032b}"[::-1], 2)


def eth_engine():
    e = Engine()
    e.crcpoly, e.crcpoly_x, e.crc, e.crc_x = 0x04C1, 0x1DB7, 0xFFFF, 0xFFFF
    e.shift = SH_CRC_IN | SH_CRC32
    return e


@pytest.mark.parametrize("seed", range(20))
def test_ethernet_crc_matches_zlib_and_residue(seed):
    rng = random.Random(seed)
    frame = bytes(rng.randrange(256) for _ in range(rng.randrange(0, 200)))
    e = eth_engine()
    for b in eth.bits_lsb_first(frame):  # wire order
        e.crc_feed(b)
    r = e.crc << 16 | e.crc_x
    assert bitrev32(~r & 0xFFFFFFFF) == zlib.crc32(frame)
    # The FCS view: what `mov osr, crc` sees with CRC_FCS, sent LSB first
    e.shift |= SH_CRC_FCS
    fcs_bits = [(e.crc_view >> k) & 1 for k in range(16)]
    e.crc, e.crc_x = e.crc_x, e.crc   # mov crc, crc swap
    fcs_bits += [(e.crc_view >> k) & 1 for k in range(16)]
    assert fcs_bits == eth.bits_lsb_first(zlib.crc32(frame).to_bytes(4, "little"))
    # Receive: after the FCS has passed, the register holds the residue
    e = eth_engine()
    for b in eth.bits_lsb_first(frame + zlib.crc32(frame).to_bytes(4, "little")):
        e.crc_feed(b)
    assert (e.crc, e.crc_x) == (0xC704, 0xDD7B)


def test_crc16_mode_is_v4():
    rng = random.Random(1)
    for _ in range(2000):
        v, h, p, px, b = (rng.randrange(1 << 16) for _ in range(5))
        b &= 1
        assert crc_step32(v, h, p, px, 0, b) == (crc_step(v, p, b), h)


def test_other_widths_left_justified():
    """CRC-24 (OpenPGP, poly 0x864CFB, init 0xB704CE) in the upper 24 bits."""
    data = b"123456789"
    e = Engine()
    e.crcpoly, e.crcpoly_x = 0x864C, 0xFB00
    e.crc, e.crc_x = 0xB704, 0xCE00
    e.shift = SH_CRC_IN | SH_CRC32
    for byte in data:
        for i in range(7, -1, -1):
            e.crc_feed(byte >> i & 1)
    assert (e.crc << 8 | e.crc_x >> 8) == 0x21CF02


def run(core, n, **kw):
    for _ in range(n):
        core.clock(**kw)


def test_swap_fcs_view_and_ext_registers_through_the_host():
    c = Core()
    b = engine_base(0)
    prog = assemble("mov crc, crc swap\nmov x, crc\nhang: jmp hang")
    for a, w in enumerate(prog.code):
        c.clock(we=True, addr=a, wdata=w)
    c.clock(we=True, addr=b + R_CRC, wdata=0x1234)
    c.clock(we=True, addr=A_BANK, wdata=2)
    c.clock(we=True, addr=b + R_CRC, wdata=0xABCD)
    c.clock(we=True, addr=b + R_CRCPOLY, wdata=0x1DB7)
    assert c.read(b + R_CRC) == 0xABCD and c.read(b + R_CRCPOLY) == 0x1DB7
    assert c.read(b + R_STATUS) == 0  # other offsets read 0 with BANK.EXT
    c.clock(we=True, addr=A_BANK, wdata=0)
    assert c.read(b + R_CRC) == 0x1234 and c.read(b + R_CRCPOLY) == 0
    c.clock(we=True, addr=b + R_SHIFT, wdata=SH_CRC_FCS)
    assert c.read(b + R_SHIFT) == SH_CRC_FCS
    c.clock(we=True, addr=A_CTRL, wdata=0x11)
    run(c, 6)
    e = c.engines[0]
    assert (e.crc, e.crc_x) == (0xABCD, 0x1234)
    assert e.x == int(f"{~0xABCD & 0xFFFF:016b}"[::-1], 2)


@pytest.mark.parametrize("bit", ["timed_out", "rx_ovf"])
def test_sticky_bit_race_every_offset(bit):
    """A write-1 clear in the clock the engine raises the bit leaves it set
    (the new event wins); one clock earlier the event sets it again; one
    clock later the clear clears it."""
    if bit == "timed_out":
        src, mask = "wait 1 flag 7 timeout\nhang: jmp hang", 1 << 12
    else:  # four pushes fill the RX FIFO, the fifth is dropped
        src, mask = "push noblock\npush noblock\npush noblock\npush noblock\npush noblock\nhang: jmp hang", 1 << 13
    prog = assemble(src)
    b = engine_base(0)

    def event_clock():
        c = Core()
        for a, w in enumerate(prog.code):
            c.clock(we=True, addr=a, wdata=w)
        c.clock(we=True, addr=b + 5, wdata=3)  # TIMEOUT
        c.clock(we=True, addr=b + 6, wdata=prog.labels["hang"])
        c.clock(we=True, addr=A_CTRL, wdata=0x11)
        return c

    c = event_clock()
    t = 0
    while not getattr(c.engines[0], bit):
        c.clock()
        t += 1
    for off in range(-3, 4):
        c = event_clock()
        for k in range(t + 5):
            if k == t - 1 + off:  # off 0: the write lands in the event's clock
                c.clock(we=True, addr=b + R_STATUS, wdata=mask)
            else:
                c.clock()
        assert getattr(c.engines[0], bit) == (1 if off <= 0 else 0), off
