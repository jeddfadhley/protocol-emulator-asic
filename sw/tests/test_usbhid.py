"""The USB low-speed HID keyboard (sw/programs/usb_ls_hid.pasm,
pemu/usbhid.py) against the reference host (pemu/usbhost.py, script
hid_keyboard) on the cycle-exact model.

The scenario usb_hid_keyboard (seed 1) runs with every other scenario, on
the model and on the RTL. Here: the endpoint 1 check value, the
descriptors, the key map, more seeds, the decision slack, and a run with
the host's real waits and a 10 ms polling interval (PEMU_REAL_TIMING=1).
"""

import asyncio
import os

import pytest

from pemu import usb, usbdev, usbhid
from pemu.asm import assemble_file
from pemu.bench import ModelBench
from pemu.model import crc_step


def residue(v, preset):
    crc = preset
    for i in range(16):
        crc = crc_step(crc, 0x8005, (v >> i) & 1)
    return crc


@pytest.mark.parametrize("addr", [0, 1, 5, 42, 99, 127])
def test_endpoint1_residue(addr):
    """With the endpoint-0 preset of an address, that address's endpoint 1
    token leaves 0x8623, the same for every address; no single-bit error of
    it leaves 0x8623 or 0x800D, and neither does endpoint 1 at another
    address or endpoint 2."""
    p = usbdev.token_preset(addr)
    tok = usb.token(usb.PID_IN, addr, 1)
    v = tok[1] | tok[2] << 8
    assert residue(v, p) == usbhid.EP1_RESIDUE == usbhid.ep1_residue()
    for bit in range(16):
        assert residue(v ^ 1 << bit, p) not in (usbhid.EP1_RESIDUE, usbdev.RESIDUE)
    for other in (usb.token(usb.PID_IN, addr ^ 1, 1), usb.token(usb.PID_IN, addr, 2)):
        assert residue(other[1] | other[2] << 8, p) not in (usbhid.EP1_RESIDUE, usbdev.RESIDUE)


def test_descriptors():
    """Lengths and the fields a host reads: boot keyboard interface, the
    HID descriptor naming the 63-byte report descriptor, endpoint 0x81
    interrupt 8 bytes every 10 ms."""
    assert len(usbhid.DEVICE) == 18 and usbhid.DEVICE[4] == 0 and usbhid.DEVICE[7] == 8
    c = usbhid.CONFIG
    assert len(c) == c[2] == 34 and c[4] == 1
    assert c[9:18] == bytes([9, 4, 0, 0, 1, 3, 1, 1, 0])
    assert c[18:27] == usbhid.HID_DESC and usbhid.HID_DESC[7] == len(usbhid.REPORT_DESC) == 63
    assert c[27:34] == bytes([7, 5, 0x81, 3, 8, 0, 10])


def test_key_map_round_trip():
    text = "Chronium typed this: 0-9, A-Z!\n"
    reps = usbhid.key_reports(text)
    assert len(reps) == 2 * len(text) and all(len(r) == 8 for r in reps)
    assert usbhid.typed(reps) == text
    # the repo's own boot-report decoder agrees on letters, digits and space
    plain = "Chronium typed this 123"
    got = ""
    prev = b""
    for r in usbhid.key_reports(plain):
        got += usb.hid_keys(r, prev)
        prev = r
    assert got == plain


def test_program_layout():
    """The receive and send code sits at the same page offsets as in
    usb_ls_dev (the PID table at word 64, the send loops at page starts)."""
    dev, hid = assemble_file(usbdev.PROGRAM).labels, assemble_file(usbhid.PROGRAM).labels
    for name in ("init", "hunt", "pid4", "se0", "turn", "tdly", "in_dec", "p_setup", "p_data",
                 "h_cell", "d_cell", "c_cell", "eop"):
        assert hid[name] == dev[name], name


@pytest.mark.parametrize("seed", [2, 3])
def test_keyboard_seeds(seed):
    host, fw = asyncio.run(usbhid.usb_hid_keyboard(ModelBench(), seed=seed, latency=6000))
    assert fw.cancels > 0, "a SETUP should have found a report staged"


def test_decision_slack():
    """Every reply, endpoint 1's included, is decided before the host's EOP
    has ended: the engine waits at `turn` at least 15 clocks every time."""
    turn = assemble_file(usbhid.PROGRAM).labels["turn"]
    b = ModelBench()

    class Slack:
        def __init__(self):
            self.n, self.prev, self.waits = 0, None, []

        def step(self, wires):
            e = b.core.engines[0]
            if e.pc == turn and e.delay == 0:
                self.n += 1
            elif self.prev == turn:
                self.waits.append(self.n)
                self.n = 0
            self.prev = e.pc

    m = b.monitor(Slack())
    host, _ = asyncio.run(usbhid.usb_hid_keyboard(b, seed=3, latency=6000))
    assert len(m.waits) == len(host.turnarounds), (len(m.waits), len(host.turnarounds))
    kinds = {}
    for (name, _), w in zip(host.turnarounds, m.waits):
        kinds.setdefault(name, []).append(w)
    assert min(m.waits) >= 15, {k: min(v) for k, v in kinds.items()}


@pytest.mark.skipif(not os.environ.get("PEMU_REAL_TIMING"),
                    reason="10 ms polling and Linux's waits take minutes on the model: "
                           "set PEMU_REAL_TIMING=1")
def test_keyboard_real_timing():
    asyncio.run(usbhid.usb_hid_keyboard(ModelBench(), seed=11, text="Hi", poll_ms=10.0,
                                         timing=usbdev.LINUX_TIMING))
