# Chronium UART receiver test: MicroPython on a Seeed XIAO RP2040
# (docs/real-devices.md, section 3).
#
# Run from the Mac with  python3 -m pemu.xiao_uart ...  (sw/pemu/xiao_uart.py),
# which prepends a line  CFG = {...}  to this file and runs it with mpremote.
#
# Pin: XIAO D10 = GP3 <- Basys 3 JA10 (Chronium pin 7, uio[7]), the wire the
# board captures already use. GND <- any Basys 3 Pmod GND. Never connect 3V3/5V.
#
# The PIO program is uart_rx from the MicroPython example
# examples/rp2/pio_uart_rx.py (8 PIO cycles a bit; a missing stop bit raises
# IRQ 4 and the byte is dropped), unchanged except that its RX FIFO is joined
# (8 deep). Instead of sm.get() in a loop, a DMA channel moves each byte from
# the RX FIFO straight into a buffer, so the CPU is idle while a block arrives.
#
# Protocol on stdout (one line each; the Mac waits for READY before sending):
#   UARTRX HELLO <sys_hz> <pio_hz> <baud>
#   UARTRX READY <k> <n>            block k armed: n bytes expected
#   UARTRX DATA <k> <base64>        the bytes received (1024 per line)
#   UARTRX END <k> got=<n> framing=<f> stall=<s> ms=<t>
#   UARTRX DONE total=<n> framing=<f> stall=<s> sha256=<hex>

try:
    CFG
except NameError:
    CFG = {}

import rp2
from rp2 import PIO, asm_pio

RX_PIN = CFG.get("pin", 3)               # GP3 = D10
BAUD = CFG.get("baud", 115200)
TOTAL = CFG.get("bytes", 1 << 20)
BLOCK = CFG.get("block", 16384)
TIMEOUT_MS = CFG.get("timeout_ms", 20000)

PIO0_BASE = 0x50200000
FDEBUG = PIO0_BASE + 0x008               # [3:0] RXSTALL: an SM stalled on a full RX FIFO
RXF0 = PIO0_BASE + 0x020                 # SM0 RX FIFO; +3 is the byte that in_ shifted right fills
DREQ_PIO0_RX0 = 4
LINE = 1024


@asm_pio(in_shiftdir=PIO.SHIFT_RIGHT, fifo_join=PIO.JOIN_RX)
def uart_rx():
    # fmt: off
    label("start")
    # Stall until start bit is asserted
    wait(0, pin, 0)
    # Preload bit counter, then delay until halfway through
    # the first data bit (12 cycles incl wait, set).
    set(x, 7)                 [10]
    label("bitloop")
    # Shift data bit into ISR
    in_(pins, 1)
    # Loop 8 times, each loop iteration is 8 cycles
    jmp(x_dec, "bitloop")     [6]
    # Check stop bit (should be high)
    jmp(pin, "good_stop")
    # Either a framing error or a break. Set a sticky flag,
    # and wait for line to return to idle state.
    irq(block, 4)
    wait(1, pin, 0)
    # Don't push data if we didn't see good framing.
    jmp("start")
    # No delay before returning to start; a little slack is
    # important in case the TX clock is slightly too fast.
    label("good_stop")
    push(block)
    # fmt: on


def main():
    import time
    import machine
    import ubinascii
    from machine import Pin
    try:
        import hashlib
        h = hashlib.sha256()
    except (ImportError, AttributeError):
        h = None

    framing = [0]

    def on_framing(sm):
        framing[0] += 1

    pin = Pin(RX_PIN, Pin.IN, Pin.PULL_UP)
    sm = rp2.StateMachine(0, uart_rx, freq=8 * BAUD, in_base=pin, jmp_pin=pin)
    sm.irq(on_framing)
    machine.mem32[FDEBUG] = 0xF                    # clear RXSTALL
    sm.active(1)
    print("UARTRX HELLO", machine.freq(), 8 * BAUD, BAUD)

    buf = bytearray(BLOCK)
    dma = rp2.DMA()
    ctrl = dma.pack_ctrl(size=0, inc_read=False, inc_write=True, treq_sel=DREQ_PIO0_RX0)
    total = k = stalls = 0
    while total < TOTAL:
        n = min(BLOCK, TOTAL - total)
        f0 = framing[0]
        dma.config(read=RXF0 + 3, write=buf, count=n, ctrl=ctrl, trigger=True)
        print("UARTRX READY", k, n)
        t0 = time.ticks_ms()
        while dma.active() and time.ticks_diff(time.ticks_ms(), t0) < TIMEOUT_MS:
            time.sleep_ms(1)
        got = n - dma.count if dma.active() else n
        dma.active(0)
        ms = time.ticks_diff(time.ticks_ms(), t0)
        stall = machine.mem32[FDEBUG] & 1
        machine.mem32[FDEBUG] = 1
        stalls += stall
        mv = memoryview(buf)
        for i in range(0, got, LINE):
            print("UARTRX DATA", k, ubinascii.b2a_base64(mv[i:min(got, i + LINE)]).decode().strip())
        if h:
            h.update(mv[:got])
        print("UARTRX END", k, "got=%d framing=%d stall=%d ms=%d" % (got, framing[0] - f0, stall, ms))
        total += got
        k += 1
        if got < n:
            break
    dma.close()
    sm.active(0)
    digest = ubinascii.hexlify(h.digest()).decode() if h else "none"
    print("UARTRX DONE total=%d framing=%d stall=%d sha256=%s" % (total, framing[0], stalls, digest))


if not CFG.get("_model"):        # the Mac-side model (pemu.devmodels) only imports uart_rx
    main()
