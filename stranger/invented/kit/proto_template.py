"""<id>: <NAME>. The inventor's reference: messages, encoder, broken
encoders, strict decoder. Copy to stranger/<family>/<id>/ref.py and fill in.
Run `python3 kit/selftest.py stranger/<family>/<id>` until SELFTEST OK.

Samples: a list of ints, one per 20 ns (50 MHz); bit k is wire k.
Standard library only. Keep decode() fast: work on run lengths (a test
signal has up to 4,000,000 samples).
"""
import random   # noqa: F401  (encode gets an rng; do not use the global one)

NAME = "CHANGE-ME"                 # the name you give the protocol
WIRES = ["DATA"]                   # 1-4 wire names; wire k is bit k
IDLE = [1]                         # idle level of each wire
RATE_TOL = 0.03                    # all durations together may be off by this fraction (>= 0.02)
CORNERS = ["nominal", "fast", "slow"]   # "nominal" (no variation) plus >= 2 tolerance corners


def messages(rng):
    """8-16 test messages, in their JSON form (SPEC.md, "Message"), drawn
    from rng over the protocol's whole range (include extremes)."""
    raise NotImplementedError


def payload_bits(msg):
    """The information in one message, in bits (<= 128)."""
    raise NotImplementedError


def encode(msgs, rng, corner=None):
    """The signal a sender puts on the wires for msgs, one sample per 20 ns.
    corner None: every timing quantity the spec lets a sender vary is drawn
    from rng inside the tolerance (the overall rate within RATE_TOL, each
    edge's jitter, gaps). corner "nominal": every quantity nominal. Other
    corners: every quantity held at one end of its tolerance. Begin and end
    with at least 1,000 idle samples."""
    raise NotImplementedError


def _broken_example(msgs, rng):
    """A realistic sender mistake (wrong bit order, bad check, a timing
    outside the tolerance, a missing stop, ...). Must not be a valid
    capture of msgs."""
    raise NotImplementedError


BROKEN = {"example": _broken_example}   # at least 3


def decode(samples):
    """A strict receiver: (messages, problems). messages in their JSON
    form, in order; problems lists every error (SPEC.md, "Errors"), empty
    only if the whole capture is valid. Must not raise on any input."""
    raise NotImplementedError
