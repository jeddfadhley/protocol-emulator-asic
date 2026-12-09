"""PEMU host driver for MicroPython on the Tiny Tapeout demo board (RP2040).

Copy pemu_board.py and pemu_demos.py to the board, then:

    >>> import pemu_board
    >>> pemu_board.selftest()          # on-chip UART loopback, no wiring needed
    >>> pemu_board.bringup()           # every on-chip self-test (day one)
    >>> chip = pemu_board.Pemu(pemu_board.TTBoardSpi())
    >>> chip.uart_print("Hello from PEMU\\r\\n")

The host link is SPI mode 0 on ui_in[4] (CS_N), ui_in[5] (SCK), ui_in[6]
(MOSI) and uo_out[7] (MISO), bit-banged from MicroPython. The chip only
requires SCK <= clk / 8, which bit-banging never approaches.

NOTE: the TTBoardSpi adapter targets the Tiny Tapeout MicroPython SDK
(ttboard). It has not been run on silicon yet; the Pemu class above it is
tested against the reference model (sw/tests/test_board_driver.py).
"""

from pemu_demos import CLK_HZ, DEMOS, ETH_RX_X, SONGS2

try:  # CPython (FPGA host): the package; MicroPython: copy sw/pemu/eth.py as pemu_eth.py
    from pemu import eth
except ImportError:
    try:
        import pemu_eth as eth
    except ImportError:
        eth = None
try:  # likewise sw/pemu/usb.py as pemu_usb.py
    from pemu import usb
except ImportError:
    try:
        import pemu_usb as usb
    except ImportError:
        usb = None

(A_CTRL, A_FLAGS, A_PIN_IN, A_PIN_OUT, A_PIN_OE, A_ID, A_PIN_SET, A_PIN_CLR,
 A_RAM_ADDR, A_RAM_DATA, A_DMA0, A_DMA1, A_FLAG_SET, A_FLAG_CLR, A_VERSION) = range(0x60, 0x6F)
TT_CLOCK_HZ = 60_000_000
CHIP_ID = 0x5045
R_STATUS, R_FIFO = 0xD, 0xF


def engine_base(e):
    return 0x40 + 16 * e


class TTBoardSpi:
    """Bit-banged SPI over the demo board's ui_in/uo_out pins."""

    CS, SCK, MOSI, MISO = 4, 5, 6, 7

    def __init__(self, project="tt_um_jeddfadhley_protocol_emu", clock_hz=TT_CLOCK_HZ):
        self.core_hz = clock_hz
        from ttboard.demoboard import DemoBoard
        tt = DemoBoard.get()
        getattr(tt.shuttle, project).enable()
        tt.clock_project_PWM(clock_hz)
        tt.ui_in.value = 1 << self.CS
        tt.reset_project(True)
        tt.reset_project(False)
        self.tt = tt

    def transfer(self, data):
        ui, uo = self.tt.ui_in, self.tt.uo_out
        rx = bytearray(len(data))
        ui[self.CS] = 0
        for i, byte in enumerate(data):
            r = 0
            for b in range(7, -1, -1):
                ui[self.MOSI] = (byte >> b) & 1
                ui[self.SCK] = 0
                ui[self.SCK] = 1
                r = (r << 1) | uo[self.MISO]
            rx[i] = r
        ui[self.SCK] = 0
        ui[self.CS] = 1
        return rx


class HwSpi:
    """The RP2040's own SPI peripheral instead of bit-banging: about 780 kB/s
    on the wire at 6.25 MHz (PEMU's limit at 50 MHz is clk / 8), enough to
    stream the sound card (Pemu.dac_play). This assumes the demo board's
    RP2040 pins: ui_in[4] (CS_N) GPIO 17, ui_in[5] (SCK) GPIO 18, ui_in[6]
    (MOSI) GPIO 19, uo_out[7] (MISO) GPIO 16, which are SPI0's SCK, TX and
    RX. UNTESTED: check the pin map of your board's revision first."""

    def __init__(self, baudrate=6_250_000, cs=17, sck=18, mosi=19, miso=16,
                 project="tt_um_jeddfadhley_protocol_emu", clock_hz=TT_CLOCK_HZ):
        self.core_hz = clock_hz
        from machine import SPI, Pin
        try:
            from ttboard.demoboard import DemoBoard
            tt = DemoBoard.get()
            getattr(tt.shuttle, project).enable()
            tt.clock_project_PWM(clock_hz)
            tt.reset_project(True)
            tt.reset_project(False)
        except ImportError:
            pass
        self.cs = Pin(cs, Pin.OUT, value=1)
        self.spi = SPI(0, baudrate=baudrate, polarity=0, phase=0, bits=8, firstbit=SPI.MSB,
                       sck=Pin(sck), mosi=Pin(mosi), miso=Pin(miso))

    def transfer(self, data):
        rx = bytearray(len(data))
        self.cs(0)
        self.spi.write_readinto(data, rx)
        self.cs(1)
        return rx


class Pemu:
    """Register-level access to the chip over any transport with transfer()."""

    def __init__(self, link):
        self.link = link

    def write(self, addr, *words):
        buf = bytearray([addr & 0x7F])
        for w in words:
            buf += bytes(((w >> 8) & 0xFF, w & 0xFF))
        self.link.transfer(buf)

    def read(self, addr, n=1):
        rx = self.link.transfer(bytearray([0x80 | (addr & 0x7F)]) + bytearray(2 * n))
        words = [rx[1 + 2 * i] << 8 | rx[2 + 2 * i] for i in range(n)]
        return words[0] if n == 1 else words

    def check(self):
        ident = self.read(A_ID)
        if ident != CHIP_ID:
            raise RuntimeError("PEMU not found (ID read %#06x)" % ident)

    def _demo(self, name):
        hz = getattr(self.link, "core_hz", None)
        if name in ("ETHERNET", "ETH_LOOPBACK"):
            if hz is None:
                hz = getattr(self.link, "clock_hz", lambda: None)() or CLK_HZ
            if abs(hz - TT_CLOCK_HZ) <= TT_CLOCK_HZ // 10000:
                name += "_60"
            elif abs(hz - CLK_HZ) > CLK_HZ // 10000 and name == "ETHERNET":
                raise ValueError("10BASE-T needs a 50 or 60 MHz clock within 100 ppm")
        elif hz == TT_CLOCK_HZ and (name in ("UART_TX", "UART_LOOPBACK", "I2C", "WS2812")
                                    or name.startswith("MUSIC")):
            # These board presets encode the wire rate entirely in CLKDIV.
            # Keep the existing music note/tempo words at their original tick.
            desc, writes, en, lb, pins = DEMOS[name]
            adjusted = []
            for addr, value in writes:
                if addr in (engine_base(0), engine_base(1)):
                    if name.startswith("UART"):
                        value = round(hz / (8 * 115200)) - 1
                    elif name == "WS2812":
                        value = round(hz / 8_000_000) - 1
                    else:
                        value = round((value + 1) * hz / CLK_HZ) - 1
                adjusted.append((addr, value))
            return desc, adjusted, en, lb, pins
        return DEMOS[name]

    def load_demo(self, name):
        _desc, writes, enable, loopback, pin_set = self._demo(name)
        self.write(A_CTRL, 0)
        for addr, value in writes:
            self.write(addr, value)
        if pin_set:
            self.write(A_PIN_SET, pin_set)
        # Enable + restart the engines in one write so they start together
        self.write(A_CTRL, enable | (4 if loopback else 0) | enable << 4)

    def status(self, engine):
        return self.read(engine_base(engine) + R_STATUS)

    def push(self, engine, word):
        """Push one word, waiting for TX FIFO space."""
        while (self.status(engine) >> 5) & 7 >= 4:
            pass
        self.write(engine_base(engine) + R_FIFO, word)

    def pop(self, engine, timeout=1000):
        """Pop one word from the RX FIFO, or None after `timeout` polls."""
        for _ in range(timeout):
            if (self.status(engine) >> 8) & 7:
                return self.read(engine_base(engine) + R_FIFO)
        return None

    # ----- demos -----

    def uart_print(self, text):
        self.load_demo("UART_TX")
        for ch in text:
            self.push(0, ord(ch))

    def ws2812(self, grb_bytes):
        self.load_demo("WS2812")
        for b in grb_bytes:
            self.push(0, b << 8)

    def i2c_transfer(self, words, n_results):
        """Raw i2c_master words (see sw/programs/i2c_master.pasm)."""
        for w in words:
            self.push(0, w)
        return [self.pop(0) for _ in range(n_results)]

    def i2c_scan(self):
        self.load_demo("I2C")
        found = []
        for addr in range(0x08, 0x78):
            # START, address + W, STOP: a 9-bit result with ACK in bit 0
            word = 1 << 15 | (~(addr << 1) & 0xFF) << 7 | 1 << 5
            r = self.i2c_transfer([word], 1)[0]
            if r is not None and r & 1 == 0:
                found.append(addr)
        return found


    def vga(self, words=None):
        """640x480 VGA on uio[7:0] (TinyVGA Pmod). `words`: your own 64x32
        picture, 128 words, 4 per row, leftmost pixel in bit 15."""
        self.load_demo("VGA")
        if words:
            self.ram_write(0, words)

    def music(self, song="ODE_TO_JOY"):
        """A tune on a speaker on uio[7], played from the packet RAM with no
        host help: "ODE_TO_JOY" or "GUT_GENUG" (my own composition; on one
        voice it plays its melody)."""
        self.load_demo("MUSIC" if song == "ODE_TO_JOY" else "MUSIC_" + song)

    def music2(self, song="GUT_GENUG"):
        """A song on two voices, played by this host ("GUT_GENUG" or
        "SMOOTH_GROOVES", my own compositions): the melody on uio[7], the
        bass on uio[6], one steady note each. Mix the two pins into one
        speaker or amplifier input through a ~1 kOhm resistor each."""
        self.load_demo("MUSIC2")
        arp_us, parts = SONGS2[song]
        self.play_parts(parts, arp_us)

    def play_parts(self, parts, arp_us, send=None):
        """Play host-driven voices (see SONGS2 in pemu_demos.py): voice v is
        engine v, switched on flag v. `send(t_us, voice, word)` replaces
        the real writes (for tests). Makes the same writes, in the same
        order, as sw/pemu/arrange.py's schedule()."""
        if send is None:
            send = self._voice_sender()
        for t0, t1, acts in parts:
            events = []
            for v, act in enumerate(acts):
                if act is None:
                    continue
                if len(act) == 1:
                    events.append((t0, v, act[0]))
                    continue
                k, t = 0, t0
                while t < t1 and (k == 0 or t1 - t >= arp_us // 2):   # no stub at the end
                    events.append((t, v, act[k % len(act)]))
                    k, t = k + 1, t + arp_us
            events.sort()
            for e in events:
                send(*e)

    def _voice_sender(self):
        try:
            from time import ticks_diff, ticks_us   # MicroPython
        except ImportError:
            import time
            ticks_us = lambda: int(time.monotonic() * 1e6)   # noqa: E731
            ticks_diff = lambda a, b: a - b                    # noqa: E731
        start = ticks_us()

        def send(t, voice, word):
            while ticks_diff(ticks_us(), start) < t:
                pass
            while self.read(A_FLAGS) >> voice & 1:    # its last note not taken yet
                pass
            self.write(engine_base(voice) + R_FIFO, word)
            self.write(A_FLAG_SET, 1 << voice)
        return send

    # ----- the sound card (sw/programs/dac.pasm, sw/pemu/dac.py) -----

    def _ring_put(self, written, data):
        """Write `data` (bytes, 2 per word) into the 128-word ring from word
        `written`. v5's RAM_ADDR does not wrap at 128 as v4's did, so set it
        and split the write at the ring's end."""
        k = written & 127
        cut = 2 * (128 - k)
        self.write(A_RAM_ADDR, k)
        self.link.transfer(bytes([A_RAM_DATA]) + data[:cut])
        if len(data) > cut:
            self.write(A_RAM_ADDR, 0)
            self.link.transfer(bytes([A_RAM_DATA]) + data[cut:])

    def dac_play(self, stream, clkdiv=63, chunk=96):
        """Play a 1-bit stream made by the PC (midi2pemu.py --dac --pdm FILE:
        big-endian 16-bit words) on uio[7]: `stream` is an open file (or
        bytes). Keeps the packet RAM ring topped up, reading DMA0's address
        to see how far the chip has got. Needs a fast link (HwSpi): at the
        default CLKDIV 63 the chip takes 97,656 bytes a second, and the
        ring holds 2.6 ms. -> the number of words played."""
        if isinstance(stream, (bytes, bytearray)):
            import io
            stream = io.BytesIO(stream)
        self.load_demo("DAC")
        if clkdiv != 63:
            self.write(engine_base(0), clkdiv)
        buf = bytearray(2 * chunk)
        n = stream.readinto(buf)
        first = bytes(buf[:n])
        self.write(A_RAM_ADDR, 0)
        self.link.transfer(bytes([A_RAM_DATA]) + first)
        written = n // 2
        self.dma(0, 0, 255)
        self.write(A_CTRL, 1 | 1 << 4)
        done = False
        while not done:
            fill = (written - (self.read(A_DMA0) & 127)) & 127
            room = 120 - fill
            if room < 16:
                continue
            room = min(room, chunk)
            mv = memoryview(buf)[:2 * room]
            n = stream.readinto(mv)
            if not n:
                n, done = 2 * room, True       # the end: the pin low, all round the ring
                for i in range(n):
                    buf[i] = 0
            self._ring_put(written, bytes(buf[:n]))
            written += n // 2
        for _ in range(2):                     # zeros all round the ring, then stop
            while (written - (self.read(A_DMA0) & 127)) & 127 > 56:
                pass
            self._ring_put(written, bytes(128))
            written += 64
        while (written - (self.read(A_DMA0) & 127)) & 127 > 8:
            pass
        self.write(A_CTRL, 0)
        self.dma(0, 0, 0)
        return written

    # ----- packet RAM and DMA -----

    def ram_write(self, addr, words):
        self.write(A_RAM_ADDR, addr)
        for i in range(0, len(words), 32):
            self.write(A_RAM_DATA, *words[i:i + 32])

    def ram_read(self, addr, n):
        self.write(A_RAM_ADDR, addr)
        out = []
        while len(out) < n:
            k = min(64, n - len(out))
            w = self.read(A_RAM_DATA, k)
            out += [w] if k == 1 else w
        return out

    def dma(self, channel, addr, count, rx=False):
        self.write(A_DMA0 + channel, (addr & 127) | (count & 255) << 7 | (0x8000 if rx else 0))

    # ----- 10BASE-T Ethernet (see sw/pemu/ethhost.py for the layout) -----

    ETH_RX_BASE, ETH_TX_BASE, ETH_WORDS = 0, 64, 64

    def eth_start(self, loopback=False):
        _desc, writes, enable, lb, _pins = self._demo("ETH_LOOPBACK" if loopback else "ETHERNET")
        self.write(A_CTRL, 0)
        self.write(A_FLAG_CLR, 3)
        for addr, value in writes:
            self.write(addr, value)
        self.dma(1, self.ETH_RX_BASE, self.ETH_WORDS, rx=True)
        self.write(A_CTRL, enable | (4 if lb else 0) | enable << 4)

    def eth_send(self, frame):
        """Send a frame (without FCS; it is padded and the FCS added)."""
        img = eth.tx_image(eth.with_fcs(frame))
        if len(img) > self.ETH_WORDS:
            raise ValueError("frame too long")
        while (self.read(A_DMA0) >> 7) & 255:
            pass  # previous frame still being fetched
        self.ram_write(self.ETH_TX_BASE, img)
        self.dma(0, self.ETH_TX_BASE, len(img))
        self.write(A_FLAG_SET, 1)

    def eth_recv(self, polls=1):
        """A received frame (with FCS) or None. Check eth.fcs_ok()."""
        for _ in range(polls):
            if self.read(A_FLAGS) & 2:
                break
        else:
            return None
        end = self.read(A_DMA1) & 127
        words = self.ram_read(self.ETH_RX_BASE, (end - self.ETH_RX_BASE) % 128)
        self.write(A_FLAG_CLR, 2)
        self.dma(1, self.ETH_RX_BASE, self.ETH_WORDS, rx=True)
        return eth.rx_decode(words, ETH_RX_X)[0]

    def eth_serve(self, mac=None, ip=None, frames=None, polls=None, log=print):
        """Answer ARP, ping and UDP echo (port 7) until `frames` good frames
        or `polls` polls (None = forever)."""
        mac = mac or eth.DEFAULT_MAC
        ip = ip or eth.DEFAULT_IP
        seen = n = 0
        while polls is None or n < polls:
            n += 1
            f = self.eth_recv()
            if f is None or not eth.fcs_ok(f):
                continue
            seen += 1
            reply = eth.respond(f[:-4], mac, ip)
            if log:
                log("rx %3d bytes %s -> %s" % (len(f), _ethdesc(f), "reply" if reply else "ignored"))
            if reply:
                self.eth_send(reply)
            if frames is not None and seen >= frames:
                break
        return seen


    # ----- USB low-speed sniffer -----

    def usb_sniff_start(self):
        """Start recording the USB pair on ui_in[1] (D+) and ui_in[2] (D-)."""
        _desc, writes, enable, lb, _pins = DEMOS["USB_SNIFF"]
        self.write(A_CTRL, 0)
        for addr, value in writes:
            self.write(addr, value)
        self.dma(1, 0, 255, rx=True)        # ring buffer over the whole RAM
        self.write(A_CTRL, enable | enable << 4)
        self._usb_rd = 0
        self._usb_states = []

    def usb_sniff_poll(self):
        """Packets captured since the last call: [(bytes or None, error)].
        Call often: the ring holds 128 words (about 1000 bit times)."""
        wr = self.read(A_DMA1) & 127
        n = (wr - self._usb_rd) % 128
        if n:
            start = self._usb_rd
            words = self.ram_read(start, min(n, 128 - start))
            if n > len(words):
                words += self.ram_read(0, n - len(words))
            self._usb_rd = wr
            self._usb_states += usb.capture_states(words)
        found, used = usb.split_stream(self._usb_states)
        self._usb_states = self._usb_states[used:]
        return found


def _ethdesc(f):
    etype = f[12] << 8 | f[13]
    if etype == 0x0806:
        return "ARP"
    if etype == 0x0800 and len(f) > 23:
        return {1: "ICMP", 6: "TCP", 17: "UDP"}.get(f[23], "IPv4")
    return "type %04x" % etype


def eth_selftest(link=None):
    """10BASE-T on-chip: engine 0 sends a UDP frame, engine 1 receives it."""
    chip = Pemu(link or TTBoardSpi())
    chip.check()
    chip.eth_start(loopback=True)
    frame = eth.udp_frame(b"PEMU Ethernet self-test")
    chip.eth_send(frame)
    got = chip.eth_recv(polls=2000)
    ok = got == eth.with_fcs(frame) and eth.fcs_ok(got)
    print("PEMU Ethernet self-test", "PASSED" if ok else "FAILED: got %r" % (got,))
    return ok


def usb_selftest(link=None):
    """USB low speed on-chip: engine 0 sends packets from the packet RAM,
    engine 1 records them; every packet must decode with a good CRC."""
    chip = Pemu(link or TTBoardSpi())
    chip.check()
    _desc, writes, enable, lb, _pins = DEMOS["USB_LOOPBACK"]
    chip.write(A_CTRL, 0)
    for addr, value in writes:
        chip.write(addr, value)
    chip.dma(1, 64, 64, rx=True)
    chip.write(A_CTRL, enable | 4 | enable << 4)
    get_descriptor = bytes([0x80, 0x06, 0x00, 0x01, 0x00, 0x00, 0x40, 0x00])
    packets = [usb.token(usb.PID_SETUP, 0, 0), usb.data_packet(usb.PID_DATA0, get_descriptor),
               usb.handshake(usb.PID_ACK), usb.data_packet(usb.PID_DATA1, b"\xff" * 4)]
    words = []
    for p in packets:
        words += usb.to_words(usb.encode(p))
    chip.ram_write(0, words)
    chip.dma(0, 0, len(words))
    while (chip.read(A_DMA0) >> 7) & 255:
        pass                      # the transmitter is still fetching words
    end, same = -1, 0
    while same < 20:              # then wait until the recording stops growing
        now = chip.read(A_DMA1) & 127
        same = same + 1 if now == end else 0
        end = now
    got = usb.split_capture(usb.capture_states(chip.ram_read(64, (end - 64) % 128)))
    ok = [p for p, err in got if not err] == packets
    print("PEMU USB self-test", "PASSED" if ok else "FAILED: %r" % (got,))
    return ok


def _dma_settle(chip, reg):
    """Wait until a DMA channel's address stops moving; return it."""
    end, same = -1, 0
    while same < 20:
        now = chip.read(reg) & 127
        same = same + 1 if now == end else 0
        end = now
    return end


def replay_selftest(link=None):
    """Record and replay, on-chip: engine 0 records a UART signal from
    engine 1; engine 1 then replays the recording and engine 0 records the
    replay. Every interval of the second recording must equal the first,
    to the clock."""
    chip = Pemu(link or TTBoardSpi())
    chip.check()
    chip.load_demo("RECORD_UART")
    for b in (0x55, 0xA3, 0x0F, 0x81):
        chip.push(1, b)
    n = _dma_settle(chip, A_DMA0)
    first = chip.ram_read(0, n)
    _desc, writes, enable, lb, pins = DEMOS["REPLAY"]
    chip.write(A_CTRL, 0)
    for addr, value in writes:
        chip.write(addr, value)
    # word 0 is the level after the first edge: the replay starts at its inverse
    chip.write(A_PIN_CLR, pins) if first[0] & 1 else chip.write(A_PIN_SET, pins)
    chip.dma(1, 0, n)
    chip.write(A_CTRL, enable | 4 | enable << 4)
    m = _dma_settle(chip, A_DMA0)
    second = chip.ram_read(64, m - 64)
    # word 0 is a level and word 1 the time from the start: compare edges
    ok = n > 20 and first[2:] == second[2:] and (first[0] ^ second[0]) & 1 == 0
    print("PEMU record/replay self-test", "PASSED (%d edges, every interval exact)" % (n - 1)
          if ok else "FAILED: %r vs %r" % (first, second))
    return ok


def selftest(link=None):
    """UART loopback between the two engines, entirely on-chip."""
    chip = Pemu(link or TTBoardSpi())
    chip.check()
    chip.load_demo("UART_LOOPBACK")
    sent = [0x55, 0xAA, 0x00, 0xFF]
    for b in sent:
        chip.push(0, b)
    got = [chip.pop(1) for _ in sent]
    ok = got == sent
    print("PEMU self-test", "PASSED" if ok else "FAILED: sent %r got %r" % (sent, got))
    return ok


def bringup(link=None, clocks_hz=None):
    """Day one with real silicon: every on-chip self-test, no wiring needed.

    With clocks_hz (e.g. range(40_000_000, 66_000_000, 2_000_000)) on the
    demo board, the project clock is stepped through each frequency and the
    tests rerun, which measures how fast this chip really is, against the
    layout's 50 MHz typical / 49.5 MHz worst-corner sign-off. Returns
    {clock: {test: passed}}."""
    link = link or TTBoardSpi()
    tests = (("UART", selftest), ("record/replay", replay_selftest),
             ("USB", usb_selftest), ("Ethernet", eth_selftest))
    results = {}
    for hz in (clocks_hz or [None]):
        if hz is not None:
            link.tt.clock_project_PWM(hz)
        row = {}
        for name, test in tests:
            if (name == "USB" and usb is None) or (name == "Ethernet" and eth is None):
                continue
            try:
                row[name] = bool(test(link))
            except Exception as e:  # a dead chip must not stop the sweep
                print(name, "raised", repr(e))
                row[name] = False
        results[hz] = row
        print("PEMU bring-up", "at %.1f MHz" % (hz / 1e6) if hz else "",
              "ALL PASSED" if all(row.values()) else "FAILED: %r" % row)
    if clocks_hz:
        good = [hz for hz, row in results.items() if all(row.values())]
        print("Highest clock with every test passing: %s" %
              ("%.1f MHz" % (max(good) / 1e6) if good else "none"))
    return results
