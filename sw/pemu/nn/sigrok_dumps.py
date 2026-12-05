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


# Round 5 (ROUND5.md) reads captures of unitsize 3/5/6/7 (z80/kc85: 5) by
# widening each sample to 64 bits. Off by default, so every earlier set
# (and the locked FRESH-TEST, whose sdcard and midi captures have unitsize 5)
# reads exactly as before; round5.py turns it on.
WIDE_UNITS = False


def edges(path, chans, max_edges=6000, chunk=1 << 24):
    """{chan: (initial level, [sample index of each edge])} for the given
    0-based channels, stopping once every channel has max_edges edges."""
    rate, unit, probes, members = read_meta(path)
    dt = {1: np.uint8, 2: np.uint16, 4: np.uint32, 8: np.uint64}.get(unit)
    if dt is None and not WIDE_UNITS:
        raise KeyError(unit)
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
                    if dt is None:        # unitsize 3, 5, 6, 7 (z80/kc85: 5): widen to 64 bits
                        raw = np.frombuffer(buf[:n * unit], dtype=np.uint8).reshape(n, unit)
                        a = np.zeros((n, 8), dtype=np.uint8)
                        a[:, :unit] = raw
                        a = a.view("<u8").ravel()
                    else:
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


def catalogue(root, lists=None, per_dir=None):
    """[(kind, family, relpath, channels)] kind = single / pair / other / negative.
    lists = (SINGLE, PAIRS, OTHER, NEGATIVE) (default: rounds 1-2's)."""
    single, pairs, other, negative = lists or (SINGLE, PAIRS, OTHER, NEGATIVE)
    n = per_dir or PER_DIR
    out, seen = [], set()
    for pat, fam, rx in single:
        for p in _pick(_glob(root, pat), n):
            try:
                _, _, probes, _ = read_meta(os.path.join(root, p))
            except Exception:
                continue
            for c in _chans(probes, rx):
                if (p, c) not in seen:
                    seen.add((p, c))
                    out.append(("single", fam, p, (c,)))
    for pat, crx, drx in pairs:
        for p in _pick(_glob(root, pat), n):
            try:
                _, _, probes, _ = read_meta(os.path.join(root, p))
            except Exception:
                continue
            cs, ds = _chans(probes, crx), _chans(probes, drx)
            if cs and ds:
                out.append(("pair", "BUS", p, (cs[0], ds[0])))
    for kind, pats in (("other", other), ("negative", negative)):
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


def recordings(root, entry, nmax=1022, windows=WINDOWS, clkdiv=0, nmin=None):
    """record.pasm words for each wire of a catalogue entry:
    {channel: [words, ...]} (consecutive windows of up to nmax runs), plus
    the capture's samplerate. clkdiv: an int, or "auto" = the smallest of
    0, 1, 3, 7, ... 1023 at which no interval of the wire's first window
    exceeds 65,535 ticks, bar 1 in 32 (idle gaps may wrap): a host that
    ranges before recording.
    nmin (the on-chip recogniser, VARLEN-PLAN.md): gap-cut windows as the
    chip captures them (onchip.capture: close at nmax runs, or at a
    65,536-tick idle gap once >= nmin runs are stored; None = a window
    abandoned after 16 timeouts). For a pair entry the second channel's
    entry i is that wire's edges inside the first channel's window i (same
    CLKDIV), as words; and {"runs": total complete runs} per channel is
    added under the key ("n", channel)."""
    kind, fam, rel, chans = entry
    if nmin is not None:
        return _chip_recordings(root, entry, nmax, windows, clkdiv, nmin)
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


def _autodiv(samples, rate, nmax):
    clocks = np.round(np.asarray(samples[:nmax + 2], dtype=np.float64) * CLK_HZ / rate)
    d = np.diff(clocks)
    return next((v for v in [0, 1, 3, 7, 15, 31, 63, 127, 255, 511, 1023]
                 if np.sum(d / (v + 1) > 65535) <= len(d) // 32), 1023)


def _chip_recordings(root, entry, nmax, windows, clkdiv, nmin):
    from .onchip import capture
    kind, fam, rel, chans = entry
    rate, ed = edges(os.path.join(root, rel), list(chans), max_edges=windows * (nmax + 2) + 64)
    if not rate:
        raise ValueError("no samplerate")
    out = {}
    pair = kind == "pair"
    for ci, c in enumerate(chans):
        if pair and ci == 1:
            continue
        lvl0, samples = ed[c]
        if lvl0 is None or len(samples) < 3:
            out[c], out[("n", c)] = [], 0
            continue
        div = _autodiv(samples, rate, nmax) if clkdiv == "auto" else clkdiv
        ticks = to_ticks(samples, rate, div).tolist()
        ws = capture(lvl0, ticks, nmin, windows, nmax)
        out[c] = [w if w is None else w[2] for w in ws]
        out[("n", c)] = len(record(lvl0, ticks, max_runs=1 << 30) or [0, 0]) - 2
        if pair:
            d = chans[1]
            l1, s1 = ed[d]
            t1all = to_ticks(s1, rate, div).tolist() if l1 is not None else []
            dw = []
            for w in ws:
                if w is None or l1 is None:
                    dw.append(None if w is None else [0, 6])
                    continue
                idx = [k for k, x in enumerate(t1all) if w[0] <= x <= w[1]]
                if len(idx) < 2:
                    dw.append([0, 6])
                    continue
                dw.append(record(l1 ^ (idx[0] & 1), [t1all[k] for k in idx], max_runs=1 << 30) or [0, 6])
            out[d] = dw
    return out, rate


# ----- round 3: the FRESH-TEST catalogue (ROUND3.md) -----
# Directories of sigrok-dumps that no earlier round evaluated (they were
# outside the round 1-2 globs, or no probe name matched). Chosen and labelled
# from probe names and directory names only. Loading it needs R3_FINAL=1.
FRESH_SINGLE = [
    ("uart/amulet_lcd/*.sr", "NRZ", r"^Pin [13]$"),
    ("uart/cyrustek_es51978/*.sr", "NRZ", r"^RX$"),
    ("uart/gps/mtk3339/*.sr", "NRZ", r"^TX$"),
    ("uart/maxim_max3232e/*.sr", "NRZ", r"^MAX3232E (DOUT1|DIN1)$"),
    ("uart/midi/artifically_generated/*.sr", "NRZ", r"^0$"),
    ("uart/midi/falcosoft_midi_player_3/*.sr", "NRZ", r"^CH1$"),
    ("uart/modbus_rtu/brainchild_io_16do/*.sr", "NRZ", r"^[01]$"),
    ("uart/unitsize/zp_a0_*.sr", "NRZ", r"^A0$"),
    ("uart/unitsize/zp_b4_*.sr", "NRZ", r"^B4$"),
    ("lens_mounts/sony_emount/*.sr", "NRZ", r"^(RXD|TXD)$"),
    ("rfid/em4102/rdm630/*.sr", "NRZ", r"^RX$"),
    ("rfid/fk4100/rdm630/*.sr", "NRZ", r"^RX$"),
    ("usb_power_delivery/**/*.sr", "MANCH", r"^CC[12]$"),            # BMC
    ("dsi/**/*.sr", "MANCH", r"^D0$"),
    ("qi/**/*.sr", "MANCH", r"^0$"),                                   # bi-phase
    ("onewire/sockit_owm/*.sr", "ONEWIRE", r"^OWR$"),
    ("misc/1mhz_clock/*.sr", "PERIODIC", r"^\d+$"),
    ("misc/square_wave_analog/*.sr", "PERIODIC", r"^D[01]$"),
]
FRESH_PAIRS = [
    ("avr_isp/**/*.sr", r"^(SCK|CLK|SPICLK)$", r"^MOSI$"),
    ("dac/ti_tlc5620/*.sr", r"^CLK$", r"^DATA$"),
    ("display/nokia_1200/**/*.sr", r"^SCK$", r"^SDA$"),
    ("display/ssd1306/ssd1306-i2c.sr", r"^SCL$", r"^SDA$"),
    ("display/ssd1306/ssd1306-spi.sr", r"^CLK$", r"^MOSI$"),
    ("display/st7735/*.sr", r"^SCLK$", r"^MOSI$"),
    ("i2c/eeprom_24xx/attiny13_i2c/*.sr", r"SCL$", r"SDA$"),
    ("i2c/network-transceivers/*.sr", r"^SCL$", r"^SDA$"),
    ("i2s/**/*.sr", r"^CLOCK$", r"^DATA$"),
    ("microwire/**/*.sr", r"^(CLK|SK)$", r"^(DI|SI)$"),
    ("mouse_sensors/avago_adns_2051/*.sr", r"^SCLK$", r"^SDIO$"),
    ("mouse_sensors/agilent_hdns_2000/*.sr", r"^PS2_C$", r"^PS2_D$"),
    ("sdcard/**/*.sr", r"^(CLK|SCK)$", r"^(MOSI|CMD)$"),
    ("spi/adns5020/*.sr", r"^SCK$", r"^SDIO$"),
    ("tdm_audio/*.sr", r"^Bitclk$", r"^Data$"),
    ("vfd/**/*.sr", r"^CLK$", r"^DATA$"),
    ("xy2-100/*.sr", r"^CLK$", r"^DATA$"),
    ("signature/*.sr", r"^CLOCK$", r"^DATA$"),
    ("nonstandard_eeproms/**/*.sr", r"^CLK$", r"^D$"),
    ("led/hub75/*.sr", r"^CLK$", r"^R1$"),
]
FRESH_OTHER = ["swim/**/*.sr", "pwm/alsa_test/*.sr", "spdif/2ch-16bit-48khz/*.sr"]
FRESH_NEGATIVE = ["misc/demo/random_8ch_short.sr", "display/seven_segment/*.sr"]
# too fast for record.pasm at 50 MHz (bit time under 6 clocks): not scored
FRESH_EXCLUDED = ["ac97 (12.288 MHz BIT_CLK)", "lpc (33 MHz LCLK)", "flexray (10 Mbit/s)",
                  "usb full speed (12 Mbit/s)", "arm_trace (trace clock)", "spi/sqi (100 MHz capture of a fast SCK)"]
PER_DIR_FRESH = 6


def fresh_catalogue(root):
    """FRESH-TEST (round 3). Refuses unless R3_FINAL=1: it is loaded once."""
    if os.environ.get("R3_FINAL") != "1":
        raise PermissionError("FRESH-TEST is locked until the final run (set R3_FINAL=1)")
    return catalogue(root, (FRESH_SINGLE, FRESH_PAIRS, FRESH_OTHER, FRESH_NEGATIVE), PER_DIR_FRESH)


def fresh_files(root):
    """The FRESH-TEST file list and SHA-256 (no recordings are made: safe
    to call before the final run)."""
    import hashlib
    files = set()
    for pat, *_ in FRESH_SINGLE + FRESH_PAIRS:
        files.update(_pick(_glob(root, pat), PER_DIR_FRESH))
    for pat in FRESH_OTHER + FRESH_NEGATIVE:
        files.update(_pick(_glob(root, pat), 2))
    out = []
    for p in sorted(files):
        h = hashlib.sha256()
        with open(os.path.join(root, p), "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        out.append((p, h.hexdigest()[:16]))
    return out
