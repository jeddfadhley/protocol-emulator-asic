"""Real captures for the classifier's data gate: sigrok-dumps .sr files
(https://github.com/sigrokproject/sigrok-dumps, cloned shallow into a
scratch directory, never committed) turned into record.pasm recordings.

A .sr file is a zip: `metadata` (ini: samplerate, probeN = name,
unitsize, capturefile) and the logic samples, `logic-1` or
`logic-1-1`, `logic-1-2`, ... (unitsize bytes per sample, bit N-1 =
probe N). Each wire is resampled onto PEMU's 50 MHz clock (an edge at
sample s lands on clock round(s * 50 MHz / samplerate), so a capture
sampled at f Hz has 50e6/f clocks of timing resolution) and recorded as
record.pasm would at a given CLKDIV: pulses shorter than 6 ticks are
lost (both edges dropped), intervals wrap modulo 65,536 ticks.

Labels come from the directory (and the probe's name for buses); see
LABELS / label_for().
"""

import configparser
import io
import os
import re
import zipfile

import numpy as np

CLK_HZ = 50e6
MIN_GAP = 6

_UNITS = {"hz": 1, "khz": 1e3, "mhz": 1e6, "ghz": 1e9}


def _rate(s):
    m = re.match(r"\s*([\d.]+)\s*([kKmMgG]?[hH]z)?", s)
    return float(m.group(1)) * _UNITS[(m.group(2) or "Hz").lower()]


def read_meta(path):
    """(samplerate, unitsize, {probe index (0-based): name}, data members)."""
    with zipfile.ZipFile(path) as z:
        text = z.read("metadata").decode("utf-8", "replace")
        names = z.namelist()
    cp = configparser.ConfigParser(strict=False, interpolation=None)
    cp.read_string(text)
    dev = cp[[s for s in cp.sections() if s.startswith("device")][0]]
    rate = _rate(dev.get("samplerate", "0 Hz")) if "samplerate" in dev else 0
    unit = int(dev.get("unitsize", "1"))
    probes = {}
    for k, v in dev.items():
        m = re.fullmatch(r"probe\s*(\d+)", k)
        if m:
            probes[int(m.group(1)) - 1] = v.strip()
    cap = dev.get("capturefile", "logic-1")
    members = [n for n in names if n == cap] or \
        sorted((n for n in names if n.startswith(cap + "-")), key=lambda n: int(n.rsplit("-", 1)[1]))
    return rate, unit, probes, members


def edges(path, chans, max_edges=6000, chunk=1 << 24):
    """{chan: (initial level, [sample index of each edge])} for the given
    0-based channels, stopping once every channel has max_edges edges."""
    rate, unit, probes, members = read_meta(path)
    dt = {1: np.uint8, 2: np.uint16, 4: np.uint32, 8: np.uint64}[unit]
    out = {c: [None, []] for c in chans}
    base, prev = 0, None
    with zipfile.ZipFile(path) as z:
        for mem in members:
            with z.open(mem) as f:
                rest = b""
                while True:
                    buf = f.read(chunk)
                    if not buf:
                        break
                    buf = rest + buf
                    n = len(buf) // unit
                    rest = buf[n * unit:]
                    a = np.frombuffer(buf[:n * unit], dtype=dt)
                    if prev is None:
                        for c in chans:
                            out[c][0] = int((a[0] >> c) & 1)
                        prev = a[0]
                    full = np.concatenate(([prev], a))
                    d = full[1:] ^ full[:-1]
                    idx = np.nonzero(d)[0]
                    for c in chans:
                        if len(out[c][1]) >= max_edges:
                            continue
                        sel = idx[((d[idx] >> c) & 1).astype(bool)]
                        out[c][1].extend((sel + base).tolist())
                    prev = a[-1]
                    base += n
                    if all(len(out[c][1]) >= max_edges for c in chans):
                        return rate, out
    return rate, out


def to_ticks(samples, rate, clkdiv=0):
    """Edge times on PEMU's clock, in ticks of CLKDIV + 1 clocks."""
    s = np.asarray(samples, dtype=np.float64)
    return np.floor(np.round(s * CLK_HZ / rate) / (clkdiv + 1)).astype(np.int64)


def record(level0, times, max_runs=1022, min_gap=MIN_GAP):
    """record.pasm words from edge times (ticks): a pulse shorter than
    min_gap ticks is lost (its two edges dropped); intervals wrap at 2^16.
    Word 0 = the level after the first edge, word 1 = the time to it
    (6 here: it is ignored), then up to max_runs intervals."""
    t = list(times)
    lvl = level0
    kept = []
    for x in t:                        # drop pulses shorter than min_gap
        if kept and x - kept[-1] < min_gap:
            kept.pop()
            lvl ^= 1                   # (both edges gone: level unchanged)
            continue
        kept.append(x)
    del lvl
    if len(kept) < 2:
        return None
    first_after = level0 ^ 1
    # level0 is the level before times[0]; dropping pairs keeps parity
    words = [first_after, 6]
    for a, b in zip(kept, kept[1:]):
        words.append((b - a) & 0xFFFF)
        if len(words) - 2 >= max_runs:
            break
    return words


# directory -> family; probe-name patterns for which wire carries what
LABELS = {
    "uart": "NRZ", "dmx512": "NRZ", "can": "NRZ", "midi": "NRZ", "usb": "NRZ",
    "ir/nec": "PULSE", "ir/sirc": "PULSE", "ir/rc-5": "MANCH", "ir/rc-6": "MANCH",
    "dali": "MANCH", "onewire": "ONEWIRE", "led/ws281x": "PWMBIT", "led/ws2812b_neopixel24": "PWMBIT",
    "led/ws281x_rgbw": "PWMBIT", "pwm": "PWM", "sent": "PULSE", "wiegand": "PULSE",
    "i2c": "BUS", "spi": "BUS", "ps2": "BUS",
}
