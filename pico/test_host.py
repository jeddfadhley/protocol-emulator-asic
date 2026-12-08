"""CPython checks. Run python -m pytest -q pico/test_host.py at the repo root."""
import os
import runpy
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "sw/tests"), str(ROOT / "lab")]
from session import engines
from test_board_driver import ModelLink
from pemu.host import config_writes
from pemu_host import Pemu
from selftest import BRANCH, BRANCH_CONFIG, run


def test_lab_image_and_config():
    program, cfg, _ = next(engines("branch", "A"))
    assert list(BRANCH) == program.code
    assert config_writes(0, program, 0, cfg) == list(enumerate(BRANCH_CONFIG, 0x40))


def test_model():
    link = ModelLink(idle_clocks=64)
    chip = Pemu(link)
    assert run(chip)
    assert run(chip)
    chip.load(2, [0xcafe, 0x1357, 0xabcd], origin=447)
    assert link.core.imem[2][447:450] == [0xcafe, 0x1357, 0xabcd]
    assert chip.read(0x71) == 0
    chip.load(2, [0xe037, 0xa042])
    chip.write(0x78, 1)  # BANK.ENG selects engine 2
    chip.write(0x41, 0x0410)
    chip.start(4)
    assert chip.read(0x49) == 23
    chip.stop()
    assert chip.read(0x79) == 0


def test_disconnected(capsys):
    class Floating:
        def transfer(self, data):
            assert data == bytes([0xe5, 0, 0])
            return bytes(len(data))
    assert not run(Pemu(Floating()))
    assert "FAIL SPI identity" in capsys.readouterr().out


@pytest.mark.parametrize("machine_name,uname,override,pins", [
    ("Seeed XIAO RP2040", "", None, (1, 2, 3, 4)),
    ("RP2040", "Raspberry Pi Pico with RP2040", None, (17, 18, 19, 16)),
    ("Raspberry Pi Pico", "", "xiao", (1, 2, 3, 4)),
])
def test_board_spi(monkeypatch, machine_name, uname, override, pins):
    cs_pin, sck, mosi, miso = pins
    monkeypatch.setattr(sys.implementation, "_machine", machine_name, raising=False)
    monkeypatch.setattr(os, "uname", lambda: SimpleNamespace(machine=uname), raising=False)
    cs = Mock()
    pin = Mock(IN=0, OUT=1, side_effect=lambda n, *args, **kw: cs if n == cs_pin else n)
    spi = Mock(MSB=0)
    sleep_us = Mock()
    monkeypatch.setitem(sys.modules, "machine", SimpleNamespace(Pin=pin, SPI=spi))
    monkeypatch.setattr(time, "sleep_us", sleep_us, raising=False)

    chip = Pemu(board=override)
    if cs_pin == 1:
        pin.assert_any_call(28, pin.IN)
        pin.assert_any_call(29, pin.IN)
    pin.assert_any_call(cs_pin, pin.OUT, value=1)
    spi.assert_called_once_with(0, baudrate=1_000_000, polarity=0, phase=0,
                                bits=8, firstbit=spi.MSB, sck=sck, mosi=mosi, miso=miso)

    def transfer(tx, rx):
        assert cs.call_args.args == (0,)
        assert tx == bytes([0xe5, 0, 0])
        rx[:] = b"\x00PE"

    spi.return_value.write_readinto.side_effect = transfer
    assert chip.read(0x65) == 0x5045
    spi.return_value.write_readinto.side_effect = OSError("SPI failure")
    with pytest.raises(OSError):
        chip.read(0x65)
    assert [call.args for call in cs.call_args_list] == [(0,), (1,), (0,), (1,)]
    sleep_us.assert_called_with(1)


def test_uart_echo_pins(monkeypatch):
    pin = Mock(IN=0, side_effect=lambda gpio, *mode: gpio)
    uart = Mock()
    uart.return_value.readinto.side_effect = KeyboardInterrupt
    monkeypatch.setitem(sys.modules, "machine", SimpleNamespace(Pin=pin, UART=uart))
    with pytest.raises(KeyboardInterrupt):
        runpy.run_path(str(ROOT / "pico/uart_echo.py"))

    for gpio in (1, 2, 3, 4):
        pin.assert_any_call(gpio, pin.IN)
    uart.assert_called_once_with(0, baudrate=115200, bits=8, parity=None, stop=1,
                                 tx=28, rx=29, timeout=0)
