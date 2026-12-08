"""XIAO RP2040 timing X-ray target. Copy to main.py to echo on power-up."""

from machine import Pin, UART

for gpio in (1, 2, 3, 4):  # Release the permanently wired SPI bus.
    Pin(gpio, Pin.IN)

uart = UART(0, baudrate=115200, bits=8, parity=None, stop=1,
            tx=Pin(28), rx=Pin(29), timeout=0)
byte = bytearray(1)
while True:
    if uart.readinto(byte):
        uart.write(byte)
