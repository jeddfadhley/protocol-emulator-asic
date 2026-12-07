"""v5 stage 5: the receive line decoder (model `Line`, RTL src/pe_line.v).

The decoder alone against generated lines (every code, rate error up to
1%, edge jitter of one clock), and the firmware scenarios over a sweep of
sender clocks. The RTL runs the same scenarios over SPI (test/test.py) and
in lockstep with the model (test/test_cosim.py)."""

import asyncio
import random

import pytest

from pemu import scenarios  # noqa: F401  (import order: scenarios first)
from pemu import scenarios_v5 as V
from pemu import usb
from pemu.bench import ModelBench
from pemu.model import Line

PIN = 3


def levels_to_pins(halves, clocks_per_half, ppm=0.0, jitter=0, seed=1, lead=40):
    """Line levels (one per half bit, or per bit) -> per-clock pin words."""
    rng = random.Random(seed)
    edges, t = [], lead
    step = clocks_per_half * (1 + ppm * 1e-6)
    for h in halves:
        edges.append((t + (rng.choice([-jitter, 0, jitter]) if jitter else 0), h))
        t += step
    out, k, lvl = [], 0, halves[0]
    for c in range(int(t) + 60):
        while k < len(edges) and edges[k][0] <= c:
            lvl = edges[k][1]
            k += 1
        out.append(lvl << PIN)
    return out


def run_line(cfg, bitinc, sample, pins):
    ln = Line()
    ln.step(0, 1, bitinc)
    ln.step(0, 2, sample)
    ln.step(pins[0], 0, cfg & ~0x10)  # RX_PIN first, then EN (as line_setup)
    ln.step(pins[0], 0, cfg)
    bits, events, clk = [], 0, ln.rx_clk
    for p in pins:
        ln.step(p)
        if ln.rx_clk != clk:
            clk = ln.rx_clk
            if ln.rx_evt:
                events += 1
            else:
                bits.append(ln.rx_bit)
    return bits, events


def find(bits, want):
    s = "".join(map(str, bits))
    return "".join(map(str, want)) in s


@pytest.mark.parametrize("ppm", [-10000, -3000, 0, 3000, 10000])
@pytest.mark.parametrize("jitter", [0, 1])
def test_manchester(ppm, jitter):
    rng = random.Random(ppm + jitter)
    data = [1, 0] * 16 + [rng.randrange(2) for _ in range(200)]
    halves = [1] * 4
    for b in data:
        halves += [1 - b, b]
    halves += [1] * 6
    # 16 clocks per bit: +-1 clock of jitter plus the clock quantisation
    # move an edge by up to 3 clocks against the last one, 19% of a bit
    # (10BASE-T itself, 5 clocks per bit, is the eth_rx_line scenario)
    bits, events = run_line(V.linecfg(PIN, V.CODE_MAN), 4096, 0xC0,
                            levels_to_pins(halves, 8, ppm, jitter))
    assert find(bits, data[8:]), (ppm, jitter)
    assert events >= 1  # the line stops toggling: a code violation


@pytest.mark.parametrize("ppm", [-10000, 0, 10000])
def test_biphase_mark(ppm):
    """S/PDIF, USB-PD style: a transition at every bit boundary, one more
    in the middle of a 1."""
    rng = random.Random(5)
    data = [rng.randrange(2) for _ in range(300)]
    halves, lvl = [], 0
    for b in [0] * 8 + data:
        lvl ^= 1
        halves.append(lvl)
        if b:
            lvl ^= 1
        halves.append(lvl)
    bits, _ = run_line(V.linecfg(PIN, V.CODE_BIPH), 4096, 0xC0,
                       levels_to_pins(halves, 8, ppm, 1))
    assert find(bits, data), ppm


@pytest.mark.parametrize("ppm", [-10000, 0, 10000])
def test_nrzi_unstuff_hdlc_style(ppm):
    """NRZI with a 0 stuffed after five 1s (HDLC/SDLC over NRZI): the stuff
    bits vanish; six 1s (a flag) give a stuff-error event."""
    rng = random.Random(9)
    data = [0] + [rng.choice([1, 1, 1, 0]) for _ in range(300)]
    stuffed, run = [], 0
    for b in data:
        stuffed.append(b)
        run = run + 1 if b else 0
        if run == 5:
            stuffed.append(0)
            run = 0
    flag = [0, 1, 1, 1, 1, 1, 1, 0]
    line, lvl = [1] * 8, 1
    for b in stuffed + flag:
        if b == 0:
            lvl ^= 1
        line.append(lvl)
    bits, events = run_line(V.linecfg(PIN, V.CODE_NRZI, stuff=5, ones=True), 8192, 0x80,
                            levels_to_pins(line, 8, ppm, 1))
    assert find(bits, data), ppm
    assert events in (1, 2)  # the flag's six 1s (and then the idle line's)


@pytest.mark.parametrize("ppm", [-10000, -2500, 0, 2500, 10000])
@pytest.mark.parametrize("phase", [0.0, 6.5, 13.0])
def test_usb_fs_rate_sweep(ppm, phase):
    packets = [usb.data_packet(usb.PID_DATA0, bytes(range(48))), usb.token(usb.PID_OUT, 3, 2)]
    got = asyncio.run(V._usb_fs(ModelBench(), packets, ppm=ppm, phase_ns=phase, jitter_ns=4.0,
                                seed=int(phase) + 7))
    assert got == [(packets[0], True), (packets[1], False)]


def test_line_registers_and_stat_race():
    """LINESTAT: write 1 to clear; an event in the same clock wins."""
    ln = Line()
    ln.step(0, 1, 13107)
    ln.step(0, 2, 0xC0)
    ln.step(0, 0, V.linecfg(PIN, V.CODE_MAN))
    assert ln.read(0) & 0x1F == 0x10 | PIN and ln.read(1) == 13107 and ln.read(2) == 0xC0
    k = 0
    while not ln.stat & 2:    # an idle Manchester line: a code violation per bit
        ln.step(0)
        k += 1
    for _ in range(40):       # clear in every clock: violations still land
        ln.step(0, 3, 7)
    seen = 0
    for _ in range(20):
        before = ln.stat
        ln.step(0, 3, 7)
        seen |= ln.stat
    assert seen & 2


@pytest.mark.parametrize("code", [0, 1, 2])
def test_locked(code):
    """LOCKED (LINESTAT[3]) for NRZ, NRZI and Manchester: set while edges
    keep arriving, clear 8 samples after the line stops toggling."""
    rng = random.Random(code)
    if code == 2:
        halves = [1] * 4
        for b in [rng.randrange(2) for _ in range(100)]:
            halves += [1 - b, b]
        per = 8
    else:
        halves = [rng.randrange(2) for _ in range(100)] + [1, 0] * 4
        per = 16
    pins = levels_to_pins(halves, per, 0, 0) + [halves[-1] << PIN] * (16 * 12)
    ln = Line()
    cfg = V.linecfg(PIN, code)
    ln.step(0, 1, 4096)
    ln.step(0, 2, 0xC0 if code == 2 else 0x80)
    ln.step(pins[0], 0, cfg & ~0x10)
    ln.step(pins[0], 0, cfg)
    seen = []
    for p in pins:
        ln.step(p)
        seen.append(ln.read(3) >> 3 & 1)
    n = len(pins) - 16 * 12
    assert all(seen[200:n - 120]), code
    assert seen[-1] == 0, code
