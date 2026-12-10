# A 256-byte register file at I2C address 0x50 on the RP2040's hardware I2C
# block (MicroPython machine.I2CTarget, v1.29.0), for Chronium's I2C
# controller test: python3 -m pemu.i2c_xiao board (sw/pemu/i2c_xiao.py).
#
# The host prepends a line  CFG = {...}  and runs this file in the raw REPL
# over the XIAO's USB serial port, then writes command lines to its stdin.
#
# Pins (Seeed XIAO RP2040 pin map; RP2040 datasheet 1.4.3, GPIO function
# table: GPIO n is I2C(n // 2 % 2), SDA if n % 2 == 0, else SCL):
#   D10 = GP3 = I2C1 SCL  <-> Basys JA10 = Chronium pin 7 (uio[7])
#   D4  = GP6 = I2C1 SDA  <-> Basys JA9  = Chronium pin 6 (uio[6])
# MicroPython turns on the RP2040's own pull-ups on both (about 50-80 kOhm);
# the Basys 3 bitstream adds the FPGA's weak pull-ups on JA (basys3.xdc).
#
# Device (24C02-style, linear, no page wrap): in a write, the first byte is
# the register pointer and the rest are stored from there on; a read returns
# bytes from the pointer on. The pointer wraps at 256. A wrong address gets
# no ACK from the I2C block itself (no event reaches this script).
#
# Clock stretching: the RP2040's I2C block holds SCL low after it raises
# RD_REQ (each byte the controller reads) until the byte is in its TX FIFO
# (RP2040 datasheet 4.3.10, "Slave-Transmitter"). The handler below waits
# STRETCH microseconds before it writes the byte, so the block stretches SCL
# by that much plus the interrupt latency. With STRETCH 0 the latency alone
# still stretches every read byte a little.
#
# MicroPython's rp2 port also raises READ_REQ on RX_DONE, i.e. after the
# controller NACKs the last byte of a read (ports/rp2/machine_i2c_target.c,
# RD_REQ | RX_DONE). Then nothing is held and no byte will be read: the
# block only wants its RD_REQ interrupt re-armed, which write() does (the
# byte left in the TX FIFO is flushed by the block at the next read,
# IC_TX_ABRT_SOURCE.ABRT_SLVFLUSH_TXFIFO). The handler tells the two apart
# by asking the pad whether the I2C block is pulling SCL low right now
# (IO_BANK0 GPIOn_STATUS.OEFROMPERI, RP2040 datasheet 2.19.6.1): it counts
# and stretches only real requests. The byte handed over and the pointer
# are the same either way, so a wrong guess can change the counters and the
# stretching, never the data. CFG hold_check=False: treat every READ_REQ
# as real (the host then accepts one extra request per read).
#
# Handler rules (hard IRQ): no allocation. State lives in a preallocated
# array; BUF is the one-byte buffer for readinto/write.
#
# Protocol on stdout (one line each):
#   I2CT HELLO addr=<a> id=<i> sda=<n> scl=<n> <repr of the target>
#   I2CT OK <command>                   after STRETCH, FILL, ZERO
#   I2CT MEM <ptr> <hex>                after DUMP
#   I2CT STATS k=v ...                  after STATS
#   I2CT BYE                            after QUIT
#   I2CT ERR <text>                     a bad command line
# Commands on stdin: STRETCH <us> | FILL <ptr> <hex> | DUMP <ptr> <n> |
#   STATS | ZERO | QUIT

import sys
import time
from array import array
from binascii import hexlify, unhexlify

from machine import I2CTarget, Pin, mem32

try:
    CFG
except NameError:
    CFG = {}

ADDR = CFG.get("addr", 0x50)
I2C_ID = CFG.get("id", 1)
SDA = CFG.get("sda", 6)
SCL = CFG.get("scl", 3)
HOLD_CHECK = CFG.get("hold_check", True)
SCL_STATUS = 0x40014000 + 8 * SCL       # IO_BANK0 GPIOn_STATUS
OEFROMPERI = 1 << 12                    # the peripheral drives the pad (I2C: pulls low)

MEM = bytearray(256)
BUF = bytearray(1)

# State and counters (array: stores in the handler do not allocate)
PTR, FIRST, STRETCH, RD, WR, NSTR, TSTR, MAXSTR, AW, AR, EW, ER, NACKRQ = range(13)
NAMES = ("ptr", "first", "stretch_us", "read_bytes", "written_bytes", "stretched",
         "stretch_us_total", "stretch_us_max", "addr_write", "addr_read", "end_write",
         "end_read", "nack_requests")
S = array("i", [0] * len(NAMES))

F_AW = I2CTarget.IRQ_ADDR_MATCH_WRITE
F_AR = I2CTarget.IRQ_ADDR_MATCH_READ
F_WREQ = I2CTarget.IRQ_WRITE_REQ
F_RREQ = I2CTarget.IRQ_READ_REQ
F_EW = I2CTarget.IRQ_END_WRITE
F_ER = I2CTarget.IRQ_END_READ
TRIGGERS = F_AW | F_AR | F_WREQ | F_RREQ | F_EW | F_ER


def handler(t):
    f = t.irq().flags()
    if f & F_AW:
        S[FIRST] = 1
        S[AW] += 1
    if f & F_AR:
        S[AR] += 1
    if f & F_WREQ:
        if t.readinto(BUF):
            if S[FIRST]:
                S[PTR] = BUF[0]
                S[FIRST] = 0
            else:
                MEM[S[PTR]] = BUF[0]
                S[PTR] = (S[PTR] + 1) & 0xFF
                S[WR] += 1
    if f & F_RREQ:
        BUF[0] = MEM[S[PTR]]
        S[PTR] = (S[PTR] + 1) & 0xFF
        if HOLD_CHECK and not mem32[SCL_STATUS] & OEFROMPERI:
            S[NACKRQ] += 1                  # after the controller's NACK: re-arm only
        else:
            S[RD] += 1
            d = S[STRETCH]
            if d:
                t0 = time.ticks_us()
                time.sleep_us(d)
                dt = time.ticks_diff(time.ticks_us(), t0)
                S[NSTR] += 1
                S[TSTR] += dt
                if dt > S[MAXSTR]:
                    S[MAXSTR] = dt
        t.write(BUF)
    if f & F_EW:
        S[EW] += 1
    if f & F_ER:
        S[ER] += 1


def command(line):
    """One stdin command; returns the reply line (None for QUIT)."""
    p = line.split()
    if not p:
        return ""
    c = p[0]
    try:
        if c == "STRETCH":
            S[STRETCH] = int(p[1])
            return "I2CT OK STRETCH %d" % S[STRETCH]
        if c == "FILL":
            a, data = int(p[1]), unhexlify(p[2])
            if a < 0 or a + len(data) > len(MEM):
                return "I2CT ERR FILL past the end"
            MEM[a:a + len(data)] = data
            return "I2CT OK FILL %d %d" % (a, len(data))
        if c == "DUMP":
            a, n = int(p[1]), int(p[2])
            return "I2CT MEM %d %s" % (a, hexlify(MEM[a:a + n]).decode())
        if c == "STATS":
            return "I2CT STATS " + " ".join("%s=%d" % (k, S[i]) for i, k in enumerate(NAMES))
        if c == "ZERO":
            for i in range(RD, len(NAMES)):
                S[i] = 0
            return "I2CT OK ZERO"
        if c == "QUIT":
            return None
    except (ValueError, IndexError) as e:
        return "I2CT ERR %s %s" % (c, e)
    return "I2CT ERR unknown " + c


def start():
    t = I2CTarget(I2C_ID, ADDR, scl=Pin(SCL), sda=Pin(SDA))
    t.irq(handler, trigger=TRIGGERS, hard=True)
    return t


if CFG.get("main", True):
    target = start()
    print("I2CT HELLO addr=%d id=%d sda=%d scl=%d %r" % (ADDR, I2C_ID, SDA, SCL, target))
    try:
        while True:
            reply = command(sys.stdin.readline())
            if reply is None:
                break
            if reply:
                print(reply)
    finally:
        target.deinit()
    print("I2CT BYE")
