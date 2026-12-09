"""The real-world receive harness (pemu/realrx.py) on synthetic captures:
the window, the sigrok reference and the model run agree on known bytes for
each protocol, and the measurements (baud, idle level, SPI mode, PS/2 host
frames) find what was generated. The real captures are not in the
repository (docs/realrx.md)."""

import json
import zipfile

import numpy as np
import pytest

from pemu import realrx as X
from pemu.nn.captures import Capture

DATA = [0x48, 0x00, 0xFF, 0xA5, 0x3C, 0x81, 0x7E, 0x0D]


def _edges(levels_at):
    """[(sample, level)] with the level from that sample on -> (level0, edges)."""
    l0 = levels_at[0][1]
    lv, out = l0, []
    for t, v in levels_at[1:]:
        if v != lv:
            out.append(t)
            lv = v
    return l0, np.array(out, np.int64)


def uart_capture(data, baud, rate, gap_bits=3, lead_bits=40, skew=1.0):
    T = rate / (baud * skew)
    pts = [(0, 1)]
    t = lead_bits * T
    for b in data:
        bits = [0] + [(b >> i) & 1 for i in range(8)] + [1]
        for k, v in enumerate(bits):
            pts.append((int(round(t + k * T)), v))
        t += (10 + gap_bits) * T
    pts.append((int(t + 20 * T), 1))
    return Capture(rate, {0: "TX"}, {0: _edges(pts)}, "test")


def uart_wire(baud):
    return X.Wire(id="t:uart", proto="uart", chans=[0], cfg=dict(baud=baud, bits=8, parity=0, lsb=1, inv=0,
                                                                     mode=0, stop=1))


def test_measure_baud():
    cap = uart_capture(DATA * 4, 115200, 10e6)
    T = X.measure_bit(cap.edges[0][1], cap.rate)
    assert abs(cap.rate / T / 115200 - 1) < 0.01
    assert X.snap_baud(cap.rate / T) == 115200
    # glitch-sized intervals are not a bit time
    assert X.baud_score(cap.edges[0][1], cap.rate / 115200) > 0.95
    assert X.baud_score(cap.edges[0][1], cap.rate / 57600) < 0.8


def test_idle_level():
    cap = uart_capture(DATA, 9600, 1e6)
    l0, e = cap.edges[0]
    assert X._idle_level(l0, e, 12 * 1e6 / 9600) == 1
    assert X._idle_level(1 - l0, e, 12 * 1e6 / 9600) == 0     # the same edges, inverted


@pytest.mark.parametrize("baud,rate", [(115200, 10e6), (9600, 2e6), (460800, 100e6)])
def test_uart_window_sigrok_model(baud, rate):
    cap = uart_capture(DATA, baud, rate)
    w = uart_wire(baud)
    st = X.window(w, cap, frames=len(DATA))
    assert st.info["clean_start"]
    ref, notes = X.sigrok_ref(w, st)
    assert ref == DATA and notes["frame_errors"] == 0
    words, _ = X.run_model(w, st)
    assert X.chip_bytes(w, words)[0] == DATA


def test_uart_back_to_back_fast_sender():
    """A sender 2.5 % fast with no idle between frames: sigrok follows it,
    uart_rx at the stated baud does not (it waits 3 ticks after the stop
    bit's centre), and at the measured baud it does."""
    data = DATA * 3
    cap = uart_capture(data, 115200, 50e6, gap_bits=0, skew=1.025)
    w = uart_wire(115200)
    st = X.window(w, cap, frames=len(data))
    ref, _ = X.sigrok_ref(w, st)
    assert ref == data
    chip = X.chip_bytes(w, X.run_model(w, st)[0])[0]
    assert chip != data
    w2 = X.Wire(w, chip_baud=st.rate / X.measure_bit(st.chans["rx"][1], st.rate))
    assert X.chip_bytes(w2, X.run_model(w2, st)[0])[0] == data


def spi_capture(data, rate, sck_hz, cs=True):
    hp = rate / (2 * sck_hz)
    clk, mosi, csl = [(0, 0)], [(0, 1)], [(0, 1)]
    t = 20 * hp
    for i, b in enumerate(data):
        if cs and i % 4 == 0:
            csl.append((int(t), 0))
            t += 2 * hp
        for k in range(8):
            mosi.append((int(t), (b >> (7 - k)) & 1))
            clk.append((int(t + hp), 1))
            clk.append((int(t + 2 * hp), 0))
            t += 2 * hp
        if cs and i % 4 == 3:
            t += 2 * hp
            csl.append((int(t), 1))
            t += 10 * hp
        t += 2 * hp
    clk.append((int(t + 10 * hp), 0))
    csl.append((int(t + 10 * hp), 1))
    mosi.append((int(t + 10 * hp), 1))
    e = {0: _edges(clk), 1: _edges(mosi)}
    if cs:
        e[2] = _edges(csl)
    return Capture(rate, {0: "CLK", 1: "MOSI", 2: "CS"}, e, "test")


@pytest.mark.parametrize("cs", [True, False])
def test_spi_window_sigrok_model(cs):
    cap = spi_capture(DATA, 24e6, 1e6, cs)
    assert X.spi_phase(cap.edges[0], cap.edges[1], cap.rate) == (0, 0)
    w = X.Wire(id="t:spi", proto="spi", chans=[0, 1], cs=2 if cs else None, sck_hz=1e6,
               cfg=dict(cpol=0, cpha=0, bits=8, lsb=0, cs_high=0))
    st = X.window(w, cap, frames=len(DATA))
    ref, _ = X.sigrok_ref(w, st)
    assert ref == DATA
    assert X.chip_bytes(w, X.run_model(w, st)[0])[0] == DATA


def ps2_frame(t, byte, us, clk, dat):
    """Device to host: data valid on each falling clock edge."""
    bits = [0] + [(byte >> i) & 1 for i in range(8)] + [1 - bin(byte).count("1") % 2, 1]
    for b in bits:
        dat.append((int(t), b))
        clk.append((int(t + 5 * us), 0))
        clk.append((int(t + 45 * us), 1))
        t += 80 * us
    dat.append((int(t), 1))
    return t


def test_ps2_host_frames_cut():
    us = 1.0                                   # 1 MHz capture
    clk, dat = [(0, 1)], [(0, 1)]
    t = 1000 * us
    t = ps2_frame(t, 0xFA, us, clk, dat) + 500 * us
    # host to device (0xF4): inhibit 110 us, DATA low, release, 11 device clocks
    clk.append((int(t), 0))
    dat.append((int(t + 100 * us), 0))
    clk.append((int(t + 110 * us), 1))
    t += 150 * us
    bits = [(0xF4 >> i) & 1 for i in range(8)] + [0, 1]
    for b in bits + [0]:
        clk.append((int(t), 0))
        dat.append((int(t + 5 * us), b))
        clk.append((int(t + 40 * us), 1))
        t += 80 * us
    dat.append((int(t), 1))
    t += 500 * us
    for byte in (0xAA, 0x00, 0x08):
        t = ps2_frame(t, byte, us, clk, dat) + 300 * us
    clk.append((int(t + 2000), 1))
    cap = Capture(1e6, {0: "Clock", 1: "Data"}, {0: _edges(clk), 1: _edges(dat)}, "test")
    w = X.Wire(id="t:ps2", proto="ps2", chans=[0, 1], cfg={})
    st = X.window(w, cap, frames=8)
    assert st.info["host_frames_cut"] == 1
    ref, notes = X.sigrok_ref(w, st)
    assert ref == [0xFA, 0xAA, 0x00, 0x08] and notes["parity_errors"] == 0
    chip, cn = X.chip_bytes(w, X.run_model(w, st)[0])
    assert chip == [0xFA, 0xAA, 0x00, 0x08] and cn["bad_frames"] == 0


def test_ws2812_window_sigrok_model():
    rate = 24e6
    P, h0, h1 = 1.25e-6, 0.35e-6, 0.8e-6
    pts, t = [(0, 0)], 100e-6
    data = DATA[:6]
    for frame in range(2):
        for b in data:
            for k in range(8):
                bit = (b >> (7 - k)) & 1
                pts.append((int(t * rate), 1))
                pts.append((int((t + (h1 if bit else h0)) * rate), 0))
                t += P
        t += 300e-6
    pts.append((int(t * rate), 0))
    cap = Capture(rate, {0: "DIN"}, {0: _edges(pts)}, "test")
    w = X.Wire(id="t:ws", proto="ws2812", chans=[0])
    X._plan_ws(w, cap)
    assert abs(w.cfg["bit_s"] - P) < 0.05e-6
    st = X.window(w, cap, frames=12)
    ref, _ = X.sigrok_ref(w, st)
    assert ref == data * 2
    assert X.chip_bytes(w, X.run_model(w, st)[0])[0] == data * 2


def test_sal_settings(tmp_path):
    meta = {"data": {"analyzers": [{"type": "Async Serial", "settings": [
        {"title": "Input Channel", "setting": {"type": "Channel", "value": 2}},
        {"title": "Bit Rate (Bits/s)", "setting": {"type": "Integer", "value": 57600}}]}]}}
    p = tmp_path / "x.sal"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("meta.json", json.dumps(meta))
    s = X.sal_settings(str(p))
    assert s == [("Async Serial", {"Input Channel": 2, "Bit Rate (Bits/s)": 57600})]
    assert X._analyzer(s, "Async Serial", "Input Channel", 2)["Bit Rate (Bits/s)"] == 57600


def test_stim_json_and_replay():
    cap = uart_capture(DATA[:2], 115200, 10e6)
    st = X.window(uart_wire(115200), cap, frames=2)
    st2 = X.Stim.from_json(json.loads(json.dumps(st.to_json())))
    assert st2.length == st.length and (st2.chans["rx"][1] == st.chans["rx"][1]).all()
    r = X.Replay(1, [2, 5])
    assert [r.step(0) for _ in range(3)] == [1, 1, 1]      # holds until go
    r.go = True
    assert [r.step(0) for _ in range(7)] == [1, 1, 0, 0, 0, 1, 1]


def test_compare():
    c = X.compare([1, 2, 3, 4], [1, 3, 4, 9])
    assert (c["matched"], c["missing"], c["extra"], c["equal"]) == (3, 1, 1, False)


def test_ann_bytes_frame_error():
    """The bytes taken from the annotations (what sigrok-cli prints) equal
    the ones sigrok_ref takes from the Python output, including leaving
    out a frame whose stop bit is low."""
    from pemu import sigrok_cli
    baud, rate = 115200, 10e6
    T = rate / baud
    pts, t = [(0, 1)], 40 * T
    for n, b in enumerate(DATA):
        stop = 0 if n == 3 else 1
        for k, v in enumerate([0] + [(b >> i) & 1 for i in range(8)] + [stop]):
            pts.append((int(round(t + k * T)), v))
        pts.append((int(round(t + 10 * T)), 1))
        t += 14 * T
    pts.append((int(t + 20 * T), 1))
    cap = Capture(rate, {0: "TX"}, {0: _edges(pts)}, "test")
    w = uart_wire(baud)
    st = X.window(w, cap, frames=len(DATA))
    with sigrok_cli.recording() as calls:
        ref, notes = X.sigrok_ref(w, st)
    assert notes["frame_errors"] == 1 and DATA[3] not in ref and len(ref) == len(DATA) - 1
    assert X.ann_bytes("uart", sigrok_cli.ann_rows(calls[0]["_results"]), st.rate) == ref
