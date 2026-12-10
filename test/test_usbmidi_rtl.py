# SPDX-License-Identifier: Apache-2.0
"""Chronium as a USB full-speed host for a simulated USB-MIDI keyboard
(sw/pemu/usbmidi.py, sw/pemu/usbmididev.py) on the RTL: the same scenarios
as sw/tests/test_usbmidi.py runs on the model, through the chip's SPI host
port. Long (millions of clocks): not part of the default run.

    make COCOTB_TEST_MODULES=test_usbmidi_rtl COCOTB_TEST_FILTER='test_usb_host_midi$'

The summary (SOF period, ACK turnaround, edge errors, counts) is logged and
written to $USBMIDI_OUT/<test>.json when USBMIDI_OUT is set."""

import json
import os

import cocotb

from pemu import usbmidi
from rtl_bench import RtlBench


def _test(scenario):
    async def run(dut):
        b = RtlBench(dut)
        await b.start_clock()
        res = await scenario(b)
        text = json.dumps(res, indent=1, default=str)
        dut._log.info(f"{scenario.__name__}: {text}")
        out = os.environ.get("USBMIDI_OUT")
        if out:
            os.makedirs(out, exist_ok=True)
            with open(os.path.join(out, f"{scenario.__name__}.json"), "w") as f:
                f.write(text + "\n")
    run.__name__ = run.__qualname__ = f"test_{scenario.__name__}"
    run.__doc__ = scenario.__doc__
    return cocotb.test()(run)


for _s in usbmidi.USBMIDI_SCENARIOS:
    globals()[f"test_{_s.__name__}"] = _test(_s)
