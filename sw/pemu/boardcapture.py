"""Protocol captures from the board, judged by sigrok (docs/board-probe.md).

The XIAO RP2040 (sw/xiao/probe.py, mode "capture") is a 2-channel logic
analyser on Pmod JB2 (PEMU pin 9 = uo_out[1], XIAO D10/GP3) and JB8 (PEMU
pin 13 = uo_out[5], XIAO D7/GP1): one PIO sample every DIV x 5 ns at
200 MHz, DMA to RAM, started by an edge on one of the two pins.

For each protocol the same list of register writes goes to the board and
to the Python model (sw/pemu/model.py, unchanged). The data reaches the
engines from the packet RAM by DMA, so once the last write (CTRL: start)
lands nothing from the host is in the timing: the board's edges should be
the model's edges, plus a fixed pad delay (it cancels: times are taken
from the trigger edge), the XIAO's +-1 sample, and the two crystals'
frequency difference (fitted and reported in ppm).

Each capture is written as a sigrok session file (.sr, sw/pemu/sigrok_cli
write_sr; channel uo1 = pin 9, uo5 = pin 13) with a manifest that
`python3 -m pemu.sigrok_cli compare` runs through the real sigrok-cli
(.github/workflows/board-capture.yaml). Locally the stand-in
(sw/pemu/sigrok.py) decodes the same files.

    cd sw
    python3 -m pemu.boardcapture list
    python3 -m pemu.boardcapture selftest                 # XIAO only
    python3 -m pemu.boardcapture run [NAME ...] --out DIR # board + XIAO
    python3 -m pemu.boardcapture model NAME               # model only

Open-drain protocols (I2C, 1-Wire, DALI) drive PIN_OE on the uio pins; on
the dedicated outputs uo_out (always driven) that would show nothing, so
those programs are run with `pindirs` turned into `pins` with the levels
inverted (push-pull; same timing, same waveform as on a pulled-up bus) and
`push` made non-blocking (nobody reads the results). Their inputs read the
chip's own outputs through CTRL.LOOPBACK, which on pins 8-15 returns
PIN_OUT. NEC IR and DMX512 have no transmit program on the chip: they are
played by replay.pasm from a host-computed edge list (the chip places each
edge; the waveform is the host's).
"""

import argparse
import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import time

from . import can as canmod
from . import sigrok
from . import sigrok_cli
from .asm import assemble
from .bench import ModelBench
from .host import EngineConfig, ctrl, setup_writes
from .model import (A_CTRL, A_DMA0, A_DMA1, A_PIN_CLR, A_PIN_SET, A_RAM_ADDR, A_RAM_DATA,
                    dma_word)
from .scenarios import PROGRAMS, program

HERE = os.path.dirname(os.path.abspath(__file__))
PROBE = os.path.join(HERE, "..", "xiao", "probe.py")
CLOCK = 50e6
P9 = int(os.environ.get("PEMU_CAPTURE_PIN_A", 7))   # PEMU pin on XIAO GP3: 7 (JA10) or 9 (JB2)
P13 = 13                            # PEMU pin 13 on JB8, XIAO GP1
# PEMU_CAPTURE_ONE_PIN=1: only pin A is wired; one-pin protocols move to it,
# pin 13 is not judged
ONE_PIN = bool(os.environ.get("PEMU_CAPTURE_ONE_PIN"))
S1 = P9 if ONE_PIN else P13         # the pin of the one-pin protocols
GPIO = {P9: 3, P13: 1}              # XIAO GPIO of each
XIAO_BIT = {P9: 2, P13: 0}          # bit in a capture sample (base GP1)
XIAO_NS = 5.0                       # one system clock at 200 MHz


# ---------------------------------------------------------------- programs

def patched(name, pairs, noblock=True):
    """A program's source with textual replacements (each must match)."""
    with open(os.path.join(PROGRAMS, name + ".pasm")) as f:
        src = f.read()
    for old, new in pairs:
        if old not in src:
            raise RuntimeError(f"{name}.pasm changed: '{old}' not found")
        src = src.replace(old, new)
    if noblock:
        lines = []
        for ln in src.split("\n"):
            code = ln.split(";")[0]
            if code.split()[:1] == ["push"] and "noblock" not in code:
                ln = ln.replace("push", "push noblock", 1)
            lines.append(ln)
        src = "\n".join(lines)
    return assemble(src, name + "_pushpull")


def i2c_pushpull():
    with open(os.path.join(PROGRAMS, "i2c_master.pasm")) as f:
        src = f.read()
    out = []
    for ln in src.split("\n"):
        code, sep, com = ln.partition(";")
        code = code.replace(".side_set 1 pindirs", ".side_set 1")
        code = code.replace("set pindirs, 1", "set pins, @0").replace("set pindirs, 0", "set pins, 1")
        code = code.replace("@0", "0").replace("out pindirs, 1", "out pins, 1")
        code = code.replace("side 1", "side @").replace("side 0", "side 1").replace("side @", "side 0")
        if code.split()[:1] == ["push"]:
            code = code.replace("push", "push noblock", 1)
        out.append(code + sep + com)
    return assemble("\n".join(out), "i2c_master_pushpull")


def onewire_pushpull():
    return patched("onewire", [("set pindirs, 1", "set pins, 0"), ("set pindirs, 0", "set pins, 1"),
                               ("out pindirs, 1", "out pins, 1")])


def dali_pushpull():
    return patched("dali", [("mov pindirs, x ", "mov pins, ~x "), ("mov pindirs, ~x", "mov pins, x"),
                            ("set pindirs, 0", "set pins, 1")], noblock=False)


def ram(addr, words):
    return [(A_RAM_ADDR, addr)] + [(A_RAM_DATA, w & 0xFFFF) for w in words]


# ---------------------------------------------------------------- protocols
# Each: setup writes (after a reset), start writes (sent once the XIAO is
# armed), trigger (pin, level), XIAO divider, model clocks, decoder runs:
# (name, decoder id, {channel: PEMU pin}, options, stack, annotation class,
# expected texts, decoder whose texts are compared).

def uart_div(baud):
    return max(0, round(CLOCK / (8 * baud)) - 1)


def uart_pair(b9, b13, d9, d13, xdiv, name, trig=P9):
    w = []
    for eng, pin, baud, data, base in ((0, P9, b9, d9, 0), (1, P13, b13, d13, 64)):
        cfg = EngineConfig(clkdiv=uart_div(baud), out_base=pin, set_base=pin, set_count=1,
                           out_right=True, x=7)
        w += setup_writes(eng, program("uart_tx"), 0, cfg)
        w += ram(base, data)
        w += [((A_DMA0, A_DMA1)[eng], dma_word(base, len(data), False))]
    w += [(A_PIN_SET, 1 << P9 | 1 << P13)]
    act = lambda b: CLOCK / (8 * (uart_div(b) + 1))          # noqa: E731
    longest = max(len(d9) * 10 / act(b9), len(d13) * 10 / act(b13))
    dec = [(f"{name}_pin{P9}", "uart", {"tx": P9}, {"baudrate": round(act(b9))}, [], "tx-data",
            ["%02X" % x for x in d9], "uart"),
           (f"{name}_pin13", "uart", {"tx": P13}, {"baudrate": round(act(b13))}, [], "tx-data",
            ["%02X" % x for x in d13], "uart")]
    if ONE_PIN:
        dec = dec[:1]
    return dict(setup=w, start=[(A_CTRL, ctrl(enable=3, restart=3))], trig=(trig, 0), xdiv=xdiv,
                idle={P9: 1, P13: 1},
                clocks=int(longest * CLOCK * 1.05) + 2000, decode=dec,
                setting=f"pin {P9} {act(b9):,.0f} Bd" + ("" if ONE_PIN else
                                                         f", pin 13 {act(b13):,.0f} Bd") + " (8N1, DMA)")


def p_uart_slow():
    d9 = list(b"Chronium UART at 115200 baud, every byte by DMA.\r\n")
    d13 = list(b"9600 baud!\r\n")
    return uart_pair(115200, 9600, d9, d13, 8, "uart_slow")


def p_uart_fast():
    d9 = list(b"230400 Bd: 0123456789 Chronium\r\n")
    d13 = list(b"1.5625 MBd on JB8 ABCDEFGHIJKLMNOPQRSTUVWXYZ abcdefghijklmnopqrstuvwxyz\r\n")[:64]
    return uart_pair(230400, 1_562_500, d9, d13, 1, "uart_fast", trig=P9 if ONE_PIN else P13)


def p_uart_mbd():
    d9 = list(b"1.5625 MBd: Chronium ABCDEFGHIJKLMNOPQRSTUVWXYZ 0123456789\r\n")
    return uart_pair(1_562_500, 9600, d9, list(b"x"), 1, "uart_mbd")


def p_ws2812():
    grb = [0xFF, 0x00, 0x5A, 0x00, 0x80, 0x00, 0x12, 0x34, 0x56, 0x01, 0x02, 0x03,
           0xAA, 0x55, 0xF0, 0x0F, 0xC3, 0x3C]
    cfg = EngineConfig(clkdiv=5, side_base=S1, autopull=True, pull_thresh=8)
    w = setup_writes(0, program("ws2812"), 0, cfg) + [(A_PIN_CLR, 1 << S1)]
    w += ram(0, [x << 8 for x in grb]) + [(A_DMA0, dma_word(0, len(grb), False))]
    want = ["#%02x%02x%02x" % tuple(grb[i:i + 3]) for i in range(0, len(grb), 3)]
    return dict(setup=w, start=[(A_CTRL, ctrl(enable=1, restart=1))], trig=(S1, 1), xdiv=1,
                clocks=len(grb) * 8 * 60 + 5000,
                decode=[("ws2812", "rgb_led_ws281x", {"din": S1},
                         {"wireorder": "grb", "textorder": "grb"}, [], "rgb", want,
                         "rgb_led_ws281x")],
                setting=f"ws2812.pasm CLKDIV 5: 1.2/1.32 us bits, 6 LEDs, GRB, pin {S1}")


def p_spi(div, xdiv, name):
    msg = list(b"Chronium SPI")
    cfg = EngineConfig(clkdiv=div, out_base=P13, in_base=10, side_base=P9,
                       autopull=True, pull_thresh=8)
    w = setup_writes(0, program("spi_master"), 0, cfg) + [(A_PIN_CLR, 1 << P9)]
    w += ram(0, [b << 8 for b in msg]) + [(A_DMA0, dma_word(0, len(msg), False))]
    f = CLOCK / (4 * (div + 1))
    return dict(setup=w, start=[(A_CTRL, ctrl(enable=1, restart=1))], trig=(P9, 1), xdiv=xdiv,
                clocks=int(len(msg) * 8 * 4 * (div + 1) * 1.1) + 2000,
                decode=[(name, "spi", {"clk": P9, "mosi": P13}, {"cpol": 0, "cpha": 0}, [],
                         "mosi-data", ["%02X" % b for b in msg], "spi")],
                setting=f"spi_master mode 0, SCK {f / 1e6:.4g} MHz on pin {P9}, MOSI pin 13, no CS")


def p_spi_1m():
    return p_spi(11, 2, "spi_1mhz")


def p_spi_6m():
    return p_spi(1, 1, "spi_6mhz")


def i2c_word_pp(data, start=False, stop=False):
    """i2c_master word for the push-pull variant: the data field is sent as
    pin levels (not directions), the 9th bit released high."""
    return int(start) << 15 | (data & 0xFF) << 7 | 1 << 6 | int(stop) << 5


def p_i2c(khz, name):
    div = min(0xFFFF, max(0, round(CLOCK / (10 * khz * 1e3)) - 1))
    msg = list(b"Chronium")
    words = [i2c_word_pp(0x50 << 1, start=True)] + [i2c_word_pp(b) for b in msg[:-1]] + \
        [i2c_word_pp(msg[-1], stop=True)]
    cfg = EngineConfig(clkdiv=div, out_base=P9, set_base=P9, set_count=1, side_base=P13,
                       in_base=P9, timeout=2000)
    w = setup_writes(0, i2c_pushpull(), 0, cfg) + [(A_PIN_SET, 1 << P9 | 1 << P13 | 1 << (P9 + 1))]
    w += ram(0, words) + [(A_DMA0, dma_word(0, len(words), False))]
    want = ["Start", "Address write: 50", "Write", "NACK"]
    for b in msg:
        want += ["Data write: %02X" % b, "NACK"]
    want += ["Stop"]
    f = CLOCK / (10 * (div + 1))
    return dict(setup=w, start=[(A_CTRL, ctrl(enable=1, restart=1, loopback=True))], trig=(P9, 0),
                xdiv=8 if khz < 200 else 4, clocks=int(len(words) * 9 * 12 * (div + 1) * 1.1) + 5000,
                decode=[(name, "i2c", {"scl": P13, "sda": P9}, {}, [],
                         {"start", "repeat-start", "stop", "ack", "nack", "address-read",
                          "address-write", "data-read", "data-write"}, want, "i2c")],
                setting=f"i2c_master (push-pull) SCL {f / 1e3:.4g} kHz on pin 13, SDA pin {P9}; "
                        "no device: NACKs")


def p_i2c_100k():
    return p_i2c(100, "i2c_100k")


def p_i2c_400k():
    return p_i2c(400, "i2c_400k")


def p_can(div, name, ident, data):
    words = canmod.tx_words(ident, data)
    cfg = EngineConfig(clkdiv=div, out_base=P9, set_base=P9, set_count=1, in_base=P9, jmp_pin=P9,
                       out_right=True, in_right=True, autopull=True, timeout=275)
    w = [(A_PIN_SET, 1 << P9)] + setup_writes(0, program("can_tx"), 0, cfg)
    w += ram(0, words) + [(A_DMA0, dma_word(0, len(words), False))]
    bit = 25 * (div + 1)
    rate = CLOCK / bit
    return dict(setup=w, start=[(A_CTRL, ctrl(enable=1, restart=1, loopback=True))], trig=(P9, 0),
                xdiv=2, clocks=(len(words) * 8 + 40) * bit,
                decode=[(name, "can", {"can_rx": P9}, {"nominal_bitrate": round(rate)}, [],
                         None, None, "can")],
                can=(ident, bytes(data)),
                setting=f"can_tx {rate / 1e3:g} kbit/s on pin {P9} (loopback; no other node: no ACK)")


def p_can_1m():
    return p_can(1, "can_1m", 0x123, b"Chronium")


def p_can_500k():
    return p_can(3, "can_500k", 0x5A5, b"\x00\xff\x55")


def ow_word_pp(byte=0xFF, reset=False):
    return int(reset) | (byte & 0xFF) << 1


def p_onewire():
    rom = [0x28, 0xA1, 0xB2, 0xC3, 0xD4, 0xE5, 0xF6, 0xAC]
    seq = [ow_word_pp(0xCC, True), ow_word_pp(0x44), ow_word_pp(0x55, True)] + \
        [ow_word_pp(b) for b in rom] + [ow_word_pp(0xBE)]
    cfg = EngineConfig(clkdiv=49, out_base=S1, set_base=S1, in_base=S1, set_count=1,
                       out_right=True, in_right=True)
    w = [(A_PIN_SET, 1 << S1)] + setup_writes(0, onewire_pushpull(), 0, cfg)
    w += ram(0, seq) + [(A_DMA0, dma_word(0, len(seq), False))]
    want = ["Reset/presence: false", "ROM command: 0xcc 'Skip ROM'", "Data: 0x44",
            "Reset/presence: false", "ROM command: 0x55 'Match ROM'", "ROM: 0xacf6e5d4c3b2a128",
            "Data: 0xbe"]
    return dict(setup=w, start=[(A_CTRL, ctrl(enable=1, restart=1, loopback=True))],
                trig=(S1, 0), xdiv=40, clocks=int(50 * (2 * 1000 + 12 * 8 * 70 + 500)),
                decode=[("onewire", "onewire_link", {"owr": S1}, {}, [("onewire_network", {})],
                         None, want, "onewire_network")],
                setting=f"onewire.pasm (push-pull) CLKDIV 49 (1 us ticks), pin {S1}; no device")


def p_dali():
    from .more import dali as D
    frames = [D.forward(3, 0x8C, command=False), D.forward(5, D.QUERY_ACTUAL_LEVEL)]
    cfg = EngineConfig(clkdiv=D.REAL_CLKDIV, out_base=S1, set_base=S1, in_base=S1,
                       jmp_pin=S1, set_count=1, timeout=20)
    w = [(A_PIN_SET, 1 << S1)] + setup_writes(0, dali_pushpull(), 0, cfg)
    w += ram(0, frames) + [(A_DMA0, dma_word(0, len(frames), False))]
    te = 16 * (D.REAL_CLKDIV + 1)
    return dict(setup=w, start=[(A_CTRL, ctrl(enable=1, restart=1, loopback=True))],
                trig=(S1, 0), xdiv=200, clocks=te * (75 * len(frames) + 20),
                decode=[("dali", "dali", {"dali": S1}, {"polarity": "active-low"}, [], "raw",
                         [t for f in frames for t in ("Startbit: 1", "Raw data: %02X" % (f >> 8),
                                                      "Raw data: %02X" % (f & 255))], "dali")],
                setting=f"dali.pasm (push-pull) Manchester, Te 416.6 us, pin {S1}; no gear")


REPLAY_MIN = 6
LEAD = 20                           # ticks of idle before the first edge


def replay_setup(pin, div, idle, intervals):
    """replay.pasm on `pin`: word 0 = level after the first edge, then the
    intervals (ticks) between edges."""
    # replay's first interval runs from the start to the first edge
    intervals = [LEAD] + intervals
    words = [1 - idle] + intervals
    assert len(words) <= 128 and min(intervals) >= REPLAY_MIN and max(intervals) < 65536
    cfg = EngineConfig(clkdiv=div, out_base=pin, out_count=1, out_right=True)
    w = setup_writes(0, program("replay"), 0, cfg)
    w += [((A_PIN_SET if idle else A_PIN_CLR), 1 << pin)]
    w += ram(0, words) + [(A_DMA0, dma_word(0, len(words), False))]
    return w


def p_nec():
    tick = 225                                  # clocks: 4.5 us, 125 ticks a NEC unit
    u = 125
    addr, cmd = 0x04, 0x08
    bits = []
    for byte in (addr, addr ^ 0xFF, cmd, cmd ^ 0xFF):
        bits += [(byte >> i) & 1 for i in range(8)]
    iv = [16 * u, 8 * u]
    for b in bits:
        iv += [u, 3 * u if b else u]
    iv += [u]                                   # stop burst
    iv += [9000, 16 * u, 4 * u, u]              # 40.5 ms later: a repeat code
    w = replay_setup(S1, tick - 1, 1, iv)
    return dict(setup=w, start=[(A_CTRL, ctrl(enable=1, restart=1))], trig=(S1, 0), xdiv=200,
                clocks=(sum(iv) + LEAD + 500) * tick,
                decode=[("nec", "ir_nec", {"ir": S1}, {"polarity": "active-low"}, [],
                         {"addr", "addr-inv", "cmd", "cmd-inv", "repeat-code"},
                         ["Address: 0x04", "Address#: 0xFB", "Command: 0x08", "Command#: 0xF7",
                          "Repeat code"], "ir_nec")],
                setting=f"replay.pasm, NEC unit 562.5 us (4.5 us ticks), demodulated, pin {S1}")


def p_dmx():
    div = 24                                    # 0.5 us ticks: a DMX bit is 8
    slots = [0x00, 0x11, 0x80, 0xFF, 0x01, 0x55, 0x7E]
    levels = [0] * 200 + [1] * 24               # break 100 us, mark after break 12 us
    for v in slots:
        bits = [0] + [(v >> i) & 1 for i in range(8)] + [1, 1]
        for b in bits:
            levels += [b] * 8
    levels += [1] * 16
    iv, run = [], 1
    for a, b in zip(levels, levels[1:]):
        if a == b:
            run += 1
        else:
            iv.append(run)
            run = 1
    # replay: word 0 = level after the first edge (low: the break), then the
    # intervals; the first is the break itself
    w = replay_setup(P9, div, 1, iv)
    return dict(setup=w, start=[(A_CTRL, ctrl(enable=1, restart=1))], trig=(P9, 0), xdiv=20,
                clocks=(len(levels) + 200) * 25,
                decode=[("dmx", "uart", {"rx": P9}, {"baudrate": 250000, "stop_bits": 2.0},
                         [("dmx512", {})], {"break", "startcode", "chan_data"},
                         ["BREAK", "STARTCODE 0"] + ["CHANNEL %d: %d" % (k, v)
                                                     for k, v in enumerate(slots[1:], 1)],
                         "dmx512")],
                setting=f"replay.pasm, 250 kbit/s DMX512 (break 100 us, MAB 12 us), "
                        f"{len(slots) - 1} slots, pin {P9}")


PROTOCOLS = {
    "uart_slow": p_uart_slow, "uart_fast": p_uart_fast, "uart_mbd": p_uart_mbd, "ws2812": p_ws2812,
    "spi_1mhz": p_spi_1m, "spi_6mhz": p_spi_6m, "i2c_100k": p_i2c_100k, "i2c_400k": p_i2c_400k,
    "can_1m": p_can_1m, "can_500k": p_can_500k, "onewire": p_onewire, "dali": p_dali,
    "nec": p_nec, "dmx": p_dmx,
}


# ---------------------------------------------------------------- the model

def setup_list(spec):
    """The setup writes; a uio pin (0-7) is made an output first, with its
    level at the idle high of every protocol here (the uo pins start high
    through the reset strap)."""
    if P9 < 8:
        from .model import A_PIN_OE
        return [(A_PIN_SET, 1 << P9), (A_PIN_OE, 1 << P9)] + spec["setup"]
    return spec["setup"]


class EdgeMonitor:
    """Records (clock, pin, level) of every change on pins 9 and 13."""

    def __init__(self):
        self.t, self.last, self.edges = 0, None, []

    def step(self, wires):
        v = wires & (1 << P9 | 1 << P13)
        if self.last is not None and v != self.last:
            for p in (P9, P13):
                if (v ^ self.last) >> p & 1:
                    self.edges.append((self.t, p, v >> p & 1))
        self.last = v
        self.t += 1


def model_edges(spec):
    """Run the writes on the model; return the edges after the start writes,
    as (clock since the last start write, pin, level)."""
    from .model import Core
    b = ModelBench(Core(strap=1))          # the Basys 3 pulls ui_in[7] (JC4) high: uo_out starts high
    asyncio.run(b.write(A_CTRL, 0))
    for a, v in setup_list(spec):
        asyncio.run(b.write(a, v))
    mon = b.monitor(EdgeMonitor())
    for a, v in spec["start"]:
        asyncio.run(b.write(a, v))
    t0 = mon.t
    asyncio.run(b.run(spec["clocks"]))
    return [(t - t0, p, lv) for t, p, lv in mon.edges]


# ---------------------------------------------------------------- the XIAO

def xiao_port(port=None):
    import glob
    if port:
        return port
    ports = sorted(glob.glob("/dev/cu.usbmodem*")) + sorted(glob.glob("/dev/ttyACM*"))
    if not ports:
        raise SystemExit("no XIAO found (/dev/cu.usbmodem*)")
    return ports[0]


def run_xiao_capture(port, cfg, on_armed=None, timeout=120):
    """Run probe.py in capture mode; call on_armed() once it is armed.
    Returns (result dict, capture words)."""
    with open(PROBE) as f:
        src = f.read()
    d = tempfile.mkdtemp(prefix="boardcapture-")
    path = os.path.join(d, "probe_run.py")
    with open(path, "w") as f:
        f.write("CFG = " + repr(cfg) + "\n" + src)
    p = subprocess.Popen(["mpremote", "connect", port, "run", path], stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True)
    raw, res, other = bytearray(), None, []
    t0 = time.time()
    try:
        for line in p.stdout:
            line = line.strip()
            if line == "ARMED":
                if on_armed:
                    on_armed()
            elif line.startswith("DATA "):
                raw += base64.b64decode(line[5:])
            elif line.startswith("RESULT "):
                res = json.loads(line[7:])
            elif line:
                other.append(line)
            if time.time() - t0 > timeout:
                break
    finally:
        try:
            p.wait(timeout=10)
        except subprocess.TimeoutExpired:
            p.kill()
    if res is None:
        raise RuntimeError("XIAO gave no result:\n" + "\n".join(other[-20:]) + p.stderr.read())
    words = [int.from_bytes(raw[i:i + 4], "little") for i in range(0, len(raw), 4)]
    return res, words


def unpack(words):
    out = []
    for w in words:
        for k in range(10):
            out.append((w >> (27 - 3 * k)) & 7)
    return out


def to_trace(samples):
    """XIAO samples (bit 0 = GP1 = pin 13, bit 2 = GP3 = pin 9) as a
    sigrok_cli trace: bit 9 = uo1 (pin 9), bit 13 = uo5 (pin 13)."""
    lut = [((s >> 2) & 1) << P9 | (s & 1) << P13 for s in range(8)]
    return [lut[s] for s in samples]


def trace_edges(trace):
    out, last = [], trace[0] if trace else 0
    for i, v in enumerate(trace):
        if v != last:
            for p in (P9, P13):
                if (v ^ last) >> p & 1:
                    out.append((i, p, v >> p & 1))
            last = v
    return out


# ---------------------------------------------------------------- comparing

def compare_timing(model, captured, ts_ns, trig, idle=()):
    """Pair model edges (clocks) with captured edges (samples), both from
    the trigger edge, per pin in order. Fit t_cap = a + (1 + e) t_model
    (e: the two crystals' frequency difference) and report residuals."""
    tp, tl = trig
    m0 = next(t for t, p, lv in model if p == tp and lv == tl)
    out = {"pairs": 0}
    pairs = []
    cap_end = None
    for pin in ((P9,) if ONE_PIN else (P9, P13)):
        keep = [(t, lv) for t, p, lv in model if p == pin and (t > m0 or (t == m0 and (
            p == tp or p in idle)))]
        me = [(t - m0) * 1e9 / CLOCK for t, lv in keep]
        ml = [lv for t, lv in keep]
        ce = [i * ts_ns for i, p, lv in captured if p == pin]
        cl = [lv for i, p, lv in captured if p == pin]
        n = min(len(me), len(ce))
        out[f"edges_pin{pin}"] = [len(me), len(ce)]
        if ml[:n] != cl[:n]:
            out[f"level_mismatch_pin{pin}"] = next(k for k in range(n) if ml[k] != cl[k])
        pairs += list(zip(me[:n], ce[:n]))
    if len(pairs) < 2:
        return out
    n = len(pairs)
    sx = sum(x for x, _ in pairs)
    sy = sum(y for _, y in pairs)
    sxx = sum(x * x for x, _ in pairs)
    sxy = sum(x * y for x, y in pairs)
    den = n * sxx - sx * sx
    slope = (n * sxy - sx * sy) / den if den else 1.0
    icpt = (sy - slope * sx) / n
    res = [y - (icpt + slope * x) for x, y in pairs]
    raw = [y - x for x, y in pairs]
    out.update(pairs=n, ppm=(slope - 1) * 1e6, offset_ns=icpt, resid_max_ns=max(map(abs, res)),
               resid_rms_ns=(sum(r * r for r in res) / n) ** 0.5,
               raw_max_ns=max(map(abs, raw)), ts_ns=ts_ns,
               within_1_sample=sum(1 for r in res if abs(r) <= ts_ns + 1e-9),
               span_us=max(x for x, _ in pairs) / 1e3)
    return out


# ---------------------------------------------------------------- decoding

def decode_all(spec, trace, rate):
    """Stand-in decodes of every decoder run: list of dicts with the
    manifest entry data and the verdict."""
    from . import independent
    out = []
    for name, pd, chans, opts, stack, cls, want, dec in spec["decode"]:
        r = sigrok.decode(pd, trace, dict(chans), rate, dict(opts), stack=list(stack))
        if pd == "can":
            got = [(i, d.hex(), ack) for i, d, ack in independent.can_frames(r)]
            want_v = [(spec["can"][0], spec["can"][1].hex(), False)]
            ok = got[:1] == want_v
            used = ["can=*"]
        else:
            if cls is None:
                got = sigrok.texts(r, decoder=dec)
            else:
                cs = {cls} if isinstance(cls, str) else set(cls)
                got = [d[1][0] for ss, es, nm, kind, d in r
                       if kind == "ann" and d[0] in cs and nm == dec]
            want_v = want
            ok = got == want
            used = [f"{dec}={c}" for c in sorted({cls} if isinstance(cls, str) else cls)] \
                if cls else [f"{dec}=*"]
        probs = independent.problems(r)
        call = {"trace": trace, "samplerate": rate, "pd": pd,
                "channels": dict(chans), "options": dict(opts), "stack": list(stack),
                "used": used, "_results": r}
        out.append({"name": name, "call": call, "got": got, "want": want_v, "ok": ok,
                    "problems": probs[:5], "n_problems": len(probs)})
    return out


def write_capture(outdir, name, spec, trace, rate, decoded, meta):
    entries = []
    for d in decoded:
        e = sigrok_cli.save_call(outdir, d["name"], d["call"],
                                 {"check": f"{name}: {spec['setting']}", "board": True})
        if d["call"]["pd"] != "can":
            cls = d["call"]["used"][0].split("=", 1)[1]
            if cls != "*" and len(d["call"]["used"]) == 1:
                e["want"], e["annotation"] = d["want"], cls
        entries.append(e)
        if d["name"] != entries[0]["name"]:
            # one .sr per capture is enough: point every run at the first file
            os.remove(os.path.join(outdir, e["file"]))
            e["file"] = entries[0]["file"]
    with open(os.path.join(outdir, name + ".json"), "w") as f:
        json.dump(meta, f, indent=1)
    return entries


# ---------------------------------------------------------------- running

PAD = 64                            # idle samples put before the trigger sample
WORDS = 36000                       # XIAO buffer: 360,000 samples


def model_trace(spec, edges, n_samples):
    """The model's edges resampled the way the XIAO would see them (from the
    trigger edge, every xdiv x 5 ns): a capture with no board."""
    ts = spec["xdiv"] * XIAO_NS
    tp, tl = spec["trig"]
    m0 = next(t for t, p, lv in edges if p == tp and lv == tl)
    level = {P9: 1, P13: 1}
    for t, p, lv in edges:
        if t <= m0:
            level[p] = lv
    tr, k = [], 0
    ev = [(t, p, lv) for t, p, lv in edges if t > m0]
    for i in range(n_samples):
        tns = i * ts
        while k < len(ev) and (ev[k][0] - m0) * 1e9 / CLOCK <= tns:
            level[ev[k][1]] = ev[k][2]
            k += 1
        tr.append(level[P9] << P9 | level[P13] << P13)
    return tr


def samples_needed(spec, edges):
    tp, tl = spec["trig"]
    m0 = next(t for t, p, lv in edges if p == tp and lv == tl)
    last = max(t for t, p, lv in edges)
    # a tail of idle line: a WS2812 latch, an I2C/CAN end, DALI stop bits
    ns = (last - m0) * 1e9 / CLOCK + (150_000 if spec["xdiv"] < 40 else 3_000_000)
    return int(ns / (spec["xdiv"] * XIAO_NS)) + 1


def capture_one(name, a, chip=None, link=None):
    spec = PROTOCOLS[name]()
    t0 = time.time()
    edges = model_edges(spec)
    tm = time.time() - t0
    need = samples_needed(spec, edges)
    words = min(WORDS, need // 10 + 1)
    ts = spec["xdiv"] * XIAO_NS
    rate = 1e9 / ts
    meta = {"name": name, "setting": spec["setting"], "xdiv": spec["xdiv"], "ts_ns": ts,
            "trig": spec["trig"], "model_edges": len(edges), "model_s": round(tm, 1),
            "samples_needed": need}
    if a.cmd == "model":
        trace = model_trace(spec, edges, min(need, words * 10))
        meta["source"] = "model resampled (no board)"
    else:
        def on_armed():
            for ad, v in spec["start"]:
                chip.write(ad, v)
            chip.read(A_CTRL)
        link.reset()
        chip.write(A_CTRL, 0)
        for ad, v in setup_list(spec):
            chip.write(ad, v)
        chip.read(A_CTRL)
        wait_s = max(3.0, words * 10 * ts * 1e-9 + 2)
        res, cw = run_xiao_capture(a.xiao_port, {"mode": "capture", "mhz": 200,
                                                 "trig_pin": GPIO[spec["trig"][0]],
                                                 "trig_level": spec["trig"][1],
                                                 "div": spec["xdiv"], "words": words,
                                                 "wait_s": wait_s}, on_armed)
        meta["xiao"] = res
        if res["sys_hz"] != 200_000_000:
            raise RuntimeError(f"XIAO at {res['sys_hz']} Hz")
        trace = to_trace(unpack(cw))
        meta["source"] = "board (Basys 3) captured by XIAO RP2040"
    cap = trace_edges(trace)
    # the trigger edge is sample 0's own level change: add it to the list
    tp, tl = spec["trig"]
    cap = [(0, tp, tl)] + [(0, pin, trace[0] >> pin & 1) for pin, lv in spec.get("idle", {}).items()
                           if pin != tp and trace and (trace[0] >> pin & 1) != lv] + cap
    meta["timing"] = compare_timing(edges, cap, ts, spec["trig"], spec.get("idle", {}))
    # The capture starts at the trigger edge, so sample 0 already shows it.
    # Decoders need to see that edge: PAD samples of the level before it
    # (the trigger pin at its idle level, the other pin as in sample 0) go
    # in front. They are the only samples not measured.
    pre = (trace[0] ^ (1 << tp)) if trace else 0
    for pin, lv in spec.get("idle", {}).items():
        pre = (pre & ~(1 << pin)) | lv << pin
    trace = [pre] * PAD + trace
    meta["pad_samples"] = PAD
    decoded = decode_all(spec, trace, rate)
    meta["decoders"] = [{"name": d["name"], "ok": d["ok"], "got": d["got"], "want": d["want"],
                         "problems": d["problems"], "n_problems": d["n_problems"]}
                        for d in decoded]
    meta["samples"] = len(trace)
    entries = write_capture(a.out, name, spec, trace, rate, decoded, meta)
    return meta, entries


def summary_line(meta):
    t = meta["timing"]
    dec = "; ".join(f"{d['name']}: {'MATCH' if d['ok'] else 'DIFF'}"
                    f"{'' if not d['n_problems'] else ' (%d warnings)' % d['n_problems']}"
                    for d in meta["decoders"])
    tim = (f"{t['pairs']} edges, {t.get('within_1_sample', 0)} within 1 sample of the model "
           f"after a {t.get('ppm', 0):+.1f} ppm fit (max {t.get('resid_max_ns', 0):.1f} ns)"
           if t.get("pairs", 0) > 1 else "no edges paired")
    return f"{meta['name']:10s} {dec} | {tim}"


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m pemu.boardcapture")
    p.add_argument("cmd", choices=("list", "model", "run", "selftest"))
    p.add_argument("names", nargs="*")
    p.add_argument("--out", default="board-captures")
    p.add_argument("--xiao")
    p.add_argument("--port", default=os.environ.get("PEMU_PORT"))
    a = p.parse_args(argv)
    if a.cmd == "list":
        for n, f in PROTOCOLS.items():
            print(f"{n:10s} {f()['setting']}")
        return 0
    if a.cmd == "selftest":
        a.xiao_port = xiao_port(a.xiao)
        res, cw = run_xiao_capture(a.xiao_port, {"mode": "selftest_capture", "baud": 1_000_000,
                                                 "div": 1, "words": 2000})
        samples = unpack(cw)
        tr = [1 << P9] * PAD + [((s >> 2) & 1) << P9 for s in samples]  # GP22: bit 2 of base GP20
        r = sigrok.decode("uart", tr, {"tx": P9}, 200e6, {"baudrate": 1_000_000})
        got = sigrok.texts(r, "tx-data")
        want = ["%02X" % b for b in res["sent"]]
        print(f"XIAO self-test: {res['samples']} samples, sent {want}, decoded {got}: "
              f"{'PASS' if got == want else 'FAIL'}")
        return 0 if got == want else 1
    os.makedirs(a.out, exist_ok=True)
    names = a.names or list(PROTOCOLS)
    chip = link = None
    if a.cmd == "run":
        a.xiao_port = xiao_port(a.xiao)
        from .fpga import SerialLink, pemu_board
        link = SerialLink(a.port)
        chip = pemu_board.Pemu(link)
    man_path = os.path.join(a.out, "manifest.json")
    man = {"kind": "board-capture", **sigrok_cli.standin_version(), "entries": []}
    if os.path.exists(man_path):
        with open(man_path) as f:
            man = json.load(f)
    rc = 0
    try:
        for n in names:
            try:
                meta, entries = capture_one(n, a, chip, link)
            except Exception as exc:          # noqa: BLE001 - report and go on
                import traceback
                traceback.print_exc()
                print(f"{n:10s} ERROR {type(exc).__name__}: {exc}", flush=True)
                rc = 1
                continue
            man["entries"] = [e for e in man["entries"] if not e["name"].startswith(n)] + entries
            with open(man_path, "w") as f:
                json.dump(man, f, indent=1)
            print(summary_line(meta), flush=True)
            if not all(d["ok"] for d in meta["decoders"]):
                rc = 1
    finally:
        if link:
            link.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())
