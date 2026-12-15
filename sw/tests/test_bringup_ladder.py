"""pemu_board.bringup(): the fault-isolation ladder, against the reference
model through test_board_driver's ModelLink. Each of stages 1-4 has a
faulty chip that must fail at that stage and nowhere earlier; the clock
sweep (stage 6) runs on a link with a fake SDK clock.

Not checked here: the real demo board SDK clock, real SRAM faults, the
bit-banged pins (test_ttboard_loader.py covers those).
"""

import sys
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from pemu import asm
from test_board_driver import ModelLink

import pemu_board  # noqa: E402  (sw/board is on the path via test_board_driver)

STAGES = ["SPI link + ID/VERSION", "register write/readback", "packet RAM", "instruction memory"]


def run(link, capsys, **kw):
    res = pemu_board.bringup(link, **kw)
    return res, capsys.readouterr().out


def failed_at(res, out, stage):
    row = res[None]
    assert row[stage] is False, (row, out)
    assert list(row) == STAGES[:STAGES.index(stage) + 1], "stops at the first FAIL"
    assert all(row[s] for s in STAGES[:STAGES.index(stage)])
    n = STAGES.index(stage) + 1
    assert "Stage %d %s: FAIL" % (n, stage) in out and "Hint:" in out, out
    assert "Stage %d " % (n + 1) not in out


def test_ladder_passes_on_model(capsys):
    res, out = run(ModelLink(idle_clocks=50), capsys)
    assert all(res[None].values()), res
    for n, s in enumerate(STAGES, 1):
        assert "Stage %d %s: PASS" % (n, s) in out
    assert "ALL PASSED" in out and "Stage 6 clock sweep: SKIPPED" in out


def test_probe_words_match_the_assembler():
    for e in range(3):
        words, want = pemu_board._probe(e)
        src = """.program probe
            set x, %d
            in x, 5
            set y, %d
            in y, 5
            push
        stop:
            jmp stop
        """ % (21 + e, 10 + e)
        assert asm.assemble(src).code == words
        assert want == (21 + e) << 5 | (10 + e)


def test_stage1_dead_miso(capsys):
    class Dead:
        def transfer(self, data):
            return bytearray(len(data))
    res, out = run(Dead(), capsys)
    failed_at(res, out, STAGES[0])
    assert "stuck low" in out


def test_stage1_wrong_version(capsys):
    class OldRev(ModelLink):
        def transfer(self, data):
            rx = super().transfer(data)
            if data[0] == 0x80 | pemu_board.A_VERSION:
                rx[2] ^= 1
            return rx
    res, out = run(OldRev(idle_clocks=50), capsys)
    failed_at(res, out, STAGES[0])
    assert "VERSION wrong" in out


def test_stage2_lost_writes(capsys):
    """MOSI bit 4 stuck low on engine-register writes."""
    class Mosi(ModelLink):
        def transfer(self, data):
            if not data[0] & 0x80 and 0x40 <= data[0] < 0x60:
                data = bytearray(data)
                for i in range(2, len(data), 2):
                    data[i] &= ~0x10
            return super().transfer(data)
    res, out = run(Mosi(idle_clocks=50), capsys)
    failed_at(res, out, STAGES[1])
    assert "writes do not stick" in out


def test_stage2_engine2_bank_broken(capsys):
    """BANK writes ignored: engine 2's X aliases engine 0's."""
    class NoBank(ModelLink):
        def transfer(self, data):
            if data[0] == 0x78:
                return bytearray(len(data))
            return super().transfer(data)
    res, out = run(NoBank(idle_clocks=50), capsys)
    failed_at(res, out, STAGES[1])
    assert "engine 0's registers alias engine 2's" in out


class StuckBit(list):
    def __init__(self, words, mask):
        list.__init__(self, words)
        self.mask = mask

    def __setitem__(self, i, v):
        list.__setitem__(self, i, v & ~self.mask)


def test_stage3_ram_bit3_stuck(capsys):
    """Packet RAM data bit 3 reads 0 (the model copies its RAM list on
    write, so the fault goes on the RAM_DATA read path)."""
    class Bit3(ModelLink):
        def transfer(self, data):
            rx = super().transfer(data)
            if data[0] == 0x80 | pemu_board.A_RAM_DATA:
                for i in range(2, len(rx), 2):
                    rx[i] &= ~0x08
            return rx
    res, out = run(Bit3(idle_clocks=50), capsys)
    failed_at(res, out, STAGES[2])
    assert "data bit 3 wrong at every word" in out


def test_stage3_ram_address_aliasing(capsys):
    """RAM_ADDR bit 9 lost: a read from word 512 starts at word 0."""
    class Alias(ModelLink):
        def transfer(self, data):
            if data[0] == pemu_board.A_RAM_ADDR:
                data = bytearray(data)
                data[1] &= ~0x02
            return super().transfer(data)
    res, out = run(Alias(idle_clocks=50), capsys)
    failed_at(res, out, STAGES[2])
    assert "address pattern only" in out


def test_stage4_imem_data_bit(capsys):
    """Engine 1's instruction memory has data bit 0 stuck low."""
    link = ModelLink(idle_clocks=50)
    link.core.imem[1] = StuckBit(link.core.imem[1], 1)
    res, out = run(link, capsys)
    failed_at(res, out, STAGES[3])
    assert "engine 1 pushed" in out and "wrong code" in out


def test_stage4_imem_sel_aliasing(capsys):
    """IMEM_SEL writes lost (it stays at its reset value 3): every program
    lands in engines 0 and 1, so engine 0 runs engine 2's."""
    class Sel(ModelLink):
        def transfer(self, data):
            if data[0] == pemu_board.A_IMEM_SEL:
                return bytearray(len(data))
            return super().transfer(data)
    res, out = run(Sel(idle_clocks=50), capsys)
    failed_at(res, out, STAGES[3])
    assert "engine 0 pushed 0x2ec" in out and "IMEM_SEL" in out   # engine 2's word


class SweepLink(ModelLink):
    """A demo-board-like link: select() starts the SDK clock (fake) and
    resets the model; above `limit_hz` every read returns garbage."""

    def __init__(self, tt, limit_hz):
        super().__init__(idle_clocks=50)
        self.tt, self.limit, self.clock_hz, self.selects = tt, limit_hz, 50_000_000, []

    def select(self):
        self.selects.append(self.clock_hz)
        from pemu.model import Core
        self.core = Core()
        import chronium
        chronium.start_clock(self.tt, self.clock_hz)

    def transfer(self, data):
        rx = super().transfer(data)
        if self.clock_hz > self.limit:
            rx = bytearray(b ^ 0x24 for b in rx)
        return rx


@pytest.fixture
def sdk(monkeypatch):
    """The SDK clock: 2 x hz, except 55 MHz, which the board cannot make."""
    tt = Mock()
    state = {}

    def pwm(hz, duty_u16=32768):
        state["hz"] = hz
        return SimpleNamespace(freq=lambda: hz, duty_u16=lambda: duty_u16)
    tt.clock_project_PWM.side_effect = pwm
    monkeypatch.setitem(sys.modules, "machine", SimpleNamespace(
        freq=lambda: 125_000_000 if state.get("hz") == 55_000_000 else 2 * state["hz"]))
    return tt


def test_stage6_sweep_finds_the_limit(sdk, capsys):
    link = SweepLink(sdk, limit_hz=60_000_000)
    res, out = run(link, capsys, max_mhz=66)
    assert all(res[None].values())
    assert res[55_000_000] is None and "55.0 MHz: SKIPPED" in out
    assert all(res[25_000_000].values()) and all(res[60_000_000].values())
    assert res[66_000_000]["SPI link + ID/VERSION"] is False
    assert "PASS up to 60.0 MHz" in out
    assert link.selects[-1] == 50_000_000 and link.clock_hz == 50_000_000   # restored
    sdk.clock_project_stop.assert_called()                                   # the 55 MHz refusal


def test_stage6_skipped_without_board_clock(capsys):
    res, out = run(ModelLink(idle_clocks=50), capsys, max_mhz=66)
    assert list(res) == [None] and "clock sweep needs the demo board" in out
