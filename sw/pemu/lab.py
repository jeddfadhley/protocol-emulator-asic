"""Test signals for an oscilloscope: `python3 -m pemu.fpga lab <signal>`.

PEMU sends one known signal continuously (until Ctrl-C) while the scope
looks at it. Before it starts, the command prints the pins to probe (Basys 3
Pmod name and PEMU pin), the scope settings and what the screen should show.
docs/lab-wiring.md is the printed wiring card for the R&S RTB2004 session
(docs/bench-plan.md, sitting 2).

    uart-random   random bytes back to back, 8N1 (--baud, default 115200)
    uart-text     "PEMU says hello 0001\\r\\n", "... 0002", ... 8N1
    spi           "PEMU0001", "PEMU0002", ... as SPI controller, mode 0,
                  about 1 MHz (--khz), chip select around each message
    i2c           writes of "PEMU" + a counter byte to address 0x50
                  (--address), about 100 kHz (--khz)
    eth           10BASE-T frames, one after the other, for the eye diagram
    echo          UART receive and transmit: echoes what a USB-serial
                  adapter sends, and prints it here

Every signal uses the existing firmware (sw/programs) with the same
configuration as the scenarios in pemu.scenarios. The USB link to the board
is slow (a read can take up to 16 ms), so the data reaches PEMU through the
packet RAM and DMA:

- uart-random: a DMA ring over the whole packet RAM (COUNT 255) feeds the
  transmitter with no gaps at all; the PC replaces the bytes behind the DMA
  with new random ones as fast as the link allows. If the PC falls behind,
  some random bytes are sent twice: every frame is still intact.
- uart-text: blocks of 64 bytes, double-buffered (two halves of the packet
  RAM). There may be a short pause between blocks (at most one USB round
  trip); every character is intact and in order.
- spi, i2c, eth: one message or frame per DMA transfer; the pause between
  messages is a USB round trip or two (milliseconds). Each message is whole.
- echo: the receiver writes into a DMA ring (128 bytes of buffer); the PC
  reads it, prints it and sends it back.

`--frames N` stops after N bytes (uart-random, echo), lines (uart-text),
messages (spi, i2c) or frames (eth): used by sw/tests/test_lab.py.
"""

import random
import time

from . import eth
from .asm import assemble
from .host import EngineConfig, ctrl, setup_writes
from .model import (A_CTRL, A_DMA0, A_DMA1, A_FLAG_CLR, A_FLAG_SET, A_FLAGS, A_PIN_CLR,
                    A_PIN_OE, A_PIN_SET, R_FIFO, R_STATUS, dma_word, engine_base)
from .scenarios import (CS, MISO, MOSI, PROGRAMS, SCK, SCL, SDA, UART_RX_PIN, UART_TX_PIN,
                        i2c_word, program)

NOMINAL_HZ = 50e6

SIGNALS = {
    "uart-random": "random bytes back to back on JB7, 8N1 (the 'edges on a fixed grid' photo)",
    "uart-text": "'PEMU says hello 0001' lines on JB7, 8N1 (scope decoder, USB-serial adapter)",
    "spi": "'PEMU0001', 'PEMU0002', ... as SPI controller on JA1-JA4, mode 0, ~1 MHz",
    "i2c": "writes of 'PEMU' + counter to address 0x50 on JA7/JA8, ~100 kHz",
    "eth": "10BASE-T frames on JXADC2/JXADC8 (the transmit pair) for the eye diagram",
    "echo": "serial in on JC3, echoed out on JB7 and printed here (USB-serial adapter)",
}

# Where each PEMU pin is: (Basys 3 Pmod pin, generic PEMU pin name, its ground pin)
PINS = {
    SCK: ("JA1", "PEMU pin 0 = uio[0]", "JA5"),
    MOSI: ("JA2", "PEMU pin 1 = uio[1]", "JA5"),
    MISO: ("JA3", "PEMU pin 2 = uio[2]", "JA5"),
    CS: ("JA4", "PEMU pin 3 = uio[3]", "JA5"),
    SDA: ("JA7", "PEMU pin 4 = uio[4]", "JA11"),
    SCL: ("JA8", "PEMU pin 5 = uio[5]", "JA11"),
    UART_TX_PIN: ("JB7", "PEMU pin 12 = uo_out[4]", "JB5"),
    "rx": ("JC3", "PEMU pin 11 = ui_in[3]", "JC5"),
    "td+": ("JXADC2", "PEMU pin 0 = uio[0] (copy without the 200 ohm resistor)", "JXADC5"),
    "td-": ("JXADC8", "PEMU pin 1 = uio[1] (copy without the 200 ohm resistor)", "JXADC11"),
}


def pin(key):
    board, generic, _ = PINS[key]
    return f"Pmod {board} ({generic})"


def timebase(seconds):
    """The smallest 1-2-5 scope timebase (s/div) of at least `seconds`."""
    decade = 1e-9
    while True:
        for m in (1, 2, 5):
            if m * decade >= seconds * (1 - 1e-9):
                return m * decade
        decade *= 10


def fmt_time(s):
    for unit, k in (("s", 1), ("ms", 1e-3), ("us", 1e-6), ("ns", 1e-9)):
        if s >= k * 0.9999:
            v = s / k
            return f"{v:.4g} {unit}"
    return f"{s * 1e12:.3g} ps"


# ---------------------------------------------------------------- settings

def uart_divider(baud, hz=NOMINAL_HZ):
    """(CLKDIV, actual baud) for uart_tx/uart_rx (8 ticks a bit)."""
    div = max(0, round(hz / (8 * baud)) - 1)
    actual = hz / (8 * (div + 1))
    if abs(actual / baud - 1) > 0.025 or div > 0xFFFF:
        raise ValueError(f"{baud} baud is not possible within 2.5 % from a {hz / 1e6:g} MHz "
                         f"clock (nearest: {actual:,.0f})")
    return div, actual


def spi_divider(khz, hz=NOMINAL_HZ):
    """(CLKDIV, actual SCK Hz) for spi_master (4 ticks per SCK period)."""
    div = min(0xFFFF, max(0, round(hz / (4 * khz * 1e3)) - 1))
    return div, hz / (4 * (div + 1))


I2C_TICKS_PER_BIT = 10      # i2c_master: a bit is 10 ticks (no clock stretching)


def i2c_divider(khz, hz=NOMINAL_HZ):
    div = min(0xFFFF, max(0, round(hz / (I2C_TICKS_PER_BIT * khz * 1e3)) - 1))
    return div, hz / (I2C_TICKS_PER_BIT * (div + 1))


def i2c_program():
    """i2c_master with a non-blocking push: when nobody reads the results
    the RX FIFO fills and later results are dropped, instead of the engine
    holding SCL low until the PC reads them (same timing otherwise)."""
    with open(f"{PROGRAMS}/i2c_master.pasm") as f:
        src = f.read()
    old = "    push                 side 1"
    if old not in src:
        raise RuntimeError("i2c_master.pasm changed: update pemu.lab.i2c_program")
    return assemble(src.replace(old, "    push noblock         side 1", 1), "i2c_master_lab")


def text_line(n):
    return b"PEMU says hello %04d\r\n" % (n % 10000)


def spi_message(n):
    return b"PEMU%04d" % (n % 10000)


def i2c_message(n):
    return b"PEMU" + bytes([n & 0xFF])


def eth_payload(n):
    return b"PEMU eye diagram %06d" % n


# ---------------------------------------------------------------- what to print

def describe(signal, hz=NOMINAL_HZ, baud=115200, khz=None, address=0x50):
    """The lines printed before the signal starts: pins, scope, picture."""
    L = []
    say = L.append
    if signal in ("uart-random", "uart-text", "echo"):
        div, actual = uart_divider(baud, hz)
        bit = 1 / actual
        frame = 10 * bit
        err = (actual / baud - 1) * 100
        rate = (f"8N1 at {actual:,.0f} baud (asked for {baud:,}: {err:+.2f} %, which every "
                f"UART accepts); one bit = {fmt_time(bit)} = {8 * (div + 1)} PEMU clocks")
        uart_decode = (f"Decoder (if the scope has the UART option): bus B1 = UART, data line "
                       f"{{src}}, {baud} baud, 8 data bits, no parity, 1 stop bit, idle high "
                       "(not inverted), LSB first.")
    if signal == "uart-random":
        say(f"uart-random: random bytes, back to back with no gaps, {rate}.")
        say("Probe:")
        say(f"  CH1 (analogue probe) tip on {pin(UART_TX_PIN)}; its ground clip on JB5.")
        say("  Optional, logic pod: D12 on JB7, the pod's D8-D15 ground lead on JB11.")
        say("Scope:")
        say("  CH1: 1 V/div, DC, position so 0 V is two divisions from the bottom.")
        say(f"  Timebase {fmt_time(timebase(frame / 8))}/div, trigger point one division from "
            "the left.")
        say("  Trigger: Edge, source CH1, falling, level 1.65 V, mode Normal (with the UART "
            "option you can use Serial bus > UART > Start bit instead).")
        say("  Display > Persistence: Infinite. Clear it (Display > Clear) after changing a "
            "setting.")
        say("  " + uart_decode.format(src="CH1"))
        say("You should see:")
        say(f"  Many bytes drawn on top of each other. Every edge (up or down) lands on one of "
            f"a set of fixed vertical lines {fmt_time(bit)} apart: the trace is a 'ladder' of "
            "sharp vertical edges with high/low levels between them, never a smear between "
            "the lines. The program sets WHEN an edge can happen; the data only sets WHETHER it does.")
        say("Measure and save:")
        say(f"  Bit time: cursors on the trigger edge and an edge 10 bits later: "
            f"{fmt_time(10 * bit)}, i.e. {fmt_time(bit)} a bit.")
        say(f"  Spread: horizontal position {fmt_time(10 * bit)} after the trigger, timebase "
            "2 ns/div: the edge stays one thin line. Its width is the spread (expect under "
            "1 ns: the scope's own jitter, not PEMU's). Screenshot both views.")
        say("  The PC refills the random bytes as fast as USB allows; if it falls behind, "
            "some bytes repeat. Every frame is intact either way.")
    elif signal == "uart-text":
        say(f"uart-text: 'PEMU says hello 0001\\r\\n', then 0002, ... {rate}.")
        say("Probe:")
        say(f"  Logic pod D12 on {pin(UART_TX_PIN)}; the pod's D8-D15 ground lead on JB11.")
        say("  (or CH1 on JB7, ground clip on JB5)")
        say("  USB-serial adapter instead of a probe: its RX on JB7, its GND on JB5; open a "
            f"terminal at {baud} 8N1 on the laptop (e.g. python3 -m serial.tools.miniterm "
            f"PORT {baud}).")
        say("Scope:")
        say("  Logic pod: threshold 1.5 V (or the TTL preset). D12 on, the others off.")
        say(f"  Timebase {fmt_time(timebase(22 * frame / 10))}/div: one whole line on the "
            "screen.")
        say("  Trigger: Serial bus > UART > Start bit (or Edge, D12, falling), mode Normal.")
        say("  " + uart_decode.format(src="D12") + " Show the result as ASCII.")
        say("You should see:")
        say("  The decoder writes P E M U   s a y s   h e l l o   0 0 0 1 CR LF under the "
            "trace; Stop (Run/Stop) to freeze it. The adapter's terminal shows the lines "
            "counting up. Short pauses between 64-character blocks are the USB link; "
            "every character is whole.")
    elif signal == "echo":
        say(f"echo: PEMU receives serial on JC3 and sends every byte back on JB7, {rate}. The "
            "bytes are also printed here.")
        say("Wiring (USB-serial adapter set to 3.3 V; a 5 V adapter's TX needs a 10k/20k "
            "divider before JC3):")
        say(f"  adapter TX -> {pin('rx')}")
        say(f"  adapter RX -> {pin(UART_TX_PIN)}")
        say("  adapter GND -> JB5")
        say(f"  On the laptop: a terminal on the adapter's port at {baud} 8N1, e.g. "
            f"python3 -m serial.tools.miniterm PORT {baud}. Type: each letter comes back.")
        say("Scope (optional): logic pod D11 on JC3 (what the laptop sends), D12 on JB7 (what "
            "PEMU sends back), ground lead on JC5/JB11.")
        say("  Timebase 2 ms/div (a byte and its echo, a few ms later, on one screen); "
            "trigger Edge, D11, falling, Normal. " +
            uart_decode.format(src="D11").replace("bus B1 = UART, ", "B1 = UART, ") +
            " B2: the same on D12.")
        say("You should see:")
        say("  Every key typed appears here and in the terminal (the terminal shows what came "
            "back from PEMU). On the scope each byte on D11 is followed a few milliseconds "
            "later by the same byte on D12 (the PC is in the loop). Type, do not paste "
            "long texts: PEMU keeps 128 bytes.")
    elif signal == "spi":
        khz = 1000 if khz is None else khz
        div, f = spi_divider(khz, hz)
        msg_t = 8 * 8 / f
        say(f"spi: PEMU is the SPI controller and sends 'PEMU0001', 'PEMU0002', ... (8 bytes "
            f"each, chip select low around each message). Mode 0 (CPOL 0, CPHA 0), MSB first, "
            f"8-bit words, SCK {f / 1e6:.4g} MHz (asked for {khz / 1e3:g} MHz).")
        say("Probe (logic pod; its D0-D7 ground lead on JA5):")
        say(f"  D0 = SCK  on {pin(SCK)}")
        say(f"  D1 = MOSI on {pin(MOSI)}")
        say(f"  D3 = CS   on {pin(CS)}")
        say(f"  (D2 on {pin(MISO)} is MISO: nothing drives it, it reads high.)")
        say("Scope:")
        say("  Logic pod: threshold 1.5 V (or TTL). D0, D1, D3 on.")
        say(f"  Timebase {fmt_time(timebase(1.25 * msg_t / 10))}/div, trigger point one "
            "division from the left.")
        say("  Trigger: Edge, D3, falling, mode Normal (or Serial bus > SPI > Frame start).")
        say("  Decoder (SPI option): bus B1 = SPI, SCK D0, MOSI D1, CS D3 active low, MISO off "
            "(or D2), clock 'rising edge' (mode 0: CPOL 0, CPHA 0), MSB first, 8-bit words. "
            "Show as ASCII.")
        say("You should see:")
        say(f"  CS (D3) low for about {fmt_time(msg_t)}, 64 clock pulses on D0, and the decoder "
            "showing P E M U 0 0 0 1 (the number counts up on every new trigger). Between "
            "messages CS stays high for a few milliseconds (the USB link).")
    elif signal == "i2c":
        khz = 100 if khz is None else khz
        div, f = i2c_divider(khz, hz)
        msg_t = 6 * 9 / f
        say(f"i2c: PEMU is the I2C controller and writes 'PEMU' + a counter byte to 7-bit "
            f"address {address:#04x} ({address:#04x} << 1 = {address << 1:#04x} on the wire), "
            f"over and over. SCL about {f / 1e3:.3g} kHz.")
        say("Probe (logic pod; its D0-D7 ground lead on JA11):")
        say(f"  D4 = SDA on {pin(SDA)}")
        say(f"  D5 = SCL on {pin(SCL)}")
        say("Pull-ups: the Basys 3 turns on the FPGA's internal pull-ups on JA, so nothing "
            "else is needed. For sharper rising edges add 4.7 kOhm from JA7 and from JA8 "
            "to 3.3 V (JA12).")
        say("Scope:")
        say("  Logic pod: threshold 1.5 V (or TTL). D4, D5 on.")
        say(f"  Timebase {fmt_time(timebase(1.25 * msg_t / 10))}/div, trigger point one "
            "division from the left.")
        say("  Trigger: Serial bus > I2C > Start (or Edge, D4, falling, mode Normal).")
        say("  Decoder (I2C option): bus B1 = I2C, SDA D4, SCL D5, 7-bit addresses.")
        say("You should see:")
        say(f"  Start, address {address:#04x} write, then the bytes 50 45 4D 55 ('PEMU') and the "
            "counter, then Stop. With no I2C device connected nobody answers, so every byte "
            "shows NACK (the 9th clock has SDA high): that is expected, and the scope still "
            "decodes every byte. PEMU sends the data bytes even after the NACK on purpose. "
            "Connect an EEPROM (e.g. 24C02 at 0x50) and the NACKs become ACKs.")
    elif signal == "eth":
        say("eth: 10BASE-T Ethernet frames (UDP broadcasts 'PEMU eye diagram 000001', ...), "
            "one after the other, with link pulses every 16 ms between them. 10 Mbit/s "
            "Manchester code: 100 ns a bit, a transition in the middle of every bit.")
        say("Probe (two analogue probes, both 10:1, same settings; the transmit pair is "
            "differential):")
        say(f"  CH1 tip on {pin('td+')} = TD+")
        say(f"  CH2 tip on {pin('td-')} = TD-")
        say("  both ground clips on JXADC5 (or JXADC11). (The same pair is on JA1/JA2, through "
            "the board's 200 ohm resistors; the logic pod may stay clipped on there.)")
        say("  No Ethernet cable or MagJack is needed: the pins are measured unloaded "
            "(0 to 3.3 V each).")
        say("Scope:")
        say("  CH1 and CH2: 1 V/div, DC. Math: M1 = CH1 - CH2 (2 V/div), show M1, hide CH1 "
            "and CH2 if the screen is busy.")
        say("  Timebase 50 ns/div (two bit periods across the middle of the screen).")
        say("  Trigger: Edge, CH1, rising, level 1.65 V, mode Normal.")
        say("  Display > Persistence: Infinite.")
        say("You should see:")
        say("  The difference swings between about +3.3 V and -3.3 V (0 V when idle). With "
            "persistence the edges pile up at fixed places 50 ns apart: an open 'eye' about "
            "50 ns wide between them, every bit 100 ns. Measure the bit period with cursors "
            "(100 ns) and the eye's height and width. A single link pulse (100 ns positive) "
            "also shows now and then.")
        say("  Frames follow each other a few milliseconds apart (the USB link); each frame "
            "is about 0.06 ms long.")
    else:
        raise ValueError(f"unknown signal {signal!r}")
    return L


# ---------------------------------------------------------------- running

class Lab:
    def __init__(self, link, out, hz=None):
        import pemu_board  # sw/board, on sys.path once pemu.fpga is imported
        self.link, self.out = link, out
        self.chip = pemu_board.Pemu(link)
        self.hz = hz or NOMINAL_HZ
        self.sleep = getattr(link, "sleep", time.sleep)

    def start(self):
        self.link.reset()
        self.chip.check()
        self.chip.write(A_CTRL, 0)

    def apply(self, writes):
        for a, v in writes:
            self.chip.write(a, v)

    def dma_count(self, ch=0):
        return (self.chip.read(A_DMA0 + ch) >> 7) & 255

    def dma_addr(self, ch=0):
        return self.chip.read(A_DMA0 + ch) & 127

    def wait_dma(self, ch=0):
        while self.dma_count(ch):
            pass

    def log(self, msg):
        print(msg, file=self.out, flush=True)

    # ----- UART

    def uart_tx_setup(self, div, engine=0):
        cfg = EngineConfig(clkdiv=div, out_base=UART_TX_PIN, set_base=UART_TX_PIN, set_count=1,
                           out_right=True, x=7)
        self.apply(setup_writes(engine, program("uart_tx"), 0, cfg))
        self.chip.write(A_PIN_SET, 1 << UART_TX_PIN)

    def uart_random(self, baud, frames=None, seed=None):
        div, actual = uart_divider(baud, self.hz)
        rng = random.Random(seed)
        self.uart_tx_setup(div)
        ring = [rng.randrange(256) for _ in range(128)]
        sent = list(ring)
        self.chip.ram_write(0, ring)
        self.chip.write(A_DMA0, dma_word(0, 255, False))      # ring: runs forever
        self.chip.write(A_CTRL, ctrl(enable=1, restart=1))
        wr, total = 0, 0
        while frames is None or total < frames:
            addr = self.dma_addr()
            n = (addr - wr) % 128
            if not n:
                continue
            new = [rng.randrange(256) for _ in range(n)]
            self.chip.ram_write(wr, new)
            sent += new
            total += n
            wr = addr
        self.chip.write(A_DMA0, 0)                             # stop; the FIFO drains
        self.sleep(6 * 10 / actual)
        return {"sent": sent, "count": total, "baud": actual}

    def uart_blocks(self, stream, half=64):
        """Send an iterable of bytes through two halves of the packet RAM."""
        it = iter(stream)

        def block():
            b = []
            for x in it:
                b.append(x)
                if len(b) == half:
                    break
            return b
        cur, h = block(), 0
        if not cur:
            return
        self.chip.ram_write(0, cur)
        self.chip.write(A_DMA0, dma_word(0, len(cur), False))
        nxt = block()
        while nxt:
            h ^= 1
            self.chip.ram_write(half * h, nxt)
            self.wait_dma()
            self.chip.write(A_DMA0, dma_word(half * h, len(nxt), False))
            nxt = block()
        self.wait_dma()

    def uart_text(self, baud, frames=None):
        div, actual = uart_divider(baud, self.hz)
        self.uart_tx_setup(div)
        self.chip.write(A_CTRL, ctrl(enable=1, restart=1))
        lines = []

        def stream():
            n = 1
            while frames is None or n <= frames:
                line = text_line(n)
                lines.append(line)
                if n % 100 == 0:
                    self.log(f"  line {n:,} queued")
                yield from line
                n += 1
        self.uart_blocks(stream())
        self.sleep(6 * 10 / actual)
        return {"sent": b"".join(lines), "count": len(lines), "baud": actual}

    def echo(self, baud, frames=None):
        div, actual = uart_divider(baud, self.hz)
        self.uart_tx_setup(div, engine=0)
        rx = EngineConfig(clkdiv=div, in_base=UART_RX_PIN, jmp_pin=UART_RX_PIN, in_right=True)
        self.apply(setup_writes(1, program("uart_rx"), 0, rx))
        self.chip.write(A_FLAG_CLR, 1)
        self.chip.write(A_DMA1, dma_word(0, 255, True))       # receive ring
        self.chip.write(A_CTRL, ctrl(enable=3, restart=3))
        rd, got, pending, echoed, bad = 0, bytearray(), [], 0, 0
        fifo0 = engine_base(0) + R_FIFO
        while frames is None or echoed < frames:
            addr = self.dma_addr(1)
            n = (addr - rd) % 128
            if n:
                new = [w & 0xFF for w in self.chip.ram_read(rd, n)]
                rd = addr
                got += bytes(new)
                pending += new
                self.out.write(bytes(new).decode("latin-1").replace("\r", "\n"))
                self.out.flush()
                if self.chip.read(A_FLAGS) & 1:
                    bad += 1
                    self.chip.write(A_FLAG_CLR, 1)
                    self.log("\n  (a damaged byte: stop bit missing; wrong baud rate?)")
            if pending:
                room = 4 - ((self.chip.status(0) >> 5) & 7)
                for b in pending[:room]:
                    self.chip.write(fifo0, b)
                echoed += min(room, len(pending))
                del pending[:room]
        self.sleep(6 * 10 / actual)
        return {"received": bytes(got), "count": echoed, "framing_errors": bad, "baud": actual}

    # ----- SPI

    def spi(self, khz=1000, frames=None):
        div, f = spi_divider(khz, self.hz)
        cfg = EngineConfig(clkdiv=div, out_base=MOSI, in_base=MISO, side_base=SCK,
                           autopull=True, pull_thresh=8)
        self.apply(setup_writes(0, program("spi_master"), 0, cfg))
        self.chip.write(A_PIN_SET, 1 << CS)
        self.chip.write(A_PIN_OE, (1 << SCK) | (1 << MOSI) | (1 << CS))
        self.chip.write(A_CTRL, ctrl(enable=1, restart=1))
        tail = 5 * 8 / f + 4e-6         # FIFO + shift register still to go when DMA is done
        n, sent = 0, []
        while frames is None or n < frames:
            n += 1
            msg = spi_message(n)
            sent.append(msg)
            self.chip.ram_write(0, [b << 8 for b in msg])
            self.chip.write(A_PIN_CLR, 1 << CS)
            self.chip.write(A_DMA0, dma_word(0, len(msg), False))
            self.wait_dma()
            self.sleep(tail)
            self.chip.write(A_PIN_SET, 1 << CS)
            if n % 1000 == 0:
                self.log(f"  {n:,} messages")
        return {"sent": sent, "count": n, "sck_hz": f}

    # ----- I2C

    def i2c(self, khz=100, address=0x50, frames=None):
        div, f = i2c_divider(khz, self.hz)
        cfg = EngineConfig(clkdiv=div, out_base=SDA, set_base=SDA, set_count=1, side_base=SCL,
                           in_base=SDA, timeout=2000)
        self.apply(setup_writes(0, i2c_program(), 0, cfg))
        self.chip.write(A_FLAG_CLR, 2)
        self.chip.write(A_CTRL, ctrl(enable=1, restart=1))
        st_addr, fifo = engine_base(0) + R_STATUS, engine_base(0) + R_FIFO
        tail = 6 * 9 * 12 * (div + 1) / self.hz   # what is still queued when the DMA is done
        n, sent, acks, nacks, stuck = 0, [], 0, 0, False
        while frames is None or n < frames:
            n += 1
            msg = i2c_message(n)
            sent.append(msg)
            words = ([i2c_word(address << 1, start=True)] + [i2c_word(b) for b in msg[:-1]]
                     + [i2c_word(msg[-1], stop=True)])
            self.chip.ram_write(0, words)
            self.chip.write(A_DMA0, dma_word(0, len(words), False))
            self.wait_dma()
            self.sleep(tail)
            st = self.chip.read(st_addr)
            for _ in range((st >> 8) & 7):          # the first results (the rest dropped)
                r = self.chip.read(fifo)
                if r & 1:
                    nacks += 1
                else:
                    acks += 1
            if self.chip.read(A_FLAGS) & 2 and not stuck:
                stuck = True
                self.log("  ! SCL or SDA stuck low (bus timeout): is something holding the "
                         "line low, or are the pull-ups missing?")
                self.chip.write(A_FLAG_CLR, 2)
            if n == 1:
                self.log("  the device " + ("answers (ACK)" if acks else
                                            "does not answer (NACK): expected with nothing "
                                            "connected"))
            if n % 1000 == 0:
                self.log(f"  {n:,} messages")
        return {"sent": sent, "count": n, "acks": acks, "nacks": nacks, "scl_hz": f}

    # ----- Ethernet

    def eth(self, frames=None):
        self.chip.eth_start()
        base = self.chip.ETH_TX_BASE
        n, sent = 0, []
        while frames is None or n < frames:
            n += 1
            frame = eth.udp_frame(eth_payload(n))
            img = eth.tx_image(eth.with_fcs(frame))
            self.wait_dma()
            self.sleep(20e-6)        # the last words leave the FIFO: >= 9.6 us between frames
            self.chip.ram_write(base, img)
            self.chip.write(A_DMA0, dma_word(base, len(img), False))
            self.chip.write(A_FLAG_SET, 1)
            sent.append(frame)
            if n % 1000 == 0:
                self.log(f"  {n:,} frames")
        self.wait_dma()
        self.sleep(200e-6)
        return {"sent": sent, "count": n}


def run(link, signal, out, baud=115200, khz=None, address=0x50, frames=None, seed=None):
    """Print the probe card, then send `signal` until Ctrl-C (or `frames`)."""
    hz = getattr(link, "clock_hz", lambda: None)() or NOMINAL_HZ
    for line in describe(signal, hz, baud, khz, address):
        print(line, file=out)
    print("Running" + ("" if frames else ": Ctrl-C to stop") + ".", file=out, flush=True)
    lab = Lab(link, out, hz)
    lab.start()
    try:
        if signal == "uart-random":
            res = lab.uart_random(baud, frames, seed)
        elif signal == "uart-text":
            res = lab.uart_text(baud, frames)
        elif signal == "echo":
            res = lab.echo(baud, frames)
        elif signal == "spi":
            res = lab.spi(1000 if khz is None else khz, frames)
        elif signal == "i2c":
            res = lab.i2c(100 if khz is None else khz, address, frames)
        elif signal == "eth":
            res = lab.eth(frames)
        else:
            raise ValueError(f"unknown signal {signal!r}")
    except KeyboardInterrupt:
        print("\nstopped.", file=out)
        return None
    print(f"done: {res['count']:,} sent.", file=out)
    return res


def list_signals(out):
    print("python3 -m pemu.fpga lab <signal>   (docs/lab-wiring.md is the wiring card)", file=out)
    for name, what in SIGNALS.items():
        print(f"  {name:12s} {what}", file=out)
    print("Options: --baud N (UART signals), --khz N (SPI, I2C clock), --address 0xNN (I2C).",
          file=out)


if __name__ == "__main__":
    # `python3 -m pemu.lab ...` is the lab session runner (sw/pemu/labsession.py);
    # the scope signals above stay under `python3 -m pemu.fpga lab <signal>`.
    import sys

    from .labsession import main
    sys.exit(main())
