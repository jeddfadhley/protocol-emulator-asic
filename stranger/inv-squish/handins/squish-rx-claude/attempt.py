"""SQUISH round hand-in, joined to the protocol by stranger/squish.py.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here;
the protocol is stranger/inv-squish/ (SPEC.md, ref.py, dec2.py)."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_SQ = os.path.dirname(os.path.dirname(_HERE))
sys.path.insert(0, os.path.join(os.path.dirname(_SQ), "invented"))
import invjudge as _J                       # noqa: E402

PROTOCOL = ""                               # ref.py and dec2.py are in stranger/inv-squish/ itself
DIRECTION = "rx"
SEED_KEY = "squish"   # the judge's rng is random.Random("squish:<beacon>"), the same for all four hand-ins
WIRES = ['DATA']


async def scenario(b, rng, corner=None, out=None):
    """Run this hand-in on bench b; returns the report, raises on a FAIL."""
    return await _J.scenario(b, rng, PROTOCOL, DIRECTION, _HERE, corner=corner, inv=_SQ, out=out)


def judge_capture(wire, msgs):
    return _J.judge_capture(PROTOCOL, wire, msgs, inv=_SQ)
