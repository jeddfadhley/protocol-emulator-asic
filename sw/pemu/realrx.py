"""Real-world receive test: real logic-analyser captures replayed into the
chip's receiver programs, checked against sigrok's decode of the same edges.

For every harvested wire (R6_DATA.md, R7_DATA.md) whose protocol has a PEMU
receiver program today, this

  1. reads the capture with our own parsers (nn/captures.py) and cuts one
     window of it (the same window for both decoders, see `window`);
  2. replays the window's edges into the cycle-exact model (model.py) on
     a 50 MHz clock: each edge lands on the nearest clock (zero-order
     hold), so the chip sees what a real chip wired to that bus would see,
     to within one clock;
  3. runs the EXISTING receiver program unchanged (uart_rx, spi_device,
     ps2_host, pulse_bits), configured only through its registers
     (CLKDIV, pins, X, TIMEOUT), with an RX DMA moving every received word
     into the packet RAM, which the host reads afterwards;
  4. decodes the same window with sigrok's decoder (libsigrokdecode at the
     commit pinned in sigrok.py, run by the stand-in sigrok.py) at the
     capture's own sample rate (capped at 100 MHz: see `SIGROK_MAX_RATE`);
  5. compares the two byte streams.

Pass rule (declared before the run): the chip's bytes must equal sigrok's
valid bytes exactly. sigrok's frames with a framing error (UART: stop bit
low) are left out of the reference, because uart_rx drops such a frame by
design (it sets flag 0); a PS/2 frame sigrok decodes with a parity error is
kept, because ps2_host pushes every frame. Differences are counted with a
sequence match (difflib), so one lost byte counts once.

Scope (no new firmware): UART 8N1 LSB first, not inverted; SPI mode 0, 8
bits, MSB first, chip select active low or absent, SCK at most clk / 16;
PS/2 device-to-host; WS2812. A wire outside that (7-bit or 9-bit frames,
parity, inverted lines, other SPI modes, LSB-first SPI, I2C, CAN, ...) is
listed with the reason and not run. The copyleft group of round 7 is
dropped as one block (R7_DATA.md).

Configuration per wire: the capture's own Saleae analyzer (baud, bits,
parity, SPI mode), else the README (README_BAUD), else measured from the
edges (marked "measured"). The baud is always measured as well; where the
analyzer's setting disagrees with the signal by more than 5 %, the
measured (standard-snapped) baud is used and the wire is marked.

Capture files are never committed; fetch them by hash:
    cd sw && python3 -s -E -m pemu.nn.r6data fetch ROOT/r6_data
    cd sw && python3 -s -E -m pemu.nn.r7data fetch ROOT/r7_data

    cd sw
    python3 -s -E -m pemu.realrx list   [--data ROOT]                 # the wires, scope and config
    python3 -s -E -m pemu.realrx run    [--data ROOT] [-j 4] [--only SRC,...] [--out F.json]
    python3 -s -E -m pemu.realrx report F.json                        # the markdown tables
    python3 -s -E -m pemu.realrx export F.json --ids ID,... --out S.json   # stimuli for the RTL run
    python3 -s -E -m pemu.realrx run --sr OUT ...      # also each window as a sigrok session file
    python3 -s -E -m pemu.realrx judge OUT/manifest.json [--cli sigrok-cli]   # the real sigrok-cli as judge
                                                       # (.github/workflows/sigrok.yaml, job realrx)

ROOT holds r6_data/ and r7_data/ (default: build/nn, or $PEMU_NN_DATA).
"""

import argparse
import asyncio
import collections
import difflib
import json
import os
import re
import subprocess
import time
import zipfile

import numpy as np

CLOCK = 50e6
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
DATA_DEFAULT = os.environ.get("PEMU_NN_DATA", os.path.join(REPO, "build", "nn"))
OUT_DIR = os.path.join(REPO, "build", "realrx")

SIGROK_MAX_RATE = 100e6     # timing exports on a 1 ns grid (CSV) are re-gridded to 10 ns for sigrok
CLOCK_BUDGET = 2_500_000    # model clocks per wire at most (the model runs ~40k clocks/s)
FRAMES = dict(uart=64, spi=64, ps2=48, ws2812=96)    # bytes per wire at most
MAX_BAUD = 3.5e6            # a measured bit shorter than this is glitches, not UART
MIN_RUNS = 16               # a wire counts with >= 16 runs (R6_DATA.md, round 5)
DMA_WORDS = 1000

# Pins (all ui_in, none of ui_in[4..6], the host SPI port):
UART_PIN = 11               # ui_in[3], the Tiny Tapeout UART RX pin
SPI_MOSI = 8                # ui_in[0]; SCK ui_in[1], CS_N ui_in[2] (spi_device's layout)
PS2_DATA = 8                # ui_in[0]; CLK ui_in[1]
WS_PIN = 11                 # ui_in[3]

STD_BAUDS = (300, 600, 1200, 1560, 2400, 4800, 7812.5, 9600, 14400, 19200, 31250, 38400, 57600, 76800,
             100000, 115200, 125000, 230400, 250000, 256000, 400000, 420000, 460800, 500000, 576000,
             921600, 1000000, 1500000, 1843200, 1875000, 2000000, 3000000)

# Baud rates stated in a source's README (regex on the file path -> baud).
README_BAUD = {
    "brlumen": [(r"", 921600, "README: 921600 8n1")],
    "adamshal": [(r"", 115200, "PHYSICAL-SETUP.md: 115200")],
    "alientek": [(r"uart_tx_115200", 115200, "file name: uart_tx_115200")],
    "dutchmate": [(r"460800", 460800, "file name: 460800")],
}

# Wires that the labels call NRZ but that are not asynchronous serial, or
# formats the labels already state (README); the reason is reported.
NOT_UART = {
    "wheelwriter": "9-bit frames (README); uart_rx takes 8 data bits",
    "iolink": "IO-Link COM frames are 8E1 (even parity); uart_rx takes 8N1",
}
NOT_UART_FILE = [(r"can_500K", "CAN bus (bit stuffing, no start/stop framing), not UART")]

# Name-labelled SPI pairs: settings stated in the README, and the chip
# select channel by name.
SPI_README = {
    "adrian-stanea": dict(cpol=1, cpha=0, why="README: CPOL 1, CPHA 0 (mode 2)"),
}
CS_NAMES = r"(?i)^(cs#?|cs_?n|ncs|ss|nss|d3|enable)$"
CS_NAME_SOURCES = {"emotion": r"^D3$", "lazysig": r"^CS$", "adrian-stanea": r"^cs$"}


# ----- wires -----

def copyleft_sources():
    from .nn import r7data as R7
    return sorted(n for n, s in R7.SOURCES.items() if s.get("copyleft"))


def catalogue(data=DATA_DEFAULT, cache=True):
    """[(round, source, kind, family, relpath, channels, sha256)] of every
    labelled wire (r6data / r7data catalogues; round 7 without the copyleft
    group). Cached in build/realrx/catalogue.json."""
    path = os.path.join(OUT_DIR, "catalogue.json")
    if cache and os.path.exists(path):
        return [tuple(e[:5]) + (tuple(e[5]), e[6]) for e in json.load(open(path))]
    from .nn import r6data as R6, r7data as R7
    r6 = R6.catalogue(os.path.join(data, "r6_data"))
    keep = [n for n, s in R7.SOURCES.items() if not s.get("copyleft")]
    r7 = R7.catalogue(os.path.join(data, "r7_data"), names=keep)
    out = [("r6",) + tuple(e) for e in r6] + [("r7",) + tuple(e) for e in r7]
    os.makedirs(OUT_DIR, exist_ok=True)
    json.dump([list(e[:5]) + [list(e[5]), e[6]] for e in out], open(path, "w"))
    return out


def sal_settings(path):
    """[(analyzer type, {setting title: value})] from a .sal meta.json."""
    with zipfile.ZipFile(path) as z:
        meta = json.loads(z.read("meta.json"))
    out = []
    for a in meta.get("data", {}).get("analyzers", []) or []:
        d = {}
        for st in a.get("settings", []) or []:
            d[st.get("title")] = (st.get("setting") or {}).get("value")
        out.append((a.get("type") or a.get("name"), d))
    return out


def _analyzer(settings, kind, key, chan):
    for t, d in settings:
        if t == kind and d.get(key) == chan:
            return d
    return None


# ----- measurements on the edges -----

def baud_score(edges, T):
    """Share of the edge intervals that are 1 to 10 bit times T (within
    20 %): near 1 for the right bit time, low for a wrong one, also for a
    glitch-sized one (most intervals are then far longer than 10 T)."""
    iv = np.diff(np.asarray(edges, dtype=np.float64))
    if len(iv) == 0 or not T:
        return 0.0
    k = np.round(iv / T)
    ok = (k >= 1) & (k <= 10) & (np.abs(iv / T - k) <= 0.2)
    return float(np.mean(ok))


def measure_bit(edges, rate):
    """UART bit time (samples) from the edge intervals: candidates from the
    short end of the interval distribution, each refined so that the short
    intervals are whole numbers of bits; the best baud_score wins."""
    iv = np.diff(np.asarray(edges, dtype=np.float64))
    iv = iv[iv > 0]
    if len(iv) < 8:
        return None
    best = (0.0, None)
    for q in (1, 3, 5, 10, 20, 30):
        t = float(np.percentile(iv, q))
        for _ in range(4):
            sel = iv[(iv > 0.5 * t) & (iv < 10.5 * t)]
            if len(sel) == 0:
                break
            t = float(sel.sum() / np.maximum(1, np.round(sel / t)).sum())
        if t < rate / MAX_BAUD:                 # glitches, not bits
            continue
        sc = baud_score(edges, t)
        if sc > best[0] + 1e-9:
            best = (sc, t)
    return best[1]


def snap_baud(baud, tol=0.03):
    best = min(STD_BAUDS, key=lambda b: abs(b / baud - 1))
    return float(best) if abs(best / baud - 1) <= tol else float(round(baud))


def uart_frames_at(lvl0, edges, T, start=0):
    """Levels at the bit centres of every frame (start found by a falling
    edge after the previous frame's stop bit): [(start sample, [11 levels])]."""
    e = np.asarray(edges, dtype=np.int64)
    out = []
    i = int(np.searchsorted(e, start))
    nxt = start

    def level(t):
        k = int(np.searchsorted(e, t, side="right"))
        return lvl0 ^ (k & 1)
    while i < len(e) and len(out) < 4000:
        if e[i] < nxt or level(e[i]) != 0:
            i += 1
            continue
        s = int(e[i])
        bits = [level(s + (j + 0.5) * T) for j in range(11)]
        out.append((s, bits))
        nxt = s + 9.6 * T
        i = int(np.searchsorted(e, nxt))
    return out


def uart_format(lvl0, edges, T):
    """'8N1' or '9 bits' (parity or 9-bit data, measured: the 10th bit of a
    frame is low in >= 5 % of the frames while the 11th is high)."""
    fr = uart_frames_at(lvl0, edges, T)
    if len(fr) < 4:
        return "8N1", 0
    low10 = sum(1 for s, b in fr if b[9] == 0 and b[10] == 1)
    return ("9 bits" if low10 >= max(2, 0.05 * len(fr)) else "8N1"), len(fr)


def half_period(edges, rate):
    """Median SCK half period in seconds (clock edges inside bursts)."""
    iv = np.diff(np.asarray(edges, dtype=np.float64))
    if len(iv) < 4:
        return None
    med = float(np.median(iv))
    burst = iv[iv < 3 * med]
    return float(np.median(burst)) / rate if len(burst) else med / rate


def spi_phase(clk, data, rate):
    """Measured SPI mode: (cpol, cpha) from the clock's idle level and
    which clock edge the data changes after."""
    l0, ce = clk
    _, de = data
    ce = np.asarray(ce)
    de = np.asarray(de)
    if len(ce) < 16 or len(de) < 4:
        return None
    # idle level: the level during the longest gap
    iv = np.diff(ce)
    k = int(np.argmax(iv))
    idle = l0 ^ ((k + 1) & 1)
    # for each data edge, the last clock edge before it: rising or falling?
    idx = np.searchsorted(ce, de, side="right") - 1
    idx = idx[idx >= 0]
    lv_after = l0 ^ ((idx + 1) & 1)          # level after that clock edge
    rising = float(np.mean(lv_after == 1)) if len(idx) else 0.5
    # data changes after the falling edge -> sampled on rising
    sample_rising = rising < 0.5
    cpol = idle
    cpha = 0 if (sample_rising == (cpol == 0)) else 1
    return cpol, cpha


# ----- the wire list -----

class Wire(dict):
    """A dict whose keys read and write as attributes."""
    __getattr__ = dict.get
    __setattr__ = dict.__setitem__


def _read(path, chans=None, max_edges=None):
    from .nn import captures as C
    ext = os.path.splitext(path)[1].lower()
    return C.read(path, max_edges=max_edges, chans=chans if ext in (".dsl", ".atkdl") else None)


def wire_id(rnd, rel, chans):
    base = re.sub(r"[^A-Za-z0-9]+", "-", os.path.splitext(rel.split("/", 1)[-1])[0]).strip("-")[-40:]
    return f"{rnd}:{rel.split('/', 1)[0].split('__')[0]}:{base}:{'-'.join(map(str, chans))}"


def plan(data=DATA_DEFAULT, ents=None, only=None):
    """Every candidate wire (families NRZ, BUS, PWMBIT) with its protocol,
    channels, configuration and scope (None = in scope, else the reason)."""
    ents = ents if ents is not None else catalogue(data)
    out = []
    caps = {}
    for rnd, src, kind, fam, rel, chans, sha in ents:
        if fam not in ("NRZ", "BUS", "PWMBIT") or (only and src not in only):
            continue
        path = os.path.join(data, rnd + "_data", rel)
        w = Wire(id=wire_id(rnd, rel, chans), round=rnd, source=src, family=fam, rel=rel, sha=sha,
                 chans=list(chans), scope=None, notes=[])
        out.append(w)
        if not os.path.exists(path):
            w.scope = "file not fetched"
            continue
        if path not in caps:
            caps.clear()
            try:
                caps[path] = _read(path)
            except Exception as e:                       # noqa: BLE001 (reported)
                caps[path] = e
        cap = caps[path]
        if isinstance(cap, Exception):
            w.scope = f"unreadable: {cap!r}"[:80]
            continue
        w.rate = cap.rate
        w.names = [str(cap.names.get(c)) for c in chans]
        settings = sal_settings(path) if path.endswith(".sal") else []
        runs = len(cap.edges.get(chans[-1] if kind == "pair" else chans[0], (0, []))[1])
        if runs < MIN_RUNS:
            w.scope = f"no traffic on the labelled channel ({runs} edges)"
            w.proto = {"NRZ": "uart", "PWMBIT": "ws2812"}.get(fam, "bus")
            continue
        if fam == "NRZ":
            _plan_uart(w, cap, settings)
        elif fam == "PWMBIT":
            _plan_ws(w, cap)
        else:
            _plan_bus(w, cap, settings)
    return out


def _plan_uart(w, cap, settings):
    w.proto = "uart"
    c = w.chans[0]
    lvl0, e = cap.edges[c]
    if w.source in NOT_UART:
        w.scope = NOT_UART[w.source]
        return
    for rx, why in NOT_UART_FILE:
        if re.search(rx, w.rel):
            w.scope = why
            return
    T = measure_bit(e[:20000], cap.rate)
    meas = snap_baud(cap.rate / T) if T else None
    w.baud_measured = meas
    a = _analyzer(settings, "Async Serial", "Input Channel", c)
    cfg = None
    if a:
        cfg = dict(baud=a.get("Bit Rate (Bits/s)"), bits=a.get("Bits per Frame"), parity=a.get("Parity Bit"),
                   lsb=a.get("Significant Bit"), inv=a.get("Signal inversion"), mode=a.get("Mode"),
                   stop=a.get("Stop Bits"))
        w.cfg_from = "analyzer"
    else:
        for rx, baud, why in README_BAUD.get(w.source, []):
            if re.search(rx, w.rel):
                cfg = dict(baud=baud, bits=8, parity=0, lsb=1, inv=0, mode=0, stop=1)
                w.cfg_from = why
                break
    if cfg is None:
        cfg = dict(baud=meas, bits=8, parity=0, lsb=1, inv=0, mode=0, stop=1)
        w.cfg_from = "measured"
    # the baud: the stated one unless the signal clearly fits another better
    ee = e[:20000]
    if cfg["baud"] and meas and abs(meas / cfg["baud"] - 1) > 0.05:
        s_cfg, s_meas = baud_score(ee, cap.rate / cfg["baud"]), baud_score(ee, cap.rate / meas)
        if s_meas > s_cfg + 0.1:
            w.notes.append(f"{w.cfg_from} says {cfg['baud']:g} baud, the signal fits {meas:g} "
                           f"({s_meas:.2f} against {s_cfg:.2f} of the intervals): measured used")
            cfg["baud"] = meas
            w.cfg_from += " (baud measured)"
        else:
            w.notes.append(f"measured {meas:g} baud fits no better than the stated {cfg['baud']:g}: stated used")
    # the idle level: an inverted line rests low. The analyzer's setting is
    # used where there is one; otherwise the level of the long gaps.
    idle = _idle_level(lvl0, ee, 12 * cap.rate / cfg["baud"]) if cfg["baud"] else 1
    if cfg.get("inv"):
        w.scope = "inverted line (analyzer: signal inversion)"
    elif idle == 0 and w.cfg_from != "analyzer":
        w.scope = "inverted line (idles low, measured)"
    elif cfg.get("bits") != 8:
        w.scope = f"{cfg.get('bits')}-bit frames ({w.cfg_from}); uart_rx takes 8 data bits"
    elif cfg.get("parity"):
        w.scope = f"parity bit ({w.cfg_from}); uart_rx takes 8N1"
    elif cfg.get("lsb") != 1:
        w.scope = f"MSB first ({w.cfg_from}); uart_rx is LSB first"
    elif cfg.get("mode"):
        w.scope = f"multi-processor mode ({w.cfg_from})"
    if idle == 0 and w.scope is None:
        w.notes.append("the long gaps are mostly low, but the analyzer says not inverted: run as stated")
    if w.scope is None and T:
        fmt, nfr = uart_format(lvl0, e[:20000], cap.rate / cfg["baud"])
        if fmt != "8N1":
            w.scope = "9-bit frames (parity or 9 data bits, measured: the 10th bit is often low)"
    if not cfg["baud"]:
        w.scope = w.scope or "baud not measurable"
    w.cfg = cfg


def _idle_level(lvl0, e, long=None):
    """The level the line rests at: the level of most gaps longer than
    `long` samples, counting the lead-in before the first edge (default:
    the longest gap's level). With no gap that long: 1 (no evidence)."""
    e = np.asarray(e)
    if len(e) < 3:
        return lvl0
    iv = np.concatenate([[e[0]], np.diff(e)])
    lv = lvl0 ^ (np.arange(len(e)) & 1)              # level during gap k (before edge k)
    if long is None:
        return int(lv[int(np.argmax(iv))])
    sel = iv > long
    if not sel.any():
        return 1
    return int(np.mean(lv[sel]) >= 0.5)


def _plan_ws(w, cap):
    w.proto = "ws2812"
    lvl0, e = cap.edges[w.chans[0]]
    e = np.asarray(e[:20000], dtype=np.float64)
    if _idle_level(lvl0, e) != 0:
        w.scope = "idles high: not a WS2812 data line"
        return
    lv = lvl0 ^ ((np.arange(len(e)) + 1) & 1)          # level after each edge
    rises = e[lv == 1]
    per = np.diff(rises) / cap.rate
    per = per[per < 3e-6]
    highs = []
    for i in range(len(e) - 1):
        if lv[i] == 1:
            highs.append((e[i + 1] - e[i]) / cap.rate)
    highs = np.array(highs)
    if len(per) < 16 or len(highs) < 16:
        w.scope = "too few bits"
        return
    P = float(np.median(per))
    thr = (highs.min() + highs.max()) / 2
    h0, h1 = float(np.median(highs[highs < thr])), float(np.median(highs[highs >= thr]))
    w.cfg = dict(bit_s=P, t0h_s=h0, t1h_s=h1)
    w.cfg_from = "measured"


def _plan_bus(w, cap, settings):
    clk, dat = w.chans
    names = cap.names
    ps2 = _analyzer(settings, "PS/2 Keyboard", "Clock", clk) or _analyzer(settings, "PS/2 Mouse", "Clock", clk)
    if not ps2:
        for t, d in settings:
            if t and t.startswith("PS/2") and d.get("Clock") == clk:
                ps2 = d
    if ps2 or (w.source == "kamocat" and "/ps2/" in w.rel):
        w.proto = "ps2"
        w.cfg = dict()
        w.cfg_from = "analyzer" if ps2 else "names"
        return
    if _analyzer(settings, "I2C", "SCL", clk) or re.search(r"(?i)scl", str(names.get(clk, ""))) or \
            re.search(r"(?i)i2c", w.rel) or \
            w.source in ("loeriver", "ti-usbpd", "gptechinno-i2c", "siddacious") or "/i2c/" in w.rel:
        w.proto = "i2c"
        w.scope = "I2C: no I2C receiver program (a sniffer would be new firmware)"
        return
    if w.source == "kamocat":
        w.proto = "biss"
        w.scope = "BiSS: no BiSS receiver program"
        return
    if w.source == "pic-icsp":
        w.proto = "icsp"
        w.scope = "PIC ICSP: no receiver program"
        return
    w.proto = "spi"
    a = _analyzer(settings, "SPI", "Clock", clk)
    meas = spi_phase(cap.edges[clk], cap.edges[dat], cap.rate)
    cs = None
    if a:
        cfg = dict(cpol=a.get("Clock State"), cpha=a.get("Clock Phase"), bits=a.get("Bits per Transfer"),
                   lsb=a.get("Significant Bit"), cs_high=a.get("Enable Line"))
        cs = a.get("Enable")
        w.cfg_from = "analyzer"
    else:
        cfg = dict(cpol=meas[0] if meas else 0, cpha=meas[1] if meas else 0, bits=8, lsb=0, cs_high=0)
        w.cfg_from = "measured (mode); names"
        if w.source in SPI_README:
            r = SPI_README[w.source]
            cfg.update(cpol=r["cpol"], cpha=r["cpha"])
            w.cfg_from = r["why"]
        rx = CS_NAME_SOURCES.get(w.source)
        if rx:
            cs = next((c for c, n in names.items() if re.search(rx, str(n))), None)
    if cs is not None and (cs not in cap.edges or len(cap.edges[cs][1]) < 2):
        w.notes.append("chip select channel has no edges: run without it")
        cs = None
    w.cs = cs
    w.cfg = cfg
    w.mode_measured = list(meas) if meas else None
    hp = half_period(cap.edges[clk][1][:20000], cap.rate)
    w.sck_hz = 1 / (2 * hp) if hp else None
    if cfg.get("bits") != 8:
        w.scope = f"{cfg.get('bits')}-bit words ({w.cfg_from}); spi_device takes 8"
    elif cfg.get("lsb"):
        w.scope = f"LSB first ({w.cfg_from}); spi_device shifts MSB first"
    elif (cfg.get("cpol"), cfg.get("cpha")) != (0, 0):
        w.scope = f"SPI mode {cfg['cpol'] * 2 + cfg['cpha']} ({w.cfg_from}); spi_device is mode 0"
    elif cfg.get("cs_high"):
        w.scope = "chip select active high (analyzer); spi_device's CS_N is active low"
    elif w.sck_hz and w.sck_hz > CLOCK / 16:
        w.scope = f"SCK {w.sck_hz / 1e6:.2f} MHz > clk / 16 ({CLOCK / 16e6:.3f} MHz), spi_device's limit"
    if meas and a and w.scope is None and tuple(meas) != (cfg["cpol"], cfg["cpha"]):
        w.notes.append(f"analyzer mode 0, edges suggest mode {meas[0] * 2 + meas[1]}")


# ----- the window (both decoders get exactly these edges) -----

class Stim:
    """Edges of one window: rate (Hz), length (samples), chans {role:
    (level at sample 0, int64 array of edge samples)}."""

    def __init__(self, rate, length, chans, info):
        self.rate, self.length, self.chans, self.info = rate, int(length), chans, info

    def to_json(self):
        return dict(rate=self.rate, length=self.length, info=self.info,
                    chans={k: [int(l), [int(x) for x in e]] for k, (l, e) in self.chans.items()})

    @classmethod
    def from_json(cls, d):
        return cls(d["rate"], d["length"], {k: (l, np.asarray(e, np.int64)) for k, (l, e) in d["chans"].items()},
                   d.get("info", {}))

    def resampled(self, rate):
        """The same edges on another sample grid (rounded)."""
        f = rate / self.rate
        return Stim(rate, int(round(self.length * f)),
                    {k: (l, np.round(np.asarray(e) * f).astype(np.int64)) for k, (l, e) in self.chans.items()},
                    self.info)

    def ticks(self):
        """{role: (level0, [clock of each edge])} at 50 MHz, total clocks."""
        f = CLOCK / self.rate
        return ({k: (l, [int(round(x * f)) for x in e]) for k, (l, e) in self.chans.items()},
                int(round(self.length * f)))

    def samples(self, roles):
        """sigrok input: one int per sample, bit i = roles[i]."""
        n = self.length
        v = np.zeros(n, dtype=np.int64)
        for i, r in enumerate(roles):
            l0, e = self.chans[r]
            lv = np.full(n, l0, dtype=np.int64)
            e = e[(e > 0) & (e < n)]
            if len(e):
                ch = np.zeros(n, dtype=np.int64)
                ch[e] = 1
                lv ^= np.cumsum(ch) & 1
            v |= lv << i
        return v.tolist()


def _lvl_at(l0, e, t):
    return l0 ^ (int(np.searchsorted(e, t, side="right")) & 1)


def window(w, cap, frames=None):
    """Cut one window from the capture and shorten long idle gaps (both
    decoders wait for an edge, so a shorter idle changes nothing they
    decode; the cut is the same for both). Returns a Stim."""
    rate = cap.rate
    p = w.proto
    if p in ("uart", "ws2812"):
        roles = [("rx" if p == "uart" else "din", w.chans[0])]
    elif p == "ps2":
        roles = [("clk", w.chans[0]), ("data", w.chans[1])]
    else:
        roles = [("clk", w.chans[0]), ("mosi", w.chans[1])] + ([("cs", w.cs)] if w.cs is not None else [])
    ed = {r: (cap.edges[c][0], np.asarray(cap.edges[c][1], dtype=np.int64)) for r, c in roles}
    n_max = frames or FRAMES[p]
    if p == "uart":
        T = rate / w.cfg["baud"]
        l0, e = ed["rx"]
        start = None
        for i in range(len(e)):
            if _lvl_at(l0, e, e[i]) != 0:
                continue
            prev = e[i - 1] if i else 0
            if (i or l0 == 1) and e[i] - prev >= 11 * T:
                start = int(e[i] - 2 * T)
                break
        clean = start is not None
        if start is None:
            start = 0
        fr = uart_frames_at(l0, e, T, start)
        gap = 12 * T
        clocks_per = 30 * T * CLOCK / rate
        n = max(4, min(n_max, int(CLOCK_BUDGET / clocks_per)))
        end = (fr[n][0] - T) if len(fr) > n else (fr[-1][0] + 10.5 * T if fr else e[-1])
        info = dict(clean_start=clean, frames_cut=min(n, len(fr)))
    elif p == "spi":
        l0, ce = ed["clk"]
        cpol = 0
        hp = rate / (2 * w.sck_hz) if w.sck_hz else 10
        start = 0
        if "cs" in ed:
            cl0, cse = ed["cs"]
            falls = [x for x in cse if _lvl_at(cl0, cse, x) == 0]
            if falls:
                start = int(max(0, falls[0] - 4 * hp))
        else:
            iv = np.diff(ce)
            big = np.nonzero(iv > 8 * hp)[0]
            if len(big):
                start = int(ce[big[0] + 1] - 4 * hp)
        rises = [x for x in ce[ce >= start] if _lvl_at(l0, ce, x) == 1 - cpol]
        gap = max(4 * 2 * hp, 2e-6 * rate)
        n = n_max
        if len(rises) > 8 * n:
            end = int(rises[8 * n - 1] + hp)
        else:
            end = int((ce[-1] if len(ce) else start) + 2 * hp)
        info = dict(clean_start=True, bits_cut=min(8 * n, len(rises)))
    elif p == "ps2":
        l0, ce = ed["clk"]
        quiet = 300e-6 * rate
        start = 0
        for i in range(len(ce)):
            if _lvl_at(l0, ce, ce[i]) == 0 and (ce[i] - (ce[i - 1] if i else 0)) >= quiet and (i or l0 == 1):
                start = int(ce[i] - 50e-6 * rate)
                break
        falls = [x for x in ce[ce >= start] if _lvl_at(l0, ce, x) == 0]
        gap = 3e-3 * rate                       # > ps2_host's TIMEOUT (2 ms here): it resyncs as on the bench
        n = max(4, min(n_max, int(CLOCK_BUDGET / (2e-3 * CLOCK))))
        if len(falls) > 11 * n:
            nxt = ce[ce > falls[11 * n - 1]]
            end = int((nxt[0] if len(nxt) else falls[11 * n - 1]) + 20e-6 * rate)
        else:
            end = int(ce[-1] + 50e-6 * rate)
        info = dict(clean_start=True, falls_cut=min(11 * n, len(falls)))
    else:  # ws2812
        l0, e = ed["din"]
        start = 0
        for i in range(len(e)):
            if _lvl_at(l0, e, e[i]) == 1 and e[i] - (e[i - 1] if i else 0) >= 50e-6 * rate and (i or l0 == 0):
                start = int(e[i] - 60e-6 * rate)
                break
        rises = [x for x in e[e >= start] if _lvl_at(l0, e, x) == 1]
        gap = 300e-6 * rate
        n = n_max
        if len(rises) > 8 * n:
            k = int(np.searchsorted(e, rises[8 * n - 1], side="right"))
            end = int(e[k] + 1) if k < len(e) else int(e[-1] + 1)
        else:
            end = int(e[-1] + 1)
        info = dict(clean_start=True, bits_cut=min(8 * n, len(rises)))
    start = max(0, int(start))
    end = int(max(end, start + 1))
    # union of edges inside the window, gaps longer than `gap` shortened to it
    sel = {r: (_lvl_at(l0, e, start), e[(e > start) & (e <= end)]) for r, (l0, e) in ed.items()}
    if p == "spi" and "cs" in sel:              # cut mid-transfer: deselect at the end
        l0c, ec = sel["cs"]
        if _lvl_at(l0c, ec - start, end - start) == 0:
            sel["cs"] = (l0c, np.append(ec, end))
    if p == "ws2812":                           # the line low at the end (the reset)
        l0w, ew = sel["din"]
        if _lvl_at(l0w, ew, end) == 1:
            sel["din"] = (l0w, np.append(ew, end + 1))
    if p == "ps2":                              # device-to-host frames only
        spans = ps2_host_spans(sel["clk"], sel["data"], rate)
        sel, cut = _cut_spans(sel, spans)
        info.update(host_frames_cut=sum(1 for s_ in cut if s_[2] == "frame"),
                    inhibits_cut=sum(1 for s_ in cut if s_[2] == "inhibit"))
    pts = np.unique(np.concatenate([np.array([start], np.int64)] + [e for _, e in sel.values()]))
    new = np.concatenate([[0], np.cumsum(np.minimum(np.diff(pts), int(gap)))])
    m = dict(zip(pts.tolist(), new.tolist()))
    chans = {r: (l0, np.array([m[int(x)] for x in e], np.int64)) for r, (l0, e) in sel.items()}
    length = int(new[-1] + gap)
    info.update(start=start, end=end, gap=int(gap))
    return Stim(rate, length, chans, info)


def ps2_host_spans(clk, data, rate):
    """Host-side traffic on a PS/2 port, which ps2_host (written to BE the
    host) never sees on its own port. The host holds CLK low longer than
    the device's own clock low (spec: >= 100 us; real hosts also hold it
    for ~60 us after each byte, to pause the device): an inhibit. If DATA
    is low when it lets CLK go, that is a request to send, and the device
    then clocks 11 times (8 data bits, parity, stop, then its ACK).
    [(start, end, "frame" or "inhibit")]."""
    l0c, ce = clk
    l0d, de = data
    ce = np.asarray(ce)
    out = []
    lows = [ce[k + 1] - ce[k] for k in range(len(ce) - 1) if _lvl_at(l0c, ce, ce[k]) == 0]
    long = max(50e-6 * rate, 1.4 * float(np.median(lows))) if lows else 90e-6 * rate
    i = 0
    while i < len(ce) - 1:
        if _lvl_at(l0c, ce, ce[i]) == 0 and (ce[i + 1] - ce[i]) > long:
            f, r = int(ce[i]), int(ce[i + 1])
            falls = [k for k in range(i + 2, min(len(ce), i + 40)) if _lvl_at(l0c, ce, ce[k]) == 0][:11]
            # a request to send: DATA low when CLK is released (a coarse
            # capture can put both edges on one sample: the level after it)
            rts = _lvl_at(l0d, de, r) == 0 and _lvl_at(l0d, de, f - 1) == 1
            if rts and falls and ce[falls[0]] - r < 20e-3 * rate:
                if len(falls) == 11 and falls[-1] + 1 < len(ce):
                    end = int(ce[falls[-1] + 1])
                    ups = [x for x in np.asarray(de)[np.asarray(de) > ce[falls[-1]]][:2] if _lvl_at(l0d, de, x) == 1]
                    if ups and ups[0] - end < 200e-6 * rate:
                        end = max(end, int(ups[0]))
                    out.append((f - 1, end + 1, "frame"))
                    i = falls[-1] + 1
                    continue
            out.append((f - 1, r + 1, "inhibit"))
        i += 1
    return out


def _cut_spans(sel, spans):
    """Remove the edges inside each span (start, end] from every channel,
    where that leaves every line's level unchanged (an even number of
    edges cut); returns (sel, spans cut)."""
    keep = {r: np.ones(len(e), bool) for r, (l0, e) in sel.items()}
    done = []
    for a, b, kind in spans:
        masks = {r: (e > a) & (e <= b) for r, (l0, e) in sel.items()}
        if all(int(m.sum()) % 2 == 0 for m in masks.values()):
            for r, m in masks.items():
                keep[r] &= ~m
            done.append((a, b, kind))
    return {r: (l0, e[keep[r]]) for r, (l0, e) in sel.items()}, done


# ----- sigrok's side -----

def sigrok_ref(w, stim):
    """sigrok's decode of the window: (bytes, notes dict)."""
    from . import sigrok
    s = stim.resampled(SIGROK_MAX_RATE) if stim.rate > SIGROK_MAX_RATE else stim
    p = w.proto
    if p == "uart":
        r = sigrok.decode("uart", s.samples(["rx"]), {"rx": 0}, s.rate,
                          {"baudrate": int(round(w.cfg["baud"])), "data_bits": 8, "parity": "none",
                           "stop_bits": 1.0, "bit_order": "lsb-first"})
        frames = [d for ss, es, name, kind, d in r if kind == "python" and d[0] == "FRAME" and d[1] == 0]
        good = [v for _, _, (v, ok) in frames if ok]
        return good, dict(frames=len(frames), frame_errors=len(frames) - len(good))
    if p == "spi":
        roles = ["clk", "mosi"] + (["cs"] if "cs" in s.chans else [])
        ch = {r: i for i, r in enumerate(roles)}
        r = sigrok.decode("spi", s.samples(roles), ch, s.rate,
                          {"cpol": 0, "cpha": 0, "bitorder": "msb-first", "wordsize": 8,
                           "cs_polarity": "active-low"})
        data = [d[1] for ss, es, name, kind, d in r if kind == "python" and d[0] == "DATA"]
        return data, dict(words=len(data))
    if p == "ps2":
        r = sigrok.decode("ps2", s.samples(["clk", "data"]), {"clk": 0, "data": 1}, s.rate)
        words = [int(d[1][0].split(": ")[1], 16) for ss, es, name, kind, d in r
                 if kind == "ann" and d[0] == "word"]
        perr = sum(1 for ss, es, name, kind, d in r if kind == "ann" and d[0] == "parity-err")
        return words, dict(words=len(words), parity_errors=perr)
    # ws2812: the bits, grouped into frames at each reset (>= 50 us low), whole bytes per frame
    r = sigrok.decode("rgb_led_ws281x", s.samples(["din"]), {"din": 0}, s.rate,
                      {"wireorder": "grb", "textorder": "wire"})
    bits = [(ss, int(d[1][0])) for ss, es, name, kind, d in r if kind == "ann" and d[0] == "bit"]
    out, cur, last = [], [], None
    for ss, b in bits:
        if last is not None and (ss - last) / s.rate > 20e-6:
            out += _bytes(cur)
            cur = []
        cur.append(b)
        last = ss
    out += _bytes(cur)
    return out, dict(bits=len(bits))


def _bytes(bits):
    return [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits) - 7, 8)]


# ----- the chip's side -----

class Replay:
    """A ui_in device that plays recorded edges (clock numbers) once `go`
    is set; before that it holds the first level."""

    def __init__(self, level, ticks):
        self.level, self.ticks, self.i, self.n, self.go = int(level), list(ticks), 0, 0, False

    def step(self, wires):
        if self.go:
            while self.i < len(self.ticks) and self.ticks[self.i] <= self.n:
                self.level ^= 1
                self.i += 1
            self.n += 1
        return self.level


def chip_config(w, stim=None):
    """(program, EngineConfig, {role: ui pin number}, note) for a wire."""
    from .host import EngineConfig
    p = w.proto
    if p == "uart":
        want = w.get("chip_baud") or w.cfg["baud"]
        div = max(0, int(round(CLOCK / (8 * want))) - 1)
        cfg = EngineConfig(clkdiv=div, in_base=UART_PIN, jmp_pin=UART_PIN, in_right=True)
        chip_baud = CLOCK / (8 * (div + 1))
        return "uart_rx", cfg, {"rx": UART_PIN}, dict(clkdiv=div, chip_baud=round(chip_baud, 1),
                                                     baud_error=round(chip_baud / w.cfg["baud"] - 1, 4))
    if p == "spi":
        cfg = EngineConfig(clkdiv=0, out_base=0, set_base=0, set_count=1, in_base=SPI_MOSI,
                           jmp_pin=SPI_MOSI + 2, autopush=True, push_thresh=8, x=0xFF00)
        pins = {"mosi": SPI_MOSI, "clk": SPI_MOSI + 1, "cs": SPI_MOSI + 2}
        return "spi_device", cfg, pins, dict(cs="recorded" if w.cs is not None else "held low")
    if p == "ps2":
        # one tick = 1 us (CLKDIV 49, as on silicon); never sends (no host
        # data). TIMEOUT 2000 (2 ms, against 15 ms in scenarios_ext.ps2):
        # only receiving, so no wait for a device after a request to send;
        # a frame cut short is dropped after 2 ms (any PS/2 clock gap inside
        # a frame is < 0.1 ms)
        cfg = EngineConfig(clkdiv=49, in_base=PS2_DATA, out_base=0, set_base=0, set_count=2,
                           jmp_pin=PS2_DATA + 1, out_right=True, in_right=True, timeout=2000)
        return "ps2_host", cfg, {"data": PS2_DATA, "clk": PS2_DATA + 1}, dict(clkdiv=49)
    # ws2812: pulse_bits set up as autodetect.live_decode does
    P = w.cfg["bit_s"] * CLOCK
    pdiv = max(0, int(P / 40) - 1)
    tk = pdiv + 1
    f0, f1 = w.cfg["t0h_s"] * CLOCK / P, w.cfg["t1h_s"] * CLOCK / P
    thr = (f0 + f1) / 2 * P / tk
    cfg = EngineConfig(clkdiv=pdiv, in_base=WS_PIN, autopush=True, push_thresh=8,
                       x=max(0, round(thr) - 3), timeout=round(1.2 * P / tk))
    return "pulse_bits", cfg, {"din": WS_PIN}, dict(clkdiv=pdiv, sample_ticks=round(thr))


async def chip_run(b, w, stim, tail=2000):
    """Run the wire's receiver on bench `b` (model or RTL) with the window's
    edges on its pins; returns the received words (from the packet RAM)."""
    from .model import A_DMA0_COUNT
    from .scenarios import program
    name, cfg, pins, _ = chip_config(w)
    ticks, length = stim.ticks()
    devs = []
    for role, (l0, t) in ticks.items():
        devs.append(b.ui(Replay(l0, t), pins[role] - 8))
    if w.proto == "spi" and "cs" not in ticks:
        b.ui(Replay(0, []), pins["cs"] - 8)          # no chip select recorded: selected throughout
    await b.setup(0, program(name), 0, cfg)
    await b.dma_wide(0, 0, DMA_WORDS, rx=True)
    await b.start(1)
    await b.run(50)
    for d in devs:
        d.go = True
    await b.run(length + tail)
    left = await b.read(A_DMA0_COUNT, pop=False)
    n = DMA_WORDS - (left & 0x7FF)
    words = await b.ram_read(0, n) if n else []
    await b.start(0)
    return words


def chip_bytes(w, words):
    """Received words -> bytes (and notes)."""
    if w.proto == "ps2":
        out, bad = [], 0
        for x in words:
            byte = (x >> 6) & 0xFF
            ok = (x >> 5) & 1 == 0 and x >> 15 == 1 and ((x >> 14) & 1) == (1 - bin(byte).count("1") % 2)
            bad += not ok
            out.append(byte)
        return out, dict(bad_frames=bad)
    return [x & 0xFF for x in words], {}


def run_model(w, stim):
    from .bench import ModelBench
    b = ModelBench()
    t0 = time.time()
    words = asyncio.run(chip_run(b, w, stim))
    return words, dict(clocks=b.cycles, seconds=round(time.time() - t0, 1))


# ----- compare -----

def compare(ref, chip):
    sm = difflib.SequenceMatcher(None, ref, chip, autojunk=False)
    matched = sum(bl.size for bl in sm.get_matching_blocks())
    return dict(ref=len(ref), chip=len(chip), matched=matched,
                missing=len(ref) - matched, extra=len(chip) - matched, equal=ref == chip)


def run_wire(w, data=DATA_DEFAULT, sr=None):
    """Window, sigrok, model, compare: the result dict for one wire.
    With `sr` (a directory), also write the window as a sigrok session file
    for the real sigrok-cli (sigrok_cli.py) and return (result, manifest
    entry); the entry holds the stand-in's annotations and bytes and the
    chip's bytes (also those of the retry)."""
    path = os.path.join(data, w.round + "_data", w.rel)
    res = dict(w)
    entry = None
    try:
        cap = _read(path)
        stim = window(w, cap)
        t0 = time.time()
        if sr:
            from . import sigrok_cli
            with sigrok_cli.recording() as calls:
                ref, rnotes = sigrok_ref(w, stim)
            name = re.sub(r"[^A-Za-z0-9]+", "_", w.id).strip("_")
            entry = sigrok_cli.save_call(sr, name, calls[0], dict(
                wire=w.id, proto=w.proto, check=f"realrx {w.proto}", ref=ref,
                rate=stim.rate, baud=(w.cfg or {}).get("baud")))
        else:
            ref, rnotes = sigrok_ref(w, stim)
        res["sigrok_seconds"] = round(time.time() - t0, 1)
        words, mnotes = run_model(w, stim)
        chip, cnotes = chip_bytes(w, words)
        if entry is not None:
            entry["chip"] = chip
            entry["chip_retry"] = []
        res.update(chip_cfg=chip_config(w)[3], window=stim.info, sigrok=rnotes, model=mnotes, chip_notes=cnotes,
                   cmp=compare(ref, chip), ref_head=ref[:16], chip_head=chip[:16])
        res["verdict"] = "match" if res["cmp"]["equal"] and ref else ("empty" if not ref and not chip else "mismatch")
        if w.proto == "uart":
            # the baud the edges of this window measure (not snapped): what
            # autodetect would set. On a mismatch, run the chip once more
            # with the CLKDIV for it (sigrok's side is unchanged).
            l0, e = stim.chans["rx"]
            T = measure_bit(e, stim.rate)
            res["baud_window"] = round(stim.rate / T, 1) if T else None
            if res["verdict"] == "mismatch" and T:
                # the CLKDIV nearest the measured baud, and the next faster
                # one (uart_rx keeps up with a sender only if it is not slower)
                q = CLOCK / (8 * stim.rate / T)
                res["retry"] = []
                for div in sorted({int(round(q)) - 1, int(q) - 1} - {res["chip_cfg"]["clkdiv"]}):
                    if div < 0:
                        continue
                    w2 = Wire(w, chip_baud=CLOCK / (8 * (div + 1)))
                    words2, _ = run_model(w2, stim)
                    chip2, _ = chip_bytes(w2, words2)
                    res["retry"].append(dict(chip_cfg=chip_config(w2)[3], cmp=compare(ref, chip2)))
                    if entry is not None:
                        entry["chip_retry"].append(dict(clkdiv=div, chip=chip2))
    except Exception as e:                           # noqa: BLE001 (reported per wire)
        res["verdict"] = "error"
        res["error"] = repr(e)[:300]
    if entry is not None:
        entry["verdict"] = res["verdict"]
    return (res, entry) if sr else res


def _job(args):
    w, data, sr = args
    return run_wire(Wire(w), data, sr)


def run_all(wires, data=DATA_DEFAULT, jobs=4, sr=None):
    """Run the in-scope wires in `jobs` processes. With `sr`, also write
    each window as a sigrok session file plus sr/manifest.json."""
    from concurrent.futures import ProcessPoolExecutor
    todo = [(dict(w), data, sr) for w in wires if w.scope is None]
    if sr:
        os.makedirs(sr, exist_ok=True)
    out, entries = [], []
    with ProcessPoolExecutor(jobs) as ex:
        for r in ex.map(_job, todo):
            if sr:
                r, e = r
                if e is not None:
                    entries.append(e)
            out.append(r)
            c = r.get("cmp", {})
            print(f"{r['verdict']:8s} {r['id']:70s} ref {c.get('ref')} chip {c.get('chip')} "
                  f"matched {c.get('matched')} {r.get('model', {}).get('seconds')} s", flush=True)
    if sr:
        from . import sigrok_cli
        with open(os.path.join(sr, "manifest.json"), "w") as f:
            json.dump(dict(kind="realrx", **sigrok_cli.standin_version(), entries=entries), f)
    return out


# ----- the real sigrok-cli as judge (run_all(sr=...) wrote the windows) -----

def ann_bytes(proto, rows, rate):
    """The bytes sigrok_ref takes from the decoder's Python output, read
    instead from its annotations [ss, es, decoder, class, text] (what
    sigrok-cli prints). UART: rx-data whose frame has no frame error (the
    error is an rx-warning with the same span as the frame's rx-stop)."""
    rows = sorted(rows, key=lambda r: (r[0], r[1]))
    if proto == "uart":
        warn = {(r[0], r[1]) for r in rows if r[3] == "rx-warning"}
        stops = [r for r in rows if r[3] == "rx-stop"]
        out, k = [], 0
        for r in rows:
            if r[3] != "rx-data":
                continue
            while k < len(stops) and stops[k][0] <= r[0]:
                k += 1
            if k < len(stops) and (stops[k][0], stops[k][1]) not in warn:
                out.append(int(r[4], 16))
        return out
    if proto == "spi":
        return [int(r[4], 16) for r in rows if r[3] == "mosi-data"]
    if proto == "ps2":
        return [int(r[4].split(": ")[1], 16) for r in rows if r[3] == "word"]
    out, cur, last = [], [], None                  # ws2812, as in sigrok_ref
    for r in rows:
        if r[3] != "bit":
            continue
        if last is not None and (r[0] - last) / rate > 20e-6:
            out += _bytes(cur)
            cur = []
        cur.append(int(r[4]))
        last = r[0]
    return out + _bytes(cur)


def _judge_one(e, base, cli):
    from . import sigrok_cli
    if cli:
        rows, info = sigrok_cli.run_cli(e, os.path.join(base, e["file"]), cli)
    else:                                            # dry run: the stand-in's own rows
        rows, info = e["standin"], dict(rc=0)
    return rows, info


def judge(manifest_path, cli="sigrok-cli", jobs=4, summary=None):
    """Decode every window again with sigrok-cli, then (1) compare every
    annotation with the stand-in's, (2) take the bytes from sigrok-cli's
    annotations and recount the result against the chip's bytes, at the
    nominal divider and with the retry divider. Exit 1 on any difference.
    cli=None: dry run on the stand-in's annotations (tests the extraction)."""
    from concurrent.futures import ThreadPoolExecutor
    from . import sigrok_cli
    man = json.load(open(manifest_path))
    base = os.path.dirname(os.path.abspath(manifest_path))
    ver = subprocess.run([cli, "--version"], capture_output=True, text=True).stdout.strip() if cli else "dry run"
    ents = man["entries"]
    with ThreadPoolExecutor(jobs) as ex:
        got = list(ex.map(lambda e: _judge_one(e, base, cli), ents))
    lines, bad = [], 0
    tally = collections.Counter()
    for e, (rows, info) in zip(ents, got):
        ids = [layer["id"] for layer in e["stack"]]
        same = sigrok_cli._ordered(e["standin"], ids) == sigrok_cli._ordered(rows, ids) and info["rc"] == 0
        ext_ok = ann_bytes(e["proto"], e["standin"], e["samplerate"]) == e["ref"]
        b = ann_bytes(e["proto"], rows, e["samplerate"])
        chip = e.get("chip")
        v = "match" if b and chip == b else ("empty" if not b and not chip else "mismatch")
        retry = v == "mismatch" and any(t["chip"] == b for t in e.get("chip_retry", []))
        tally[v] += 1
        tally["retry"] += retry
        tally[e["proto"] + ":" + v] += 1
        tally["bytes"] += len(b)
        ok = same and ext_ok and v == e["verdict"]
        bad += not ok
        if not ok:
            lines.append(f"- `{e['wire']}`: annotations {'same' if same else 'DIFFER'}, "
                         f"byte extraction {'ok' if ext_ok else 'DIFFERS from the Python output'}, "
                         f"verdict with sigrok-cli {v} / with the stand-in {e['verdict']}"
                         + (f", sigrok-cli exit {info['rc']}: {info.get('stderr')}" if info["rc"] else ""))
    n = len(ents)
    run = n - tally["empty"]
    head = [f"## Real-world receive: sigrok-cli as judge", "", "```", ver, "```", "",
            f"- windows decoded: {n}; sigrok-cli annotations identical to the stand-in's, "
            f"bytes and verdict the same: {n - bad}/{n}",
            f"- bytes sigrok-cli decodes: {tally['bytes']}",
            f"- chip = sigrok-cli at the nominal-baud divider: {tally['match']}/{n}",
            f"- with the divider set from the measured baud: {tally['match'] + tally['retry']}/{run} "
            f"({tally['empty']} windows empty on both sides)"]
    for p in ("uart", "spi", "ps2", "ws2812"):
        k = sum(tally[f"{p}:{v}"] for v in ("match", "mismatch", "empty"))
        if k:
            head.append(f"- {p}: {tally[p + ':match']}/{k} match")
    text = "\n".join(head + ([""] + lines if lines else []))
    print(text)
    if summary:
        with open(summary, "a") as f:
            f.write(text + "\n")
    return 1 if bad else 0


# ----- report -----

def _retries(r):
    t = r.get("retry") or []
    return [t] if isinstance(t, dict) else t


def _retry_ok(r):
    """The CLKDIV that matched on the retry, or None."""
    for t in _retries(r):
        if t["cmp"]["equal"]:
            return t["chip_cfg"]["clkdiv"]
    return None


def report(results, wires):
    """Markdown: per protocol and source, the wires run and their verdicts
    and bytes; then the wires not run, by reason."""
    by = collections.OrderedDict()
    for r in sorted(results, key=lambda r: (r["proto"], r["source"])):
        by.setdefault((r["proto"], r["source"]), []).append(r)
    lines = ["| protocol | source | wires run | matched | mismatched | no valid frame | bytes (sigrok) | "
             "bytes matched | mismatched wires that match at the measured baud's CLKDIV | config from |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    tot = collections.Counter()
    for (p, s), rs in by.items():
        m = sum(r["verdict"] == "match" for r in rs)
        e = sum(r["verdict"] == "empty" for r in rs)
        mm = len(rs) - m - e
        nb = sum(r.get("cmp", {}).get("ref", 0) for r in rs)
        nm = sum(r.get("cmp", {}).get("matched", 0) for r in rs)
        rt = sum(1 for r in rs if r["verdict"] == "mismatch" and _retry_ok(r) is not None)
        cf = sorted({re.sub(r" \(baud measured\)", "", r.get("cfg_from") or "") for r in rs})
        lines.append(f"| {p} | {s} | {len(rs)} | {m} | {mm} | {e} | {nb} | {nm} | "
                     f"{rt if p == 'uart' else ''} | {'; '.join(cf)} |")
        tot.update(wires=len(rs), match=m, mismatch=mm, empty=e, bytes=nb, matched=nm, retry=rt)
    lines.append(f"| **total** | | **{tot['wires']}** | **{tot['match']}** | **{tot['mismatch']}** | "
                 f"**{tot['empty']}** | **{tot['bytes']}** | **{tot['matched']}** | **{tot['retry']}** | |")
    oos = collections.Counter()
    for w in wires:
        if w.get("scope"):
            oos[(w.get("proto"), re.sub(r"\d+(\.\d+)? MHz", "x MHz", w["scope"]).split(" (")[0].split(";")[0])] += 1
    lines += ["", "| protocol | not run: reason | wires |", "|---|---|---|"]
    for (p, why), n in sorted(oos.items(), key=lambda x: (str(x[0][0]), x[0][1])):
        lines.append(f"| {p} | {why} | {n} |")
    return "\n".join(lines)


def reason(r):
    """A plain reason for a wire that did not match, from its numbers."""
    p = r["proto"]
    sg = r.get("sigrok") or {}
    if r["verdict"] == "empty":
        return (f"no valid frame in the window: sigrok decodes {sg.get('frames', sg.get('words', 0))} frame(s), "
                f"{sg.get('frame_errors', 0)} with a framing error")
    if p == "uart":
        cc = r.get("chip_cfg") or {}
        err = 100 * cc.get("baud_error", 0)
        ok = _retry_ok(r)
        bits = []
        if r.get("rate") and r["cfg"]["baud"] and r["rate"] / r["cfg"]["baud"] < 8:
            bits.append(f"capture at {r['rate'] / 1e6:g} MHz is {r['rate'] / r['cfg']['baud']:.1f} samples per bit")
        meas = r.get("baud_window")
        if meas and abs(meas / r["cfg"]["baud"] - 1) > 0.01:
            bits.append(f"the sender runs at {meas:,.0f} baud ({100 * (meas / r['cfg']['baud'] - 1):+.1f} % "
                        f"from the stated {r['cfg']['baud']:,.0f})")
        if abs(err) > 1:
            bits.append(f"baud rounding at 50 MHz: the nearest CLKDIV ({cc.get('clkdiv')}) gives "
                        f"{cc.get('chip_baud', 0):,.0f} baud ({err:+.1f} %)")
        if ok is not None:
            t = next(t for t in _retries(r) if t["cmp"]["equal"])
            bits.append(f"uart_rx waits for the next start bit only 3 ticks after the stop bit's centre, so a chip "
                        f"slower than the sender misses a start bit that follows with little idle; matches at CLKDIV {ok} "
                        f"({100 * t['chip_cfg']['baud_error']:+.1f} % from the stated baud)")
        elif _retries(r):
            bits.append("no CLKDIV near the measured baud matches either (" + ", ".join(
                f"CLKDIV {t['chip_cfg']['clkdiv']}: {100 * t['chip_cfg']['baud_error']:+.1f} %"
                for t in _retries(r)) + ")")
        return "; ".join(bits) or "not explained"
    if p == "ps2":
        w = r.get("window") or {}
        return (f"host-side traffic: the harness cut {w.get('host_frames_cut', 0)} host-to-device frames and "
                f"{w.get('inhibits_cut', 0)} inhibits, but sigrok still flags {sg.get('parity_errors', 0)} parity "
                f"errors and the chip {(r.get('chip_notes') or {}).get('bad_frames', 0)} bad frames: frames the cut "
                f"did not recognise as the host's")
    return "not explained"


def per_wire(results):
    """Markdown: one row per wire that did not match, with its reason."""
    lines = ["| wire | capture rate | stated | chip | sigrok frames (errors) | sigrok / chip / matched bytes | "
             "reason |", "|---|---|---|---|---|---|---|"]
    for r in results:
        if r["verdict"] == "match":
            continue
        c = r.get("cmp", {})
        cc = r.get("chip_cfg") or {}
        chip = (f"CLKDIV {cc.get('clkdiv')}" if r["proto"] == "uart" else f"CLKDIV {cc.get('clkdiv', '')}")
        sg = r.get("sigrok") or {}
        stated = f"{(r.get('cfg') or {}).get('baud', 0):,.0f} baud" if r["proto"] == "uart" else "PS/2"
        lines.append(f"| {r['id']} | {r.get('rate', 0) / 1e6:g} MHz | {stated} | {chip} | "
                     f"{sg.get('frames', sg.get('words', ''))} ({sg.get('frame_errors', sg.get('parity_errors', ''))}) | "
                     f"{c.get('ref')} / {c.get('chip')} / {c.get('matched')} | {reason(r)} |")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["list", "run", "report", "export", "judge"])
    ap.add_argument("file", nargs="?")
    ap.add_argument("--data", default=DATA_DEFAULT)
    ap.add_argument("-j", type=int, default=4)
    ap.add_argument("--only", default="")
    ap.add_argument("--ids", default="")
    ap.add_argument("--out", default="")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--redo", default="", help="earlier results: rerun its mismatches (and --redo-proto), merge")
    ap.add_argument("--redo-proto", default="")
    ap.add_argument("--sr", default="", help="run: also write each window as a sigrok session file here")
    ap.add_argument("--cli", default="sigrok-cli", help="judge: the sigrok-cli binary ('' = dry run)")
    ap.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY"))
    a = ap.parse_args(argv)
    if a.cmd == "judge":
        return judge(a.file, a.cli or None, a.j, a.summary)
    only = set(a.only.split(",")) - {""} or None
    if a.cmd in ("list", "run"):
        wires = plan(a.data, catalogue(a.data, cache=not a.no_cache), only)
        if a.cmd == "list":
            for w in wires:
                print(f"{w.id:72s} {w.proto or '':6s} {'IN ' if w.scope is None else 'out'} "
                      f"{w.scope or json.dumps(w.cfg, default=str)} {w.cfg_from or ''} {'; '.join(w.notes or [])}")
            c = collections.Counter((w.proto, w.scope is None) for w in wires)
            print(dict(c))
            return
        ids = set(a.ids.split(",")) - {""}
        if a.redo:
            prev = json.load(open(a.redo))["results"]
            ids |= {r["id"] for r in prev if r["verdict"] != "match" or r["proto"] in a.redo_proto.split(",")}
        res = run_all([w for w in wires if not ids or w.id in ids], a.data, a.j, a.sr or None)
        if a.redo:                              # merge into the earlier results
            new = {r["id"]: r for r in res}
            res = [new.get(r["id"], r) for r in prev]
        out = a.out or os.path.join(OUT_DIR, "results.json")
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        json.dump(dict(results=res, wires=[dict(w) for w in wires]), open(out, "w"), indent=0, default=float)
        print(report(res, wires))
        return
    d = json.load(open(a.file))
    if a.cmd == "report":
        print(report(d["results"], d["wires"]))
        print()
        print(per_wire(d["results"]))
        return
    # export: the windows of chosen wires, with sigrok's and the model's bytes, for the RTL run
    ids = set(a.ids.split(","))
    out = []
    for r in d["results"]:
        if r["id"] not in ids:
            continue
        w = Wire(r)
        cap = _read(os.path.join(a.data, w.round + "_data", w.rel))
        stim = window(w, cap)
        ref, _ = sigrok_ref(w, stim)
        words, _ = run_model(w, stim)
        out.append(dict(wire={k: r.get(k) for k in ("id", "proto", "cfg", "cs", "source", "chans", "sck_hz")},
                        stim=stim.to_json(), sigrok=ref, model_words=words))
    json.dump(out, open(a.out, "w"))
    print(f"{len(out)} wires -> {a.out}")


if __name__ == "__main__":
    import sys
    sys.exit(main())
