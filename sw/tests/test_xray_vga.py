"""The external echo, engine handover and the picture as seen on the VGA wires."""

from PIL import Image

from pemu import fpga, vga, xray_vga
from pemu.more.xray_devices import UartEcho
from test_fpga_host import FakeBridge


def test_sweep_on_vga(tmp_path, monkeypatch):
    # Corners and the sampling point of the simulated 16x voting receiver.
    monkeypatch.setattr(xray_vga, "POSITIONS", (0, 45, 87))
    monkeypatch.setattr(xray_vga, "WIDTHS", (4, 44))
    path = tmp_path / "screen.png"
    assert fpga.main(["xray-vga", "--sim", "--png", str(path)]) == 0
    ink = vga.to_rgb(1 << vga.B0 | 1 << vga.G1)
    blue = vga.to_rgb(1 << vga.B0)
    with Image.open(path) as frame:
        assert frame.format == "PNG" and frame.size == (64, 32)
        assert frame.getpixel((17, 1)) == ink  # X of the title
        for y in (9, 10):
            assert [frame.getpixel((x, y)) for x in range(2, 8)] == [ink] * 6
        for y in (11, 12):
            assert [frame.getpixel((x, y)) for x in range(2, 8)] == [ink, ink, blue, blue, ink, ink]


def test_missing_echo_stops_before_display(capsys):
    link = fpga.SerialLink(ser=FakeBridge())
    assert fpga.main(["xray-vga"], link=link) != 0
    assert "clean 0xA5 echo failed" in capsys.readouterr().err
    assert link.ser.spi.core.pin_oe == 0


def test_board_command_leaves_map_running(monkeypatch):
    monkeypatch.setattr(xray_vga, "POSITIONS", (0, 45))
    monkeypatch.setattr(xray_vga, "WIDTHS", (4, 44))
    link = fpga.SerialLink(ser=FakeBridge())
    link.ser.spi.ui_devs.append((UartEcho(xray_vga.BIT_CLOCKS), 1))
    assert fpga.main(["xray-vga"], link=link) == 0
    core = link.ser.spi.core
    assert core.ctrl == 3 and core.pin_oe == 0xFF
    assert core.ram[4 * 9] == 0x3C00  # two green cells
    assert core.ram[4 * 11] == 0x3000  # green then dark
    assert core.dch[0].count == 0
    assert core.dch[1].legacy_word() >> 7 == 255  # repeating VGA TX DMA
