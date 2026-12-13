# MicroPython (rp2, v1.22 or later) for a Raspberry Pi Pico: plays a run list
# onto GP2..GP(2+n-1), which go to the Basys 3's Pmod JC1..JC(n) (and GND to
# JC5). Copy to the Pico as main.py; the host side is player_host.py.
#
# One 32-bit word per run: the low n bits are the pin levels, the other
# 32 - n bits are x = Q * samples - 3, where Q = 200 MHz / sample rate. The
# PIO program below spends exactly x + 3 cycles per word (out, out, x + 1
# jumps), so every run lasts exactly Q * samples cycles of the 200 MHz
# system clock: no rounding at all. DMA feeds the words from RAM. After the
# last word the state machine stalls on the next `out` and the pins hold
# their last level (the idle level), until the next chunk.
#
# Serial protocol (binary, USB CDC; Ctrl-C is turned off while it runs):
#   b"I"                           -> b"RSP1 <sysclk> <base gpio> <max words>\n"
#   b"L" n:u8 first:u8 count:u32le <count words, u32le>
#                                  -> b"K" crc32:u32le     (load a chunk; pins set to `first`)
#   b"G"                           -> b"D" stall:u8 us:u32le  (play it; stall=1: the FIFO ran dry
#                                     before the DMA finished = a fault)
#   b"Q"                           -> quit to the REPL
import binascii
import machine
import micropython
import rp2
import struct
import sys
import time
from machine import Pin, mem32

SYSCLK = 200_000_000
BASE = 2                                    # GP2 = JC1, GP3 = JC2, GP4 = JC3, GP5 = JC4
MAX_WORDS = 32 * 1024                       # 128 KB of RAM
PIO0_BASE = 0x50200000
FDEBUG = PIO0_BASE + 0x008
TXF0 = PIO0_BASE + 0x010
DREQ_PIO0_TX0 = 0

buf = bytearray(4 * MAX_WORDS)               # the words, little-endian (DMA reads 32 bits)
count = 0
sm = None
n_pins = 1
dma = rp2.DMA()


def program(n, first):
    init = tuple(rp2.PIO.OUT_HIGH if first >> k & 1 else rp2.PIO.OUT_LOW for k in range(n))

    @rp2.asm_pio(out_init=init, out_shiftdir=rp2.PIO.SHIFT_RIGHT, autopull=True, pull_thresh=32,
                 fifo_join=rp2.PIO.JOIN_TX)
    def play():
        out(pins, n)                        # noqa: F821  (PIO assembler names)
        out(x, 32 - n)                      # noqa: F821
        label("hold")                       # noqa: F821
        jmp(x_dec, "hold")                  # noqa: F821
    return play


def read_into(mv):
    got, k = 0, len(mv)
    while got < k:
        r = sys.stdin.buffer.readinto(mv[got:], k - got)
        got += r or 0


def read_exact(k):
    b = bytearray(k)
    read_into(memoryview(b))
    return b


def load(n, first, cnt):
    global count, sm, n_pins
    if sm is not None:
        sm.active(0)
    mv = memoryview(buf)[:4 * cnt]
    read_into(mv)                           # straight into the DMA buffer: no second copy
    count, n_pins = cnt, n
    sm = rp2.StateMachine(0, program(n, first), freq=SYSCLK, out_base=Pin(BASE))
    return binascii.crc32(mv) & 0xFFFFFFFF


def play():
    mem32[FDEBUG] = 0xFFFFFFFF               # clear the stall flags
    ctrl = dma.pack_ctrl(size=2, inc_read=True, inc_write=False, treq_sel=DREQ_PIO0_TX0)
    t0 = time.ticks_us()
    dma.config(read=buf, write=TXF0, count=count, ctrl=ctrl, trigger=True)
    sm.active(1)
    while dma.active():
        pass
    stall = 1 if mem32[FDEBUG] >> 24 & 1 else 0   # TXSTALL of SM0 before the last words drained
    while sm.tx_fifo():
        pass
    return stall, time.ticks_diff(time.ticks_us(), t0)


def main():
    machine.freq(SYSCLK)
    micropython.kbd_intr(-1)
    out = sys.stdout.buffer
    while True:
        c = read_exact(1)
        if c == b"I":
            out.write(b"RSP1 %d %d %d\n" % (SYSCLK, BASE, MAX_WORDS))
        elif c == b"L":
            n, first, cnt = struct.unpack("<BBI", read_exact(6))
            if cnt > MAX_WORDS or not 1 <= n <= 4:
                out.write(b"E")
                continue
            out.write(b"K" + struct.pack("<I", load(n, first, cnt)))
        elif c == b"G":
            stall, us = play()
            out.write(b"D" + struct.pack("<BI", stall, us))
        elif c == b"Q":
            micropython.kbd_intr(3)
            return


main()
