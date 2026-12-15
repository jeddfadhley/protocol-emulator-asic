"""DCF77 time-code transmitter on PEMU (stranger test).

The firmware (dcf77_tx.pasm) makes all of the signal: the 100/200 ms pulses,
the 1 s bit period, the missing pulse of bit 59 (the minute mark) and the
three even-parity bits. The host only packs each minute's 56 data bits
(DCF77 bits 0-20, 21-27, 29-34, 36-57) into four words.

The chip clock is 10 kHz here (SAMPLERATE): a DCF77 minute is 60 s, which
at 50 MHz would be 3e9 clocks, far too many to simulate. The firmware only
counts ticks, so at any other clock the host sets CLKDIV = clk / 100 Hz - 1
(at most 65535, so up to 6.5 MHz with a 10 ms tick; see NOTES.md).
"""
import calendar
import datetime
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "sw"))
from pemu.asm import assemble_file          # noqa: E402
from pemu.host import EngineConfig          # noqa: E402

PIN = 8                        # uo_out[0], idles low
CLK = 10_000                   # chip clock (Hz)
DIV = CLK // 100 - 1           # one tick = 10 ms
DECODER = "dcf77"
CHANNELS = {"data": PIN}
OPTIONS = {}
SAMPLERATE = float(CLK)
ANNOTATION = "raw-bit"         # "Bit n: v" for every bit 0-58 of each minute
MINUTES = 3


def bcd(v, width):
    b = (v // 10) << 4 | (v % 10)
    return [(b >> i) & 1 for i in range(width)]


def frame(rng):
    """One random minute: the 59 bits 0-58, parity bits included."""
    year = rng.randrange(2000, 2100)
    month = rng.randrange(1, 13)
    day = rng.randrange(1, calendar.monthrange(year, month)[1] + 1)
    dow = datetime.date(year, month, day).isoweekday()     # 1 = Monday
    hour, minute = rng.randrange(24), rng.randrange(60)
    cest = rng.randrange(2)
    bits = [0]                                             # start of minute
    bits += [rng.randrange(2) for _ in range(14)]          # special bits 1-14
    bits += [rng.randrange(2)]                             # 15 call bit
    bits += [rng.randrange(2)]                             # 16 summer time announcement
    bits += [cest, 1 - cest]                               # 17 CEST, 18 CET
    bits += [rng.randrange(2)]                             # 19 leap second announcement
    bits += [1]                                            # 20 start of time
    m = bcd(minute, 7)
    h = bcd(hour, 6)
    d = bcd(day, 6) + bcd(dow, 3) + bcd(month, 5) + bcd(year % 100, 8)
    bits += m + [sum(m) & 1] + h + [sum(h) & 1] + d + [sum(d) & 1]
    assert len(bits) == 59
    return bits


def words(bits):
    """The 56 data bits (parities left out: the firmware makes them), LSB first."""
    data = bits[0:28] + bits[29:35] + bits[36:58]
    v = sum(b << i for i, b in enumerate(data))
    return [(v >> (16 * k)) & 0xFFFF for k in range(4)]


async def scenario(b, rng):
    frames = [frame(rng) for _ in range(MINUTES)]
    prog = assemble_file(os.path.join(os.path.dirname(__file__), "dcf77_tx.pasm"))
    cfg = EngineConfig(clkdiv=DIV, out_base=PIN, out_count=1, set_base=PIN, set_count=1,
                       out_right=True, autopull=True, pull_thresh=16,
                       crc_out=True, crc_poly=0x8000, crc_init=0, x=20)
    await b.setup(0, prog, 0, cfg)
    await b.send(0, words(frames[0]))        # first minute in the FIFO before start
    await b.start(1)
    for f in frames[1:]:
        await b.send(0, words(f))            # polls for FIFO space
    # 2 s lead-in + 60 s per minute; the last minute ends with bit 58's pulse
    end = (2 + 60 * MINUTES - 1) * CLK
    await b.run(max(0, end - b.cycles))
    return [f"Bit {i}: {v}" for f in frames for i, v in enumerate(f)]
