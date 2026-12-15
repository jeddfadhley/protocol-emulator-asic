"""Real logic-analyser captures for "What is this wire?": public
sigrok-dumps (https://github.com/sigrokproject/sigrok-dumps, cloned into a
scratch directory, never committed) turned into record.pasm recordings,
the VAL/TEST split by directory, and scoring at family level.

A read-only copy of the v5 branch's sw/pemu/nn/sigrok_dumps.py (loader,
catalogue, labels) and sw/pemu/nn/rules_baseline.py (recordings on one
timeline for two-wire buses, FAMILY_OF, fine labels, failure tags,
summary), without the neural net's parts, so that main can score
autodetect on exactly the windows the net and its baseline use.

    python3 -m pemu.realcaptures DUMPS_DIR [VAL|TEST|both] [--failures] [--module PATH]

`--module` scores another copy of autodetect.py (the "before" version).
"""

import configparser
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
    kept = []
    for x in times:                    # drop pulses shorter than min_gap
        if kept and x - kept[-1] < min_gap:
            kept.pop()                 # (both edges gone: the level after
            continue                   # them is the level before: parity kept)
        kept.append(x)
    if len(kept) < 2:
        return None
    words = [level0 ^ 1, 6]            # level0 = the level before times[0]
    for a, b in zip(kept, kept[1:]):
        words.append((b - a) & 0xFFFF)
        if len(words) - 2 >= max_runs:
            break
    return words


# ----- the labelled catalogue -----
# (path glob under the dumps root, family, probe-name regex). Families as
# data.FAMILIES; "BUS" entries are two-wire (clock regex, data regex) and
# also give CLOCK single-wire tests (the clock wire alone). Probe names are
# the capture's own; a regex of None takes channel 0.
SINGLE = [
    ("uart/**/*.sr", "NRZ", r"(?i)(^|[ /_])(tx|rx|rxtx|txd|rxd|utxd1|urxd1|td_232|rd_232|lin-bus|sdo)$"),
    ("uart/toim4243/*.sr", "PULSE", r"(?i)(td_led|rd_led)$"),          # IrDA SIR pulses
    ("dmx512/**/*.sr", "NRZ", r"(?i)^dmx\+?$"),
    ("can/**/*.sr", "NRZ", r"(?i)^(can_l|can_rx|0)$"),
    ("usb/setup/usb_reset_and_setup_lowspeed.sr", "NRZ", r"(?i)^dm$"),
    ("usb/hid/mouse/logitech_rx250/*.sr", "NRZ", r"^David Prowse$"),   # low-speed D-
    ("rfid/em4100/rdm630/*.sr", "NRZ", r"^RX$"),                       # the reader's UART
    ("ir/nec/**/*.sr", "PULSE", r"(?i)^(ir|ir toy irdetect)$"),
    ("ir/other/nec_ru-m111/*.sr", "PULSE", r"(?i)^ir toy irdetect$"),
    ("ir/sirc/*.sr", "PULSE", r"(?i)^ir$"),
    ("sent/*.sr", "PULSE", None),
    ("wiegand/**/*.sr", "PULSE", r"^[01]$"),
    ("ir/rc-5/**/*.sr", "MANCH", r"(?i)irdetect$"),
    ("ir/rc-6/**/*.sr", "MANCH", r"(?i)^ir$"),
    ("dali/**/*.sr", "MANCH", r"(?i)^d0$"),
    ("spdif/more/*.sr", "MANCH", r"^(D6|6)$"),                          # biphase-mark
    ("spdif/pcm2707/pcm2707_attach_usb_24mhz.sr", "MANCH", r"^S/PDIF$"),
    ("onewire/**/*.sr", "ONEWIRE", r"(?i)^(owr|0)$"),
    ("onewire/ds2408/*.sr", "ONEWIRE", None),
    ("led/ws281x/*.sr", "PWMBIT", r"^UNI\d$"),
    ("led/ws2812b_neopixel24/*.sr", "PWMBIT", r"^DATA_IN$"),
    ("led/ws281x_rgbw/*.sr", "PWMBIT", r"^D0$"),
    ("pwm/lidarlite/*.sr", "PERIODIC", r"^PWM$"),
    ("led/5050rgbset_led_strip/*.sr", "PERIODIC", r"^(Red|Green|Blue)$"),
]
PAIRS = [
    ("i2c/**/*.sr", r"(?i)^scl$", r"(?i)^sda$"),
    ("spi/**/*.sr", r"(?i)^(clk|sck|sclk|spi_sck|7_clk)$", r"(?i)^(mosi|miso|sdi|sdo|spi_mosi|8_sd0)$"),
    ("ps2/**/*.sr", r"(?i)^clock$", r"(?i)^data$"),
    ("led/ws2801/*.sr", r"^CLK$", r"^UNI1$"),
    ("usb/hid/mouse/lisa_m_usbhid/*.sr", r"^SPI_SCK$", r"^SPI_MOSI$"),
]
# Protocols outside the families (or whose family is debatable): reported,
# not scored. NEGATIVE: wires that are no line code at all (parallel-bus
# data/address lines, a dial, a stepper): the right answer is UNKNOWN or a
# low margin.
OTHER = ["dcf77/**/*.sr", "cec/*.sr", "sae-j1850/**/*.sr", "am230x/**/*.sr", "rc/**/*.sr",
         "ook/**/*.sr", "pjon/**/*.sr", "sdq/*.sr", "dcc/**/*.sr", "morse/**/*.sr",
         "rfid/t55xx/*.sr", "ir/other/bose/*.sr", "maple_bus/*.sr", "jtag/**/*.sr", "swd/**/*.sr",
         "mdio/**/*.sr"]
NEGATIVE = ["z80/**/*.sr", "display/hd44780/**/*.sr", "gpib/**/*.sr", "mcs48/**/*.sr",
            "graycode/**/*.sr", "stepper_motor/**/*.sr", "caliper/*.sr"]

PER_DIR = 4          # files per leaf directory (sorted, evenly spaced)
WINDOWS = 2          # recordings per wire (consecutive windows)


def _pick(paths, n=PER_DIR):
    by = {}
    for p in sorted(paths):
        by.setdefault(os.path.dirname(p), []).append(p)
    out = []
    for d, ps in sorted(by.items()):
        if len(ps) <= n:
            out += ps
        else:
            out += [ps[round(i * (len(ps) - 1) / (n - 1))] for i in range(n)] if n > 1 else ps[:1]
    return out


def _glob(root, pat):
    import glob
    return [os.path.relpath(p, root) for p in glob.glob(os.path.join(root, pat), recursive=True)]


def _chans(probes, rx):
    if rx is None:
        return [min(probes)] if probes else [0]
    return [k for k, v in sorted(probes.items()) if re.search(rx, v)]


def catalogue(root):
    """[(kind, family, relpath, channels)] kind = single / pair / other / negative."""
    out, seen = [], set()
    for pat, fam, rx in SINGLE:
        for p in _pick(_glob(root, pat)):
            try:
                _, _, probes, _ = read_meta(os.path.join(root, p))
            except Exception:
                continue
            for c in _chans(probes, rx):
                if (p, c) not in seen:
                    seen.add((p, c))
                    out.append(("single", fam, p, (c,)))
    for pat, crx, drx in PAIRS:
        for p in _pick(_glob(root, pat)):
            try:
                _, _, probes, _ = read_meta(os.path.join(root, p))
            except Exception:
                continue
            cs, ds = _chans(probes, crx), _chans(probes, drx)
            if cs and ds:
                out.append(("pair", "BUS", p, (cs[0], ds[0])))
    for kind, pats in (("other", OTHER), ("negative", NEGATIVE)):
        for pat in pats:
            for p in _pick(_glob(root, pat), 2):
                try:
                    _, _, probes, _ = read_meta(os.path.join(root, p))
                except Exception:
                    continue
                chans = sorted(probes) or [0]
                out.append((kind, "UNKNOWN" if kind == "negative" else pat.split("/")[0], p,
                            tuple(chans)))
    return out


def recordings(root, entry, nmax=1022, windows=WINDOWS, clkdiv=0):
    """record.pasm words for each wire of a catalogue entry:
    {channel: [words, ...]} (consecutive windows of up to nmax runs), plus
    the capture's samplerate. clkdiv: an int, or "auto" = the smallest of
    0, 1, 3, 7, ... 1023 at which no interval of the wire's first window
    exceeds 65,535 ticks, bar 1 in 32 (idle gaps may wrap): a host that
    ranges before recording."""
    kind, fam, rel, chans = entry
    rate, ed = edges(os.path.join(root, rel), list(chans), max_edges=windows * (nmax + 2) + 8)
    out = {}
    if not rate:
        raise ValueError("no samplerate")
    for c in chans:
        lvl0, samples = ed[c]
        if lvl0 is None or len(samples) < 3:
            out[c] = []
            continue
        div = clkdiv
        if clkdiv == "auto":
            clocks = np.round(np.asarray(samples[:nmax + 2], dtype=np.float64) * CLK_HZ / rate)
            d = np.diff(clocks)
            div = next((v for v in [0, 1, 3, 7, 15, 31, 63, 127, 255, 511, 1023]
                        if np.sum(d / (v + 1) > 65535) <= len(d) // 32), 1023)
        ticks = to_ticks(samples, rate, div).tolist()
        ws, pos = [], 0
        for _ in range(windows):
            seg = ticks[pos:pos + nmax + 1]
            if len(seg) < 3:
                break
            w = record(lvl0 ^ (pos & 1), seg, max_runs=nmax)
            if w is None:
                break
            ws.append(w)
            pos += nmax + 1
        out[c] = ws
    return out, rate


# ======================================================================
# Scoring (from rules_baseline.py; the autodetect module is a parameter)
# ======================================================================

import collections   # noqa: E402
import zlib          # noqa: E402

MIN_RUNS = 16        # as the net's features.MIN_RUNS: fewer runs are not classified
NMAX = 1022
CHIP_SINGLE, CHIP_PAIR = 127, 63
import sys           # noqa: E402

S = sys.modules[__name__]   # (rules_baseline.py's `S.` was sigrok_dumps: this module)
A = None             # the autodetect module being scored: use() sets it

FAMILY_OF = {
    "UART": "NRZ", "DMX512": "NRZ", "S.BUS": "NRZ", "LIN": "NRZ",
    "PRBS-7": "NRZ", "PRBS-9": "NRZ", "PRBS-15": "NRZ", "PRBS-23": "NRZ", "PRBS-31": "NRZ",
    "NEC IR": "PULSE", "SENT": "PULSE", "IrDA SIR": "PULSE", "Sony SIRC": "PULSE",
    "DShot": "PWMBIT", "WS2812": "PWMBIT",
    "PWM": "PERIODIC", "Servo PWM": "PERIODIC", "Clock": "PERIODIC",
    "1-Wire": "ONEWIRE",
    "Manchester": "MANCH", "Manchester (Ethernet-style framing)": "MANCH",
    "I2C": "BUS", "SPI": "BUS", "PS/2": "BUS", "Wiegand": "BUS",
    "unknown": "UNKNOWN",
}
FAMS = ["NRZ", "MANCH", "PULSE", "PWMBIT", "ONEWIRE", "PERIODIC", "BUS"]


def split(relpath):
    """As sw/tests/test_nn.py split(): VAL or TEST by the capture's directory."""
    return "VAL" if zlib.crc32(os.path.dirname(relpath).encode()) % 3 == 0 else "TEST"


def fine_label(kind, rel, probe=""):
    """(autodetect protocol name or None, gap name or ""). None = autodetect
    does not implement this protocol (a rule gap by design)."""
    top = rel.split("/")[0]
    if kind == "pair":
        if top == "i2c":
            return "I2C", ""
        if top == "ps2":
            return "PS/2", ""
        return "SPI", ""                      # spi/, ws2801, lisa_m SPI
    if kind == "clock":
        return "PWM", "clock alone"           # autodetect's nearest: a steady PWM
    if rel.startswith("uart/lin") or re.search(r"(?i)lin-bus", probe):
        return "LIN", ""
    if rel.startswith("uart/toim4243") and re.search(r"(?i)_led$", probe):
        return "IrDA SIR", ""
    m = re.search(r"_(\d)([neo])(\d)", os.path.basename(rel))
    if top == "uart" and m and m.group(1) not in "78":
        return None, f"{m.group(1)}-bit UART"
    if top in ("uart",) or rel.startswith("rfid/em4100/rdm630"):
        return "UART", ""
    return {
        "dmx512": ("DMX512", ""), "can": (None, "CAN"), "usb": (None, "USB low speed"),
        "sent": ("SENT", ""), "wiegand": (None, "Wiegand, one wire"),
        "dali": ("Manchester", ""), "spdif": (None, "S/PDIF biphase-mark"),
        "onewire": ("1-Wire", ""), "pwm": ("PWM", ""),
    }.get(top) or (
        ("NEC IR", "") if "nec" in rel else
        (None, "Sony SIRC") if rel.startswith("ir/sirc") else
        ("Manchester", "") if rel.startswith("ir/rc-5") else
        (None, "RC-6") if rel.startswith("ir/rc-6") else
        ("WS2812", "") if rel.startswith("led/ws281") else
        ("PWM", "") if rel.startswith("led/5050") else (None, "?"))


def fine_ok(pred, fine):
    if fine is None:
        return False
    if fine == "PWM":
        return pred in ("PWM", "Servo PWM")
    if fine == "Manchester":
        return pred.startswith("Manchester")
    return pred == fine




# ----- recordings -----

# CLKDIV ranging: 32 = sigrok_dumps.recordings()'s "auto" (1 interval in 32
# may wrap: the net's recordings); 0 = no interval may wrap (--strict, a
# sensitivity run: autodetect measures absolute time, the net does not)
WRAP_ALLOW = 32


def _auto_div(samples, rate, nmax=NMAX):
    """sigrok_dumps.recordings()'s CLKDIV ranging, returning the CLKDIV."""
    clocks = np.round(np.asarray(samples[:nmax + 2], dtype=np.float64) * S.CLK_HZ / rate)
    d = np.diff(clocks)
    lim = len(d) // WRAP_ALLOW if WRAP_ALLOW else 0
    return next((v for v in [0, 1, 3, 7, 15, 31, 63, 127, 255, 511, 1023]
                 if np.sum(d / (v + 1) > 65535) <= lim), 1023)


def _keep(times, min_gap=S.MIN_GAP):
    """record()'s pulse loss: a pulse shorter than min_gap ticks loses both edges."""
    kept = []
    for x in times:
        if kept and x - kept[-1] < min_gap:
            kept.pop()
            continue
        kept.append(x)
    return kept


def _wraps(sample_gaps, rate, div):
    """Intervals in the window that wrapped at 65,536 ticks."""
    return int(np.sum(np.asarray(sample_gaps) * S.CLK_HZ / rate / (div + 1) > 65535))


def _rec(level_before, times, origin, div, max_edges=None):
    """An autodetect Recording of edges at `times` (ticks) after `origin`."""
    kept = _keep(times)
    if max_edges:
        kept = kept[:max_edges]
    if not kept:
        return None
    iv = [(kept[0] - origin) & 0xFFFF] + [(b - a) & 0xFFFF for a, b in zip(kept, kept[1:])]
    return A.Recording(level_before, iv, div)


def load(root, entry, nmax=NMAX, windows=S.WINDOWS):
    """Rows for one catalogue entry: dicts with kind, family, rel, chan,
    window, rate, div, runs, p10 (10th-percentile run in capture samples),
    and `words` (single) or `pair` = (clock Recording, data Recording) on
    one timeline."""
    kind, fam, rel, chans = entry
    path = os.path.join(root, rel)
    rate, _, probes, _ = S.read_meta(path)
    rate, ed = S.edges(path, list(chans), max_edges=windows * (nmax + 2) + 8)
    if not rate:
        raise ValueError("no samplerate")          # as sigrok_dumps.recordings()
    out = []
    if kind != "pair":
        for c in chans:
            lvl0, samples = ed[c]
            if lvl0 is None or len(samples) < 3:
                continue
            div = _auto_div(samples, rate, nmax)
            ticks = S.to_ticks(samples, rate, div).tolist()
            pos = 0
            for k in range(windows):
                seg = ticks[pos:pos + nmax + 1]
                if len(seg) < 3:
                    break
                w = S.record(lvl0 ^ (pos & 1), seg, max_runs=nmax)
                if w is None:
                    break
                sm = np.diff(samples[pos:pos + nmax + 1])
                out.append(dict(kind=kind, family=fam, rel=rel, chan=c, window=k, rate=rate,
                                div=div, words=w, runs=len(w) - 2,
                                p10=float(np.percentile(sm, 10)) if len(sm) else 0.0,
                                wraps=_wraps(sm, rate, div), lv0=(1 - (w[0] & 1),),
                                probe=probes.get(c, "")))
                pos += nmax + 1
        return out
    cc, dc = chans
    (l0c, sc), (l0d, sd) = ed[cc], ed[dc]
    if l0c is None or len(sc) < 3:
        return out
    div = _auto_div(sc, rate, nmax)          # the clock wire's (as the net's clock words)
    tc = S.to_ticks(sc, rate, div).tolist()
    td = S.to_ticks(sd, rate, div).tolist() if sd else []
    pos = 0
    for k in range(windows):
        seg = tc[pos:pos + nmax + 1]
        if len(seg) < 3:
            break
        t0, t1 = seg[0], seg[-1]
        i0 = int(np.searchsorted(td, t0))
        i1 = int(np.searchsorted(td, t1, side="right"))
        origin = t0 - 6
        rc = _rec(l0c ^ (pos & 1), seg, origin, div)
        if rc is None or len(rc) < 3:          # every clock pulse under 6 ticks: nothing
            break                              # recorded (the net's words are None too)
        dseg = td[i0:i1]
        rd = _rec(l0d ^ (i0 & 1), dseg, origin, div) if dseg else \
            A.Recording(l0d ^ (i0 & 1), [], div, end=rc.end)
        rd.end = rc.end = max(rc.end, rd.end)
        # the chip's window: 63 edges per wire, on the same timeline
        rc63 = _rec(l0c ^ (pos & 1), seg, origin, div, CHIP_PAIR)
        cut = (t0 + int(sum(rc63.intervals) - 6)) if rc63 else t1
        d63 = [x for x in dseg if x <= cut][:CHIP_PAIR]
        rd63 = _rec(l0d ^ (i0 & 1), d63, origin, div) if d63 else \
            A.Recording(l0d ^ (i0 & 1), [], div, end=rc63.end)
        sm = np.diff(sc[pos:pos + nmax + 1])
        out.append(dict(kind="pair", family="BUS", rel=rel, chan=chans, window=k, rate=rate,
                        div=div, pair=(rc, rd), pair63=(rc63, rd63), runs=len(rc) - 1,
                        p10=float(np.percentile(sm, 10)) if len(sm) else 0.0,
                        wraps=_wraps(sm, rate, div) + _wraps(np.diff(sd[i0:i1]), rate, div),
                        lv0=(rc.level0, rd.level0), probe=""))
        pos += nmax + 1
    return out




def _constant(rec):
    """True when one line level never lasts under 1.6 bit times (on the
    recording's own grid): the data is (nearly) one repeated value, which
    fit_serial deliberately discounts by half."""
    runs = rec.runs()
    T = A.grid_T([L for _, _, L in runs], rec.tick)[0] if len(runs) >= 8 else None
    if not T:
        return False
    sh = {0: [], 1: []}
    for lvl, _, L in runs:
        sh[lvl].append(L)
    return any(v and min(v) > 1.6 * T for v in sh.values())


def _det(d):
    return dict(pred=d.protocol, score=round(d.score, 3), amb=bool(d.ambiguous),
                alts=d.alternatives[:3], notes=d.notes[:3], params=d.params)


def trim_to_idle(rec, idle, k_long=3.0):
    """Diagnostic only (not part of the baseline): the recording from the
    end of its first long run at the idle level, so that it starts idle as
    most fitters require. None if there is no such run."""
    runs = rec.runs()
    if not runs:
        return None
    med = A._median([L for _, _, L in runs])
    for k, (lvl, _, L) in enumerate(runs):
        if lvl == idle and L >= k_long * med:
            t = rec.times[k + 1:]
            iv = [6] + [(b - a) / rec.tick for a, b in zip(t, t[1:])]
            return A.Recording(idle, iv, rec.clkdiv) if len(t) > 12 else None
    return None


def trim_pair(rc, rd, k_long=4.0):
    """Diagnostic: both wires from the middle of the first clock-high run
    of k_long median runs or more at which the data is also high (a bus
    idle between transactions)."""
    runs = rc.runs()
    if not runs:
        return None
    med = A._median([L for _, _, L in runs])
    for k, (lvl, t0, L) in enumerate(runs):
        if lvl == 1 and L >= k_long * med and rd.level_at(t0 + L // 2) == 1:
            cut = t0 + L // 2
            out = []
            for r in (rc, rd):
                t = [x for x in r.times if x > cut]
                if not t:
                    return None
                iv = [(t[0] - cut) / r.tick] + [(b - a) / r.tick for a, b in zip(t, t[1:])]
                out.append(A.Recording(1, iv, r.clkdiv))
            return out
    return None


IDLE = {"NEC IR": 1, "SENT": 1, "IrDA SIR": 1, "1-Wire": 1, "WS2812": 0}




# fewest runs that hold one checkable frame (or a burst for the generic
# fitters): below this a window cannot be identified by any rule
MIN_EVIDENCE = {"UART": 20, "LIN": 40, "DMX512": 40, "IrDA SIR": 20, "NEC IR": 67, "SENT": 20,
                "WS2812": 48, "1-Wire": 24, "PWM": 12, "Manchester": 24, "I2C": 40, "SPI": 32,
                "PS/2": 22}


def failure_tags(y):
    """Automatic, first-match tags for a wrong scored row (checked by hand
    for the report): 'gap: X' = autodetect has no rule for X; 'short' = the
    window holds less than one checkable frame; 'undersampled' = the
    capture's sample period is more than 1/4 of the signal's 10th-percentile
    run (the fitters' grid tolerances are 0.08-0.3 of a unit, so +-1 sample
    of quantisation alone breaks them); 'carrier' = an IR capture of the
    modulated LED drive (runs under 40 us), not a receiver's output;
    'start' = the window starts away from the idle level the fitter
    requires (mid-frame, or a capture triggered on the first falling edge);
    'wrap' = CLKDIV ranging (which allows 1 in 32) left intervals over
    65,535 ticks inside the window (on a pair this also shifts one wire's
    timeline against the other's); 'constant' = serial data
    that is one repeated value (a periodic wave: fit_serial halves its
    score on purpose); 'rule' = none of these:
    the protocol is supported, sampled well enough and long enough, and the
    fitter still did not accept it."""
    if y["kind"] in ("negative", "other") or y.get("ok"):
        return []
    if y["fine"] is None or y["kind"] == "clock":
        return ["gap: " + y["gap"]]
    if y["runs"] < MIN_EVIDENCE.get(y["fine"], 20):
        return ["short"]
    if y["p10"] and y["p10"] < 4:
        return ["undersampled"]
    if y["fine"] in ("NEC IR", "Manchester") and y["rel"].startswith("ir/") and \
            y["p10"] / y["rate"] < 40e-6:
        return ["carrier"]
    if (y["fine"] in IDLE and y["lv0"][0] != IDLE[y["fine"]]) or \
            (y["fine"] in ("I2C", "PS/2") and y["lv0"] != (1, 1)):
        return ["start"]
    if y["wraps"]:
        return ["wrap"]
    if y["fine"] in ("UART", "DMX512", "LIN") and y.get("const"):
        return ["constant"]
    return ["rule"]


def _acc(sel, key="ok"):
    return (float(np.mean([r[key] for r in sel])), len(sel)) if sel else (float("nan"), 0)


def summary(rows, part, clocks=True):
    sc = [r for r in rows if r.get("split") == part and r["kind"] in ("single", "pair")
          + (("clock",) if clocks else ())]
    neg = [r for r in rows if r.get("split") == part and r["kind"] == "negative"]
    per = {f: _acc([r for r in sc if r["family"] == f]) for f in FAMS}
    ans = [r for r in sc if r["pred"] != "unknown"]
    conf = [r for r in ans if not r["amb"]]
    fine = [r for r in sc if r["fine"] is not None and r["kind"] != "clock"]
    return dict(
        n=len(sc), acc=_acc(sc)[0], per=per,
        macro=float(np.nanmean([a for a, n in per.values() if n])),
        coverage=len(ans) / max(1, len(sc)), acc_answered=_acc(ans)[0],
        coverage_conf=len(conf) / max(1, len(sc)), acc_conf=_acc(conf)[0],
        neg_n=len(neg), neg_unknown=float(np.mean([r["pred"] == "unknown" for r in neg])) if neg else 0,
        neg_unk_amb=float(np.mean([r["pred"] == "unknown" or r["amb"] for r in neg])) if neg else 0,
        fine_n=len(fine), fine=float(np.mean([fine_ok(r["pred"], r["fine"]) for r in fine])) if fine else 0,
        gaps=len([r for r in sc if r["fine"] is None]))


def in_scope(r):
    """A window autodetect claims to handle and that the capture serves:
    a protocol it implements (not a clock alone), at least one checkable
    frame, at least 4 samples per short run, not an IR carrier."""
    return (r["kind"] in ("single", "pair") and r["fine"] is not None
            and r["runs"] >= MIN_EVIDENCE.get(r["fine"], 20) and r["p10"] >= 4
            and not (r["fine"] in ("NEC IR", "Manchester") and r["rel"].startswith("ir/")
                     and r["p10"] / r["rate"] < 40e-6))




# ----- running (no net) -----

CRASHES = collections.Counter()


def _guard(f):
    """As rules_baseline.py: a fitter that raises on a real recording is
    counted (CRASHES, reported) and treated as 'does not fit'."""
    def g(*a):
        try:
            return f(*a)
        except Exception as e:
            CRASHES[f"{f.__name__}: {type(e).__name__}: {e}"] += 1
            return None
    g.__name__ = f.__name__
    return g


def use(module):
    """Score this autodetect module (pemu.autodetect, or a copy of it),
    with its fitters guarded."""
    global A
    A = module
    if not getattr(A, "_guarded", False):
        A.FITTERS[:] = [_guard(f) for f in A.FITTERS]
        for n in ("fit_i2c", "fit_spi", "fit_ps2", "fit_wiegand"):
            if hasattr(A, n):
                setattr(A, n, _guard(getattr(A, n)))
        A._guarded = True


def classify_row(r):
    """pred/score/amb for one window ('pair' rows also give a 'clock' row:
    the clock wire alone). A fitter that raises is a bug: it propagates."""
    out = []
    if r["kind"] == "pair":
        rc, rd = r["pair"]
        if r["runs"] < MIN_RUNS:
            return out
        x = dict(r, **_det(A.classify2(rc, rd)))
        clk = A.Recording(rc.level0, rc.intervals, rc.clkdiv)
        y = dict(r, kind="clock", family="PERIODIC", **_det(A.classify(clk)))
        for z in (x, y):
            z.pop("pair", None), z.pop("pair63", None)
        return [x, y]
    w = r["words"]
    if len(w) - 2 < MIN_RUNS:
        return out
    x = dict(r, **_det(A.classify_words(w, r["div"])))
    x["const"] = _constant(A.Recording.from_words(w, r["div"]))
    return [x]


def _work(args):
    root, entry, modpath = args
    if modpath:
        import importlib.util
        import pemu                             # noqa: F401  (relative imports inside it)
        spec = importlib.util.spec_from_file_location("pemu._autodetect_scored", modpath)
        mod = importlib.util.module_from_spec(spec)
        mod.__package__ = "pemu"
        sys.modules["pemu._autodetect_scored"] = mod
        spec.loader.exec_module(mod)
    else:
        from . import autodetect as mod
    use(mod)
    try:
        rows = load(root, entry)
    except Exception as e:                      # unreadable capture (as the net's cache skips)
        return [dict(kind="error", rel=entry[2], err=str(e))]
    out = []
    CRASHES.clear()
    for r in rows:
        out += classify_row(r)
    if CRASHES:
        out.append(dict(kind="crash", rel=entry[2], err="; ".join(CRASHES)))
    return out


# extra fine labels for protocols this version recognises that the v5
# baseline counted as gaps
FINE_EXTRA = {"Sony SIRC": "SIRC", "RC-6": "RC-6"}


def run(root, parts=("VAL",), modpath=None, workers=8):
    """Rows for the catalogue entries in `parts` (VAL and/or TEST only:
    nothing else is even loaded)."""
    from concurrent.futures import ProcessPoolExecutor
    cat = [e for e in catalogue(root) if split(e[2]) in parts]
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_work, [(root, e, modpath) for e in cat], chunksize=2))
    rows = [y for rs in res for y in rs]
    for y in rows:
        if y["kind"] in ("error", "crash"):
            continue
        y["split"] = split(y["rel"])
        y["fine"], y["gap"] = fine_label(y["kind"], y["rel"], y.get("probe", ""))
        if y["fine"] is None and y["gap"] in FINE_EXTRA:
            y["fine_extra"] = FINE_EXTRA[y["gap"]]
        y["pfam"] = FAMILY_OF.get(y["pred"], "OTHER")
        y["ok"] = y["pfam"] == y["family"]
        y["tags"] = failure_tags(y)
    return rows


def report(rows, part):
    """Family-level accuracy per family, overall, coverage and accuracy
    when answering, negatives, failure tags."""
    s = summary(rows, part)
    L = [f"== {part} ==  scored windows {s['n']}"]
    for f in FAMS:
        a, n = s["per"][f]
        L.append(f"  {f:9s}{n:5d}  {a:.3f}")
    L.append(f"  overall {s['acc']:.3f}  macro {s['macro']:.3f}")
    L.append(f"  answered: coverage {s['coverage']:.3f}, accuracy when answering {s['acc_answered']:.3f}")
    L.append(f"  confident: coverage {s['coverage_conf']:.3f}, accuracy {s['acc_conf']:.3f}")
    L.append(f"  negatives: unknown {s['neg_unknown']:.3f} (n={s['neg_n']})")
    sc = [r for r in rows if r.get("split") == part and r["kind"] in ("single", "pair", "clock")]
    fails = [r for r in sc if not r["ok"]]
    tags = collections.Counter(r["tags"][0].split(":")[0] if r["tags"] else "?" for r in fails)
    L.append(f"  failures {len(fails)}: " + ", ".join(f"{k} {v}" for k, v in tags.most_common()))
    byfine = collections.defaultdict(lambda: [0, 0])
    for r in sc:
        if r["kind"] != "clock":
            k = r["fine"] or ("gap: " + r["gap"])
            byfine[k][0] += r["ok"]
            byfine[k][1] += 1
    L.append("  family-right by fine label: " +
             ", ".join(f"{k} {a}/{n}" for k, (a, n) in sorted(byfine.items())))
    crashes = [r for r in rows if r["kind"] == "crash" and split(r["rel"]) == part]
    if crashes:
        L.append(f"  CRASHES {len(crashes)}: {collections.Counter(r['err'] for r in crashes).most_common(3)}")
    return "\n".join(L)


def failures(rows, part):
    out = []
    for r in rows:
        if r["kind"] in ("single", "pair", "clock") and not r["ok"] and r["split"] == part:
            out.append(f"{(r['tags'] or ['?'])[0]:22s} {r['family']:8s} {r['fine'] or '-':10s} "
                       f"-> {r['pred']}{'?' if r['amb'] else ''} {r['score']:.2f} runs {r['runs']:4d} "
                       f"p10 {r['p10']:7.1f} rate {r['rate']:.0e} div {r['div']} "
                       f"{r['rel']}:{r['chan']}#{r['window']} lv0 {r['lv0']} alts {r['alts']}")
    return "\n".join(out)


if __name__ == "__main__":
    import pickle
    root = sys.argv[1]
    which = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "VAL"
    parts = ("VAL", "TEST") if which == "both" else (which,)
    mod = sys.argv[sys.argv.index("--module") + 1] if "--module" in sys.argv else None
    rows = run(root, parts, mod)
    for part in parts:
        print(report(rows, part))
        if "--failures" in sys.argv:
            print(failures(rows, part))
    if "--save" in sys.argv:
        pickle.dump(rows, open(sys.argv[sys.argv.index("--save") + 1], "wb"))
