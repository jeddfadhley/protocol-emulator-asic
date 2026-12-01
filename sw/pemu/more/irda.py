"""IrDA SIR: the infrared link of IrDA 1.0 (2400-115200 baud), as used by
old phones, PDAs, printers and many meters and data loggers today.

On the wire it is an ordinary UART frame (a start bit, 8 data bits LSB
first, a stop bit), but sent as light: each 0 bit is a short flash of 3/16
of the bit time at the start of the bit, and a 1 bit is no light. The start
bit is therefore always a flash, and the stop bit and the idle line are dark.
The receiving IR module turns light into a low pulse on its output.

`irda_tx` drives the LED (active high) from engine 0 and `irda_rx` decodes
the receiver module's output (active low) on engine 1. Both use 16 ticks per
bit, so the flash is exactly 3 ticks.

The models here are written from the IrDA physical-layer spec, not from the
firmware: `IrdaReceiver` watches the LED pin and decodes and checks every
flash (width and position); `IrdaTransmitter` drives the receiver input like
a remote IrDA port, with its own baud rate and optional faults; `IrLink`
points the LED at the receiver module (inverts and delays the light).

Pins: LED = uo_out[0] (pin 8), receiver module = ui_in[0] (pin 8 input).
"""

from ..host import EngineConfig, ctrl
from ..model import A_CTRL
from . import program

LED = 8             # uo_out[0]: the IR LED driver, 1 = light
RX = 8              # ui_in[0]: the IR receiver module's output, 0 = light

TICKS_PER_BIT = 16
PULSE_TICKS = 3     # 3/16 of a bit

# Real speed at 50 MHz: CLKDIV = 50e6 / (16 * baud) - 1.
CLKDIV_115200 = 26  # 432 clocks per bit: 115,741 baud (+0.47%), 1.62 us flash
CLKDIV_9600 = 324   # 5200 clocks per bit: 9615 baud (+0.16%)

# The simulations run faster than real time (2 clocks per tick, 32 per bit:
# 1.56 Mbaud at 50 MHz). The timing is in ticks, so it scales exactly.
SIM_DIV = 1
SIM_BIT = TICKS_PER_BIT * (SIM_DIV + 1)


def tx_cfg(clkdiv=SIM_DIV):
    return EngineConfig(clkdiv=clkdiv, out_base=LED, set_base=LED, set_count=1, out_right=True)


def rx_cfg(clkdiv=SIM_DIV):
    return EngineConfig(clkdiv=clkdiv, in_base=RX, in_right=True, timeout=9)


def rx_word(word):
    """(byte, stop_ok) from an irda_rx word."""
    return word & 0xFF, bool(word >> 8 & 1)


# ----- device models -----

class IrdaReceiver:
    """A spec IrDA SIR decoder watching the LED pin (a monitor).

    Records every flash as (start clock, width). `decode()` then rebuilds the
    UART frames: the first flash is a start bit at t0; bit k (1-8 data, 9
    stop) is a 0 if a flash starts within 1/8 bit of t0 + k bits, else a 1.
    It reports a flash anywhere else, a flash in the stop bit (framing
    error) and a flash whose width is not 3/16 bit within `width_tol`."""

    def __init__(self, pin, bit_clocks, width_tol=0.05):
        self.pin, self.bit = pin, bit_clocks
        self.width_tol = width_tol
        self.flashes = []
        self.t, self.prev, self.rise = 0, 0, None

    def step(self, wires):
        v = (wires >> self.pin) & 1
        if v and not self.prev:
            self.rise = self.t
        if self.prev and not v and self.rise is not None:
            self.flashes.append((self.rise, self.t - self.rise))
        self.prev = v
        self.t += 1

    def decode(self):
        """Returns (frames, errors); frames are (byte, stop_ok, t0)."""
        bit, frames, errors = self.bit, [], []
        want = bit * 3 / 16
        for t, w in self.flashes:
            if abs(w - want) > self.width_tol * want:
                errors.append(f"flash at {t}: {w} clocks, want {want:.1f} (3/16 bit)")
        i = 0
        while i < len(self.flashes):
            t0 = self.flashes[i][0]
            i += 1
            value, stop_ok = 0, True
            for k in range(1, 10):
                slot = t0 + k * bit
                hit = i < len(self.flashes) and abs(self.flashes[i][0] - slot) <= bit / 8
                if i < len(self.flashes) and not hit and self.flashes[i][0] < slot - bit / 8:
                    errors.append(f"flash at {self.flashes[i][0]} between bit slots")
                    i += 1
                    hit = i < len(self.flashes) and abs(self.flashes[i][0] - slot) <= bit / 8
                if hit:
                    i += 1
                    if k == 9:
                        stop_ok = False
                        errors.append(f"framing error: flash in the stop bit at {slot:.0f}")
                elif k <= 8:
                    value |= 1 << (k - 1)
            frames.append((value, stop_ok, t0))
        return frames, errors


class IrdaTransmitter:
    """A remote IrDA SIR port seen through an IR receiver module: drives a
    ui pin low for each flash (a ui device). `bit_clocks` may be fractional
    (a sender whose clock is off). Bytes listed in `bad_stop` get a flash in
    their stop bit (a framing error). Starts when `go` is set."""

    def __init__(self, data, bit_clocks, pulse=3 / 16, gap_bits=1, bad_stop=()):
        self.go, self.done = False, False
        self.level = 1
        self._plan = self._run(list(data), bit_clocks, pulse, gap_bits, set(bad_stop))

    def _run(self, data, bit, pulse, gap_bits, bad_stop):
        flashes = []        # (start, end) clocks
        t = 2 * bit
        for n, b in enumerate(data):
            zeros = [0] + [k + 1 for k in range(8) if not (b >> k) & 1]
            if n in bad_stop:
                zeros.append(9)
            for k in zeros:
                s = round(t + k * bit)
                flashes.append((s, s + round(pulse * bit)))
            t += (10 + gap_bits) * bit
        end = round(t + 2 * bit)
        now = 0
        for s, e in flashes:
            while now < s:
                yield 1
                now += 1
            while now < e:
                yield 0
                now += 1
        while now < end:
            yield 1
            now += 1
        self.done = True
        while True:
            yield 1

    def step(self, wires):
        if self.go:
            self.level = next(self._plan)
        return self.level


class IrLink:
    """The LED shining on an IR receiver module across the room: the
    module's output (a ui device) is low while the LED is lit, `delay`
    clocks later (the module's response time)."""

    def __init__(self, led_pin, delay=3):
        self.pin = led_pin
        self.pipe = [1] * delay

    def step(self, wires):
        self.pipe.append(1 - ((wires >> self.pin) & 1))
        return self.pipe.pop(0)


# ----- scenarios -----

async def _tx_setup(b, data, engine=0, clkdiv=SIM_DIV):
    await b.setup(engine, program("irda_tx"), 0, tx_cfg(clkdiv))
    await b.ram_write(0, list(data))
    await b.dma(engine, 0, len(data))


async def irda_tx(b):
    """Send 8 bytes (incl. 0x00: nine flashes, and 0xFF: only the start
    flash) from the packet RAM by DMA. A spec decoder on the LED pin gets
    every byte, every flash is exactly 3/16 bit (6 clocks) wide and starts
    exactly on the 32-clock bit grid, and the bytes follow each other with
    exactly one stop bit (320 clocks per byte)."""
    data = b"IrDA\x00\xff\x55\xa5"
    mon = b.monitor(IrdaReceiver(LED, SIM_BIT))
    await _tx_setup(b, data)
    await b.start(1)
    await b.run_until(lambda: len(mon.flashes) >= sum(1 + 8 - bin(x).count("1") for x in data),
                      limit=len(data) * 10 * SIM_BIT + 2000)
    await b.run(2 * SIM_BIT)
    frames, errors = mon.decode()
    assert not errors, errors
    assert bytes(f[0] for f in frames) == data, frames
    assert all(f[1] for f in frames)
    assert {w for _, w in mon.flashes} == {PULSE_TICKS * (SIM_DIV + 1)}, mon.flashes
    t0 = frames[0][2]
    assert all((t - t0) % SIM_BIT == 0 for t, _ in mon.flashes), "flash off the bit grid"
    assert [f[2] - t0 for f in frames] == [10 * SIM_BIT * k for k in range(len(data))], \
        [f[2] - t0 for f in frames]


async def _rx_run(b, data, bit_clocks, bad_stop=()):
    src = b.ui(IrdaTransmitter(data, bit_clocks, bad_stop=bad_stop), RX - 8)
    await b.setup(1, program("irda_rx"), 0, rx_cfg())
    await b.dma(1, 0, 64, rx=True)
    await b.start(2)
    src.go = True
    await b.run_until(lambda: src.done, limit=(len(data) + 2) * 11 * SIM_BIT + 2000)
    addr, _ = await b.dma_state(1)
    return [rx_word(w) for w in await b.ram_read(0, addr)]


async def irda_rx(b):
    """Receive from a spec IrDA sender: 0x00, 0xFF and text, a byte with a
    flash in its stop bit (reported as a framing error, the next byte is
    still received), and two bytes sent back to back with no idle time."""
    data = b"\x00\xffSIR\x81\x7e"
    got = await _rx_run(b, data, SIM_BIT, bad_stop=[3])
    assert [g[0] for g in got] == list(data), got
    assert [g[1] for g in got] == [k != 3 for k in range(len(data))], got


async def _rx_drift(b, scale):
    data = b"\xff\x00\xfe\x7fOK"
    got = await _rx_run(b, data, SIM_BIT * scale)
    assert got == [(x, True) for x in data], (scale, got)


async def irda_rx_slow(b):
    """The sender's clock is 2.5% slow (IrDA allows 0.87%): 0xFF (nothing to
    re-time on for 9 bits) and 0x00 still decode."""
    await _rx_drift(b, 1.025)


async def irda_rx_fast(b):
    """The sender's clock is 2.5% fast."""
    await _rx_drift(b, 0.975)


async def irda_loopback(b):
    """Engine 0 sends a string through the LED; an IR receiver module
    (IrLink) sees it and engine 1 decodes it. A spec decoder on the LED
    checks the light at the same time."""
    data = b"Hello, IrDA \x00\xff!"
    mon = b.monitor(IrdaReceiver(LED, SIM_BIT))
    b.ui(IrLink(LED), RX - 8)
    await _tx_setup(b, data, engine=0)
    await b.setup(1, program("irda_rx"), 0, rx_cfg())
    await b.dma(1, 64, 64, rx=True)
    await b.write(A_CTRL, ctrl(enable=3, restart=3))
    await b.run(len(data) * 10 * SIM_BIT + 400)
    addr, _ = await b.dma_state(1)
    got = [rx_word(w) for w in await b.ram_read(64, addr - 64)]
    assert got == [(x, True) for x in data], got
    frames, errors = mon.decode()
    assert not errors and bytes(f[0] for f in frames) == data, (frames, errors)


SCENARIOS = [irda_tx, irda_rx, irda_rx_slow, irda_rx_fast, irda_loopback]
