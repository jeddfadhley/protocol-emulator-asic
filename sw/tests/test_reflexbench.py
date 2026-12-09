"""The reflex bench script (sw/pemu/reflexbench.py), run on the reference
model: the band it shows on a scope is 3 clocks after the sampling edge
under its 'hammer' traffic, and its 'imem' traffic moves some edges by
exactly one clock (formal/lat_reflex.v proves both on the RTL)."""

import io
import random

from pemu import reflexbench as rb
from pemu.model import Core, is_port

CLOCKS_PER_WORD = 128   # the fastest SPI the chip allows: SCK = clk / 8, 16 bits


class SquareWaveLink:
    """transfer() on the model, with the reflex input driven by a square
    wave whose period is not a multiple of anything on the bus, and every
    falling input edge's response time recorded in clocks."""

    def __init__(self, half=37):
        self.core = Core()
        self.half, self.t, self.lat = half, 0, []
        self.since = None   # clocks since the input fell, while waiting for OUT

    def clock(self, **kw):
        level = (self.t // self.half) & 1 == 0
        self.t += 1
        r = self.core.clock(ui_in=0xF7 | (level << (rb.IN_PIN - 8)), **kw)
        out = (self.core.pin_out >> rb.OUT_PIN) & 1
        if not level and self.since is None and self.t % self.half == 1:
            self.since = 0                  # this clock's edge first samples IN low
        elif self.since is not None:
            self.since += 1
        if self.since is not None and out:
            self.lat.append(self.since)     # OUT high after edge k + since
            self.since = None
        if level:
            self.since = None
        return r

    def transfer(self, data):
        cmd, payload = data[0], data[1:]
        addr, rd = cmd & 0x7F, cmd & 0x80
        rx = bytearray(1)
        for _ in range(16):
            self.clock()
        for i in range(0, len(payload), 2):
            if rd:
                self.clock(pre=True, addr=addr)
                w = self.clock(re=True, addr=addr)
                self.clock(rc=True, addr=addr)
                rx += bytes((w >> 8, w & 0xFF))
            else:
                self.clock(we=True, addr=addr, wdata=payload[i] << 8 | payload[i + 1])
            for _ in range(CLOCKS_PER_WORD - 3):
                self.clock()
            if not is_port(addr, self.core.bank, self.core.n):
                addr = (addr + 1) & 0x7F
        return rx


def _bench(mode, rounds):
    from pemu.fpga import pemu_board as pb   # sw/board's driver
    link = SquareWaveLink()
    chip = pb.Pemu(link)
    rb.run(chip, "none", out=io.StringIO())
    link.lat.clear()
    rnd = random.Random(2)
    for _ in range(rounds):
        rb.traffic_round(chip, mode, rnd)
    return link.lat


def test_band_does_not_move_under_hammer():
    lat = _bench("hammer", 2)
    assert len(lat) > 500 and set(lat) == {3}


def test_imem_writes_to_engine_0_move_single_edges_by_one_clock():
    lat = _bench("imem", 2)
    assert set(lat) == {3, 4} and lat.count(4) < len(lat) // 4
