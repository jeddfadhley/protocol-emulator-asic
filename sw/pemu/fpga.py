"""Talk to PEMU running on an FPGA board over a USB serial link.

The FPGA image (fpga/rtl, wrapped for a board in fpga/basys3, fpga/ulx3s,
fpga/tangnano20k, ...) puts a UART-to-SPI bridge in front of the unmodified
chip design. The board's USB cable (or any 3.3 V USB-serial adapter) carries
a 1,000,000 baud serial link, and this module speaks the bridge's byte
protocol:

    'S' len_hi len_lo <len bytes>   one SPI transaction; returns len bytes
    'R'                             reset PEMU; returns 'R'
    'I'                             returns b"PEMU"
    'C'                             returns PEMU's clock in Hz (4 bytes, MSB first)

Pure Python plus pyserial: the same on Windows, macOS and Linux. Pin names
below are the Basys 3's (the reference board); docs/fpga.md has the table
of PEMU pins for the other boards.

Command line (run from the sw/ directory):

    python3 -m pemu.fpga ports              list serial ports
    python3 -m pemu.fpga check              read the chip ID
    python3 -m pemu.fpga selftest           on-chip UART loopback test
    python3 -m pemu.fpga uart "Hello"       115200 8N1 text out of Pmod JB7
    python3 -m pemu.fpga peek 0x65 [count]  read registers
    python3 -m pemu.fpga poke 0x49 0x1234   write registers
    python3 -m pemu.fpga eth-selftest       10BASE-T on-chip loopback test
    python3 -m pemu.fpga eth-send "text"    broadcast a UDP packet (port 7777)
    python3 -m pemu.fpga eth-serve          answer ping/ARP/UDP echo as 192.168.7.2
    python3 -m pemu.fpga usb-selftest       USB send + sniff, on-chip
    python3 -m pemu.fpga replay-selftest    record a signal, replay it, record the replay
    python3 -m pemu.fpga bringup            every on-chip self-test in one go
    python3 -m pemu.fpga ir-learn           record a TV remote (IR receiver on JC1), replay
                                            it through an IR LED on JB1
    python3 -m pemu.fpga usb-sniff          decode USB low-speed traffic (e.g. a keyboard)
    python3 -m pemu.fpga usb-device         a USB device on JA9/JA10 that a PC enumerates
    python3 -m pemu.fpga usb-keyboard TEXT  a USB keyboard on JA9/JA10 that types TEXT
    python3 -m pemu.fpga lockstep           compare the board with the Python model, tick by tick
    python3 -m pemu.fpga vga [--emu] ["TEXT"] a picture on the Basys 3 VGA port (640x480)
    python3 -m pemu.fpga music              play a tune on a speaker on Pmod JA10
    python3 -m pemu.fpga music --song gut-genug --voices 2   two voices (JA10 + JA9)
    python3 -m pemu.fpga dac --song smooth-grooves   the sound card: every note, mixed by the
                                            PC, streamed as 1-bit audio to JA10 (RC filter)
    python3 -m pemu.fpga band               the three-engine band (Smooth Grooves) on ten pins,
                                            mixed by resistors into an amplifier
    python3 -m pemu.fpga midi               a MIDI keyboard on Pmod JC3 plays the speaker (chords too)
    python3 -m pemu.fpga xray self          the timing X-ray (also calibrate, ws2812, uart)
    python3 -m pemu.fpga bert               bit-error-rate test, on-chip loopback (--external:
                                            a wire from Pmod JB1 to JC1)
    python3 -m pemu.fpga wire               What is this wire? Records Pmod JC1 and names the
                                            protocol (--demo uart: no wiring)
    python3 -m pemu.fpga demo-all           the first hour with the board: every no-wiring
                                            check, one PASS/FAIL line each
    python3 -m pemu.fpga lab <signal>       one test signal, continuously, for an oscilloscope:
                                            uart-random, uart-text, spi, i2c, eth, echo
                                            (prints the pins to probe and the scope settings)

Auto-detection prefers an FPGA board's FTDI UART channel, then any known
USB-serial chip, then any USB serial port, and asks each tied candidate for
PEMU's 'I' reply. If it picks the wrong port, pass one explicitly:
    --port COM3                              (Windows)
    --port /dev/ttyUSB1  or  /dev/ttyACM0    (Linux)
    --port /dev/cu.usbserial-XXXX1           (macOS)
or set the environment variable PEMU_PORT. pyserial (python3 -m pip install
pyserial) is only needed to talk to real hardware.
"""

import argparse
import atexit
import os
import sys
import time

_BOARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board")
if _BOARD not in sys.path:
    sys.path.insert(0, _BOARD)

import pemu_board  # noqa: E402  (sw/board: the shared register-level driver)

BAUD = 1_000_000
# Bytes per 'S' command. The bridge (fpga/rtl/uart_spi_bridge.v) accepts up
# to 65,535, but its UART transmitter needs one clock more per byte than the
# receiver delivers at 1 Mbaud, so a long command builds a backlog in its two
# 16-byte FIFOs and loses bytes beyond about 1,500 (review 14 Dec, 3-hardware
# item 24). 1,024 keeps the backlog to about 2 bytes. Every driver call
# (Pemu.write bursts, ram_write's 32-word chunks) is far below it.
MAX_CHUNK = 1024
# batch=True (Round 6b): posted writes wait in the host and go to the port in
# one write() of at most this many bytes, instead of one USB transfer each;
# over pyftdi, replies are read without its serial layer's 10 ms sleep.
BATCH_BYTES = 1024
NOMINAL_HZ = 50_000_000      # PEMU's firmware and this tool assume a 50 MHz clock
FTDI_VID, FT2232_PID = 0x0403, 0x6010

# USB-serial chips found on FPGA boards and USB-serial cables:
# (vid, pid) -> (name, number of channels). On a dual or quad FTDI chip,
# channel A (interface 0) is usually JTAG for programming and channel B
# (interface 1) the UART: Digilent Basys 3 / Arty / Nexys / Cmod, Sipeed
# Tang Nano 20K (its BL616 presents itself as an FT2232), and many others.
USB_SERIAL = {
    (0x0403, 0x6010): ("FTDI FT2232", 2),
    (0x0403, 0x6011): ("FTDI FT4232", 4),
    (0x0403, 0x6014): ("FTDI FT232H", 1),
    (0x0403, 0x6015): ("FTDI FT231X", 1),      # ULX3S
    (0x0403, 0x6001): ("FTDI FT232R", 1),
    (0x10C4, 0xEA60): ("Silicon Labs CP210x", 1),
    (0x1A86, 0x7523): ("WCH CH340", 1),
    (0x1A86, 0x55D4): ("WCH CH9102", 1),
    (0x067B, 0x2303): ("Prolific PL2303", 1),
    (0x359F, 0x3101): ("Sipeed BL616 debugger", 2),
}


class LinkError(RuntimeError):
    pass


def _serial():
    try:
        import serial
        import serial.tools.list_ports  # noqa: F401
    except ImportError:
        raise LinkError("pyserial is not installed: run  python3 -m pip install pyserial") from None
    return serial


def _interface(p):
    """USB interface number of a port (0 = channel A, 1 = channel B), or None.

    pyserial's `location` ends in ":<config>.<interface>" on Linux and
    Windows ("1-2:1.1", "1-2:x.1"). On macOS it has no interface, but the
    FTDI driver names a dual chip's ports after the serial number plus the
    channel ("/dev/cu.usbserial-210183A27BA70" and "...A71"). On Windows,
    FTDI's driver adds the channel letter to the serial number
    ("210183A27BA7B")."""
    loc = getattr(p, "location", None) or ""
    if ":" in loc:
        tail = loc.rsplit(":", 1)[1]
        if "." in tail and tail.rsplit(".", 1)[1].isdigit():
            return int(tail.rsplit(".", 1)[1])
    dev = p.device or ""
    if "usbserial-" in dev and dev[-1:].isdigit():
        return int(dev[-1])
    sn = getattr(p, "serial_number", None) or ""
    windows_ftdi = getattr(p, "vid", None) == FTDI_VID and dev.upper().startswith("COM")
    if windows_ftdi and sn and sn[-1] in "AB":
        return "AB".index(sn[-1])
    return None


def classify_port(p):
    """(score, label) for a pyserial ListPortInfo: how likely it is that
    PEMU's FPGA board is on the other end.

    3  channel B of a dual/quad FTDI chip (the usual FPGA-board UART)
    2  a known USB-serial chip (FT231X, CP210x, CH340, ...), or a dual FTDI
       chip whose channel can't be told
    1  some other USB serial port (USB CDC ACM, unknown chips)
    0  not a candidate: channel A of a dual FTDI chip (JTAG), Bluetooth and
       built-in ports, ports with no USB IDs
    """
    vid, pid = getattr(p, "vid", None), getattr(p, "pid", None)
    if vid is None:
        return 0, ""
    name, channels = USB_SERIAL.get((vid, pid), (None, 1))
    if name is None:
        return 1, "USB serial"
    if channels == 1:
        return 2, name
    iface = _interface(p)
    if iface is None:
        return 2, f"{name}, channel unknown"
    if iface == 0:
        return 0, f"{name} channel A (JTAG, not the UART)"
    return 3, f"{name} channel {'ABCD'[iface] if iface < 4 else iface}: FPGA board UART"


def list_ports():
    """[(device, description, label)] for every serial port; `label` is
    non-empty for ports that could be the FPGA board (see classify_port)."""
    _serial()
    from serial.tools import list_ports as lp
    out = []
    for p in sorted(lp.comports(), key=lambda p: p.device):
        score, label = classify_port(p)
        out.append((p.device, p.description or "", label if score else ""))
    return out


def _probe(port, baud, timeout=0.3):
    """True if the PEMU bridge answers 'I' on this port."""
    serial = _serial()
    try:
        with serial.Serial(port, baud, timeout=timeout) as ser:
            ser.reset_input_buffer()
            ser.write(b"I")
            return ser.read(4) == b"PEMU"
    except (OSError, serial.SerialException):
        return False


def find_port(baud=BAUD, ports=None, probe=_probe):
    """The serial port PEMU's FPGA board is most likely on.

    Prefers channel B of a dual FTDI chip (Basys 3 and most Digilent boards,
    Tang Nano 20K), then any known USB-serial chip, then any USB serial
    port. If several ports tie, each is asked for PEMU's 'I' reply and the
    first that answers wins. `ports` (pyserial ListPortInfo objects) and
    `probe` are for tests."""
    if ports is None:
        _serial()
        from serial.tools import list_ports as lp
        ports = lp.comports()
    ranked = sorted(((classify_port(p)[0], p.device) for p in ports), key=lambda t: (-t[0], t[1]))
    ranked = [(score, dev) for score, dev in ranked if score > 0]
    if not ranked:
        raise LinkError("no USB serial port found: is the board plugged in (with a data "
                        "cable) and switched on? Run  python3 -m pemu.fpga ports  to see "
                        "every port, then pass one with --port (e.g. --port COM3, "
                        "--port /dev/ttyUSB1, --port /dev/cu.usbserial-XXXX1)")
    best = [dev for score, dev in ranked if score == ranked[0][0]]
    if len(best) > 1:
        for dev in best:
            if probe(dev, baud):
                return dev
    return best[0]


class SerialLink:
    """PEMU's SPI host port, reached through the FPGA's UART bridge.

    transfer(data) runs one SPI transaction (CS low for the whole of data)
    and returns the bytes read back, so it plugs straight into
    pemu_board.Pemu. Pass `ser` to use an already open serial-like object
    (anything with write(), read(n) and reset_input_buffer()).
    """

    def __init__(self, port=None, baud=BAUD, ser=None, timeout=1.0, batch=False):
        own = ser is None
        if own:
            serial = _serial()
            port = port or os.environ.get("PEMU_PORT") or find_port(baud)
            ser = serial.Serial(port, baud, timeout=timeout)
        self.ser = ser
        self.port = port
        self._pending = 0    # reply bytes of posted writes not yet read
        # batch: posted writes are held here and handed to the port together,
        # just before the next read, wait, reset or close (or at BATCH_BYTES).
        # The bytes and their order on the wire are the same as without it.
        self._batch = bool(batch)
        self._out = bytearray()
        self._closed = False
        if own:
            # A program that ends without close() (audio_shield board amp,
            # any script) must still deliver its posted writes: pyserial opens
            # the port non-blocking, and on macOS (BSD ttylclose) closing a
            # non-blocking tty throws away every byte still queued for the
            # USB chip, so the last writes (usually the one that starts the
            # engines) never reach the board. The strong reference also keeps
            # the port from being closed by garbage collection first.
            atexit.register(self._close_at_exit)
        self._sync()

    def _flush(self):
        """Hand held posted writes (batch) to the port."""
        if self._out:
            out, self._out = bytes(self._out), bytearray()
            self.ser.write(out)

    def _drain(self):
        """Collect the replies of posted writes (their content is unused)."""
        self._flush()
        if self._pending:
            n, self._pending = self._pending, 0
            self._read(n)

    def _read(self, n):
        data = bytearray()
        # batch (Round 6b), over pyftdi: read from the FTDI device itself.
        # pyftdi 0.57.2's serial read() sleeps 10 ms whenever one USB poll
        # finds no byte, which happens when replies are still on the wire
        # (Round 7d: about one 10 ms stall per scenario). read_data() returns
        # after one poll, 1 ms at latency timer 1, so this loop only polls.
        fast = getattr(getattr(self.ser, "udev", None), "read_data", None) if self._batch else None
        if fast:
            wait = getattr(self.ser, "timeout", None) or 1.0
            deadline = time.monotonic() + wait
            while len(data) < n:
                chunk = fast(n - len(data))
                if chunk:
                    data += chunk
                    deadline = time.monotonic() + wait
                elif time.monotonic() > deadline:
                    raise LinkError(f"timeout: expected {n} bytes from the FPGA, got {len(data)}")
            return bytes(data)
        while len(data) < n:
            chunk = self.ser.read(n - len(data))
            if not chunk:
                raise LinkError(f"timeout: expected {n} bytes from the FPGA, got {len(data)}")
            data += chunk
        return bytes(data)

    def _sync(self):
        """Make sure the bridge is idle and answering."""
        self.ser.reset_input_buffer()
        try:
            self.identify()
            return
        except LinkError:
            pass
        # The bridge may be half way through a transaction left by a crashed
        # program: it gives up after 0.5 s of silence.
        time.sleep(0.6)
        self.ser.reset_input_buffer()
        self.identify()

    def identify(self):
        """Check that the PEMU FPGA image is answering; returns b'PEMU'."""
        self._drain()
        self.ser.write(b"I")
        reply = self._read(4)
        if reply != b"PEMU":
            raise LinkError(f"unexpected reply {reply!r} to 'I': is the PEMU bitstream loaded?")
        return reply

    def clock_hz(self):
        """PEMU's clock frequency on this board, from the bridge's 'C' reply
        (4 bytes, most significant first). None if the bitstream is older
        than the 'C' command, which it then ignores."""
        if hasattr(self, "_clock_hz"):
            return self._clock_hz
        self._drain()
        old = getattr(self.ser, "timeout", None)
        if old is not None:
            self.ser.timeout = min(old, 0.3)
        try:
            self.ser.write(b"C")
            data = bytearray()
            while len(data) < 4:
                chunk = self.ser.read(4 - len(data))
                if not chunk:
                    break
                data += chunk
        finally:
            if old is not None:
                self.ser.timeout = old
        if not data:
            self._clock_hz = None
        elif len(data) == 4:
            self._clock_hz = int.from_bytes(data, "big")
        else:
            raise LinkError(f"short reply {bytes(data)!r} to 'C'")
        return self._clock_hz

    def reset(self):
        """Pulse PEMU's reset (all registers back to their reset values)."""
        self._drain()
        self.ser.write(b"R")
        if self._read(1) != b"R":
            raise LinkError("bad reply to reset")

    def transfer(self, data):
        data = bytes(data)
        if not 1 <= len(data) <= MAX_CHUNK:
            raise ValueError("an SPI transaction must be 1..%d bytes" % MAX_CHUNK)
        frame = b"S" + len(data).to_bytes(2, "big") + data
        if self._batch:
            self._out += frame
            if data[0] & 0x80 or len(self._out) >= BATCH_BYTES:
                self._flush()
        else:
            self.ser.write(frame)
        if not data[0] & 0x80:
            # A register write: its reply carries nothing, so don't wait for
            # it (each USB round trip costs milliseconds). The bridge keeps
            # the order, and the reply bytes are collected before the next
            # read.
            self._pending += len(data)
            # Drain at 2048 pending reply bytes (Round 7c, 14 Dec). The Basys 3's
            # FT2232HQ holds about 4 KB for the host; over pyftdi nothing reads
            # it until we do, and at 4096 one byte overflowed (4097 of 4098).
            if self._pending > 2048:
                self._drain()
            return bytearray(len(data))
        self._drain()
        return bytearray(self._read(len(data)))

    def sleep(self, seconds):
        """Let PEMU run for a while. (A test stand-in for the serial port
        can provide sleep() and clock() of its own: the model's time.)

        The wait starts once the bridge has taken every posted write:
        otherwise a posted write that starts the engines can still be in
        the USB/serial queue when the wait ends, so the engines run for
        far less than `seconds` (on a Basys 3 this cut every `xray self`
        shot short, and the stop write arrived right behind the start)."""
        self._drain()
        hook = getattr(self.ser, "sleep", None)
        (hook or time.sleep)(seconds)

    def clock(self):
        """Seconds, for measuring how long PEMU has been running."""
        hook = getattr(self.ser, "clock", None)
        return hook() if hook else time.monotonic()

    def close(self):
        """Wait for the bridge to take every posted write, then close. Closing
        the port with writes still in flight drops them: a demo that ends
        with posted writes (vga, music: the last one starts the engines)
        would leave the engines stopped. Safe to call twice; a SerialLink
        that opened its own port is also closed this way when Python exits."""
        if self._closed:
            return
        self._closed = True
        atexit.unregister(self._close_at_exit)
        try:
            self._drain()
            flush = getattr(self.ser, "flush", None)   # pyserial: wait until sent
            if flush:
                flush()
        finally:
            self.ser.close()

    def _close_at_exit(self):
        try:
            self.close()
        except Exception as e:      # noqa: BLE001  (exiting anyway: say why)
            print(f"warning: closing {self.port}: {e}; the last writes may not have "
                  "reached the board", file=sys.stderr)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# ---------------------------------------------------------------- CLI

def _int(s):
    return int(s, 0)


def clock_warning(hz):
    """A warning (or None) for Chronium clocked at hz instead of 50 MHz."""
    if hz is None or abs(hz - NOMINAL_HZ) <= NOMINAL_HZ * 1e-4:
        return None
    ratio = hz / NOMINAL_HZ
    if abs(ratio - 1) <= 0.003:
        return (f"Chronium is clocked at {hz / 1e6:.3f} MHz on this board "
                f"({(ratio - 1) * 100:+.2f} %): "
                "every protocol is that much off speed. Fine for UART, I2C, SPI, USB, VGA and "
                "music; Ethernet asks for 0.01 %, so some receivers may reject it.")
    return (f"Chronium is clocked at {hz / 1e6:.3f} MHz on this board, not 50 MHz: every protocol "
            f"runs at {ratio:.2f} times its normal speed (UART 115200 baud becomes "
            f"{115200 * ratio:,.0f}). Ethernet, USB, VGA and the music pitch will not work; the "
            "on-chip self-tests still pass.")


def cmd_ports(args, out):
    ports = list_ports()
    if not ports:
        print("no serial ports found", file=out)
    for dev, desc, label in ports:
        print(f"{dev:40s} {desc}{'   <- ' + label if label else ''}", file=out)
    try:
        print(f"auto-detect picks: {find_port(args.baud)}", file=out)
    except LinkError:
        print("auto-detect finds no candidate: use --port", file=out)
    return 0


def cmd_check(args, out):
    link = args.open_link()
    chip = pemu_board.Pemu(link)
    chip.check()
    clock = getattr(link, "clock_hz", lambda: None)()
    if clock is not None:
        print(f"FPGA bridge: Chronium clocked at {clock / 1e6:.3f} MHz", file=out)
    print(f"Chronium found: chip ID {chip.read(pemu_board.A_ID):#06x}, "
          f"version {chip.read(pemu_board.A_VERSION)}", file=out)
    return 0


def cmd_selftest(args, out):
    link = args.open_link()
    link.reset()
    old, sys.stdout = sys.stdout, out
    try:
        ok = pemu_board.selftest(link)
    finally:
        sys.stdout = old
    return 0 if ok else 1


def cmd_uart(args, out):
    link = args.open_link()
    chip = pemu_board.Pemu(link)
    chip.check()
    text = args.text.encode().decode("unicode_escape")   # allow "\r\n"
    chip.uart_print(text)
    print(f"sent {len(text)} characters at 115200 8N1 on PEMU pin 12 "
          f"(uo_out[4], Pmod JB7)", file=out)
    return 0


def cmd_peek(args, out):
    chip = pemu_board.Pemu(args.open_link())
    words = chip.read(args.addr, args.count)
    if args.count == 1:
        words = [words]
    step = 0 if 0x40 <= args.addr < 0x60 and args.addr & 15 == 15 else 1
    for i, w in enumerate(words):
        print(f"{(args.addr + i * step) & 0x7F:#04x}: {w:#06x}", file=out)
    return 0


def cmd_poke(args, out):
    chip = pemu_board.Pemu(args.open_link())
    chip.write(args.addr, *args.values)
    print(f"wrote {len(args.values)} word(s) at {args.addr:#04x}", file=out)
    return 0


def cmd_eth_selftest(args, out):
    link = args.open_link()
    link.reset()
    old, sys.stdout = sys.stdout, out
    try:
        ok = pemu_board.eth_selftest(link)
    finally:
        sys.stdout = old
    return 0 if ok else 1


def cmd_replay_selftest(args, out):
    link = args.open_link()
    link.reset()
    old, sys.stdout = sys.stdout, out
    try:
        ok = pemu_board.replay_selftest(link)
    finally:
        sys.stdout = old
    return 0 if ok else 1


def cmd_bringup(args, out):
    link = args.open_link()
    link.reset()
    old, sys.stdout = sys.stdout, out
    try:
        res = pemu_board.bringup(link)
    finally:
        sys.stdout = old
    return 0 if all(res[None].values()) else 1


def cmd_usb_selftest(args, out):
    link = args.open_link()
    link.reset()
    old, sys.stdout = sys.stdout, out
    try:
        ok = pemu_board.usb_selftest(link)
    finally:
        sys.stdout = old
    return 0 if ok else 1


def cmd_eth_send(args, out):
    eth = pemu_board.eth
    chip = pemu_board.Pemu(args.open_link())
    chip.check()
    chip.eth_start()
    text = args.text.encode().decode("unicode_escape").encode()
    for i in range(args.count):
        chip.eth_send(eth.udp_frame(text, src_ip=_ip(args.ip)))
        if args.count > 1:
            time.sleep(args.interval)
    print(f"sent {args.count} UDP broadcast(s) to port 7777 from {args.ip} "
          f"({len(text)} bytes each)", file=out)
    return 0


def cmd_eth_serve(args, out):
    chip = pemu_board.Pemu(args.open_link())
    chip.check()
    chip.eth_start()
    print(f"Chronium is {args.ip} (MAC 02:50:45:4d:55:01). On the laptop: give the "
          f"Ethernet port a 192.168.7.x address, then  ping {args.ip}   (Ctrl-C to stop)",
          file=out)
    try:
        chip.eth_serve(ip=_ip(args.ip), frames=args.frames, polls=args.polls,
                       log=lambda m: print(m, file=out))
    except KeyboardInterrupt:
        pass
    return 0


def cmd_usb_sniff(args, out):
    usb = pemu_board.usb
    chip = pemu_board.Pemu(args.open_link())
    chip.check()
    chip.usb_sniff_start()
    print("Recording USB low speed: D+ on Pmod JC1, D- on JC2, GND to JC5. "
          "Ctrl-C to stop.", file=out)
    last_report, typed, shown = b"", "", 0
    polls = 0
    try:
        while args.polls is None or polls < args.polls:
            polls += 1
            for pkt, err in chip.usb_sniff_poll():
                if err:
                    print(f"  ! {err}", file=out)
                    continue
                pid = pkt[0] & 15
                is_data = pid in (usb.PID_DATA0, usb.PID_DATA1)
                if args.all or not (pid in (usb.PID_IN, usb.PID_NAK, usb.PID_ACK, 0x5)):
                    print(f"  {usb.describe(pkt)}", file=out)
                    shown += 1
                if is_data and len(pkt) == 11:          # 8-byte HID boot report
                    keys = usb.hid_keys(pkt[1:9], last_report)
                    last_report = pkt[1:9]
                    if keys:
                        typed += keys
                        print(f"  keys: {keys!r}   typed so far: {typed!r}", file=out)
            if args.packets is not None and shown >= args.packets:
                break
    except KeyboardInterrupt:
        pass
    return 0


def cmd_usb_device(args, out):
    """Chronium as a USB low-speed device (sw/programs/usb_ls_dev.pasm); this
    computer plays the RP2350's part: requests in, descriptor bytes out."""
    from . import usbdev
    link = args.open_link()
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    b = _Bench(chip)
    _run(usbdev.usb_dev_start(b))
    fw = usbdev.Rp2350(b)
    print("Chronium is a USB low-speed device: D- on Pmod JA9 (pin 6), D+ on JA10 (pin 7), "
          "GND to JA11; 1.5 kohm from D- to 3.3 V. Plug the cable into the PC now; "
          "Ctrl-C stops.", file=out)
    shown, polls = 0, 0
    try:
        while args.polls is None or polls < args.polls:
            polls += 1
            _run(fw.poll())
            for req in fw.requests[shown:]:
                print(f"  {usbdev.describe_request(req)}", file=out)
            shown = len(fw.requests)
    except KeyboardInterrupt:
        pass
    print(f"{shown} requests; device address {fw.addr}", file=out)
    return 0


def cmd_usb_keyboard(args, out):
    """Chronium as a USB low-speed HID keyboard (sw/programs/usb_ls_hid.pasm);
    this computer plays the RP2350's part and, once the PC has configured
    the keyboard and --delay seconds have passed, types the text. The run is
    written as a witness folder (sw/pemu/witness.py; --out, default
    test/board/<date>-usb-keyboard)."""
    import shlex
    from . import devbus, usbhid
    link = args.open_link()
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    ev = devbus.Evidence("usb_keyboard", out, [], args.out, args.bit,
                         "Chronium as a USB low-speed keyboard typing to a PC",
                         "the PC's USB port: D- on Pmod JA9 (pin 6), D+ on JA10 (pin 7), GND on JA11, "
                         "1.5 kohm from D- to 3.3 V; no logic analyser")
    text = " ".join(args.text)
    ev.data["command"] = ("python3 -m pemu.fpga usb-keyboard " + " ".join(shlex.quote(t) for t in args.text)
                          + f" --delay {args.delay:g}" + (f" --polls {args.polls}" if args.polls else ""))
    ev.board(link, chip)
    b = _Bench(chip)
    _run(usbhid.usb_hid_start(b))
    fw = usbhid.HidKeyboard(b)
    ev.log("Chronium is a USB keyboard: D- on Pmod JA9 (pin 6), D+ on JA10 (pin 7), "
           "GND to JA11; 1.5 kohm from D- to 3.3 V. Plug the cable into the PC now; "
           "Ctrl-C stops.")
    shown, polls, t_cfg, typing = 0, 0, None, False
    try:
        while args.polls is None or polls < args.polls:
            polls += 1
            _run(fw.poll())
            for req in fw.requests[shown:]:
                ev.log(f"  {usbhid.describe_request(req)}")
            shown = len(fw.requests)
            if fw.configured and t_cfg is None:
                t_cfg = time.monotonic()
                ev.log(f"configured; typing in {args.delay:g} s: click into the window "
                       "that should receive the text")
            if t_cfg is not None and not typing and time.monotonic() - t_cfg >= args.delay:
                fw.type(text)
                typing = True
            if typing and not fw.reports:
                ev.log(f"typed {text!r}: {len(fw.sent)} reports taken by the PC, "
                       f"{fw.cancels} taken back for a SETUP; LEDs {fw.leds}")
                break
    except KeyboardInterrupt:
        pass
    ev.log(f"{shown} requests; device address {fw.addr}")
    ok = typing and not fw.reports
    ev.limit("key reports the PC did not take", 0, 0, "",
             "every report must be read by the PC's interrupt IN polls", ["result", "reports_left"])
    ev.limit("USB address set by the PC", 1, 127, "", "USB 2.0 specification 9.4.6: SET_ADDRESS 1 to 127",
             ["result", "address"])
    ev.limit("key reports taken by the PC", None, None, "", "informational", ["result", "reports_sent"])
    ev.save(result={"go": bool(ok), "text": text, "typed": typing, "reports_sent": len(fw.sent),
                    "reports_left": len(fw.reports), "cancels": fw.cancels,
                    "leds": fw.leds.hex() if isinstance(fw.leds, (bytes, bytearray)) else fw.leds,
                    "address": fw.addr, "configured": bool(fw.configured), "polls": polls},
            requests=[usbhid.describe_request(r) for r in fw.requests])
    return 0 if ok else 1


def _ip(s):
    parts = tuple(int(p) for p in s.split("."))
    if len(parts) != 4 or not all(0 <= p < 256 for p in parts):
        raise argparse.ArgumentTypeError(f"bad IPv4 address {s!r}")
    return parts


def cmd_lockstep(args, out):
    from . import hwcheck
    link = args.open_link()
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    try:
        n, retries = hwcheck.run(chip, seed=args.seed, programs=args.programs,
                                 ticks=args.ticks, reset=lambda: _relink(link),
                                 link_errors=(LinkError,),
                                 log=lambda s: print(s, file=out, flush=True))
    except AssertionError as e:
        print(f"Chronium lockstep FAILED: {e}", file=out)
        return 1
    note = f" ({retries} program(s) rerun after a lost USB reply)" if retries else ""
    print(f"Chronium lockstep PASSED: {n} ticks, every register equal to the model{note}",
          file=out)
    return 0


class _Bench:
    """The async bench interface of sw/pemu/hostapi.py over the board, so the
    demo setup code in vga.py and music.py runs here unchanged."""

    def __init__(self, chip):
        from .hostapi import HostApi
        self.chip = chip
        for name in ("apply", "setup", "start", "push", "send", "drain", "status", "pop",
                     "ram_write", "ram_read", "dma", "dma_wide", "banked", "flag_set", "flag_clr"):
            setattr(self, name, getattr(HostApi, name).__get__(self))

    bank = 0
    WORDS = (MAX_CHUNK - 1) // 2   # words per SPI transaction (MAX_CHUNK bytes)

    def _pieces(self, addr, n):
        """Split an n-word burst at addr into transactions of at most WORDS
        words: the address stays on a streaming port, else moves on."""
        from .model import is_port
        step = 0 if is_port(addr, self.bank) else 1
        for i in range(0, n, self.WORDS):
            yield (addr + step * i) & 0x7F, i, min(self.WORDS, n - i)

    async def write(self, addr, value):
        self.chip.write(addr, value)
        if addr == 0x78:            # BANK: which addresses are ports
            self.bank = value

    async def read(self, addr, pop=True):
        return self.chip.read(addr)

    async def write_burst(self, addr, values):
        values = list(values)
        for a, i, k in self._pieces(addr, len(values)):
            self.chip.write(a, *values[i:i + k])
        if addr == 0x78 and values:
            self.bank = values[0]

    async def read_burst(self, addr, n):
        out = []
        for a, i, k in self._pieces(addr, n):
            words = self.chip.read(a, k)
            out += words if k > 1 else [words]
        return out

    async def run(self, n):
        time.sleep(n / 50e6)


def _run(coro):
    import asyncio
    return asyncio.run(coro)


def cmd_vga(args, out):
    from . import vga
    from .scenarios import program
    link = args.open_link()
    link.reset()                      # clear flags and engines left by other demos
    chip = pemu_board.Pemu(link)
    chip.check()
    try:
        if not args.text:
            img = vga.demo_picture()
        elif args.emu:
            img = vga.emu_picture(args.text)
        else:
            img = vga.text_picture(args.text)
    except ValueError as e:
        print(f"error: {e}", file=out)
        return 2
    _run(vga.setup(_Bench(chip), vga.picture(img), program("vga_sync"),
                   program("vga_pixels")))
    for row in img[::2]:
        print("".join("#" if a or b else " " for a, b in zip(row[::2], row[1::2])), file=out)
    print("VGA running: 640x480 at 60 Hz on the Basys 3 VGA port (and Pmod JA, "
          "TinyVGA order)", file=out)
    return 0


def cmd_load(args, out):
    """Reset the chip and send a list of host register writes, [[addr, value],
    ...] in JSON (a list, or an object with a "writes" list): the form a
    video design's writes() gives, so a design rendered on the PC runs
    unchanged on the board."""
    import json
    with open(args.file) as f:
        data = json.load(f)
    writes = data["writes"] if isinstance(data, dict) else data
    link = args.open_link()
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    for addr, value in writes:
        chip.write(addr, value)
    print(f"sent {len(writes)} writes from {os.path.basename(args.file)}", file=out)
    return 0


IR_DIV = 657          # 13.16 us ticks: half a 38 kHz carrier period at 50 MHz


def cmd_ir_learn(args, out, wait=input):
    """A learning remote: engine 0 records an IR receiver module's output
    (TSOP38238 on Pmod JC1 = ui_in[1]) into the packet RAM; engine 1 then
    replays it with the 38 kHz carrier on Pmod JB1 (uo_out[0], an IR LED
    through a transistor). The host never reads the recording."""
    from .host import EngineConfig, setup_writes
    from .model import A_CTRL, A_DMA0, A_DMA1, A_PIN_CLR, dma_word
    from .scenarios import program
    link = args.open_link()
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    chip.write(A_CTRL, 0)
    rec = EngineConfig(clkdiv=IR_DIV, in_base=9, autopush=True, push_thresh=16)
    for a, v in setup_writes(0, program("record"), 0, rec):
        chip.write(a, v)
    chip.write(A_DMA0, dma_word(0, 127, True))
    chip.write(A_CTRL, 1 | 1 << 4)
    print("Recording: point the remote at the receiver on JC1 and press one button.", file=out)
    last, since = -1, time.time()
    while True:
        now = chip.read(A_DMA0) & 127
        if now != last:
            last, since = now, time.time()
        elif now > 2 and time.time() - since > 0.3:
            break
        time.sleep(0.01)
    chip.write(A_CTRL, 0)
    print(f"Recorded {last - 1} edges ({last} words of the packet RAM).", file=out)
    play = EngineConfig(clkdiv=IR_DIV, side_base=8, out_right=True)
    for a, v in setup_writes(1, program("replay_ir"), 0, play):
        chip.write(a, v)
    chip.write(A_PIN_CLR, 1 << 8)
    try:
        while True:
            wait("Press Enter to send it (Ctrl-C to stop) ")
            chip.write(A_DMA1, dma_word(0, last, False))
            chip.write(A_CTRL, 2 | 2 << 4)
    except (KeyboardInterrupt, EOFError):
        pass
    return 0


def cmd_music(args, out):
    from . import arrange, music, songs
    from .scenarios import program
    link = args.open_link()
    link.reset()                      # clear flags and engines left by other demos
    chip = pemu_board.Pemu(link)
    chip.check()
    if args.song == "ode-to-joy":
        if args.voices != 1:
            print("Ode to Joy is a one-voice tune", file=out)
            return 2
        bpm = args.bpm or 120
        words = music.song_words(music.ODE_TO_JOY)
        step = music.step_crc(30 / bpm)               # a step is an 8th note
        title, tone_cfg = "Ode to Joy", None
    else:
        song = songs.SONGS[args.song]
        bpm = args.bpm or song["bpm"]
        title = f"{song['title']} (my own composition)"
        song = dict(song, bpm=bpm)
        if args.voices == 2:
            return _music_voices(chip, song, title, out, args.arp)
        words, step_s, _, tk = arrange.song_box(song)
        step = music.step_crc(step_s)
        tone_cfg = music.tone_config(clkdiv=50 * tk - 1, gap=312 // tk)
    _run(music.music_box(_Bench(chip), words, program("tone"), program("conductor"),
                         tone_cfg=tone_cfg, conductor_cfg=music.conductor_config(step=step)))
    print(f"playing {title} ({len(words) - 1} notes at {bpm:g} bpm) from the packet "
          "RAM, with no help from the PC: speaker on PEMU pin 7 (Pmod JA10)", file=out)
    return 0


def _music_voices(chip, song, title, out, arp=False):
    """Two voices, played by the PC: the melody on PEMU pin 7, the bass on
    pin 6 (with `arp`, the rest of each chord as a fast arpeggio)."""
    from . import arrange, music
    bench = _Bench(chip)
    tk = arrange.song_tick_us(song)
    _run(music.voices_start(bench, 2, clkdiv=50 * tk - 1,
                            gaps=[g // tk for g in music.VOICE_GAPS]))
    events = arrange.song_events(song, 2, arp=arp)
    print(f"playing {title} at {song['bpm']:g} bpm on two voices, sent by the PC: melody on "
          f"PEMU pin 7 (Pmod JA10), {'chords' if arp else 'bass'} on pin 6 (JA9); join them "
          "through 1 kOhm each",
          file=out, flush=True)
    start = time.monotonic()
    try:
        for t, v, note in events:
            wait = start + t / 1e6 - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            while not _run(music.voice_play(bench, v, note, tick_s=tk * 1e-6)):
                pass
    except KeyboardInterrupt:
        for v in range(2):
            while not _run(music.voice_play(bench, v, None, tick_s=tk * 1e-6)):
                pass
    return 0


def cmd_dac(args, out):
    """The sound card: the PC mixes every note and streams a 1-bit signal."""
    from . import dac, songs
    link = args.open_link()
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    clk = link.clock_hz() or dac.CLK_HZ
    baud = getattr(link.ser, "baudrate", BAUD)
    clkdiv = args.clkdiv
    if clkdiv is None:                  # the fastest stream the wire can carry, with 2% to spare
        clkdiv = 0
        while dac.bytes_per_second(clkdiv, clk) > 0.98 * baud / 10:
            clkdiv += 1
    if args.song.endswith((".mid", ".midi")):
        perf, title = dac.performance(args.song), os.path.basename(args.song)
    else:
        song = songs.SONGS[args.song]
        title = song["title"]
        mid = os.path.join(_BOARD, "songs", args.song + ".mid")
        perf = dac.performance(mid) if os.path.exists(mid) else dac.song_performance(song)
    print(f"mixing {title}: {len(perf)} notes, every one of them ...", file=out, flush=True)
    words, _, rate = dac.render(perf, clkdiv, clk)
    print(f"streaming {len(words) * 2 / 1e6:.2f} MB at {rate / 1e3:.2f} kbit/s "
          f"({dac.bytes_per_second(clkdiv, clk) / (baud / 10):.1%} of the link) to PEMU pin 7 "
          "(Pmod JA10): through 1 kOhm, with 10 nF to ground, to the amplifier", file=out,
          flush=True)
    low = dac.play_bridge(link, words, clkdiv)
    print("done" + ("" if low > 4 else f" (the ring ran low: {low:.0f} words)"), file=out)
    return 0


def band_plan(song):
    """The band's plan for `song`: smooth-grooves (the five part files in
    sw/board/songs/smooth-grooves-band) or a .mid file (midi2pemu --band's
    track roles). -> (plan, title)."""
    import midi2pemu
    if song.endswith((".mid", ".midi")):
        plan, _ = midi2pemu.band_plan(midi2pemu.read_midi_band(song))
        return plan, os.path.basename(song)
    d = os.path.join(_BOARD, "songs", song + "-band")
    f = lambda n: os.path.join(d, n)        # noqa: E731
    plan, _ = midi2pemu.band_plan_parts(bass=f("bass.mid"), chords=f("chords.mid"), drums=f("drums.mid"),
                                        melody=f("trumpet.mid"), counter=f("sax.mid"))
    return plan, "Smooth Grooves (my own composition)"


def cmd_band(args, out):
    """The three-engine band live: chords on engine 0, bass/melody/counter-
    melody on engine 1 (both `edges`, fed from the packet RAM by DMA, the PC
    keeping the two rings topped up), drums on engine 2 (`drums`)."""
    from . import band
    band.VOLUME = max(0.02, min(1.0, getattr(args, "volume", 1.0)))
    plan, title = band_plan(args.song)
    link = args.open_link()
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    clk = link.clock_hz() or NOMINAL_HZ
    clkdiv = max(0, round(clk / 1e6) - 1)          # 1 us ticks: the plan is in microseconds
    baud = getattr(link.ser, "baudrate", None) or args.baud
    bud = band.link_budget(plan, baud)
    print(band.wiring_text(), file=out)
    print(f"playing {title}, {plan['end_us'] / 1e6:.1f} s: {bud['avg'] / 1e3:.1f} kB/s on average, "
          f"{bud['peak'] / 1e3:.1f} kB/s at the busiest 50 ms ({bud['peak_share']:.0%} of the "
          f"{baud:,} baud link); the PC must come back every {bud['deadline_us'] / 1e3:.0f} ms "
          f"at most (it polls every {args.poll_ms:g} ms)", file=out, flush=True)
    st = band.play_link(link, plan, clkdiv, poll_s=args.poll_ms / 1000, out=out)
    if st["interrupted"]:
        print("stopped: engines off, all pins low", file=out)
        return 0
    low = min(st["min_words_left"])
    print(f"done: {st['visits']} visits, longest gap {st['longest_gap_us'] / 1e3:.0f} ms, "
          f"fewest words left in a ring {low} of {band.HALF_RING}"
          + (f"; WARNING: {st['underruns']} underrun(s), the sound glitched" if st["underruns"] else
             ", no underrun"), file=out)
    return 1 if st["underruns"] else 0


def cmd_midi(args, out):
    from . import music
    from .scenarios import program
    link = args.open_link()
    link.reset()                      # clear flags and engines left by other demos
    chip = pemu_board.Pemu(link)
    chip.check()
    bench = _Bench(chip)
    _run(music.midi_synth_start(bench, program("synth"), program("uart_rx")))
    parser, arp = music.MidiParser(), music.Arpeggiator(step_s=args.arp_ms / 1000)
    print("MIDI synth: MIDI in on PEMU pin 11 (Pmod JC3), speaker on pin 7 (Pmod JA10). "
          "Hold several keys for a chord. Ctrl-C to stop.", file=out, flush=True)
    polls, sent = 0, None
    try:
        while args.polls is None or polls < args.polls:
            polls += 1
            level = (chip.status(0) >> 8) & 7
            changed = False
            for _ in range(level):
                for ev in parser.feed(chip.read(pemu_board.engine_base(0) + pemu_board.R_FIFO)):
                    arp.update(ev, time.monotonic())
                    changed = True
            if changed:
                keys = " ".join(music.note_name(n) for n in sorted(arp.held))
                print(f"playing {keys}" if keys else "quiet", file=out, flush=True)
            note = arp.note(time.monotonic())
            if note != sent and _run(music.midi_synth_play(bench, note)):
                sent = note
    except KeyboardInterrupt:
        pass
    while not _run(music.midi_synth_play(bench, None)):
        pass
    return 0


def cmd_xray(args, out):
    from . import xray_cli
    if not args.xray_args:
        args.xray_args = ["--help"]
    return xray_cli.main(args.xray_args, link=args.open_link(), out=out)


def cmd_bert(args, out):
    from . import instruments
    return instruments.bert_cmd(args.open_link(), out, bits=args.bits, order=args.prbs,
                                clkdiv=args.clkdiv, external=args.external)


def cmd_wire(args, out):
    from . import instruments
    return instruments.wire_cmd(args.open_link(), out, pin=args.pin, second_pin=args.second_pin,
                                clkdiv=args.clkdiv, vcd=args.vcd, demo=args.demo,
                                seconds=args.seconds if args.seconds is not None
                                else 0.005 if args.demo else 2.0)


def cmd_lab(args, out):
    from . import lab
    if not args.signal:
        lab.list_signals(out)
        return 0
    lab.run(args.open_link(), args.signal, out, baud=args.signal_baud, khz=args.khz,
            address=args.address, frames=args.frames, seed=args.seed)
    return 0


def demo_all_steps(bits=100_000, clkdiv=31):
    """(name, pemu.fpga arguments) of every check that needs no wiring."""
    return [
        ("chip ID", ["check"]),
        ("UART self-test", ["selftest"]),
        ("lockstep with the model", ["lockstep", "--programs", "4", "--ticks", "60"]),
        ("record/replay self-test", ["replay-selftest"]),
        ("timing X-ray of uart_rx", ["xray", "self", "--quick"]),
        ("BERT, on-chip loopback", ["bert", "--bits", str(bits), "--clkdiv", str(clkdiv)]),
        ("What is this wire? (demo)", ["wire", "--demo", "uart"]),
    ]


def cmd_demo_all(args, out):
    """Every check that needs no wiring, one line each, then a summary."""
    import io
    import traceback
    print("Chronium on the FPGA: the no-wiring checks (nothing needs to be plugged in)",
          file=out, flush=True)
    results = []
    for name, argv in demo_all_steps(args.bits, args.clkdiv):
        buf = io.StringIO()
        t0 = time.monotonic()
        try:
            sub, rest = build_parser().parse_known_args(argv)
            sub.xray_args = rest
            sub.open_link = args.open_link
            rc = sub.func(sub, buf)
        except Exception as e:  # one failing check must not stop the others
            rc = 1
            buf.write(f"error: {e!r}\n" + traceback.format_exc())
        lines = [ln for ln in buf.getvalue().splitlines() if ln.strip()]
        last = lines[-1].strip() if lines else ""
        status = "PASS" if rc == 0 else "FAIL"
        print(f"  {status}  {name:<27} {time.monotonic() - t0:5.1f} s  {last[:70]}",
              file=out, flush=True)
        if args.verbose or rc != 0:
            for ln in lines[-12:] if rc != 0 and not args.verbose else lines:
                print(f"          | {ln}", file=out)
        results.append((name, rc == 0))
    bad = [n for n, ok in results if not ok]
    if bad:
        print(f"{len(bad)} of {len(results)} FAILED: {', '.join(bad)}", file=out)
        return 1
    print(f"ALL {len(results)} PASSED: the board and Chronium work.", file=out)
    return 0


def _relink(link):
    """Recover the bridge after a lost byte, then reset PEMU."""
    link._pending = 0
    link._sync()
    link.reset()


def build_parser():
    p = argparse.ArgumentParser(prog="python3 -m pemu.fpga",
                                description="Control PEMU on an FPGA board (Basys 3, ULX3S, "
                                "Tang Nano 20K, or your own port: docs/fpga.md).")
    p.add_argument("--port", default=os.environ.get("PEMU_PORT"),
                   help="serial port, e.g. COM3, /dev/ttyUSB1, /dev/cu.usbserial-XXXX1 "
                   "(default: $PEMU_PORT, else auto-detect)")
    p.add_argument("--baud", type=int, default=BAUD)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ports", help="list serial ports").set_defaults(func=cmd_ports)
    sub.add_parser("check", help="read the chip ID").set_defaults(func=cmd_check)
    sub.add_parser("selftest", help="on-chip UART loopback self-test").set_defaults(func=cmd_selftest)
    u = sub.add_parser("uart", help="send text at 115200 8N1 out of PEMU pin 12 "
                       "(Basys 3: Pmod JB7)")
    u.add_argument("text")
    u.set_defaults(func=cmd_uart)
    pk = sub.add_parser("peek", help="read register(s): peek ADDR [COUNT]")
    pk.add_argument("addr", type=_int)
    pk.add_argument("count", type=_int, nargs="?", default=1)
    pk.set_defaults(func=cmd_peek)
    po = sub.add_parser("poke", help="write register(s): poke ADDR VALUE [VALUE...]")
    po.add_argument("addr", type=_int)
    po.add_argument("values", type=_int, nargs="+")
    po.set_defaults(func=cmd_poke)
    sub.add_parser("eth-selftest", help="10BASE-T on-chip loopback self-test").set_defaults(
        func=cmd_eth_selftest)
    sub.add_parser("replay-selftest", help="record and replay, on-chip").set_defaults(
        func=cmd_replay_selftest)
    sub.add_parser("bringup", help="every on-chip self-test").set_defaults(func=cmd_bringup)
    sub.add_parser("ir-learn", help="record a TV remote and replay it").set_defaults(
        func=cmd_ir_learn)
    es = sub.add_parser("eth-send", help="broadcast UDP packets with this text (port 7777)")
    es.add_argument("text")
    es.add_argument("--count", type=int, default=1)
    es.add_argument("--interval", type=float, default=1.0)
    es.add_argument("--ip", default="192.168.7.2")
    es.set_defaults(func=cmd_eth_send)
    sv = sub.add_parser("eth-serve", help="answer ARP, ping and UDP echo (port 7)")
    sv.add_argument("--ip", default="192.168.7.2")
    sv.add_argument("--frames", type=int, default=None, help="stop after this many frames")
    sv.add_argument("--polls", type=int, default=None, help="stop after this many polls")
    sv.set_defaults(func=cmd_eth_serve)
    sub.add_parser("usb-selftest", help="USB low-speed on-chip loopback self-test").set_defaults(
        func=cmd_usb_selftest)
    us = sub.add_parser("usb-sniff", help="record and decode USB low-speed traffic")
    us.add_argument("--all", action="store_true", help="also show IN, NAK, ACK and SOF")
    us.add_argument("--packets", type=int, default=None, help="stop after this many shown")
    us.add_argument("--polls", type=int, default=None, help="stop after this many polls")
    us.set_defaults(func=cmd_usb_sniff)
    ud = sub.add_parser("usb-device", help="be a USB low-speed device on Pmod JA9/JA10 "
                                           "(the PC enumerates it)")
    ud.add_argument("--polls", type=int, default=None, help="stop after this many polls")
    ud.set_defaults(func=cmd_usb_device)
    uk = sub.add_parser("usb-keyboard", help="be a USB keyboard on Pmod JA9/JA10 and type TEXT")
    uk.add_argument("text", nargs="+")
    uk.add_argument("--delay", type=float, default=5.0,
                    help="seconds between configuration and typing (default 5)")
    uk.add_argument("--polls", type=int, default=None, help="stop after this many polls")
    uk.add_argument("--out", help="witness folder (default: test/board/<UTC date>-usb-keyboard)")
    uk.add_argument("--bit", help="the loaded .bit file: its SHA-256 goes into the witness")
    uk.set_defaults(func=cmd_usb_keyboard)
    ls = sub.add_parser("lockstep", help="compare the board with the Python model, tick by tick")
    ls.add_argument("--seed", type=int, default=1)
    ls.add_argument("--programs", type=int, default=40)
    ls.add_argument("--ticks", type=int, default=150)
    ls.set_defaults(func=cmd_lockstep)
    vg = sub.add_parser("vga", help="show a picture on the VGA port (up to 3 lines of text)")
    vg.add_argument("text", nargs="*")
    vg.add_argument("--emu", action="store_true",
                    help="draw the emu beside the text (lines of up to 5 letters)")
    vg.set_defaults(func=cmd_vga)
    ld = sub.add_parser("load", help="reset, then send a JSON list of [addr, value] "
                        "register writes (a video design's writes)")
    ld.add_argument("file")
    ld.set_defaults(func=cmd_load)
    mu = sub.add_parser("music", help="play a tune from the packet RAM on PEMU pin 7 "
                        "(Basys 3: Pmod JA10)")
    mu.add_argument("--bpm", type=int, default=None,
                    help="tempo (default: the song's own; Ode to Joy 120)")
    mu.add_argument("--song", choices=["ode-to-joy", "gut-genug", "smooth-grooves", "ode-to-joy-3"],
                    default="ode-to-joy")
    mu.add_argument("--voices", type=int, choices=[1, 2], default=1,
                    help="2: melody on pin 7 and bass on pin 6, sent by the PC")
    mu.add_argument("--arp", action="store_true",
                    help="with --voices 2: the rest of each chord as a fast arpeggio on pin 6 "
                         "(the default holds the bass and drops the other notes)")
    mu.set_defaults(func=cmd_music)
    da = sub.add_parser("dac", help="the sound card: every note of a song, mixed by the PC "
                        "and streamed as a 1-bit signal to PEMU pin 7 (Pmod JA10, through "
                        "an RC filter: see docs/fpga.md)")
    da.add_argument("--song", default="smooth-grooves",
                    help="a song (gut-genug, smooth-grooves, ode-to-joy-3) or a .mid file")
    da.add_argument("--clkdiv", type=int, default=None,
                    help="dac.pasm's CLKDIV (default 63: 781 kbit/s, 97.7%% of the link)")
    da.set_defaults(func=cmd_dac)
    bd = sub.add_parser("band", help="the three-engine band live: chords, bass and melody, "
                        "drums on ten pins (Pmod JA1-4, JA7-10, JB1-2), mixed by resistors")
    bd.add_argument("--song", default="smooth-grooves",
                    help="smooth-grooves (default) or a .mid file (midi2pemu --band's roles)")
    bd.add_argument("--poll-ms", type=float, default=10,
                    help="how often the PC tops up the rings (default 10 ms)")
    bd.add_argument("--volume", type=float, default=1.0,
                    help="chords, bass and melody level, 0.02 to 1 (narrower pulses); drums unchanged")
    bd.set_defaults(func=cmd_band)
    mi = sub.add_parser("midi", help="MIDI synth: MIDI in on PEMU pin 11, speaker on pin 7 "
                        "(Basys 3: Pmod JC3, JA10)")
    mi.add_argument("--polls", type=int, default=None, help="stop after this many polls")
    mi.add_argument("--arp-ms", type=float, default=25,
                    help="with several keys held, how long each note of the chord sounds")
    mi.set_defaults(func=cmd_midi)
    # everything after `xray` goes to pemu.xray_cli (see main)
    sub.add_parser("xray", help="the timing X-ray: xray self|calibrate|ws2812|uart "
                   "(see python3 -m pemu.fpga xray --help)", add_help=False).set_defaults(
        func=cmd_xray)
    be = sub.add_parser("bert", help="bit-error-rate test: PRBS out and back, every bit checked")
    be.add_argument("--external", action="store_true",
                    help="through a wire from Pmod JB1 (TX) to Pmod JC1 (RX) instead of "
                    "the on-chip loopback")
    be.add_argument("--bits", type=int, default=1_000_000, help="bits to check")
    be.add_argument("--prbs", type=int, choices=(7, 15), default=7, help="PRBS-7 or PRBS-15")
    be.add_argument("--clkdiv", type=int, default=31,
                    help="bit rate 50 MHz / (11 x (CLKDIV + 1)); default 31: 142 kbit/s")
    be.set_defaults(func=cmd_bert)
    wi = sub.add_parser("wire", help="What is this wire? Record a signal on Pmod JC1, "
                        "name the protocol and decode it")
    wi.add_argument("--pin", default="JC1", type=str.upper,
                    choices=("JC1", "JC2", "JC3", "JC4", "IN9", "IN10", "IN11", "IN15"),
                    help="the input the signal is on: a Basys 3 Pmod pin, or on any board a "
                    "PEMU input pin, in9 = ui_in[1] (default JC1 = in9)")
    wi.add_argument("--second-pin", type=str.upper,
                    choices=("JC1", "JC2", "JC3", "JC4", "IN9", "IN10", "IN11", "IN15"),
                    help="a second wire of the same bus (I2C, SPI, PS/2, Wiegand)")
    wi.add_argument("--clkdiv", type=int, default=0,
                    help="recording tick (CLKDIV + 1) x 20 ns; raise it for signals with "
                    "pauses longer than 1.3 ms (e.g. 49: 1 us ticks, pauses up to 65 ms)")
    wi.add_argument("--seconds", type=float, default=None,
                    help="longest wait for the signal (default 2)")
    wi.add_argument("--vcd", help="also save the recording as a VCD file (PulseView, GTKWave)")
    wi.add_argument("--demo", choices=("uart", "prbs"),
                    help="no wiring: PEMU's other engine sends this signal and loopback "
                    "brings it to the recorder")
    wi.set_defaults(func=cmd_wire)
    da = sub.add_parser("demo-all", help="the first hour with the board: every check that "
                        "needs no wiring, with a PASS/FAIL summary")
    da.add_argument("--verbose", action="store_true", help="show every check's full output")
    da.add_argument("--bits", type=int, default=100_000, help="bits for the BERT step")
    da.add_argument("--clkdiv", type=int, default=31, help="CLKDIV for the BERT step")
    da.set_defaults(func=cmd_demo_all)
    lb = sub.add_parser("lab", help="one test signal, continuously (Ctrl-C stops), for an "
                        "oscilloscope: prints the pins to probe and the scope settings")
    lb.add_argument("signal", nargs="?",
                    choices=("uart-random", "uart-text", "spi", "i2c", "eth", "echo"),
                    help="leave out to list the signals")
    lb.add_argument("--baud", dest="signal_baud", type=int, default=115200,
                    help="UART signals: baud rate (default 115200)")
    lb.add_argument("--khz", type=float, default=None,
                    help="SPI clock (default 1000) or I2C clock (default 100), in kHz")
    lb.add_argument("--address", type=_int, default=0x50, help="I2C: 7-bit address (default 0x50)")
    lb.add_argument("--frames", type=int, default=None,
                    help="stop after N bytes/lines/messages/frames (default: run until Ctrl-C)")
    lb.add_argument("--seed", type=int, default=None, help="uart-random: random seed")
    lb.set_defaults(func=cmd_lab)
    return p


def main(argv=None, link=None, out=None):
    """Run the CLI. Tests pass `link` (anything with transfer/reset/identify)."""
    out = out or sys.stdout
    parser = build_parser()
    args, rest = parser.parse_known_args(argv)
    if args.cmd == "xray":
        args.xray_args = rest
    elif rest:
        parser.error(f"unrecognized arguments: {' '.join(rest)}")
    opened = []

    def open_link():                  # one serial connection, however many commands use it
        if not opened:
            opened.append(link if link is not None else SerialLink(args.port, args.baud))
            warning = clock_warning(getattr(opened[0], "clock_hz", lambda: None)())
            if warning:
                print(f"warning: {warning}", file=sys.stderr)
        return opened[0]
    args.open_link = open_link
    try:
        rc = args.func(args, out)
        if opened and link is None:
            opened[0].close()         # posted writes reach the chip before we exit
        return rc
    except (LinkError, RuntimeError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
