"""Independent task-writer round hand-in, joined to its protocol by stranger/indep.py.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here;
the protocol is stranger/inv-indep/g08/ (SPEC.md, ref.py, dec2.py); the
judge is stranger/inv-indep/judge/gptjudge.py."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_INV = os.path.dirname(os.path.dirname(_HERE))
sys.path.insert(0, os.path.join(os.path.dirname(_INV), "indep"))
import indepjudge as _J                     # noqa: E402

PROTOCOL = "g08"
DIRECTION = "rx"
SEED_KEY = "g08-indep"   # the judge's rng is random.Random("<SEED_KEY>:<beacon>")


async def scenario(b, rng, corner=None, out=None):
    """Run this hand-in on bench b; returns the report, raises unless PASS."""
    return await _J.scenario(b, rng, PROTOCOL, DIRECTION, _HERE, corner=corner, inv=_INV, out=out)
