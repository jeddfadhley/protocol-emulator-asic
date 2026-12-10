"""Receive-round hand-in, joined to its hidden test by stranger/receive.py build.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here;
the hidden test is stranger/rx/usb_power_delivery/hidden.py."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_STR = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_STR, "..", "sw"))
sys.path.insert(0, os.path.join(_STR, "receive"))
import rxcommon as _rx                      # noqa: E402

_H = _rx.load(os.path.join(_STR, "rx", "usb_power_delivery", "hidden.py"), "rx_hidden_usb_power_delivery")
_A = _rx.load(os.path.join(_HERE, "handin.py"), "rx_handin_usb_power_delivery")

DECODER = _H.DECODER
CHANNELS = _H.CHANNELS
OPTIONS = getattr(_H, "OPTIONS", {})
STACK = tuple(getattr(_H, "STACK", ()))
SAMPLERATE = _H.SAMPLERATE
ANNOTATION = _H.ANNOTATION


async def scenario(b, rng):
    return await _rx.scenario(b, rng, _H, _A)
