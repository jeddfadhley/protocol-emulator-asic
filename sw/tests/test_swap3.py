"""swap3 (pemu.swap3, pemu.swap3_sim): three protocols at once, engine 2
swapped live, on the model. The RTL replay is test/test_swap3_rtl.py; the
XIAO checker's logic is test_swap3_checker.py."""

import pytest

from pemu import swap3 as S, swap3_sim, witness
from pemu.model import (A_BANK, A_CTRL2, A_DMA0_ADDR, A_DMA0_COUNT, A_IMEM_SEL, A_PIN_CLR,
                        A_PIN_OE, A_PIN_OUT, A_CTRL, A_RAM_DATA)
from pemu.scenarios import program


@pytest.mark.parametrize("to", ["ws2812", "i2c_master"])
def test_swap_touches_only_engine_2(to):
    """Only CTRL2, BANK, channel 2 (0x72/0x73 under BANK 1), FLUSH2,
    IMEM_SEL = 4, engine 2's memory and registers (0x40-0x4A under BANK 1),
    RESTART2 and PIN_CLR of the WS2812 pin; never CTRL, PIN_OUT, PIN_OE or
    RAM_DATA."""
    bank = 0
    for a, v in S.swap_writes(to) + S.stop_dma2():
        if a == A_BANK:
            bank = v
            continue
        assert a not in (A_CTRL, A_PIN_OUT, A_PIN_OE, A_RAM_DATA)
        if a < 0x40:
            continue                                     # IMEM, with IMEM_SEL = 4 below
        if 0x40 <= a <= 0x4A or a in (A_DMA0_ADDR, A_DMA0_COUNT):
            assert bank == 1, hex(a)
        elif a == A_IMEM_SEL:
            assert v == 4
        elif a == A_CTRL2:
            assert v in (0, 0x100, 0x10, 1)
        elif a == A_PIN_CLR:
            assert v == 1 << S.WS_PIN
        else:
            raise AssertionError(hex(a))
    assert bank == 0
    w = S.swap_writes(to)
    assert [v for a, v in w if a == A_CTRL2] == [0, 0x100, 0x10, 1]
    assert len([a for a, _ in w if a < 0x40]) == len(program(to))


def test_i2c_phase_words():
    assert len(S.i2c_words()) == len(S.i2c_expect()) == S.I2C_N == 13
    img = S.ram_image()
    assert img[S.I2C_BASE:S.I2C_BASE + S.I2C_N] == S.i2c_words()
    assert [img[k] & 0xFF for k in range(S.RING)] == list(range(S.RING))


def test_differential_no_clock_moves():
    """Six swaps: pins 8, 9, 10, 12 equal the no-swap run every clock, and
    the GO rule holds on the model's pins."""
    run, base, first, j = swap3_sim.differential(swaps=6, seed=5)
    assert first is None
    assert j["go"], j
    assert run[3]["i2c_phases"] == 3 and run[0].tgt.log.count("start") == 9


@pytest.mark.parametrize("control", ["imem7", "freeze1"])
def test_negative_controls_are_caught(control):
    run, base, first, j = swap3_sim.differential(swaps=2, seed=5, control=control)
    assert first is not None and not j["go"], (first, j)
    io, h, start, res = run
    arm = int(round(h.events[0]["t"] * S.CLOCK))
    go, checks = S.go_rule(S.reference_report(io.core.trace[arm:], io.tgt.log), res, 2)
    assert not go
    if control == "freeze1":   # caught by the interval rule alone
        assert [n for n, ok, _ in checks if not ok] == [
            "UART: every start-to-start interval within 1 PIO sample (10 ns) of the mean"]


def test_dry_run_end_to_end(tmp_path, monkeypatch):
    """The host tool over the bridge protocol to the model (SerialLink,
    pemu_board.Pemu, DrySerial): GO, and a witness folder that re-checks."""
    monkeypatch.setattr(S.DrySerial, "READ_LATENCY", 5000)
    out = tmp_path / "2026-12-15-swap3-dry"
    assert S.main(["--dry", "--swaps", "2", "--ws-ms", "0.5", "--out", str(out)]) == 0
    problems, _ = witness.check(str(out), decode=False)
    assert not problems, problems
