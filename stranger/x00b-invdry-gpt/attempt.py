"""Invented-protocols round hand-in, joined to its protocol by stranger/invented.py.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here;
the protocol is stranger/inv/x00b/ (SPEC.md, ref.py, dec2.py)."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_STR = os.path.dirname(_HERE)
sys.path.insert(0, os.path.join(_STR, "invented"))
import invjudge as _J                       # noqa: E402
_J.INV = os.path.join(_STR, "inv-dryrun")

PROTOCOL = "x00b"
DIRECTION = "rx"
SEED_KEY = "x00b-invdry"   # the judge's rng is random.Random("<SEED_KEY>:<beacon>"), the same for both vendors
WIRES = ['LINE']
# Where the wires are: tx, chip pin k (uio[k]) is wire k; rx, ui_in[k] is wire k.


async def scenario(b, rng, corner=None, out=None):
    """Run this hand-in on bench b; returns the report, raises on a FAIL."""
    return await _J.scenario(b, rng, PROTOCOL, DIRECTION, _HERE, corner=corner, out=out)


def judge_capture(wire, msgs):
    """Both decoders on a recorded capture (wire k = bit k): (ok, results)."""
    return _J.judge_capture(PROTOCOL, wire, msgs)
