"""The USB low-speed device (sw/programs/usb_ls_dev.pasm, pemu/usbdev.py)
against the reference host (pemu/usbhost.py) on the cycle-exact model.

The scenarios usb_device_enum and usb_device_robust (seed 1, 7) run with
every other scenario, on the model and on the RTL. Here: more seeds (host
clock error, jitter, gaps and RP2350 delays all change), the host clock at
both ends of its tolerance, and the token check value. The run with
Linux's own waits (10 ms resets, 10 ms after SET_ADDRESS) takes about three
minutes: PEMU_REAL_TIMING=1, and in the sigrok workflow's real-timing check.
"""

import asyncio
import os

import pytest

from pemu import usb, usbdev
from pemu.bench import ModelBench
from pemu.model import crc_step


@pytest.mark.parametrize("addr", [0, 1, 5, 42, 127])
def test_token_preset(addr):
    """From P, a token's own 16 bits leave the residue; changing the address,
    the endpoint or any bit does not."""
    def run(v, preset):
        crc = preset
        for i in range(16):
            crc = crc_step(crc, 0x8005, (v >> i) & 1)
        return crc

    p = usbdev.token_preset(addr)
    tok = usb.token(usb.PID_IN, addr, 0)
    v = tok[1] | tok[2] << 8
    assert run(v, p) == usbdev.RESIDUE
    for bit in range(16):
        assert run(v ^ 1 << bit, p) != usbdev.RESIDUE
    other = usb.token(usb.PID_IN, addr, 1)
    assert run(other[1] | other[2] << 8, p) != usbdev.RESIDUE


@pytest.mark.parametrize("seed", [2, 3, 4])
def test_enumeration_seeds(seed):
    asyncio.run(usbdev.usb_device_enum(ModelBench(), seed=seed, latency=6000))


@pytest.mark.parametrize("ppm", [-2500.0, 2500.0])
def test_enumeration_host_clock_limits(ppm):
    """The host clock at either end of its tolerance (+-0.25%)."""
    b = ModelBench()
    host = b.gpio(usbdev.UsbLsHost(usbdev.DP, usbdev.DM, seed=6, ppm=ppm, **usbdev.SHORT_TIMING))
    fw = asyncio.run(usbdev.run_device(b, host, latency=6000, seed=6))
    usbdev.check_enumeration(host, fw)
    assert host.counts["NAK"] > 0, host.counts


@pytest.mark.skipif(not os.environ.get("PEMU_REAL_TIMING"),
                    reason="Linux's waits take minutes on the model: set PEMU_REAL_TIMING=1")
def test_enumeration_linux_timing():
    host, fw = asyncio.run(usbdev.usb_device_enum(ModelBench(), seed=11,
                                                  timing=usbdev.LINUX_TIMING))
    assert host.counts["keepalive"] >= 30, host.counts


def test_decision_slack():
    """Every reply is decided before the host's EOP has even ended: the
    engine reaches `turn` and then waits there, for the J on the wires, at
    least 15 clocks for every kind of reply (measured: 21-40 on seed 3)."""
    from pemu.asm import assemble_file
    turn = assemble_file(usbdev.PROGRAM).labels["turn"]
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
    host, _ = asyncio.run(usbdev.usb_device_enum(b, seed=3, latency=6000))
    assert len(m.waits) == len(host.turnarounds), (len(m.waits), len(host.turnarounds))
    assert min(m.waits) >= 15, sorted(m.waits)[:5]
