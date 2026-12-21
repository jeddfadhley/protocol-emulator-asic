"""A strict capture decoder written from SPEC.md alone.
Copy to stranger/dx/dec2.py and fill in.

Samples: a list of ints, one per 20 ns (50 MHz); bit k is wire k (the
order of SPEC.md, "Wires"). Standard library only. Keep it fast: work on
run lengths (a capture has up to 4,000,000 samples).
"""

WIRES = ["CHANGE-ME"]              # as SPEC.md names them, in order


def decode(samples):
    """(exchanges, problems): the exchange entries in their JSON form (SPEC.md,
    "Request, reply, outcome, exchange"), in order; problems lists every error the spec names,
    empty only if the whole capture is valid. Must not raise on any input
    (an input it cannot make sense of is a problem)."""
    raise NotImplementedError
