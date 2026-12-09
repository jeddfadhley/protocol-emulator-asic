"""PEMU v5 host. Pemu() uses SPI0 on a XIAO RP2040 or Raspberry Pi Pico at 1 MHz."""

CTRL, PIN_OUT, CHIP_ID = 0x60, 0x63, 0x65
RAM_ADDR, RAM_DATA = 0x68, 0x69
IMEM_SEL, IMEM_PAGE, CTRL2 = 0x70, 0x71, 0x79


# SPI0 GPIOs in CS, SCK, MOSI, MISO order.
BOARD_PINS = {"xiao": (1, 2, 3, 4), "pico": (17, 18, 19, 16)}


def _spi_pins(board):
    if board is None:
        import sys
        import os

        machine = getattr(sys.implementation, "_machine", "").lower()
        for name in BOARD_PINS:
            if name in machine:
                return BOARD_PINS[name]
        machine = os.uname().machine.lower() if hasattr(os, "uname") else ""
        for name in BOARD_PINS:
            if name in machine:
                return BOARD_PINS[name]
        raise ValueError("Unknown board. Specify board='xiao' or board='pico'.")
    return BOARD_PINS[board.lower()]


class PicoSpi:
    def __init__(self, baudrate=1_000_000, board=None):
        from machine import Pin, SPI
        from time import sleep_us

        if not 0 < baudrate <= 2_000_000:
            raise ValueError("SPI rate must be positive and at most 2 MHz")
        pins = _spi_pins(board)
        if pins == BOARD_PINS["xiao"]:
            Pin(28, Pin.IN)  # UART TX to JC1
            Pin(29, Pin.IN)  # UART RX from JB1
        cs, sck, mosi, miso = pins
        self.cs = Pin(cs, Pin.OUT, value=1)
        self.spi = SPI(0, baudrate=baudrate, polarity=0, phase=0, bits=8,
                       firstbit=SPI.MSB, sck=Pin(sck), mosi=Pin(mosi), miso=Pin(miso))
        self.sleep_us = sleep_us

    def transfer(self, data):
        rx = bytearray(len(data))
        self.cs(0)
        try:
            self.spi.write_readinto(data, rx)
        finally:
            self.sleep_us(1)  # hold CS through the final falling edge
            self.cs(1)
            self.sleep_us(1)  # CS high for >= 1 core clock between frames
        return rx


class Pemu:
    def __init__(self, link=None, board=None):
        self.link = PicoSpi(board=board) if link is None else link

    def write_burst(self, addr, words):
        frame = bytearray([addr & 0x7f])
        for w in words:
            if not 0 <= w <= 0xffff:
                raise ValueError("expected a 16-bit word")
            frame.append(w >> 8)
            frame.append(w & 0xff)
        self.link.transfer(frame)

    def write(self, addr, *words):
        self.write_burst(addr, words)

    def read_burst(self, addr, n):
        frame = bytearray(1 + 2 * n)
        frame[0] = 0x80 | (addr & 0x7f)
        rx = self.link.transfer(frame)
        return [(rx[i] << 8) | rx[i + 1] for i in range(1, len(rx), 2)]

    def read(self, addr, n=1):
        words = self.read_burst(addr, n)
        return words[0] if n == 1 else words

    def load(self, engine, words, origin=0):
        """Write assembled words to a stopped engine. Set PROG/TRAP separately."""
        if engine not in (0, 1, 2) or origin < 0 or origin + len(words) > 512:
            raise ValueError("invalid engine or IMEM range")
        self.write(IMEM_SEL, 1 << engine)
        i = 0
        try:
            while i < len(words):
                addr = origin + i
                offset = addr % 64
                count = min(64 - offset, len(words) - i)
                self.write(IMEM_PAGE, addr // 64)
                self.write_burst(offset, words[i:i + count])
                i += count
        finally:
            self.write(IMEM_PAGE, 0)

    def stop(self):
        self.write(CTRL, 0)
        self.write(CTRL2, 0)

    def start(self, mask=1, loopback=False):
        """Restart and enable engines in mask (bits 0..2)."""
        if not 1 <= mask <= 7:
            raise ValueError("expected an engine mask from 1 to 7")
        self.write(CTRL2, 0)
        low = mask & 3
        self.write(CTRL, low | (int(loopback) << 2) | (low << 4) | ((mask & 4) << 8))
        if mask & 4:
            self.write(CTRL2, 1)

    def ram_write(self, addr, words):
        self.write(RAM_ADDR, addr)
        self.write_burst(RAM_DATA, words)

    def ram_read(self, addr, n):
        self.write(RAM_ADDR, addr)
        return self.read_burst(RAM_DATA, n)
