"""The DMX512 -> WS2812 bridge on a board: set it up, drive it from a
Raspberry Pi Pico, capture both lines with a logic analyser, and compare
the measured latencies with the predicted window (docs/bridge.md).

    cd sw
    python3 -m pemu.bridge_measure setup --first 1 --count 30
            # FPGA board on USB: load both engines and start them; the PC
            # then does nothing
    python3 -m pemu.bridge_measure pico --first 1 --count 30 > dmx_send.py
            # a MicroPython program for an RP2040/RP2350 board: DMX frames
            # on GP2, 25 a second, every channel value changing each frame
    python3 -m pemu.bridge_measure analyse capture.sr --dmx D0 --led D1 \\
            --first 1 --count 30 [--clock 50e6] [--png hist.png]
            # decode a sigrok/PulseView capture of both lines with sigrok's
            # decoders, check every frame's bytes, and print the latency
            # histogram against the window

Wiring (Basys 3 names, docs/fpga.md for other boards):
    Pico GP2  -> Pmod JC2 (chip pin 10, ui_in[2], the DMX input)
    Pico GND  -> Pmod JC5 (GND)
    analyser channel 0 -> JC2, channel 1 -> JB8 (chip pin 13, uo_out[5],
    the WS2812 output), analyser GND -> JB5
    optional: a WS2812 strip's DIN on JB8 (through a 74AHCT125 for a 5 V
    strip), its GND to the board's GND.
"""

import argparse
import asyncio
import os
import re
import sys
import zipfile
from collections import Counter

from . import dmx_bridge as D

# ----- setup on the board -----


def cmd_setup(a):
    from . import fpga
    import pemu_board
    link = fpga.SerialLink(a.port, a.baud)
    link.reset()
    chip = pemu_board.Pemu(link)
    chip.check()
    b = fpga._Bench(chip)
    asyncio.run(D.setup(b, a.first, a.count, base=0, junk=True))
    lo, hi = D.latency_window()
    print(f"bridge running: DMX on chip pin 10 (channels {a.first}-{a.first + a.count - 1}),"
          f" WS2812 on chip pin 13, predicted latency {lo}-{hi} clocks at the chip's clock "
          "(model); the PC does nothing more")
    return 0


# ----- the DMX source: MicroPython for a Pico -----

PICO = r'''# DMX512 controller for the bridge test: MicroPython on an RP2040 or RP2350.
# DMX out on GP{pin} at 3.3 V logic (no RS-485 needed for a direct wire).
# A PIO state machine sends one bit every 4 us (250 kbit/s); the CPU builds
# each frame: a 100 us break, a 12 us mark after break, the start code 0 and
# {slots} channels (8 data bits LSB first, 2 stop bits), then idle, so that
# a frame starts every {period_us} us. Channel c of frame k is
# (k * 7 + c * 31) & 255: every value changes every frame.
import array, rp2
from machine import Pin

@rp2.asm_pio(out_init=rp2.PIO.OUT_HIGH, out_shiftdir=rp2.PIO.SHIFT_RIGHT,
             autopull=True, pull_thresh=32)
def bits():
    out(pins, 1)

sm = rp2.StateMachine(0, bits, freq=250_000, out_base=Pin({pin}))
sm.active(1)
PERIOD_BITS = {period_us} // 4

def frame_words(k):
    b = [0] * 25 + [1] * 3                     # break, mark after break
    for c in range({slots} + 1):
        v = 0 if c == 0 else (k * 7 + c * 31) & 255
        b += [0] + [(v >> i) & 1 for i in range(8)] + [1, 1]
    b += [1] * (PERIOD_BITS - len(b))          # idle to the next break
    b += [1] * (-len(b) % 32)
    w = array.array("I", [0] * (len(b) // 32))
    for i, x in enumerate(b):
        w[i >> 5] |= x << (i & 31)
    return w

k = 0
while True:
    sm.put(frame_words(k))                      # blocks while the FIFO is full
    k += 1
'''


def cmd_pico(a):
    slots = a.first + a.count - 1 + a.extra
    period = max(a.period_us, 1204, 112 + 44 * (slots + 1) + 100)
    print(PICO.format(pin=a.pin, slots=slots, period_us=period))
    return 0


# ----- analysis of a capture -----

def read_capture(path):
    """A sigrok session file (.sr, as PulseView or sigrok-cli save it):
    (samples, samplerate, {channel name: bit})."""
    with zipfile.ZipFile(path) as z:
        meta = z.read("metadata").decode()
        names = z.namelist()
        rate, unitsize, probes, cap = None, 1, {}, "logic-1"
        for line in meta.splitlines():
            k, _, v = line.partition("=")
            if k == "samplerate":
                rate = _rate(v)
            elif k == "unitsize":
                unitsize = int(v)
            elif k == "capturefile":
                cap = v
            elif re.fullmatch(r"probe\d+", k):
                probes[v] = int(k[5:]) - 1
        chunks = sorted((n for n in names if n == cap or n.startswith(cap + "-")),
                        key=lambda n: int(n.rsplit("-", 1)[1]) if n != cap else 0)
        raw = b"".join(z.read(n) for n in chunks)
    if unitsize == 1:
        samples = list(raw)
    else:
        samples = [int.from_bytes(raw[i:i + unitsize], "little")
                   for i in range(0, len(raw), unitsize)]
    return samples, rate, probes


def _rate(v):
    m = re.fullmatch(r"\s*([\d.]+)\s*([kMG]?)(Hz)?\s*", v)
    if not m:
        raise ValueError(f"samplerate {v!r}")
    return float(m.group(1)) * {"": 1, "k": 1e3, "M": 1e6, "G": 1e9}[m.group(2)]


def analyse(samples, rate, dmx_bit, led_bit, first, count, clock=50e6):
    """Decode both lines with sigrok's decoders and match frames: each
    WS2812 frame must carry the channels of the DMX frame before it.
    Returns [(latency in seconds, DMX channel values)] per frame."""
    from . import sigrok
    from .independent import anns
    r_dmx = sigrok.decode("uart", samples, {"rx": dmx_bit}, rate,
                          {"baudrate": 250000, "stop_bits": 2.0},
                          stack=[("dmx512", {"show_zero": "yes"})])
    last = first + count - 1
    dmx = []                       # (start of the last kept slot, channel values)
    cur = {}
    for ss, _, name, text in anns(r_dmx, {"break", "chan_data"}, decoder="dmx512"):
        if name == "break":
            cur = {}
            continue
        ch, v = text.removeprefix("CHANNEL ").split(": ")
        cur[int(ch)] = int(v)
        if int(ch) == last:
            dmx.append((ss, [cur.get(c) for c in range(first, last + 1)]))
    r_led = sigrok.decode("rgb_led_ws281x", samples, {"din": led_bit}, rate,
                          {"wireorder": "grb", "textorder": "grb"})
    leds, cur, start = [], None, None
    for ss, _, name, text in anns(r_led, {"rgb", "reset"}):
        if name == "reset":
            if cur:
                leds.append((start, cur))
            cur = None
        else:
            if cur is None:
                cur, start = [], ss
            cur += list(bytes.fromhex(text.lstrip("#")))
    if cur:
        leds.append((start, cur))
    out, j = [], 0
    for t_led, data in leds:
        # the DMX frame whose last kept slot started last before this frame
        while j + 1 < len(dmx) and dmx[j + 1][0] < t_led:
            j += 1
        if not dmx or dmx[j][0] >= t_led:
            continue                  # a strip frame from before the capture
        t_dmx, chans = dmx[j]
        if data != chans:
            raise AssertionError(f"frame at sample {t_led}: strip {data} != DMX {chans}")
        out.append(((t_led - t_dmx) / rate, chans))
    return out


def cmd_analyse(a):
    samples, rate, probes = read_capture(a.capture)
    bit = lambda name: probes[name] if name in probes else int(name.lstrip("Dd"))
    res = analyse(samples, rate, bit(a.dmx), bit(a.led), a.first, a.count, a.clock)
    lo, hi = D.latency_window()
    # The bench's count includes two clocks a board does not have: its source
    # drives the DMX pin one clock after it sets it, and its recorder sees the
    # WS2812 pin one clock after the edge that drives it. A real DMX edge is
    # caught 0-1 clock after it happens. So a board shows lo - 2 to hi - 1
    # clocks (docs/bridge.md), plus the pads' fixed delay and +-1 sample.
    blo, bhi = lo - 2, hi - 1
    plo, phi = blo / a.clock - 1 / rate, bhi / a.clock + a.pad_ns * 1e-9 + 1 / rate
    lat = [t for t, _ in res]
    us = lambda t: f"{t * 1e6:.3f} us"
    print(f"{len(res)} frames: the strip got exactly the DMX channels "
          f"{a.first}-{a.first + a.count - 1} in every one")
    if not lat:
        return 1
    print(f"latency {us(min(lat))} - {us(max(lat))}; predicted {us(plo)} - {us(phi)} "
          f"({blo}-{bhi} clocks at {a.clock / 1e6:g} MHz, + up to {a.pad_ns:g} ns pad delay, "
          f"+-1 sample at {rate / 1e6:g} MS/s)")
    step = 1 / rate
    hist = Counter(round(t / step) for t in lat)
    for k in sorted(hist):
        print(f"  {us(k * step):>12}  {'#' * min(hist[k], 60)} {hist[k]}")
    outside = [t for t in lat if not plo <= t <= phi]
    if a.png:
        _plot(lat, plo, phi, a.png)
    if outside:
        print(f"{len(outside)} frames outside the predicted window")
        return 1
    return 0


def _plot(lat, plo, phi, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(7, 3.2))
    ax.axvspan(plo * 1e6, phi * 1e6, color="#cfe3f5", label="predicted window")
    ax.hist([t * 1e6 for t in lat], bins=40, color="#2b6cb0", label="measured")
    ax.set_xlabel("DMX last-slot start bit to first WS2812 edge (us)")
    ax.set_ylabel("frames")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m pemu.bridge_measure")
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("setup", "pico", "analyse"):
        s = sub.add_parser(name)
        s.add_argument("--first", type=int, default=1, help="first DMX channel kept (N)")
        s.add_argument("--count", type=int, default=30, help="channels kept (M, 3 per LED)")
        if name == "setup":
            s.add_argument("--port", default=os.environ.get("PEMU_PORT"))
            s.add_argument("--baud", type=int, default=1_000_000)
        if name == "pico":
            s.add_argument("--pin", type=int, default=2)
            s.add_argument("--extra", type=int, default=0, help="channels sent after the kept ones")
            s.add_argument("--period-us", type=int, default=40_000)
        if name == "analyse":
            s.add_argument("capture")
            s.add_argument("--dmx", default="D0")
            s.add_argument("--led", default="D1")
            s.add_argument("--clock", type=float, default=50e6)
            s.add_argument("--pad-ns", type=float, default=15.0,
                           help="allowance for the board's fixed pad delay (12.4 ns on the Basys 3)")
            s.add_argument("--png")
        s.set_defaults(func={"setup": cmd_setup, "pico": cmd_pico, "analyse": cmd_analyse}[name])
    a = p.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
