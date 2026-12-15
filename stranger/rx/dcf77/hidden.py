"""Receive-round hidden test for dcf77 (sigrok decoder "dcf77").

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. See NOTES.md for every choice.

Spec: PTB, DCF77 time code (https://www.ptb.de/cms/en/ptb/fachabteilungen/
abt4/fb-44/ag-442/dissemination-of-legal-time/dcf77/dcf77-time-code.html)
and PTB-Mitteilungen 119 (2009) No. 3, "Zeit- und Normalfrequenzverbreitung
mit DCF77" (amplitude modulation, time code). The signal is what a DCF77
receiver module puts out: line high while the carrier amplitude is reduced
(0.1 s = bit 0, 0.2 s = bit 1, at the start of seconds 0..58), low otherwise;
second 59 has no reduction (minute mark).

Clock: 50 kHz, not 50 MHz. One DCF77 message is one minute (60 s); even 4
minutes are 12e9 clocks at 50 MHz. 8 minutes plus the lead-in are about
482 s: at 100 kHz that is 48.2M clocks (too long), at 50 kHz 24.1M (fits).
50 kHz is the highest 1-2-5 round clock that fits.
"""
import calendar
import datetime

DECODER = "dcf77"
CHANNELS = {"data": 16}            # ui_in[0]
OPTIONS = {}                       # the decoder has no options
STACK = ()
ANNOTATION = "raw-bit"             # one text per time-code bit 0..58: all the content
SAMPLERATE = 50e6 / 1000           # 50 kHz (see module docstring)
TAIL_CLOCKS = 10_000               # 0.2 s of idle after the signal

N_MESSAGES = 8

KEYS = ("special", "call", "summer_announce", "cest", "cet", "leap_announce",
        "minute", "hour", "day", "weekday", "month", "year")

# ---- timing (seconds), see NOTES.md / TASK.md ----
W0 = (0.080, 0.120)        # high time of a 0 bit (nominal 0.100)
W1 = (0.180, 0.220)        # high time of a 1 bit (nominal 0.200)
JIT = 0.010                # leading edge within +-10 ms of its second mark
LEAD = (1.70, 1.75)        # idle from signal start to the first minute's second 0 mark

CORNERS = ["fast", "slow", "close"]


def _msg(rng, date, minute, hour, special, call, a1, cest, a2):
    return {"special": special, "call": call, "summer_announce": a1,
            "cest": cest, "cet": 1 - cest, "leap_announce": a2,
            "minute": minute, "hour": hour, "day": date.day,
            "weekday": date.isoweekday(), "month": date.month, "year": date.year % 100}


def _rand_date(rng):
    y = rng.randrange(2000, 2100)
    m = rng.randrange(1, 13)
    d = rng.randrange(1, calendar.monthrange(y, m)[1] + 1)
    return datetime.date(y, m, d)


def _date_with_weekday(rng, wd):
    while True:
        d = _rand_date(rng)
        if d.isoweekday() == wd:
            return d


def _random_msg(rng, date):
    return _msg(rng, date, rng.randrange(60), rng.randrange(24), rng.randrange(1 << 14),
                rng.randrange(2), rng.randrange(2), rng.randrange(2), rng.randrange(2))


def messages(rng):
    leap_years = [y for y in range(2000, 2100) if calendar.isleap(y)]
    msgs = [
        # every field at its top: 23:59, 31 Dec 2099, all flags and special bits set
        _msg(rng, datetime.date(2099, 12, 31), 59, 23, (1 << 14) - 1, 1, 1, 1, 1),
        # every field at its bottom: 00:00, 1 Jan 2000, nothing set, CET
        _msg(rng, datetime.date(2000, 1, 1), 0, 0, 0, 0, 0, 0, 0),
        # 29 February of a leap year
        _random_msg(rng, datetime.date(rng.choice(leap_years), 2, 29)),
        # a Monday (weekday 1) and a Sunday (weekday 7)
        _random_msg(rng, _date_with_weekday(rng, 1)),
        _random_msg(rng, _date_with_weekday(rng, 7)),
    ]
    while len(msgs) < N_MESSAGES:
        msgs.append(_random_msg(rng, _rand_date(rng)))
    rng.shuffle(msgs)
    return msgs


def payload_bits(msg):
    # special 14, call 1, summer announce 1, CEST 1, CET 1, leap announce 1,
    # minute 7, hour 6, day 6, weekday 3, month 5, year 8 (constant bits 0
    # and 20 and the three parity bits are framing/check, not counted)
    return 54


def _bcd(v, width):
    b = (v % 10) | (v // 10) << 4
    return [(b >> i) & 1 for i in range(width)]


def bits_of(m):
    """The 59 time-code bits (seconds 0..58) of one message."""
    b = [0]
    b += [(m["special"] >> i) & 1 for i in range(14)]
    b += [m["call"], m["summer_announce"], m["cest"], m["cet"], m["leap_announce"], 1]
    mi = _bcd(m["minute"], 7)
    b += mi + [sum(mi) & 1]
    hr = _bcd(m["hour"], 6)
    b += hr + [sum(hr) & 1]
    date = _bcd(m["day"], 6) + _bcd(m["weekday"], 3) + _bcd(m["month"], 5) + _bcd(m["year"], 8)
    b += date + [sum(date) & 1]
    assert len(b) == 59
    return b


def expected(msgs):
    out = []
    for m in msgs:
        out += ["Bit %d: %d" % (c, v) for c, v in enumerate(bits_of(m))]
    return out


def stimulus(msgs, rng, corner=None):
    sr = SAMPLERATE
    if corner is None:
        lead = rng.uniform(*LEAD)
    elif corner == "slow":
        lead = LEAD[1]
    else:
        lead = LEAD[0]
    edges = []                      # (rise time, fall time) in seconds
    k = 0                           # pulse counter (for the "close" corner)
    for n, m in enumerate(msgs):
        t_min = lead + 60.0 * n     # second 0 mark of this minute
        for c, bit in enumerate(bits_of(m)):
            w = W1 if bit else W0
            if corner is None:
                off, width = rng.uniform(-JIT, JIT), rng.uniform(*w)
            elif corner == "fast":
                off, width = -JIT, w[0]
            elif corner == "slow":
                off, width = JIT, w[1]
            elif corner == "close":
                # seconds alternately 20 ms short and long; 0s longest, 1s shortest
                off, width = (-JIT if k % 2 else JIT), (w[0] if bit else w[1])
            else:
                raise ValueError(f"unknown corner {corner!r}")
            k += 1
            rise = t_min + c + off
            edges.append((rise, rise + width))
    end = lead + 60.0 * len(msgs)   # end of the last minute's second 59
    sig, pos = [], 0
    hi = 1 << CHANNELS["data"]
    for rise, fall in edges:
        a, b = round(rise * sr), round(fall * sr)
        sig += [0] * (a - pos)
        sig += [hi] * (b - a)
        pos = b
    sig += [0] * (round(end * sr) - pos)
    return sig
