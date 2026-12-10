"""Chronium as a USB full-speed host for a USB-MIDI keyboard
(sw/programs/usb_host/usb_host_tx.pasm, usb_host_rx.pasm, pemu/usbmidi.py) against
the simulated keyboard (pemu/usbmididev.py) on the cycle-exact model.

The same scenarios run on the RTL in test/test_usbmidi_rtl.py (workflow
usb-host-midi). Simulation only: nothing here ran on a board, and the
keyboard is our own model, not a real one.
"""

import asyncio
import os

import pytest

from pemu import usb, usbmidi, usbmididev
from pemu.asm import assemble_file
from pemu.bench import ModelBench


def test_tx_program_file_is_what_the_generator_writes():
    with open(usbmidi.TX_PROGRAM) as f:
        assert f.read() == usbmidi.tx_program_source(1, 1)
    p = assemble_file(usbmidi.TX_PROGRAM)
    assert p.code == usbmidi.tx_program(1, 1).code
    assert p.labels["player"] % 64 == 0 and p.labels["pdone"] // 64 == p.labels["player"] // 64
    assert p.trap == p.labels["sleep"]


@pytest.mark.parametrize("packet", [
    usbmidi.sof_packet(0), usb.token(usb.PID_IN, 1, 1), usb.handshake(usb.PID_ACK),
    usb.data_packet(usb.PID_DATA0, bytes([0x80, 6, 0, 1, 0, 0, 8, 0])),
    usb.data_packet(usb.PID_DATA1, b"\xff" * 9),            # needs bit stuffing
    usb.token(usb.PID_SETUP, 127, 15)])
def test_line_coding_and_grid(packet):
    """fs_states decodes back with the device model's decoder, on the
    firmware's own edge grid: every edge within 3.34 ns of an ideal grid,
    edge to next edge within 6.67 ns of whole bits."""
    states = usbmidi.fs_states(packet)
    assert states[-3:] == [0, 0, 1]
    name = {1: "J", 2: "K"}
    runs, start, prev = [], 0, states[0]
    for k, s in enumerate(states[:-3] + [0]):
        if s != prev:
            t0 = 2 * usbmidi.tick_of(start) + usbmidi.LATE[start % 6]
            t1 = 2 * usbmidi.tick_of(k) + usbmidi.LATE[k % 6]
            runs.append((name[prev], t1 - t0))
            start, prev = k, s
    data, grid, nxt = usbmididev.decode_runs(runs)
    assert data == packet
    assert grid * 10 <= 10 / 3 + 0.01 and nxt * 10 <= 20 / 3 + 0.01


def test_stream_words():
    tok, dat = usb.token(usb.PID_SETUP, 0, 0), usb.data_packet(usb.PID_DATA0, bytes(8))
    w = usbmidi.stream_words(tok, dat)
    states = [(x >> s) & 3 for x in w[1:] for s in range(14, -2, -2)]
    want = usbmidi.fs_states(tok) + [1] * 3 + usbmidi.fs_states(dat)
    assert states[0] == 1 and states[1:1 + len(want)] == want
    assert w[0] == len(want) - 1 and set(states[1 + len(want):]) <= {1}


def test_descriptor_and_event_parsing():
    assert usbmidi.find_midi_in(usbmididev.config_descriptor(1)) == (1, 2, 64)
    assert usbmidi.find_midi_in(usbmididev.config_descriptor(3, in_type=3)) == (3, 3, 64)
    hid = bytes([9, 2, 34, 0, 1, 1, 0, 0x80, 50, 9, 4, 0, 0, 1, 3, 1, 1, 0,
                 9, 0x21, 0x11, 1, 0, 1, 0x22, 63, 0, 7, 5, 0x81, 3, 8, 0, 10])
    assert usbmidi.find_midi_in(hid) is None             # a keyboard of the other kind
    assert len(usbmididev.config_descriptor()) == 101
    ev = usbmidi.midi_events(bytes([9, 0x90, 60, 100, 8, 0x80, 60, 0, 9, 0x90, 62, 0,
                                    0, 0, 0, 0, 0x0C, 0xC0, 2, 0]))
    assert [e[:3] for e in ev] == [("on", 60, 100), ("off", 60, 0), ("off", 62, 0), ("pc", 2, 0)]
    cur = []
    assert usbmidi.split_ring([0x4B00, 0x0900, 0x9000], cur) == [] and cur == [0x4B, 9, 0x90]
    assert usbmidi.split_ring([0xFFFF, 0x5A00, 0x001F, 0x0001], cur) == [
        (bytes([0x4B, 9, 0x90]), 0xFFFF), (bytes([0x5A]), 0x001F), (b"", 0x0001)]


def test_usb_host_midi():
    """Reset, enumeration, 10 notes in order, the pitch on the I2S pins,
    SOF period and ACK turnaround inside the limits."""
    res = asyncio.run(usbmidi.usb_host_midi(ModelBench()))
    assert res["sof_period_clocks"] == [50000.0]
    lo, hi = res["ack_turnaround_clocks"]
    assert 2 * usbmidi.BIT + 4 <= lo and hi <= 7.5 * usbmidi.BIT - 4, (lo, hi)   # 4 clocks to spare
    assert res["host"]["data"] == 20 and res["host"]["repeat"] == res["host"]["bad"] == 0


def test_usb_host_midi_fussy():
    res = asyncio.run(usbmidi.usb_host_midi_fussy(ModelBench()))
    assert res["host"]["data"] == 20 and res["host"]["repeat"] >= 2 and res["host"]["bad"] >= 2
    assert res["sof_period_clocks"] == [50000.0]


def test_usb_host_midi_other_endpoint():
    res = asyncio.run(usbmidi.usb_host_midi_other_endpoint(ModelBench()))
    assert res["resets"] == 2


@pytest.mark.parametrize("what", ["ack_too_early", "edge_off_grid"])
def test_the_checks_can_fail(what, monkeypatch):
    """Break the firmware on purpose: an ACK with no delay starts before 2
    bit times; a bit moved by half a clock leaves the grid."""
    usbmidi._TX_CACHE.clear()
    if what == "ack_too_early":
        monkeypatch.setattr(usbmidi, "ACK_PAD", 0)
    else:
        monkeypatch.setattr(usbmidi, "LATE", (0, 0, 0, 1, 1, 0))
    try:
        with pytest.raises(AssertionError):
            asyncio.run(usbmidi.usb_host_midi(ModelBench(), notes=usbmidi.TEST_NOTES[:2], sound=()))
    finally:
        usbmidi._TX_CACHE.clear()


def test_sigrok_reads_the_bus(tmp_path):
    """sigrok's usb_signalling and usb_packet decoders (pinned commit, the
    stand-in) decode the whole run: the same packets as the device model
    logged, no problem reported."""
    res = usbmidi.sigrok_check(export=str(tmp_path))
    assert res["problems"] == 0 and res["packets"] > 150
    assert res["by_pid"]["SOF"] >= 40 and res["by_pid"]["SETUP"] == 8
    assert os.path.getsize(tmp_path / "trace.sr") > 1000
