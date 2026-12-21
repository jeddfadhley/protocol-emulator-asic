"""Plain-PIO arm hand-in, joined to its protocol by stranger/ablation-pio/plainpio.py.
Generated; do not edit. The hand-in is handin.py (and its .pasm files) here.
The verdict is the shared judge's (stranger/invented/invjudge.py) AND the
arm's rule (stranger/ablation-pio/piorule.py): nothing a plain PIO state machine lacks."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ABL = os.path.dirname(os.path.dirname(_HERE))
_STR = os.path.dirname(_ABL)
sys.path.insert(0, os.path.join(_STR, "invented"))
sys.path.insert(0, _ABL)
import invjudge as _J                       # noqa: E402
import piorule as _F                        # noqa: E402

PROTOCOL = ""
DIRECTION = "rx"
SEED_KEY = "squish-rx-pio"   # the judge's rng is random.Random("<SEED_KEY>:<beacon>"), the same for both vendors
INV = os.path.join(_STR, "inv-squish")


async def scenario(b, rng, corner=None, out=None):
    """Run this hand-in on bench b; returns the report, raises on a FAIL."""
    rule = _F.attach(b)
    err = None
    try:
        rep = await _J.scenario(b, rng, PROTOCOL, DIRECTION, _HERE, corner=corner, inv=INV, out=out)
    except AssertionError as e:
        err, rep = e, _J.scenario.last
    rep["judge_verdict"] = rep["verdict"]
    rep["pio_uses"] = rule.uses
    rep["pio_sizes"] = rule.sizes()
    rep["imem_words"] = rule.imem_words
    if rule.uses:
        rep["verdict"] = "FAIL"
        rep["why"] = ["plain-PIO rule: uses " + ", ".join(
            f"{k} ({_F.NAMES[k]}): {v[0]}" for k, v in sorted(rule.uses.items()))] + list(rep.get("why", []))
    _J.scenario.last = rep
    if err is not None:
        raise err
    if rule.uses:
        raise AssertionError(rep["why"][0])
    return rep
