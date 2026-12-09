"""The MicroPython board driver, run against the reference model.

A fake transport decodes the driver's SPI byte stream into model register
accesses, so the driver's framing and demo sequences are checked end to end
(everything except the GPIO bit-banging itself).
"""

import os
import subprocess
import sys

import pytest

from pemu.model import Core, is_port

BOARD = os.path.join(os.path.dirname(__file__), "..", "board")
sys.path.insert(0, BOARD)

import pemu_board  # noqa: E402


class ModelLink:
    """Implements transfer() by running each SPI transaction on the model."""

    def __init__(self, idle_clocks=400):
        self.core = Core()
        self.idle = idle_clocks  # clocks that pass per transaction, like a slow host

    def transfer(self, data):
        cmd, payload = data[0], data[1:]
        addr, rd = cmd & 0x7F, cmd & 0x80
        rx = bytearray(1)
        for i in range(0, len(payload), 2):
            if rd:
                self.core.clock(pre=True, addr=addr)
                w = self.core.clock(re=True, addr=addr)
                self.core.clock(rc=True, addr=addr)
                rx += bytes((w >> 8, w & 0xFF))
            else:
                self.core.clock(we=True, addr=addr, wdata=payload[i] << 8 | payload[i + 1])
            if not is_port(addr, self.core.bank, self.core.n):
                addr = (addr + 1) & 0x7F
        for _ in range(self.idle):
            self.core.clock(ui_in=0xFF, uio_in=0xFF)
        return rx


def test_demos_file_is_current():
    out = subprocess.run([sys.executable, os.path.join(BOARD, "gen_demos.py")],
                         capture_output=True, text=True, check=True).stdout
    assert out == open(os.path.join(BOARD, "pemu_demos.py")).read(), \
        "regenerate: python3 sw/board/gen_demos.py > sw/board/pemu_demos.py"


@pytest.mark.parametrize("name,expected", [
    ("UART_TX", [64]), ("UART_LOOPBACK", [64, 64]), ("I2C", [59]),
    ("WS2812", [7]), ("MUSIC", [599, 59]), ("MUSIC2", [119, 119]),
])
def test_tt_demo_dividers_at_60mhz(name, expected):
    link = ModelLink()
    link.core_hz = 60_000_000
    chip = pemu_board.Pemu(link)
    chip.load_demo(name)
    assert [chip.read(pemu_board.engine_base(i)) for i in range(len(expected))] == expected


def test_selftest_passes_on_model():
    assert pemu_board.selftest(ModelLink())


def test_bringup_passes_on_model():
    res = pemu_board.bringup(ModelLink())
    assert res[None] and all(res[None].values()), res


def test_replay_selftest_passes_on_model():
    assert pemu_board.replay_selftest(ModelLink())


def test_check_and_burst():
    chip = pemu_board.Pemu(ModelLink())
    chip.check()
    chip.write(0x40, 1, 2, 3)          # CLKDIV, PROG, PINMAP: a burst
    assert chip.read(0x40, 3) == [1, 2, 3]


def test_bad_id_raises():
    class Dead:
        def transfer(self, data):
            return bytearray(len(data))
    with pytest.raises(RuntimeError):
        pemu_board.Pemu(Dead()).check()


def test_ethernet_selftest_on_model():
    assert pemu_board.eth_selftest(ModelLink(idle_clocks=50))


@pytest.mark.parametrize("core_hz", [50_000_000, 60_000_000])
def test_ethernet_serves_ping_on_model(core_hz):
    """The board driver answers a ping that a laptop model sends."""
    from pemu import eth
    from pemu.periph import EthMonitor, EthSource, resolve

    class WiredLink(ModelLink):
        def __init__(self):
            super().__init__(idle_clocks=50)
            mac, ip = b"\xaa\xbb\xcc\x00\x00\x01", (192, 168, 7, 1)
            req = eth.icmp_echo_request(mac, eth.DEFAULT_MAC, ip, eth.DEFAULT_IP, 9, 3, b"hi")
            self.core_hz = core_hz
            self.src = EthSource([eth.with_fcs(req)], start_ns=200_000, core_hz=core_hz)
            self.mon = EthMonitor(0, 1, core_hz)

        def transfer(self, data):
            rx = bytearray(1)
            cmd, payload = data[0], data[1:]
            addr, rd = cmd & 0x7F, cmd & 0x80
            for i in range(0, len(payload), 2):
                if rd:
                    self._clock(pre=True, addr=addr)
                    w = self._clock(re=True, addr=addr)
                    self._clock(rc=True, addr=addr)
                    rx += bytes((w >> 8, w & 0xFF))
                else:
                    self._clock(we=True, addr=addr, wdata=payload[i] << 8 | payload[i + 1])
                if not is_port(addr, self.core.bank, self.core.n):
                    addr = (addr + 1) & 0x7F
            for _ in range(self.idle):
                self._clock()
            return rx

        def _clock(self, **kw):
            c = self.core
            wires, uio, _ = resolve(c.pin_out, c.pin_oe, 0, 0)
            early, _, _ = resolve(c.pad_early(), c.pin_oe, 0, 0)
            self.mon.step2(early, wires)
            ui = self.src.step(wires)
            return c.clock(ui_in=ui, uio_in=uio, **kw)

    link = WiredLink()
    chip = pemu_board.Pemu(link)
    chip.eth_start()
    assert chip.eth_serve(frames=1, polls=5000, log=None) == 1
    for _ in range(20000):
        if link.mon.frames:
            break
        link._clock()
    assert not link.mon.errors, link.mon.errors
    assert eth.parse_icmp_echo(link.mon.frames[0][:-4]) == (0, 9, 3, b"hi")


def test_usb_selftest_on_model():
    assert pemu_board.usb_selftest(ModelLink(idle_clocks=50))


def _uio_samples(link, clocks):
    """Run the model and record the uio wires (pulled up where not driven)."""
    out = bytearray()
    c = link.core
    for _ in range(clocks):
        c.clock(ui_in=0xFF, uio_in=0xFF)
        out.append(((c.pin_out & c.pin_oe) | ~c.pin_oe) & 0xFF)
    return out


def test_vga_demo_on_model():
    from pemu import vga
    link = ModelLink()
    pemu_board.Pemu(link).vga()
    rows, problems = vga.first_lines(_uio_samples(link, 32 * vga.LINE_CLOCKS), 30)
    assert not problems, problems[:3]
    want = vga.expected_frame(vga.demo_picture())
    assert rows == want[1:31]


def test_music_demo_on_model():
    """The first note of the tune, E4, at the real 1 us tick: each half wave
    (x + 4) us = 50 * (x + 4) clocks."""
    from pemu import music
    link = ModelLink()
    pemu_board.Pemu(link).music()
    samples = _uio_samples(link, 800_000)        # a 5 ms gap, then the note
    pin = [s >> music.SPEAKER_PIN & 1 for s in samples]
    edges = [i for i in range(1, len(pin)) if pin[i] != pin[i - 1]]
    halves = [b - a for a, b in zip(edges, edges[1:])]
    assert halves and set(halves) == {50 * (music.half_period_x(music.note_number("E4")) + 4)}
