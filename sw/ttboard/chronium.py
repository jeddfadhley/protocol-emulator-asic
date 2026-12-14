"""Chronium loader for the Tiny Tapeout demo board (MicroPython, RP2350).

NOT YET RUN ON A REAL DEMO BOARD. It is tested in CPython against a fake
ttboard SDK and the reference model, with the SPI bit-banged through the
same pins (sw/tests/test_ttboard_loader.py). See docs/tt-demoboard.md.

Copy chronium.py and chronium_programs.py to the board, then at the REPL:

    >>> import chronium
    >>> chronium.hello()                 # select, 50 MHz, reset, load, print UART text
    >>> chip = chronium.Chronium()       # select + clock + reset
    >>> chip.load("VGA")                 # TinyVGA Pmod on the uio header
    >>> chip.ensure()                    # after deselect/reselect: reload (state is lost)

The design is powered down when another project is selected, so every
register and program is lost. ensure() checks that our design is the one
selected and that CTRL still reads what the last load left there, and if
not, selects it again, resets it and reloads the last program.

Pins (info.yaml): host SPI mode 0, CS_N = ui_in[4], SCK = ui_in[5],
MOSI = ui_in[6], MISO = uo_out[7]. ui_in[7] is a reset strap and is held
low through reset.
"""

import time

from chronium_programs import CLK_HZ, PROGRAMS

PROJECT = "tt_um_jeddfadhley_protocol_emu"
CS, SCK, MOSI, MISO = 4, 5, 6, 7
A_CTRL, A_ID, A_PIN_SET, A_RAM_ADDR, A_RAM_DATA = 0x60, 0x65, 0x66, 0x68, 0x69
A_PIN_OUT, A_PIN_OE, A_FLAG_CLR = 0x63, 0x64, 0x6D
A_DMA0_ADDR, A_DMA0_COUNT, A_DMA1_ADDR, A_DMA1_COUNT = 0x72, 0x73, 0x74, 0x75
A_BANK, A_CTRL2, A_MAC_CTRL = 0x78, 0x79, 0x7A
CHIP_ID = 0x5045
ENGINES = 3
R_STATUS, R_FIFO = 0xD, 0xF
# Engines 0 and 1 have their blocks at 0x40 and 0x50. Engine 2's block is
# at 0x40 while BANK.ENG (BANK = 1) is set, and so is its DMA channel (at
# DMA0_ADDR/DMA0_COUNT); docs/isa.md, "Register map".
# Demo board v3 (RP2350B) GPIOs of the board UART convention: ui_in[3] is
# GPIO20 (UART1 TX), uo_out[4] is GPIO37 (UART1 RX). From the TT SDK's
# gpio_map_dbv3.py: ui_in[n] = GPIO17+n, uo_out[n] = GPIO33+n.
UART_ID, UART_TX_GPIO, UART_RX_GPIO = 1, 20, 37


def sleep_ms(ms):
    if hasattr(time, "sleep_ms"):
        time.sleep_ms(ms)
    else:
        time.sleep(ms / 1000)


def start_clock(tt, hz):
    """Start the project clock from the RP2350 PWM. The SDK picks a system
    clock for it (100 MHz for 50 MHz: from the 12 MHz crystal through the
    PLL, divided by 2). Refuse anything that is not an exact 50% clock."""
    from machine import freq
    pwm = tt.clock_project_PWM(hz, duty_u16=32768)
    if freq() % (2 * hz) or pwm is None or pwm.freq() != hz or pwm.duty_u16() != 32768:
        tt.clock_project_stop()
        raise ValueError("cannot make %d Hz with an exact 50%% duty" % hz)


class Board:
    """The demo board side: project select, clock, reset, bit-banged SPI."""

    def __init__(self, project=PROJECT, clock_hz=CLK_HZ):
        from ttboard.demoboard import DemoBoard
        from ttboard.mode import RPMode
        self.tt = DemoBoard.get()
        self.rp_control = RPMode.ASIC_RP_CONTROL
        self.project = project
        self.clock_hz = clock_hz
        self.ui = 1 << CS
        self.select()

    def select(self):
        """Select the design, reset it with CS_N high and the strap low,
        then start the clock. Its state is empty afterwards."""
        tt = self.tt
        tt.mode = self.rp_control          # the RP2350 drives ui_in
        tt.reset_project(True)
        tt.clock_project_stop()
        # The SDK's per-project config callback could release reset or
        # start a clock of its own: keep it out of this sequence.
        apply_configs = tt.apply_configs
        tt.apply_configs = False
        try:
            if not getattr(tt.shuttle, self.project).enable():
                raise RuntimeError("could not enable " + self.project)
        finally:
            tt.apply_configs = apply_configs
        tt.uio_oe_pico.value = 0           # never drive the uio pins the chip may drive
        self.ui = 1 << CS
        tt.ui_in.value = self.ui
        for _ in range(10):                # synchronous reset needs clock edges
            tt.clock_project_once()
        tt.reset_project(False)
        start_clock(tt, self.clock_hz)

    def selected(self):
        design = self.tt.shuttle.enabled
        return design is not None and getattr(design, "name", None) == self.project

    def transfer(self, data):
        """One SPI mode 0 transaction, MSB first; returns the MISO bytes.
        Whole-port writes (the SDK's fast path); far below SCK = clk / 8."""
        tt = self.tt
        base = self.ui & ~(1 << CS | 1 << SCK | 1 << MOSI)
        tt.ui_in.value = base                       # CS_N low, SCK low
        rx = bytearray(len(data))
        for i in range(len(data)):
            byte, r = data[i], 0
            for b in range(7, -1, -1):
                lo = base | ((byte >> b) & 1) << MOSI
                tt.ui_in.value = lo                 # MOSI with SCK low
                tt.ui_in.value = lo | 1 << SCK      # rising edge: both sides sample
                r = r << 1 | (int(tt.uo_out.value) >> MISO) & 1
                tt.ui_in.value = lo                 # falling edge: chip shifts MISO
            rx[i] = r
        tt.ui_in.value = base | 1 << CS             # CS_N high after the last fall
        self.ui = base | 1 << CS
        return rx


class Chronium:
    """Register access and program loading over a Board (or any object with
    transfer(), select() and selected())."""

    def __init__(self, board=None):
        self.board = board or Board()
        self.loaded = None

    def write(self, addr, *words):
        buf = bytearray([addr & 0x7F])
        for w in words:
            buf.append((w >> 8) & 0xFF)
            buf.append(w & 0xFF)
        self.board.transfer(buf)

    def read(self, addr, n=1):
        rx = self.board.transfer(bytearray([0x80 | (addr & 0x7F)]) + bytearray(2 * n))
        words = [rx[1 + 2 * i] << 8 | rx[2 + 2 * i] for i in range(n)]
        return words[0] if n == 1 else words

    def check(self):
        ident = self.read(A_ID)
        if ident != CHIP_ID:
            raise RuntimeError("Chronium not found (ID read %#06x)" % ident)

    def ctrls(self):
        """(CTRL, CTRL2) as read back: the enables of engines 0/1 and the
        loopback bit, and engine 2's enable."""
        return (self.read(A_CTRL), self.read(A_CTRL2) & 1)

    def load(self, name):
        """Load a program from chronium_programs.py and start it. Each
        program's bursts begin with the reset prelude (reset_state), so the
        one before it leaves nothing behind."""
        _desc, expect, bursts = PROGRAMS[name]
        self.check()
        for addr, data in bursts:
            self.board.transfer(bytes([addr & 0x7F]) + data)
        self.loaded = name
        got = self.ctrls()
        if got != tuple(expect):
            raise RuntimeError("%s did not start: (CTRL, CTRL2) read %r, expected %r"
                               % (name, got, tuple(expect)))

    def is_loaded(self):
        if self.loaded is None:
            return False
        return self.read(A_ID) == CHIP_ID and self.ctrls() == tuple(PROGRAMS[self.loaded][1])

    def reset_state(self, pin_out=0):
        """Clear what a new program must not inherit: the same writes as
        pemu.host.reset_writes (BANK 0; engines, MAC and DMA channels 0-2
        stopped; FIFOs flushed; FLAGS cleared; PIN_OE 0; PIN_OUT = pin_out,
        the new program's idle levels, before anything enables a driver)."""
        self.write(A_BANK, 0)
        self.write(A_CTRL, 0)
        self.write(A_CTRL2, 0, 0)                       # CTRL2, MAC_CTRL
        self.write(A_DMA0_ADDR, 0, 0, 0, 0)             # channels 0 and 1
        self.write(A_BANK, 1)
        self.write(A_DMA0_ADDR, 0, 0)                   # channel 2
        self.write(A_BANK, 0)
        self.write(A_CTRL, 0x300)                       # FLUSH0, FLUSH1
        self.write(A_CTRL2, 0x100)                      # FLUSH2
        self.write(A_FLAG_CLR, 0xFF)
        self.write(A_PIN_OE, 0)
        self.write(A_PIN_OUT, pin_out & 0xFFFF)

    def start(self, enable, loopback=False):
        """Enable and restart the engines in the mask `enable` (bit 2 =
        engine 2), as pemu.host.start_writes: one CTRL write restarts all of
        them on the same clock (CTRL[10] restarts engine 2), then CTRL2
        enables engine 2."""
        self.write(A_CTRL, (enable & 3) | (4 if loopback else 0) | (enable & 3) << 4
                   | ((enable >> 2) & 1) << 10)
        if enable >> 2:
            self.write(A_CTRL2, 1)

    def _block(self, engine):
        """The base address of `engine`'s register block, with BANK.ENG set
        for engine 2 (undo with _unbank)."""
        if engine not in (0, 1, 2):
            raise ValueError("engine %r: Chronium has engines 0, 1 and 2" % (engine,))
        if engine == 2:
            self.write(A_BANK, 1)
        return 0x40 + 16 * (engine & 1)

    def _unbank(self, engine):
        if engine == 2:
            self.write(A_BANK, 0)

    def ensure(self):
        """Reload after a deselect/reselect or anything else that lost the
        state. Returns True if it had to reload."""
        if self.loaded is None:
            return False
        if not self.board.selected():
            self.board.select()
        elif self.is_loaded():
            return False
        self.load(self.loaded)
        return True

    def reg_read(self, engine, offset):
        """Read engine register `offset` (0-15) of engine 0, 1 or 2."""
        b = self._block(engine)
        try:
            return self.read(b + offset)
        finally:
            self._unbank(engine)

    def reg_write(self, engine, offset, *words):
        b = self._block(engine)
        try:
            self.write(b + offset, *words)
        finally:
            self._unbank(engine)

    def status(self, engine):
        return self.reg_read(engine, R_STATUS)

    def push(self, engine, word):
        """Push one word into an engine's TX FIFO (engines 0, 1 and 2),
        waiting while it holds 4 words."""
        b = self._block(engine)
        try:
            while (self.read(b + R_STATUS) >> 5) & 7 >= 4:
                pass
            self.write(b + R_FIFO, word)
        finally:
            self._unbank(engine)

    def ram_write(self, addr, words):
        self.write(A_RAM_ADDR, addr)
        for i in range(0, len(words), 32):
            self.write(A_RAM_DATA, *words[i:i + 32])

    def uart_write(self, text):
        """Send text with the HELLO program (engine 0, uo_out[4])."""
        for ch in text:
            self.push(0, ord(ch))


def open_board_uart(baud=115200):
    """The RP2350's UART1 on the demo board's UART pins: it receives what
    the chip sends on uo_out[4]. TX is ui_in[3] and idles high."""
    from machine import UART, Pin
    return UART(UART_ID, baudrate=baud, tx=Pin(UART_TX_GPIO), rx=Pin(UART_RX_GPIO), rxbuf=256)


def hello(text="Hello from Chronium\r\n", chip=None):
    """Select, clock and reset the chip, load HELLO, send `text` and read
    it back on the board's own UART. Returns the bytes received."""
    chip = chip or Chronium()
    chip.load("HELLO")
    uart = open_board_uart()
    while uart.any():
        uart.read()
    chip.uart_write(text)
    sleep_ms(20 + len(text))              # 87 us a character at 115200 baud
    got = uart.read() or b""
    print("UART:", got)
    return got
