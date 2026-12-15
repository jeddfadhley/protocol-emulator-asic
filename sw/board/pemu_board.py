"""Demos, self-tests, Ethernet and USB for Chronium on the Tiny Tapeout
demo board (MicroPython, RP2350), on top of the loader chronium.py.

Copy chronium.py, chronium_programs.py (sw/ttboard), pemu_board.py and
pemu_demos.py to the board, then:

    >>> import pemu_board
    >>> pemu_board.selftest()          # on-chip UART loopback, no wiring needed
    >>> pemu_board.bringup()           # day one: the fault-isolation ladder
    >>> pemu_board.bringup(max_mhz=66) # ... and a clock sweep up to 66 MHz
    >>> link = pemu_board.TTBoardSpi()  # chronium.Board: select, reset, 50 MHz
    >>> chip = pemu_board.Pemu(link)
    >>> chip.uart_print("Hello from Chronium\\r\\n")

Selecting the design, reset, the clock and the SPI link are chronium.py's
(see docs/tt-demoboard.md). NOT YET RUN ON A REAL DEMO BOARD; the Pemu class
is tested against the reference model (sw/tests/test_board_driver.py).
"""

try:
    import chronium
except ImportError:  # CPython, from the repository
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ttboard"))
    import chronium

from pemu_demos import DEMOS, ETH_RX_X, SONGS2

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
R_STATUS, R_FIFO = 0xD, 0xF

TTBoardSpi = chronium.Board        # the demo board link: one implementation


def engine_base(e):
    """Engines 0 and 1 only: engine 2 is behind BANK.ENG, so use the
    banked Pemu/Chronium methods (reg_read, reg_write, push, pop, dma)."""
    if e not in (0, 1):
        raise ValueError("engine_base(%r): use the banked methods for engine 2" % (e,))
    return 0x40 + 16 * e


class Pemu(chronium.Chronium):
    """Chronium register access (write, read, check, push, ram_write) plus
    the demos, over any transport with transfer()."""

    def __init__(self, link):
        self.board = self.link = link
        self.loaded = None

    def load_demo(self, name):
        _desc, writes, enable, loopback, pin_set = DEMOS[name]
        # Nothing from the program before: engines, DMA, FIFOs, flags and
        # drivers cleared, idle levels set before any PIN_OE in `writes`
        self.reset_state(pin_set)
        for addr, value in writes:
            self.write(addr, value)
        self.start(enable, loopback)

    def pop(self, engine, timeout=1000):
        """Pop one word from the RX FIFO, or None after `timeout` polls."""
        b = self._block(engine)
        try:
            for _ in range(timeout):
                if (self.read(b + R_STATUS) >> 8) & 7:
                    return self.read(b + R_FIFO)
            return None
        finally:
            self._unbank(engine)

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
        to see how far the chip has got. Needs a fast host link: at the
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

    link_retries = 0     # multi-word reads redone after a host-link timeout (counted, see ram_read)

    def ram_read(self, addr, n):
        """Read n packet RAM words from addr, 64 at a time. On the Basys 3 the
        Mac -> bridge direction occasionally loses a byte of a long read
        request; the bridge then waits for it and the read times out
        (pemu.fpga.LinkError, reproduced 14 Dec with plain RAM reads, no
        engine running). Reading the RAM again changes nothing, so a chunk
        whose read timed out is read again from its own address after the
        link resyncs, at most 3 times; every retry is counted in
        link_retries for the evidence."""
        out = []
        while len(out) < n:
            k = min(64, n - len(out))
            for attempt in range(4):
                try:
                    self.write(A_RAM_ADDR, addr + len(out))
                    w = self.read(A_RAM_DATA, k)
                    break
                except Exception as e:                       # LinkError, by name (MicroPython has no pemu.fpga)
                    if type(e).__name__ != "LinkError" or attempt == 3 or not hasattr(self.link, "_sync"):
                        raise
                    self.link_retries += 1
                    self.link._pending = 0                   # their replies are gone with the lost request
                    self.link._sync()
            out += [w] if k == 1 else w
        return out

    def dma(self, channel, addr, count, rx=False):
        """Start DMA channel 0, 1 or 2 (channel c serves engine c): `count`
        words from packet RAM word `addr` (0-127), 255 = forever, as the
        short form DMA0/DMA1 registers count. Channel 2 has no short form:
        it is set through DMA0_ADDR/DMA0_COUNT with BANK.ENG (isa.md 3a),
        with 255 written as 0x7FF (forever) to keep the same meaning."""
        if channel in (0, 1):
            self.write(A_DMA0 + channel, (addr & 127) | (count & 255) << 7 | (0x8000 if rx else 0))
        elif channel == 2:
            count &= 255
            self.write(chronium.A_BANK, 1)
            try:
                self.write(chronium.A_DMA0_ADDR, (addr & 127) | (0x8000 if rx else 0),
                           0x7FF if count == 255 else count)
            finally:
                self.write(chronium.A_BANK, 0)
        else:
            raise ValueError("DMA channel %r: Chronium has channels 0, 1 and 2" % (channel,))

    # ----- 10BASE-T Ethernet (see sw/pemu/ethhost.py for the layout) -----

    ETH_RX_BASE, ETH_TX_BASE, ETH_WORDS = 0, 64, 64

    def eth_start(self, loopback=False):
        self.write(A_CTRL, 0)
        self.write(A_FLAG_CLR, 3)
        _desc, writes, enable, lb, _pins = DEMOS["ETH_LOOPBACK" if loopback else "ETHERNET"]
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
    frame = eth.udp_frame(b"Chronium Ethernet self-test")
    chip.eth_send(frame)
    got = chip.eth_recv(polls=2000)
    ok = got == eth.with_fcs(frame) and eth.fcs_ok(got)
    print("Chronium Ethernet self-test", "PASSED" if ok else "FAILED: got %r" % (got,))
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
    print("Chronium USB self-test", "PASSED" if ok else "FAILED: %r" % (got,))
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
    print("Chronium record/replay self-test", "PASSED (%d edges, every interval exact)" % (n - 1)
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
    print("Chronium self-test", "PASSED" if ok else "FAILED: sent %r got %r" % (sent, got))
    return ok


# ----- bring-up: a fault-isolation ladder (day one with silicon) -----

CHIP_VERSION = 0x0005          # src/pe_core.v: CHIP_ID 0x5045, VERSION 0x0005
A_IMEM_SEL, A_IMEM_PAGE = 0x70, 0x71
RAM_WORDS = 1024               # the v5 packet RAM (FEATURES[7:6] = 0)
SWEEP_MHZ = (25, 50, 55, 60, 66)


class StageFail(Exception):
    """A ladder stage failed: str() is what was seen, .hint what to check."""

    def __init__(self, what, hint):
        Exception.__init__(self, what)
        self.hint = hint


def _stage_id(chip):
    ident, ver = chip.read(A_ID), chip.read(A_VERSION)
    if ident == chronium.CHIP_ID and ver == CHIP_VERSION:
        return "ID %#06x, VERSION %#06x" % (ident, ver)
    if ident in (0, 0xFFFF):
        hint = ("MISO (uo_out[7]) stuck %s: is the design selected, the clock running, "
                "reset released?" % ("low" if ident == 0 else "high"))
    elif ident == chronium.CHIP_ID:
        hint = "ID right but VERSION wrong: a different revision of the design"
    else:
        hint = "ID garbled: SPI bits slipping (SCK at most clk/8, mode 0) or ui_in DIP switches on"
    raise StageFail("ID %#06x VERSION %#06x, expected %#06x %#06x"
                    % (ident, ver, chronium.CHIP_ID, CHIP_VERSION), hint)


def _stage_regs(chip):
    """X and Y of all three engines (stopped): plain 16-bit R/W registers.
    Every engine gets a different value, so a BANK or address decode that
    aliases two engines shows up."""
    chip.reset_state(0)
    for p in (0x0000, 0xFFFF, 0xA5A5, 0x5A5A):
        vals = [(p ^ 0x0101 * (e + 1)) & 0xFFFF for e in range(chronium.ENGINES)]
        for e in range(chronium.ENGINES):
            chip.reg_write(e, 0x9, vals[e], ~vals[e] & 0xFFFF)
        for e in range(chronium.ENGINES):
            got = (chip.reg_read(e, 0x9), chip.reg_read(e, 0xA))
            if got != (vals[e], ~vals[e] & 0xFFFF):
                other = [k for k in range(chronium.ENGINES) if k != e and got[0] == vals[k]]
                raise StageFail("engine %d X/Y read %#06x/%#06x, wrote %#06x/%#06x"
                                % (e, got[0], got[1], vals[e], ~vals[e] & 0xFFFF),
                                "engine %d's registers alias engine %d's: BANK (0x78) or the "
                                "engine address decode" % (e, other[0]) if other else
                                "reads work but writes do not stick: MOSI (ui_in[6]) or "
                                "the write framing")
    return "X/Y of engines 0-2, 4 patterns"


def _stage_ram(chip):
    """Every packet RAM word with 0x0000, 0xFFFF, 0xAAAA, 0x5555 and its own
    address: write all, then read all back."""
    chip.reset_state(0)                    # no DMA channel may touch the RAM
    for pat in (0x0000, 0xFFFF, 0xAAAA, 0x5555, None):
        words = [i if pat is None else pat for i in range(RAM_WORDS)]
        chip.ram_write(0, words)
        got = chip.ram_read(0, RAM_WORDS)
        for a in range(RAM_WORDS):
            if got[a] != words[a]:
                diff = got[a] ^ words[a]
                bits = [b for b in range(16) if diff >> b & 1]
                hint = ("data bit %s wrong at every word: a stuck SRAM data bit"
                        % ",".join(str(b) for b in bits) if pat is not None and
                        all(g ^ w == diff for g, w in zip(got, words)) else
                        "address pattern only: RAM_ADDR or SRAM address aliasing"
                        if pat is None else "SRAM cell(s) or bit(s) %r" % bits)
                raise StageFail("word %#05x wrote %#06x read %#06x (pattern %s)"
                                % (a, words[a], got[a], "address" if pat is None else "%#06x" % pat),
                                hint)
    return "%d words x 5 patterns" % RAM_WORDS


def _probe(e):
    """Stage 4's program for engine e and the word it pushes. Assembled with
    sw/pemu/asm.py (sw/tests/test_bringup_ladder.py checks the words):
        set x, 21+e ; in x, 5 ; set y, 10+e ; in y, 5 ; push ; stop: jmp stop"""
    a, b = 21 + e, 10 + e
    return [0xE020 | a, 0x4025, 0xE040 | b, 0x4045, 0x8020, 0x0005], a << 5 | b


def _stage_imem(chip):
    """IMEM is write-only, so check it by running it: each engine gets its
    own program (IMEM_SEL = that engine alone), all three run, and each must
    push its own word and stop at the last instruction."""
    chip.reset_state(0)
    chip.write(A_IMEM_PAGE, 0)
    try:
        for e in range(chronium.ENGINES):
            chip.write(A_IMEM_SEL, 1 << e)
            chip.write(0x00, *_probe(e)[0])
            chip.reg_write(e, 0x0, 0, 0xFC00)  # CLKDIV 0, PROG: origin 0
            chip.reg_write(e, 0x4, 0)          # SHIFT: shift left, no autopush
            chip.reg_write(e, 0x6, 0)          # TRAP
        chip.start(7)
        for e in range(chronium.ENGINES):
            want = _probe(e)[1]
            got = chip.pop(e)
            pc = chip.status(e) & 0x1F
            if got != want or pc != 5:
                raise StageFail("engine %d pushed %s (expected %#05x), PC %d (expected 5)"
                                % (e, "nothing" if got is None else "%#05x" % got, want, pc),
                                "engine %d does not run: CTRL/CTRL2 or its IMEM SRAM" % e
                                if got is None else "engine %d ran the wrong code: IMEM data "
                                "bits, or IMEM_SEL (0x70) writing other engines' memory" % e)
    finally:
        chip.reset_state(0)
        chip.write(A_IMEM_SEL, 3)              # the reset value
    return "engines 0-2 ran their own program"


LADDER = (("SPI link + ID/VERSION", _stage_id), ("register write/readback", _stage_regs),
          ("packet RAM", _stage_ram), ("instruction memory", _stage_imem))


def _selftests(quick=False):
    """Stage 5: (name, test or None when SKIPPED)."""
    if quick:
        return [("UART loopback", selftest)]
    return [("UART loopback", selftest), ("record/replay", replay_selftest),
            ("USB", usb_selftest if usb else None), ("Ethernet", eth_selftest if eth else None)]


def _ladder(link, quick=False):
    """Stages 1-5 in order; stop at the first FAIL. -> {stage: passed},
    with None for a SKIPPED self-test. quick: only the UART self-test."""
    chip = Pemu(link)
    row = {}
    stages = [(n, fn, None) for n, fn in LADDER]
    stages += [(n, None, fn) for n, fn in _selftests(quick)]
    for k, (name, stage, test) in enumerate(stages):
        num = "%d" % (k + 1) if k < 4 else "5" + "abcd"[k - 4]
        label = "Stage %s %s:" % (num, name)
        if stage is None and test is None:
            print(label, "SKIPPED: copy sw/pemu/%s.py to the board as pemu_%s.py"
                  % (("usb",) * 2 if name == "USB" else ("eth",) * 2))
            row[name] = None
            continue
        try:
            if stage is not None:
                detail, ok, hint = stage(chip), True, None
            else:
                ok = bool(test(link))
                detail, hint = "", ("stages 1-4 passed, so the link, RAM and IMEM work: "
                                    "suspect engine logic or loopback (CTRL[2])")
        except StageFail as e:
            detail, ok, hint = str(e), False, e.hint
        except Exception as e:  # a dead chip must not hang the ladder
            detail, ok, hint = repr(e), False, "the stage raised: check the line above"
        row[name] = ok
        if ok:
            print(label, "PASS", "(%s)" % detail if detail else "")
        else:
            print(label, "FAIL", detail)
        if not ok:
            print("  Hint:", hint)
            break
    return row


def bringup(link=None, max_mhz=None, clocks_hz=None):
    """Day one with real silicon: a fault-isolation ladder, no wiring needed.

    1 SPI link + ID/VERSION, 2 register write/readback, 3 packet RAM (all
    1,024 words, 5 patterns), 4 instruction memory (a program per engine),
    5 on-chip self-tests (UART loopback, record/replay, USB, Ethernet).
    Each stage prints PASS or FAIL, and the ladder stops at the first FAIL
    with a hint. Stage 6, a clock sweep, runs stages 1-5a again at each
    clock in SWEEP_MHZ up to `max_mhz` (or at `clocks_hz`), on the demo
    board only (it needs the SDK's clock); a clock the board cannot make
    with an exact 50% duty is SKIPPED. Returns {clock: {stage: passed}}:
    None is the default clock; passed is None for a SKIPPED stage."""
    link = link or TTBoardSpi()
    print("Chronium bring-up")
    row = _ladder(link)
    results = {None: row}
    failed = [k for k, v in row.items() if v is False]
    skipped = [k for k, v in row.items() if v is None]
    print("Chronium bring-up", "FAILED at %s" % failed[0] if failed else
          "PASSED, but SKIPPED: %s" % ", ".join(skipped) if skipped else "ALL PASSED")
    sweep = list(clocks_hz or [m * 1000000 for m in SWEEP_MHZ if max_mhz and m <= max_mhz])
    if not sweep or failed:
        print("Stage 6 clock sweep: SKIPPED (%s)" % ("fix the failure above first" if failed
              else "pass max_mhz=66 on the demo board to run it"))
        return results
    if not hasattr(link, "tt") or not hasattr(link, "select"):
        print("Stage 6 clock sweep: SKIPPED (clock sweep needs the demo board)")
        return results
    old_hz, good = link.clock_hz, []
    try:
        for hz in sweep:
            link.clock_hz = hz
            try:
                link.select()                  # reset, then the new clock
            except ValueError as e:
                print("Stage 6 at %.1f MHz: SKIPPED (%s)" % (hz / 1e6, e))
                results[hz] = None
                continue
            print("Stage 6 at %.1f MHz:" % (hz / 1e6))
            r = _ladder(link, quick=True)
            results[hz] = r
            if all(v is not False for v in r.values()):
                good.append(hz)
            else:
                break                          # stop at the first failing clock
    finally:
        link.clock_hz = old_hz
        link.select()
    print("Stage 6 clock sweep:", "PASS up to %.1f MHz" % (max(good) / 1e6) if good
          else "FAIL at every clock tried")
    return results

