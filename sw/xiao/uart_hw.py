# Chronium UART test with the RP2040's hardware UARTs (PL011): MicroPython on
# a Seeed XIAO RP2040 (docs/real-devices.md, "Hardware UARTs, both ways").
#
# Run from the Mac with  python3 -m pemu.xiao_uart --hw ...  (sw/pemu/xiao_uart.py),
# which prepends a line  CFG = {...}  to this file and runs it in the raw REPL
# over the XIAO's USB serial port. In "reverse" mode the Mac also writes
# command lines to the script's stdin.
#
# Pins (Seeed XIAO RP2040 wiki pin map; RP2040 datasheet 1.4.3, GPIO function
# table, F2 column; pico-sdk hardware/regs/io_bank0.h FUNCSEL values):
#   forward  D3 = GP29, F2 = UART0 RX  <- Basys JB7 (Chronium pin 12, uo_out[4], uart_tx.pasm)
#   reverse  D9 = GP4,  F2 = UART1 TX  -> Basys JC1 (Chronium pin 8, ui_in[0], uart_rx.pasm;
#            the board check saw GP4 toggle PIN_IN bit 8; --rx-pin if wired elsewhere)
# MicroPython's UART() always routes a TX and an RX pin. The unused one is put
# on a pin with nothing on it (UART0 TX on GP28 = D2, UART1 RX on GP5, which is
# not on a header) and then handed back to SIO as an input, so the UART drives
# no header pin it is not meant to.
#
# Registers (RP2040 datasheet 4.2.8; pico-sdk hardware/regs/uart.h): UARTDR 0x00
# (bits 8-11 FE, PE, BE, OE of the byte read), UARTRSR 0x04, UARTFR 0x18 (bit 3
# BUSY), UARTIBRD 0x24, UARTFBRD 0x28, UARTIMSC 0x38, UARTRIS 0x3C (bit 10
# OERIS), UARTICR 0x44, UARTDMACR 0x48 (bit 0 RXDMAE, bit 1 TXDMAE). DREQs
# (datasheet 2.5.3.1; hardware/regs/dreq.h): UART0 RX = 21, UART1 TX = 22.
#
# MicroPython's own UART interrupt would drain the RX FIFO into its ring
# buffer, so after init every UART interrupt is masked (UARTIMSC = 0) and DMA
# alone moves the data. Forward: each 32-bit read of UARTDR keeps the byte's
# error bits, so every byte is checked for framing, parity, break and overrun.
#
# Protocol on stdout (one line each):
#   UARTHW HELLO <mode> <uart> <baud_asked> <baud_actual> ibrd=<i> fbrd=<f> clk_peri=<hz>
#   forward (the XIAO receives):
#     UARTHW READY <k> <n>              block k armed: n bytes expected
#     UARTHW DATA <k> <base64>          the bytes received (1024 per line)
#     UARTHW END <k> got=<n> framing=<f> parity=<p> break=<b> overrun=<o> oeris=<r> ms=<t>
#   reverse (the XIAO sends; the Mac writes "SEND <k> <base64>" or "QUIT" to stdin):
#     UARTHW WAIT <k>                   ready for block k's command
#     UARTHW SENT <k> <n> ms=<t>        every byte and stop bit of block k is on the wire
#   UARTHW DONE total=<n> framing=<f> parity=<p> break=<b> overrun=<o> sha256=<hex>

try:
    CFG
except NameError:
    CFG = {}

MODE = CFG.get("mode", "forward")
BAUD = CFG.get("baud", 115741)
TOTAL = CFG.get("bytes", 1 << 20)
BLOCK = CFG.get("block", 8192)
TIMEOUT_MS = CFG.get("timeout_ms", 20000)

UART_BASE = (0x40034000, 0x40038000)
DR, RSR, FR, IBRD, FBRD, IMSC, RIS, ICR, DMACR = 0x00, 0x04, 0x18, 0x24, 0x28, 0x38, 0x3C, 0x44, 0x48
DREQ_UART0_RX, DREQ_UART1_TX = 21, 22
RX_PIN, TX_PIN = 29, 4             # D3 (forward), D9 (reverse)
SPARE_TX, SPARE_RX = 28, 5         # the routed-but-unused pins, returned to SIO
LINE = 1024


def setup(uid):
    import machine
    from machine import Pin, UART
    if uid == 0:
        u = UART(0, baudrate=BAUD, bits=8, parity=None, stop=1, tx=Pin(SPARE_TX), rx=Pin(RX_PIN))
        Pin(SPARE_TX, Pin.IN)
    else:
        u = UART(1, baudrate=BAUD, bits=8, parity=None, stop=1, tx=Pin(TX_PIN), rx=Pin(SPARE_RX))
        Pin(SPARE_RX, Pin.IN)
    base = UART_BASE[uid]
    m = machine.mem32
    m[base + IMSC] = 0             # no IRQ: DMA alone moves the data
    m[base + ICR] = 0x7FF
    m[base + RSR] = 0
    i, f = m[base + IBRD], m[base + FBRD] & 63
    # clk_peri's source: CLOCKS_BASE 0x40008000 + CLK_PERI_CTRL 0x48, AUXSRC bits 7:5
    # (0 clk_sys, 1 pll_sys, 2 pll_usb = 48 MHz; pico-sdk hardware/regs/clocks.h)
    src = (m[0x40008000 + 0x48] >> 5) & 7
    clk = 48000000 if src == 2 else machine.freq()
    actual = clk * 4 / (64 * i + f)       # clk / (16 * (i + f/64))
    return u, base, i, f, clk, actual


def forward():
    import time
    import machine
    import rp2
    import ubinascii
    from array import array
    h = sha256()
    u, base, ib, fb, clk, actual = setup(0)
    m = machine.mem32
    print("UARTHW HELLO forward 0 %d %.1f ibrd=%d fbrd=%d clk_peri=%d" % (BAUD, actual, ib, fb, clk))
    # drop anything already in the FIFO (the line's idle state can leave a break)
    while not m[base + FR] & 0x10:
        m[base + DR]
    m[base + RSR] = 0
    m[base + ICR] = 0x7FF
    words = array("I", bytes(4 * BLOCK))
    out = bytearray(BLOCK)
    dma = rp2.DMA()
    ctrl = dma.pack_ctrl(size=2, inc_read=False, inc_write=True, treq_sel=DREQ_UART0_RX)
    m[base + DMACR] = 1            # RXDMAE
    tot = [0, 0, 0, 0, 0]          # bytes, FE, PE, BE, OE
    k = 0
    while tot[0] < TOTAL:
        n = min(BLOCK, TOTAL - tot[0])
        dma.config(read=base + DR, write=words, count=n, ctrl=ctrl, trigger=True)
        print("UARTHW READY", k, n)
        t0 = time.ticks_ms()
        while dma.active() and time.ticks_diff(time.ticks_ms(), t0) < TIMEOUT_MS:
            time.sleep_ms(1)
        got = n - dma.count if dma.active() else n
        dma.active(0)
        ms = time.ticks_diff(time.ticks_ms(), t0)
        fe = pe = be = oe = 0
        for i in range(got):
            w = words[i]
            out[i] = w & 0xFF
            if w & 0xF00:
                fe += (w >> 8) & 1
                pe += (w >> 9) & 1
                be += (w >> 10) & 1
                oe += (w >> 11) & 1
        oeris = (m[base + RIS] >> 10) & 1
        m[base + ICR] = 0x7FF
        mv = memoryview(out)
        for i in range(0, got, LINE):
            print("UARTHW DATA", k, ubinascii.b2a_base64(mv[i:min(got, i + LINE)]).decode().strip())
        if h:
            h.update(mv[:got])
        print("UARTHW END", k, "got=%d framing=%d parity=%d break=%d overrun=%d oeris=%d ms=%d"
              % (got, fe, pe, be, oe, oeris, ms))
        tot[0] += got
        tot[1] += fe
        tot[2] += pe
        tot[3] += be
        tot[4] += oe + oeris
        k += 1
        if got < n:
            break
    m[base + DMACR] = 0
    dma.close()
    u.deinit()
    done(tot, h)


def reverse():
    import sys
    import time
    import machine
    import rp2
    import ubinascii
    h = sha256()
    u, base, ib, fb, clk, actual = setup(1)
    m = machine.mem32
    print("UARTHW HELLO reverse 1 %d %.1f ibrd=%d fbrd=%d clk_peri=%d" % (BAUD, actual, ib, fb, clk))
    dma = rp2.DMA()
    ctrl = dma.pack_ctrl(size=0, inc_read=True, inc_write=False, treq_sel=DREQ_UART1_TX)
    m[base + DMACR] = 2            # TXDMAE
    total = k = 0
    while True:
        print("UARTHW WAIT", k)
        line = sys.stdin.readline().strip().split()
        if not line or line[0] != "SEND":
            break
        data = ubinascii.a2b_base64(line[2])
        t0 = time.ticks_us()
        dma.config(read=data, write=base + DR, count=len(data), ctrl=ctrl, trigger=True)
        while dma.active():
            pass
        while m[base + FR] & 0x08:  # BUSY: until the last stop bit has left
            pass
        dt = time.ticks_diff(time.ticks_us(), t0)
        if h:
            h.update(data)
        total += len(data)
        print("UARTHW SENT", int(line[1]), len(data), "ms=%d" % (dt // 1000))
        k += 1
    m[base + DMACR] = 0
    dma.close()
    u.deinit()
    done([total, 0, 0, 0, 0], h)


def sha256():
    try:
        import hashlib
        return hashlib.sha256()
    except (ImportError, AttributeError):
        return None


def done(tot, h):
    import ubinascii
    digest = ubinascii.hexlify(h.digest()).decode() if h else "none"
    print("UARTHW DONE total=%d framing=%d parity=%d break=%d overrun=%d sha256=%s"
          % (tot[0], tot[1], tot[2], tot[3], tot[4], digest))


if not CFG.get("_model"):
    forward() if MODE == "forward" else reverse()
