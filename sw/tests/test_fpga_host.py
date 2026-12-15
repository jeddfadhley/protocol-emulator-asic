"""The FPGA host software (pemu.fpga), run against the reference model.

FakeBridge stands in for the serial port: it parses the FPGA bridge's byte
protocol ('S'/'R'/'I'/'C') exactly as fpga/rtl/uart_spi_bridge.v does and runs
each SPI transaction on the Python model, so SerialLink's framing and every
CLI command are checked without hardware or pyserial.
"""

import io
import json

import pytest

from pemu import fpga
from pemu import eth
from pemu.model import RAM_WORDS, Core, is_port
from pemu.periph import EthMonitor, resolve


class ModelSpi:
    """One SPI transaction on the model (same decoding as test_board_driver)."""

    def __init__(self, latency=0):
        self.core = Core()
        self.cycles = 0              # clocks run so far (the model's own time)
        self.latency = latency       # extra clocks per read (a slower USB link's round trip)
        self.tx_trace = []           # PEMU pin 12 (UART TX demo) after each idle clock
        self.eth = EthMonitor(0, 1)  # a link partner on the TD+/TD- pair
        self.usb = None              # optional UsbLsSource on ui_in[1] (D+), ui_in[2] (D-)
        self.midi = None             # optional UartSource on ui_in[3] (MIDI in)
        self.ui_devs = []            # (device, ui bit): step(wires) -> level, as ModelBench.ui
        self.ui_drive = 0xFF         # what the ui devices drive (seen one clock later)
        self.gpio_devs = []          # devices on pins 0-7, as ModelBench.gpio
        self.dev_low = self.dev_high = self.pulldown = 0

    def clock(self, **bus):
        """One clock with the pins wired up; returns the bus read data."""
        c = self.core
        wires, uio, _ = resolve(c.pin_out, c.pin_oe, self.dev_low, 0xFF, self.dev_high,
                                self.pulldown)
        early, _, _ = resolve(c.pad_early(), c.pin_oe, self.dev_low, 0xFF, self.dev_high,
                              self.pulldown)
        low = high = 0
        for d in self.gpio_devs:
            r = d.step(wires)
            low, high = (low | r[0], high | r[1]) if isinstance(r, tuple) else (low | r, high)
        self.dev_low, self.dev_high = low, high
        self.eth.step2(early, wires)
        ui = self.ui_drive
        drive = ui
        for d, bit in self.ui_devs:
            drive = (drive & ~(1 << bit)) | d.step(wires) << bit
        self.ui_drive = drive
        if self.usb:
            dp, dm = self.usb.dp.step(wires), self.usb.dm.step(wires)
            ui = (ui & ~0b110) | dp << 1 | dm << 2
        if self.midi:
            ui = (ui & ~0b1000) | self.midi.step(wires) << 3
        r = c.clock(ui_in=ui, uio_in=uio, **bus)
        self.cycles += 1
        self.tx_trace.append(c.pin_out >> 12 & 1)
        return r

    def idle(self, clocks):
        for _ in range(clocks):
            self.clock()

    def transaction(self, data):
        cmd, payload = data[0], data[1:]
        addr, rd = cmd & 0x7F, cmd & 0x80
        rx = bytearray(1)
        for i in range(0, len(payload) - 1, 2):
            if rd:
                self.clock(pre=True, addr=addr)
                w = self.clock(re=True, addr=addr)
                self.clock(rc=True, addr=addr)
                rx += bytes((w >> 8, w & 0xFF))
            else:
                self.clock(we=True, addr=addr, wdata=payload[i] << 8 | payload[i + 1])
            if not is_port(addr, self.core.bank, self.core.n):
                addr = (addr + 1) & 0x7F
        rx += bytes(len(data) - len(rx))          # odd trailing byte reads 0
        self.idle(400 + (self.latency if rd else 0))
        return rx


class FakeBridge:
    """A serial port with the PEMU FPGA image on the other end."""

    def __init__(self, latency=0, clk_hz=None):
        self.latency = latency
        self.clk_hz = clk_hz         # None: a bitstream from before the 'C' command
        self.spi = ModelSpi(latency)
        self.inbuf = bytearray()     # PC -> FPGA, not yet consumed
        self.outbuf = bytearray()    # FPGA -> PC
        self.transactions = 0

    def write(self, data):
        self.inbuf += data
        self._run()
        return len(data)

    def _run(self):
        buf = self.inbuf
        while buf:
            c = buf[0]
            if c == ord("I"):
                del buf[0]
                self.outbuf += b"PEMU"
            elif c == ord("C") and self.clk_hz is not None:
                del buf[0]
                self.outbuf += self.clk_hz.to_bytes(4, "big")
            elif c == ord("R"):
                del buf[0]
                midi, devs = self.spi.midi, self.spi.ui_devs   # what is plugged in stays
                gpio, pd = self.spi.gpio_devs, self.spi.pulldown
                cycles = self.spi.cycles     # time goes on across a reset
                self.spi = ModelSpi(self.latency)
                self.spi.midi, self.spi.ui_devs, self.spi.cycles = midi, devs, cycles
                self.spi.gpio_devs, self.spi.pulldown = gpio, pd
                self.outbuf += b"R"
            elif c == ord("S"):
                if len(buf) < 3:
                    return
                n = buf[1] << 8 | buf[2]
                if len(buf) < 3 + n:
                    return
                data = bytes(buf[3:3 + n])
                del buf[:3 + n]
                if n:
                    self.outbuf += self.spi.transaction(data)
                    self.transactions += 1
            else:
                del buf[0]           # ignored

    def read(self, n):
        out = bytes(self.outbuf[:n])
        del self.outbuf[:n]
        return out

    def sleep(self, seconds):
        """The host waits: the model runs that long (at 50 MHz)."""
        self.spi.idle(round(seconds * 50e6))

    def clock(self):
        """The host's clock, in seconds: the model's time."""
        return self.spi.cycles / 50e6

    def reset_input_buffer(self):
        self.outbuf.clear()

    def close(self):
        pass


@pytest.fixture
def link():
    return fpga.SerialLink(ser=FakeBridge())


def run(argv, link):
    out = io.StringIO()
    rc = fpga.main(argv, link=link, out=out)
    return rc, out.getvalue()


def test_identify_and_reset(link):
    assert link.identify() == b"PEMU"
    link.transfer(bytes([0x49, 0x12, 0x34]))                 # X0 = 0x1234
    assert link.transfer(bytes([0xC9, 0, 0]))[1:] == b"\x12\x34"
    link.reset()
    assert link.transfer(bytes([0xC9, 0, 0]))[1:] == b"\x00\x00"


def test_transfer_framing(link):
    rx = link.transfer(bytes([0x80 | 0x65, 0, 0]))
    assert rx == bytearray(b"\x00\x50\x45")
    with pytest.raises(ValueError):
        link.transfer(b"")


def test_transfer_capped_at_1024_bytes(link):
    """The bridge loses bytes on one command over about 1,500 bytes: the host
    refuses anything over MAX_CHUNK = 1,024; 1,024 itself still works."""
    assert fpga.MAX_CHUNK == 1024
    with pytest.raises(ValueError, match="1..1024"):
        link.transfer(bytes([0x69]) + bytes(1024))
    rx = link.transfer(bytes([0x80 | 0x65]) + bytes(1023))
    assert len(rx) == 1024 and rx[1:3] == b"\x50\x45"


def test_sync_recovers_from_stale_bytes():
    ser = FakeBridge()
    ser.outbuf += b"junk"                    # left over from an earlier session
    link = fpga.SerialLink(ser=ser)
    assert link.identify() == b"PEMU"


def test_cli_check(link):
    rc, out = run(["check"], link)
    assert rc == 0 and "0x5045" in out and "version 5" in out


def test_cli_selftest(link):
    rc, out = run(["selftest"], link)
    assert rc == 0 and "PASSED" in out


def test_cli_peek_poke(link):
    assert run(["poke", "0x49", "0xbeef"], link)[0] == 0
    rc, out = run(["peek", "0x49"], link)
    assert rc == 0 and "0x49: 0xbeef" in out
    assert run(["poke", "0x40", "1", "2", "3"], link)[0] == 0
    rc, out = run(["peek", "0x40", "3"], link)
    assert out.split() == ["0x40:", "0x0001", "0x41:", "0x0002", "0x42:", "0x0003"]


def test_cli_uart_runs_firmware(link):
    rc, out = run(["uart", "Hi\\r\\n"], link)
    assert rc == 0 and "JB7" in out
    spi = link.ser.spi
    spi.idle(4 * 10 * 432)                        # let the TX FIFO drain
    assert decode_uart(spi.tx_trace, 432) == b"Hi\r\n"


def decode_uart(trace, bit):
    """Decode 8N1 frames from a per-clock trace of a pin."""
    out, i = bytearray(), trace.index(1)      # skip until the line idles high
    while True:
        while i < len(trace) and trace[i] == 1:
            i += 1
        if i + 10 * bit > len(trace):
            return bytes(out)
        mid = i + bit // 2
        assert trace[mid] == 0
        out.append(sum(trace[mid + (k + 1) * bit] << k for k in range(8)))
        assert trace[mid + 9 * bit] == 1, "stop bit"
        i = mid + 9 * bit


def test_cli_reports_missing_chip():
    class Dead:
        def transfer(self, data):
            return bytearray(len(data))
    rc, _ = run(["check"], Dead())
    assert rc == 2


def test_pyserial_is_optional(monkeypatch):
    import builtins
    real = builtins.__import__

    def fake_import(name, *a, **k):
        if name == "serial" or name.startswith("serial."):
            raise ImportError(name)
        return real(name, *a, **k)

    monkeypatch.setattr(builtins, "__import__", fake_import)
    with pytest.raises(fpga.LinkError, match="pyserial"):
        fpga.SerialLink()


def test_cli_eth_selftest(link):
    rc, out = run(["eth-selftest"], link)
    assert rc == 0 and "PASSED" in out, out


def test_cli_eth_send_puts_a_frame_on_the_wire(link):
    rc, out = run(["eth-send", "hello wireshark"], link)
    assert rc == 0, out
    mon = link.ser.spi.eth
    link.ser.spi.idle(8000)
    assert not mon.errors and len(mon.frames) == 1, mon.errors
    f = mon.frames[0]
    assert eth.fcs_ok(f) and eth.parse_udp(f[:-4])[-1] == b"hello wireshark"


def test_cli_usb_sniff_decodes_a_keyboard(link):
    """A keyboard model types "Hi" (shift+h, i); the sniffer prints the keys."""
    from pemu import usb
    from pemu.periph import UsbLsSource
    rep = lambda mod, key: usb.data_packet(usb.PID_DATA0, bytes([mod, 0, key, 0, 0, 0, 0, 0]))
    traffic = []
    for r in (rep(2, 0x0B), rep(0, 0), rep(0, 0x0C), rep(0, 0)):
        traffic += [usb.token(usb.PID_IN, 3, 1), r, usb.handshake(usb.PID_ACK)]
    link.ser.spi.usb = UsbLsSource(traffic, gap_bits=30, start_bits=1000)  # after setup
    rc, out = run(["usb-sniff", "--polls", "300"], link)
    assert rc == 0, out
    assert "typed so far: 'Hi'" in out, out
    assert "! " not in out, out


def test_cli_usb_device_enumerates(link):
    """usb-device over the slow UART bridge: a host following Linux's order
    (waits shortened) enumerates the board, which switches address on its
    own after SET_ADDRESS."""
    from pemu import usbdev
    host = usbdev.UsbLsHost(usbdev.DP, usbdev.DM, seed=3, attach_after=150_000,
                            **usbdev.SHORT_TIMING)
    link.ser.spi.gpio_devs.append(host)
    link.ser.spi.pulldown = host.pulldown
    rc, out = run(["usb-device", "--polls", "500"], link)
    assert rc == 0, out
    assert host.done and not host.errors, (host.errors[:4], out)
    assert "SET_ADDRESS 5" in out and "SET_CONFIGURATION 1" in out, out
    assert "device address 5" in out, out
    usbdev.check_enumeration(host, None)


def test_cli_usb_keyboard_types(link, tmp_path):
    """usb-keyboard over the slow UART bridge: the host enumerates the
    keyboard, sends the HID class requests, and reads the text from
    endpoint 1 (one SET_REPORT in the middle of the typing)."""
    from pemu import usbhid
    host = usbhid.UsbLsHost(usbhid.DP, usbhid.DM, seed=3, attach_after=150_000,
                            script="hid_keyboard", **usbhid.SHORT_TIMING)
    host.want, host.led_after = 2, 1
    link.ser.spi.gpio_devs.append(host)
    link.ser.spi.pulldown = host.pulldown
    rc, out = run(["usb-keyboard", "Hi", "--delay", "0", "--polls", "3000", "--out", str(tmp_path / "w")],
                  link)
    assert rc == 0, out
    from pemu import witness
    assert witness.check(str(tmp_path / "w"), decode=False) == ([], [])
    with open(tmp_path / "w" / "witness.json") as f:
        assert json.load(f)["verdict"] == "PASS"
    assert "SET_IDLE" in out and "GET_DESCRIPTOR report (63 bytes)" in out, out
    assert "typed 'Hi'" in out, out
    while not host.done:                     # the host's last polls (no more keys)
        link.ser.spi.clock()
    assert not host.errors, (host.errors[:4], out)
    usbhid.check_keyboard(host, None, "Hi")


def test_cli_usb_selftest(link):
    rc, out = run(["usb-selftest"], link)
    assert rc == 0 and "PASSED" in out, out


def test_cli_lockstep(link):
    rc, out = run(["lockstep", "--programs", "10", "--ticks", "40"], link)
    assert rc == 0 and "PASSED: 400 ticks" in out, out


def test_lockstep_catches_a_broken_chip():
    """The board check must notice a chip that differs from the model: here a
    model whose skip never cancels anything stands in for the board."""
    import types
    from pemu import hwcheck, model
    src = open(model.__file__).read()
    assert "self.annul = int(skip)" in src
    broken = types.ModuleType("broken_model")
    exec(compile(src.replace("self.annul = int(skip)", "self.annul = 0"), "broken_model", "exec"),
         broken.__dict__)
    def broken_chip():
        chip = hwcheck.ModelChip()
        chip.host.core = broken.Core()
        return chip
    with pytest.raises(AssertionError, match="tick"):
        hwcheck.run(broken_chip(), programs=8, ticks=60, log=lambda s: None)


def test_lockstep_reruns_a_program_after_a_link_error():
    """A lost USB reply reruns that program pair from reset; it is not
    counted as a match or a mismatch."""
    from pemu import hwcheck
    chip = hwcheck.ModelChip()
    calls = {"reads": 0}
    real_read = chip.read

    def flaky_read(addr, n=1):
        calls["reads"] += 1
        if calls["reads"] == 500:
            raise ConnectionError("lost reply")
        return real_read(addr, n)
    chip.read = flaky_read

    def reset():
        chip.host.core.reset()
    n, retries = hwcheck.run(chip, programs=4, ticks=50, log=lambda s: None, reset=reset,
                             link_errors=(ConnectionError,))
    assert n == 200 and retries == 1


def test_cli_vga(link):
    rc, out = run(["vga"], link)
    assert rc == 0 and "640x480" in out, out
    assert "#" in out.splitlines()[0]            # the picture, drawn in the terminal
    core = link.ser.spi.core
    assert core.ctrl & 3 == 3 and core.pin_oe & 0xFF == 0xFF
    from pemu import vga
    assert core.ram[:RAM_WORDS] == vga.picture(vga.demo_picture())


def test_cli_closes_link_after_posted_writes(monkeypatch):
    """On the board, closing the port with posted writes still in flight
    dropped them: `vga` printed "VGA running" but the engines were never
    started. main() must wait for every reply before it closes the port."""
    made = []

    class Bridge(FakeBridge):
        def close(self):
            made[0].closed_pending = made[0]._pending

    class Link(fpga.SerialLink):
        def __init__(self, port=None, baud=None):
            super().__init__(ser=Bridge())
            made.append(self)

    monkeypatch.setattr(fpga, "SerialLink", Link)
    rc = fpga.main(["vga"], out=io.StringIO())
    assert rc == 0 and made[0].closed_pending == 0
    assert made[0].ser.spi.core.ctrl & 3 == 3


class TtyBridge(FakeBridge):
    """FakeBridge behind a macOS tty opened the way pyserial opens it
    (O_NONBLOCK): write() only queues the bytes; they reach the bridge while
    the program waits (read, flush), and close() throws away whatever is
    still queued (XNU ttylclose flushes instead of draining when the file
    is non-blocking)."""

    def __init__(self):
        super().__init__()
        self.queued = bytearray()
        self.is_open = True

    def write(self, data):
        self.queued += data
        return len(data)

    def _send(self):
        data, self.queued = bytes(self.queued), bytearray()
        FakeBridge.write(self, data)

    def read(self, n):
        self._send()
        return super().read(n)

    def flush(self):
        self._send()

    def close(self):
        self.queued.clear()
        self.is_open = False


def _own_port(monkeypatch, bridge):
    """SerialLink() opens `bridge` as if it were the real port; returns the
    exit hooks it registers."""
    import types
    hooks = []
    fake = types.SimpleNamespace(Serial=lambda port, baud, timeout=None: bridge)
    monkeypatch.setattr(fpga, "_serial", lambda: fake)
    monkeypatch.setattr(fpga.atexit, "register", hooks.append)
    monkeypatch.setattr(fpga.atexit, "unregister",
                        lambda f: hooks.remove(f) if f in hooks else None)
    return hooks


def test_tty_close_drops_posted_writes():
    """The lab bug of 10 Dec 2026, reproduced: a script that posts the write
    starting the engines and closes the port at once loses that write, so
    CTRL reads 0 afterwards (it looked like the board had been reset)."""
    bridge = TtyBridge()
    link = fpga.SerialLink(ser=bridge)
    link.reset()
    fpga.pemu_board.Pemu(link).write(fpga.pemu_board.A_FLAG_SET, 0x81)
    bridge.close()                    # what pyserial's close does
    assert bridge.spi.core.flags == 0


def test_link_left_open_still_delivers_at_exit(monkeypatch):
    """`audio_shield board amp` and other scripts end without close(): the
    exit hook must drain the posted writes before the port closes."""
    bridge = TtyBridge()
    hooks = _own_port(monkeypatch, bridge)

    def script():                     # opens, writes, returns: no close()
        link = fpga.SerialLink("/dev/cu.usbserial-TEST1")
        link.reset()
        fpga.pemu_board.Pemu(link).write(fpga.pemu_board.A_FLAG_SET, 0x81)

    script()
    assert len(hooks) == 1 and bridge.is_open     # the hook keeps the port alive
    hooks[0]()                                    # Python exits
    assert not bridge.is_open and bridge.spi.core.flags == 0x81


def test_close_is_idempotent_and_drops_exit_hook(monkeypatch):
    bridge = TtyBridge()
    hooks = _own_port(monkeypatch, bridge)
    with fpga.SerialLink("/dev/cu.usbserial-TEST1") as link:
        fpga.pemu_board.Pemu(link).write(fpga.pemu_board.A_FLAG_SET, 0x04)
    assert hooks == [] and not bridge.is_open and bridge.spi.core.flags == 0x04
    link.close()                                  # again: nothing happens


def test_exit_hook_warns_instead_of_raising(monkeypatch, capsys):
    bridge = TtyBridge()
    hooks = _own_port(monkeypatch, bridge)
    link = fpga.SerialLink("/dev/cu.usbserial-TEST1")
    link._pending = 3                             # replies that never come
    hooks[0]()
    assert "may not have reached the board" in capsys.readouterr().err
    assert not bridge.is_open


def test_portcheck_steps_on_the_model(monkeypatch):
    """pemu.portcheck's three steps against TtyBridge: the raw close loses
    its flag, the closed and exit steps keep theirs, the verdict is PASS."""
    from pemu import portcheck
    bridge = TtyBridge()
    hooks = _own_port(monkeypatch, bridge)

    def reopen(port, baud, timeout=None):
        bridge.is_open = True
        return bridge
    monkeypatch.setattr(fpga, "_serial", lambda: __import__("types").SimpleNamespace(Serial=reopen))
    seen = []
    for mode in ("closed", "raw", "exit"):
        portcheck.child(mode, "/dev/cu.usbserial-TEST1")
        for h in list(hooks):                         # that process exits
            h()
        seen.append(bridge.spi.core.flags)
    assert seen == [1, 1, 5]
    passed, lines = portcheck.verdict(*seen, ram_ok=True)
    assert passed and "lost" in lines[1]
    passed, lines = portcheck.verdict(0, 0, 4, ram_ok=True)
    assert not passed and "GONE" in lines[0]


def test_cli_load(link, tmp_path):
    f = tmp_path / "w.json"
    f.write_text('{"writes": [[100, 255], [96, 0]]}')
    rc, out = run(["load", str(f)], link)
    assert rc == 0 and "sent 2 writes" in out, out
    assert link.ser.spi.core.pin_oe & 0xFF == 0xFF


def test_cli_vga_text(link):
    rc, out = run(["vga", "Hi", "there"], link)
    assert rc == 0, out
    from pemu import vga
    assert link.ser.spi.core.ram[:RAM_WORDS] == vga.picture(vga.text_picture(["Hi", "there"]))
    rc, out = run(["vga", "a~b"], link)
    assert rc == 2 and "font" in out


def test_cli_music(link):
    from pemu import music
    rc, out = run(["music", "--bpm", "90"], link)
    assert rc == 0 and "Ode to Joy" in out and "90 bpm" in out, out
    core = link.ser.spi.core
    words = music.song_words(music.ODE_TO_JOY)
    assert core.ram[:len(words)] == words
    assert core.ctrl & 3 == 3
    assert core.engines[0].crc == music.step_crc(30 / 90)


def test_cli_music_gut_genug(link):
    from pemu import arrange, music, songs
    rc, out = run(["music", "--song", "gut-genug"], link)
    assert rc == 0 and "Gut Genug" in out and "122 bpm" in out, out
    core = link.ser.spi.core
    words, step_s, _, _ = arrange.song_box(songs.GUT_GENUG)
    assert core.ram[:len(words)] == words
    assert core.engines[0].crc == music.step_crc(step_s)
    assert core.engines[1].clkdiv == 49            # 1 us ticks


def test_cli_music_low_notes(link, monkeypatch):
    """A song with a bass below B2 (test_songs.LOW, in place of a real song)
    plays its interleaved music box at 2 us ticks."""
    from pemu import arrange, music, songs
    from test_songs import LOW
    monkeypatch.setitem(songs.SONGS, "gut-genug", LOW)
    rc, out = run(["music", "--song", "gut-genug"], link)
    assert rc == 0 and "Low test" in out and "128 bpm" in out, out
    core = link.ser.spi.core
    words, step_s, sub, _ = arrange.song_box(LOW)
    assert sub == 2 and core.ram[:len(words)] == words
    assert core.engines[0].crc == music.step_crc(step_s)
    assert core.engines[1].clkdiv == 99            # 2 us ticks for the low F2


def test_cli_midi(link):
    """A MIDI note-on arriving on ui_in[3] at 31,250 baud starts a note."""
    from pemu import music
    from pemu.periph import UartSource
    class Keyboard(UartSource):              # plays once the synth is loaded
        t = 0
        def step(self, wires):
            self.t += 1
            if self.t == 30_000:
                self.queue += [0x90, 69, 100]
            return super().step(wires)
    link.ser.spi.midi = Keyboard(1600)
    rc, out = run(["midi", "--polls", "400"], link)
    assert rc == 0 and "playing A4" in out, out
    # `synth` got A4 (440 Hz; its count stays in CRC) and then the closing rest.
    assert link.ser.spi.core.engines[1].crc == music.synth_word(69) & music.X_MAX


# ---------------------------------------------------------------- any board, any OS

def test_clock_query_old_bitstream(link):
    """A bitstream without the 'C' command: no reply, no warning, 50 MHz assumed."""
    assert link.clock_hz() is None
    rc, out = run(["check"], link)
    assert rc == 0 and "MHz" not in out


def test_clock_query_and_warning(capsys):
    link = fpga.SerialLink(ser=FakeBridge(clk_hz=25_000_000))
    assert link.clock_hz() == 25_000_000
    rc, out = run(["check"], link)
    assert rc == 0
    assert "Chronium clocked at 25.000 MHz" in out
    assert out.strip().splitlines()[-1].startswith("Chronium found: chip ID 0x5045")
    err = capsys.readouterr().err
    assert "warning" in err and "0.50 times" in err and "57,600" in err


def test_clock_warning_levels():
    assert fpga.clock_warning(None) is None
    assert fpga.clock_warning(50_000_000) is None
    near = fpga.clock_warning(50_142_857)            # Tang Nano 20K's PLL
    assert near and "+0.29 %" in near and "Ethernet" in near
    far = fpga.clock_warning(27_000_000)
    assert far and "0.54 times" in far


def test_bridge_clock_reply_after_identify():
    """'C' then 'I' on the same link: the replies stay in order."""
    link = fpga.SerialLink(ser=FakeBridge(clk_hz=50_000_000))
    assert link.clock_hz() == 50_000_000
    assert link.identify() == b"PEMU"


class Port:
    """A stand-in for pyserial's ListPortInfo."""

    def __init__(self, device, vid=None, pid=None, location=None, serial_number=None,
                 description=""):
        self.device, self.vid, self.pid = device, vid, pid
        self.location, self.serial_number, self.description = location, serial_number, description


def no_probe(dev, baud):
    raise AssertionError("no probe expected")


def test_find_port_basys3_linux():
    ports = [Port("/dev/ttyS0"),
             Port("/dev/ttyUSB0", 0x0403, 0x6010, "1-2:1.0"),
             Port("/dev/ttyUSB1", 0x0403, 0x6010, "1-2:1.1")]
    assert fpga.find_port(ports=ports, probe=no_probe) == "/dev/ttyUSB1"
    assert fpga.classify_port(ports[1])[0] == 0          # channel A is JTAG
    assert fpga.classify_port(ports[0])[0] == 0          # not USB


def test_find_port_basys3_macos():
    ports = [Port("/dev/cu.Bluetooth-Incoming-Port"),
             Port("/dev/cu.usbserial-210183A27BA70", 0x0403, 0x6010, "20-1"),
             Port("/dev/cu.usbserial-210183A27BA71", 0x0403, 0x6010, "20-1")]
    assert fpga.find_port(ports=ports, probe=no_probe) == "/dev/cu.usbserial-210183A27BA71"


def test_find_port_basys3_windows():
    ports = [Port("COM1"),
             Port("COM4", 0x0403, 0x6010, None, "210183A27BA7B")]
    assert fpga.find_port(ports=ports, probe=no_probe) == "COM4"


def test_find_port_single_channel_bridges():
    # ULX3S (FT231X) next to a phone's USB ACM port: the known chip wins
    ports = [Port("/dev/ttyACM0", 0x18D1, 0x4EE7, "1-3:1.0"),
             Port("/dev/ttyUSB0", 0x0403, 0x6015, "1-1:1.0")]
    assert fpga.find_port(ports=ports, probe=no_probe) == "/dev/ttyUSB0"
    # only an unknown USB serial port: still a candidate
    assert fpga.find_port(ports=ports[:1], probe=no_probe) == "/dev/ttyACM0"


def test_find_port_asks_tied_candidates():
    ports = [Port("COM3", 0x1A86, 0x7523), Port("COM5", 0x10C4, 0xEA60)]
    asked = []

    def probe(dev, baud):
        asked.append(dev)
        return dev == "COM5"
    assert fpga.find_port(ports=ports, probe=probe) == "COM5"
    assert asked == ["COM3", "COM5"]
    # nobody answers: the first one, and SerialLink reports the problem
    assert fpga.find_port(ports=ports, probe=lambda d, b: False) == "COM3"


def test_find_port_nothing_plugged_in():
    with pytest.raises(fpga.LinkError, match="--port COM3"):
        fpga.find_port(ports=[Port("/dev/ttyS0"), Port("COM1")], probe=no_probe)


def test_port_from_environment(monkeypatch):
    monkeypatch.setenv("PEMU_PORT", "COM7")
    args = fpga.build_parser().parse_args(["check"])
    assert args.port == "COM7"
    args = fpga.build_parser().parse_args(["--port", "/dev/ttyUSB1", "check"])
    assert args.port == "/dev/ttyUSB1"


def test_no_os_specific_code():
    """The host tool runs the same on Windows, macOS and Linux."""
    import inspect
    src = inspect.getsource(fpga)
    for bad in ("subprocess", "os.system", "glob.glob", "osascript", "termios", "fcntl",
                "winreg", "sys.platform"):
        assert bad not in src, bad


def test_sleep_waits_for_posted_writes():
    """sleep() must start only after the bridge has taken every posted write.
    On a real board the posted write that starts the engines can still be
    queued on the USB link; sleeping at once let the following stop write
    arrive right behind it (xray self on a Basys 3: every shot cut short)."""
    seen = []

    class Bridge(FakeBridge):
        def sleep(self, seconds):
            seen.append(lk._pending)
            super().sleep(seconds)

    lk = fpga.SerialLink(ser=Bridge())
    lk.transfer(bytes([0x00, 0x00, 0x12, 0x34]))     # a posted register write
    assert lk._pending
    lk.sleep(1e-3)
    assert seen == [0]
