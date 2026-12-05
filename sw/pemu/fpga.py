"""Talk to PEMU running on a Digilent Basys 3 FPGA board over USB.

The FPGA image (fpga/basys3) puts a UART-to-SPI bridge in front of the
unmodified chip design. The board's USB cable carries a 1,000,000 baud serial
link, and this module speaks the bridge's byte protocol:

    'S' len_hi len_lo <len bytes>   one SPI transaction; returns len bytes
    'R'                             reset PEMU; returns 'R'
    'I'                             returns b"PEMU"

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
    python3 -m pemu.fpga lockstep           compare the board with the Python model, tick by tick
    python3 -m pemu.fpga vga [--emu] ["TEXT"] a picture on the Basys 3 VGA port (640x480)
    python3 -m pemu.fpga music              play a tune on a speaker on Pmod JA10
    python3 -m pemu.fpga midi               a MIDI keyboard on Pmod JC3 plays the speaker (chords too)
    python3 -m pemu.fpga xray self          the timing X-ray (also calibrate, ws2812, uart)
    python3 -m pemu.fpga bert               bit-error-rate test, on-chip loopback (--external:
                                            a wire from Pmod JB1 to JC1)
    python3 -m pemu.fpga wire               What is this wire? Records Pmod JC1 and names the
                                            protocol (--demo uart: no wiring)
    python3 -m pemu.fpga demo-all           the first hour with the board: every no-wiring
                                            check, one PASS/FAIL line each

Add --port /dev/tty.usbserial-XXXX1 if auto-detection picks the wrong port.
pyserial (pip3 install pyserial) is only needed to talk to real hardware.
"""

import argparse
import os
import sys
import time

_BOARD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board")
if _BOARD not in sys.path:
    sys.path.insert(0, _BOARD)

import pemu_board  # noqa: E402  (sw/board: the shared register-level driver)

BAUD = 1_000_000
MAX_CHUNK = 65535            # bytes per 'S' command
FTDI_VID, FT2232_PID = 0x0403, 0x6010


class LinkError(RuntimeError):
    pass


def _serial():
    try:
        import serial
        import serial.tools.list_ports  # noqa: F401
    except ImportError:
        raise LinkError("pyserial is not installed: run  pip3 install pyserial") from None
    return serial


def list_ports():
    """[(device, description, is_basys3_uart)] for every serial port."""
    _serial()
    from serial.tools import list_ports as lp
    out = []
    for p in sorted(lp.comports(), key=lambda p: p.device):
        likely = _looks_like_basys3(p)
        out.append((p.device, p.description or "", likely))
    return out


def _looks_like_basys3(p):
    # The Basys 3's FT2232 has two channels: A is JTAG (programming), B is
    # the UART. On macOS the UART is the device whose name ends in 1.
    if p.vid == FTDI_VID and p.pid == FT2232_PID:
        if p.location and p.location.endswith(".1"):
            return True
        return p.device.endswith("1")
    return False


def find_port():
    _serial()
    candidates = [dev for dev, _desc, likely in list_ports() if likely]
    # The Basys 3's FTDI chip shows two channels: 0 is JTAG, 1 is the UART.
    # Both are marked likely, so prefer the one whose name ends in 1.
    candidates.sort(key=lambda dev: not dev.endswith("1"))
    if not candidates:
        # macOS fallback: the second FTDI channel
        import glob
        candidates = sorted(glob.glob("/dev/tty.usbserial-*1")) or sorted(glob.glob("/dev/ttyUSB1"))
    if not candidates:
        raise LinkError("no Basys 3 serial port found; is the board plugged in and switched on? "
                        "(try: python3 -m pemu.fpga ports, then --port)")
    return candidates[0]


class SerialLink:
    """PEMU's SPI host port, reached through the FPGA's UART bridge.

    transfer(data) runs one SPI transaction (CS low for the whole of data)
    and returns the bytes read back, so it plugs straight into
    pemu_board.Pemu. Pass `ser` to use an already open serial-like object
    (anything with write(), read(n) and reset_input_buffer()).
    """

    def __init__(self, port=None, baud=BAUD, ser=None, timeout=1.0):
        if ser is None:
            serial = _serial()
            port = port or find_port()
            ser = serial.Serial(port, baud, timeout=timeout)
        self.ser = ser
        self.port = port
        self._pending = 0    # reply bytes of posted writes not yet read
        self._sync()

    def _drain(self):
        """Collect the replies of posted writes (their content is unused)."""
        if self._pending:
            n, self._pending = self._pending, 0
            self._read(n)

    def _read(self, n):
        data = bytearray()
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

    def reset(self):
        """Pulse PEMU's reset (all registers back to their reset values)."""
        self._drain()
        self.ser.write(b"R")
        if self._read(1) != b"R":
            raise LinkError("bad reply to reset")

    def transfer(self, data):
        data = bytes(data)
        if not 1 <= len(data) <= MAX_CHUNK:
            raise ValueError("an SPI transaction must be 1..65535 bytes")
        self.ser.write(b"S" + len(data).to_bytes(2, "big") + data)
        if not data[0] & 0x80:
            # A register write: its reply carries nothing, so don't wait for
            # it (each USB round trip costs milliseconds). The bridge keeps
            # the order, and the reply bytes are collected before the next
            # read.
            self._pending += len(data)
            if self._pending > 4096:
                self._drain()
            return bytearray(len(data))
        self._drain()
        return bytearray(self._read(len(data)))

    def sleep(self, seconds):
        """Let PEMU run for a while. (A test stand-in for the serial port
        can provide sleep() and clock() of its own: the model's time.)"""
        hook = getattr(self.ser, "sleep", None)
        (hook or time.sleep)(seconds)

    def clock(self):
        """Seconds, for measuring how long PEMU has been running."""
        hook = getattr(self.ser, "clock", None)
        return hook() if hook else time.monotonic()

    def close(self):
        self.ser.close()


# ---------------------------------------------------------------- CLI

def _int(s):
    return int(s, 0)


def cmd_ports(args, out):
    ports = list_ports()
    if not ports:
        print("no serial ports found", file=out)
    for dev, desc, likely in ports:
        print(f"{dev:40s} {desc}{'   <- Basys 3 UART' if likely else ''}", file=out)
    return 0


def cmd_check(args, out):
    link = args.open_link()
    chip = pemu_board.Pemu(link)
    chip.check()
    print(f"PEMU found: chip ID {chip.read(pemu_board.A_ID):#06x}, "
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
    print(f"PEMU is {args.ip} (MAC 02:50:45:4d:55:01). On the laptop: give the "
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
        print(f"PEMU lockstep FAILED: {e}", file=out)
        return 1
    note = f" ({retries} program(s) rerun after a lost USB reply)" if retries else ""
    print(f"PEMU lockstep PASSED: {n} ticks, every register equal to the model{note}",
          file=out)
    return 0


class _Bench:
    """The async bench interface of sw/pemu/hostapi.py over the board, so the
    demo setup code in vga.py and music.py runs here unchanged."""

    def __init__(self, chip):
        from .hostapi import HostApi
        self.chip = chip
        for name in ("apply", "setup", "start", "push", "send", "drain", "status", "pop",
                     "ram_write", "dma", "flag_set", "flag_clr"):
            setattr(self, name, getattr(HostApi, name).__get__(self))

    async def write(self, addr, value):
        self.chip.write(addr, value)

    async def read(self, addr, pop=True):
        return self.chip.read(addr)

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
    from . import music
    from .scenarios import program
    link = args.open_link()
    link.reset()                      # clear flags and engines left by other demos
    chip = pemu_board.Pemu(link)
    chip.check()
    words = music.song_words(music.ODE_TO_JOY)
    step = music.step_crc(30 / args.bpm)          # a step is an 8th note
    _run(music.music_box(_Bench(chip), words, program("tone"), program("conductor"),
                         conductor_cfg=music.conductor_config(step=step)))
    print(f"playing Ode to Joy ({len(words) - 1} notes at {args.bpm} bpm) from the packet "
          "RAM, with no help from the PC: speaker on PEMU pin 7 (Pmod JA10)", file=out)
    return 0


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
    print("PEMU on the Basys 3: the no-wiring checks (nothing needs to be plugged in)",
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
    print(f"ALL {len(results)} PASSED: the board and PEMU work.", file=out)
    return 0


def _relink(link):
    """Recover the bridge after a lost byte, then reset PEMU."""
    link._pending = 0
    link._sync()
    link.reset()


def build_parser():
    p = argparse.ArgumentParser(prog="python3 -m pemu.fpga",
                                description="Control PEMU on a Basys 3 FPGA board.")
    p.add_argument("--port", help="serial port (default: auto-detect the Basys 3)")
    p.add_argument("--baud", type=int, default=BAUD)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ports", help="list serial ports").set_defaults(func=cmd_ports)
    sub.add_parser("check", help="read the chip ID").set_defaults(func=cmd_check)
    sub.add_parser("selftest", help="on-chip UART loopback self-test").set_defaults(func=cmd_selftest)
    u = sub.add_parser("uart", help="send text at 115200 8N1 out of Pmod JB7 (PEMU pin 12)")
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
    mu = sub.add_parser("music", help="play Ode to Joy from the packet RAM on Pmod JA10")
    mu.add_argument("--bpm", type=int, default=120)
    mu.set_defaults(func=cmd_music)
    mi = sub.add_parser("midi", help="MIDI synth: MIDI in on Pmod JC3, speaker on Pmod JA10")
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
    wi.add_argument("--pin", default="JC1", type=str.upper, choices=("JC1", "JC2", "JC3", "JC4"),
                    help="the Pmod pin the signal is on (default JC1)")
    wi.add_argument("--second-pin", type=str.upper, choices=("JC1", "JC2", "JC3", "JC4"),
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
        return opened[0]
    args.open_link = open_link
    try:
        return args.func(args, out)
    except (LinkError, RuntimeError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
