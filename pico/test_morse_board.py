"""Run from the repo root with python -m pytest pico/test_morse_board.py."""
import sys
from itertools import groupby
from pathlib import Path

import pytest

from morse_board import prepare, transmit
from pemu_host import Pemu

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "sw"), str(ROOT / "sw/tests")]
from test_board_driver import ModelLink


MESSAGE = " Ae  tEEE "  # six letters force a refill of the four-word TX FIFO


def check_waveform(levels, div):
    runs = [(bit, sum(1 for _ in group)) for bit, group in groupby(levels)]
    unit = 32 * (div + 1)
    # A (.-), E (.), word gap, T (-), E (.), E (.), E (.).
    units = [1, 1, 3, 3, 1, 7, 3, 3, 1, 3, 1, 3, 1]
    assert runs[0][0] == runs[-1][0] == 0
    assert runs[1:-1] == [(1 - i % 2, n * unit) for i, n in enumerate(units)]
    # A new key-down would be at tick 400. With no more data, pull stalls at 398.
    assert runs[-1][1] >= 398 * (div + 1)


def test_model():
    link = ModelLink(idle_clocks=16)
    clock = link.core.clock
    levels = bytearray()

    def sample(*args, **kwargs):
        result = clock(*args, **kwargs)
        levels.append((link.core.pin_out >> 8) & 1)
        assert len(levels) < 20000, "Morse transmitter did not finish"
        return result

    link.core.clock = sample
    div = 3
    transmit(Pemu(link), *prepare(MESSAGE, div))
    check_waveform(levels, div)
    assert 32 * (prepare(MESSAGE)[1][0] + 1) == 2_000_000  # 40 ms at 50 MHz


@pytest.mark.parametrize("message", ["  ", "SOS!"])
def test_invalid_message(message):
    with pytest.raises(ValueError):
        prepare(message)
