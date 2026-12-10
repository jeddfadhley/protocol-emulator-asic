"""v5 stage 4 scenarios: three engines at once. Each runs on any bench
(Python model or RTL), like sw/pemu/scenarios.py.

- three_protocols: UART transmit (engine 0), an SPI master (engine 1) and a
  WS2812 LED strip (engine 2, fed from the packet RAM by DMA channel 2), all
  started by one CTRL write and running at the same time. Each device model
  checks its protocol bit for bit, and the WS2812 timing is checked to the
  clock while the other two are busy.
- music_three_voices: `tone` on all three engines (main's
  music.tone_program(v)), voice v switched on flag v, voice 2 on uio[5].
  Every half wave of every voice is checked to the tick.
"""

from . import music
from .host import EngineConfig
from .model import A_PIN_CLR, A_PIN_OE, A_PIN_SET, A_FEATURES
from .periph import PulseRecorder, SpiSlave, UartSink


class Activity:
    """Records the clocks at which any of `pins` changes (a monitor)."""

    def __init__(self, pins):
        self.mask = sum(1 << p for p in pins)
        self.t = 0
        self.prev = None
        self.changes = []

    def step(self, wires):
        v = wires & self.mask
        if self.prev is not None and v != self.prev:
            self.changes.append(self.t)
        self.prev = v
        self.t += 1
        return 0


def ws2812_bits(runs, n):
    """The first n bits of a WS2812 stream from (level, length) runs, each
    checked for the shape of ws2812.pasm at CLKDIV 0: 3 high + 7 low (a 0),
    6 high + 5 low (a 1)."""
    if runs and runs[0][0] == 0:
        runs = runs[1:]  # idle low before the first bit
    bits = []
    for i in range(n):
        (hl, hn), (ll, ln) = runs[2 * i], runs[2 * i + 1] if 2 * i + 1 < len(runs) else (0, 999)
        assert hl == 1 and ll == 0, f"bit {i}: levels {hl} {ll}"
        assert hn in (3, 6), f"bit {i}: high for {hn}"
        if i < n - 1:
            assert hn + ln == (11 if hn == 6 else 10), f"bit {i}: period {hn + ln}"
        bits.append(int(hn == 6))
    return bits


LED_COLOURS = [0x10FF00, 0x00FF00, 0x0000FF, 0x5A3CA5, 0xFFFFFF, 0x000000,
               0x123456, 0xC0FFEE, 0x0F0F0F, 0xA5A5A5, 0x800001, 0x7E7E7E]
LED_RAM = 600      # beyond v4's 128 words: only the wide DMA registers reach it


async def three_protocols(b):
    """UART + SPI + WS2812 on engines 0, 1, 2 at the same time."""
    from .scenarios import (CS, LED_PIN, MISO, MOSI, SCK, UART_CPB, UART_DIV, UART_TX_PIN,
                            program, spi_cfg)
    assert (await b.read(A_FEATURES)) >> 3 & 7 == 3, "three engines"
    msg = b"three at once\r\n"
    uart = b.monitor(UartSink(UART_TX_PIN, UART_CPB))
    spi_dev = b.gpio(SpiSlave(SCK, MOSI, MISO, CS, responses=[0xC3, 0x5A, 0x01, 0xFE]))
    led = b.monitor(PulseRecorder(LED_PIN))
    act = [b.monitor(Activity([UART_TX_PIN])), b.monitor(Activity([SCK])),
           b.monitor(Activity([LED_PIN]))]

    await b.setup(0, program("uart_tx"), 0,
                  EngineConfig(clkdiv=UART_DIV, out_base=UART_TX_PIN, set_base=UART_TX_PIN,
                               set_count=1, out_right=True, x=7))
    await b.setup(1, program("spi_master"), 0, spi_cfg())
    await b.setup(2, program("ws2812"), 0,
                  EngineConfig(clkdiv=0, side_base=LED_PIN, autopull=True, pull_thresh=8))
    # the strip's bytes (G, R, B per LED) in the packet RAM, one per word,
    # streamed to engine 2 by DMA channel 2
    grb = []
    for c in LED_COLOURS:
        grb += [(c >> 16) & 255, (c >> 8) & 255, c & 255]
    await b.ram_write(LED_RAM, [x << 8 for x in grb])
    await b.dma(2, LED_RAM, len(grb))
    await b.write(A_PIN_SET, (1 << UART_TX_PIN) | (1 << CS))
    await b.write(A_PIN_OE, (1 << SCK) | (1 << MOSI) | (1 << CS))
    await b.start(7)                   # one CTRL write restarts all three
    await b.write(A_PIN_CLR, 1 << CS)
    # UART bytes and SPI bytes from the host, while the strip streams
    await b.send(0, list(msg[:4]))
    sent = [0x9F, 0x12, 0x34, 0x56]
    await b.send(1, [x << 8 for x in sent])
    await b.send(0, list(msg[4:]))
    got = await b.drain(1, 4)
    await b.run_until(lambda: len(uart.bytes) >= len(msg), 400_000)
    try:
        await b.run_until(lambda: len(led.runs) >= 2 * len(grb) * 8, 400_000)
    except TimeoutError:
        raise AssertionError(f"LED: {len(led.runs)} runs, {led.runs[:6]} ... {led.runs[-6:]}")
    await b.run(100)
    await b.write(A_PIN_SET, 1 << CS)

    assert bytes(uart.bytes) == msg, uart.bytes
    assert not uart.errors, uart.errors
    assert spi_dev.received == sent, spi_dev.received
    assert got == [0xC3, 0x5A, 0x01, 0xFE], [hex(g) for g in got]
    bits = ws2812_bits(led.runs, 8 * len(grb))
    value = int("".join(map(str, bits)), 2)
    assert value == int.from_bytes(bytes(grb), "big"), hex(value)
    # the three really overlapped: each protocol's line was busy inside
    # the time the other two were
    spans = [(a.changes[0], a.changes[-1]) for a in act]
    start, end = max(s for s, _ in spans), min(e for _, e in spans)
    assert start < end, f"not concurrent: {spans}"


async def music_three_voices(b):
    """Three `tone` voices (engines 0, 1, 2 on uio[7], uio[6], uio[5]),
    each on its own flag. At CLKDIV 0 (one tick per clock, to keep the RTL
    run short) every half wave must last exactly X + 4 clocks."""
    tick = 1 / music.CLK_HZ
    notes = [(["C9", "G8"]), (["E9", "B8"]), (["G9", "D9"])]
    recs = [b.monitor(PulseRecorder(p)) for p in music.VOICE_PINS]
    await music.voices_start(b, voices=3, clkdiv=0, gaps=(1, 1, 1))
    oe_expected = sum(1 << p for p in music.VOICE_PINS)
    assert (await b.read(A_PIN_OE)) & 0xFF == oe_expected
    halves = []
    for k in range(2):
        hs = []
        for v in range(3):
            n = music.note_number(notes[v][k])
            assert await music.voice_play(b, v, n, tick_s=tick)
            hs.append(music.half_period_x(n, tick) + 4)
        halves.append(hs)
        await b.run(12 * max(hs) + 400)
    await b.run(200)
    for v, rec in enumerate(recs):
        runs = rec.runs[1:]   # from the first rising edge: the first note's wave
        first, second = halves[0][v], halves[1][v]
        # the first note's halves, then (after the switch on flag v, which
        # comes at the end of a high half, then a silent gap) the second's
        lens = [n for _, n in runs]
        assert first in lens and second in lens, (v, first, second, runs[:8])
        k = lens.index(second)
        # the first run is the gap of silence and the first low half; then
        # every whole half wave is the first note's, up to the switch (on
        # flag v, at the end of a high half: the gap again, then the second
        # note's first low half), then every one is the second note's (up
        # to the last, still running)
        assert all(n == first for n in lens[1:k - 1]), (v, lens[:k])
        assert lens[k - 1] > second and lens[0] > first, (v, lens[0], lens[k - 1])
        assert all(n == second for n in lens[k:-1]), (v, lens[k:])
        assert len(lens[k:-1]) >= 4 and k - 2 >= 4, (v, k, len(lens))


S4_SCENARIOS = [three_protocols, music_three_voices]
