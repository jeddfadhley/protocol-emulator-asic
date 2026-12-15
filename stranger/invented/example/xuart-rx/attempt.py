"""Organiser's example hand-in joined to the example protocol (harness test only)."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_INVD = os.path.dirname(os.path.dirname(_HERE))
sys.path.insert(0, _INVD)
import invjudge as _J                       # noqa: E402

PROTOCOL, DIRECTION = "xuart", "rx"
_INV = os.path.join(os.path.dirname(_HERE), "inv")


async def scenario(b, rng, corner=None, out=None):
    return await _J.scenario(b, rng, PROTOCOL, DIRECTION, _HERE, corner=corner, inv=_INV, out=out)
