"""Round 5 hidden test for <DECODER> (template: copy to stranger/<proto>/hidden.py).

Written by the examiner before any firmware for this protocol exists. The
programmer never sees this file. Fill in every name below; the judge
(stranger/kit/r5common.py) and the selftest (stranger/kit/selftest.py) use
exactly these names.

Clock: one sample per chip clock. SAMPLERATE is the chip clock in Hz:
50e6 unless one shortest test frame would take more than 40,000,000 clocks
at 50 MHz (then the lowest round clock that fits; say why in NOTES.md).

Trace bits: 0-7 are the uio wires (bidirectional, pulled up when nothing
drives them), 8-14 are uo_out[0..6] (outputs only), 16-23 are ui_in as
device models drive them. CHANNELS maps the decoder's channel ids to these.
"""

DECODER = "<decoder id>"
CHANNELS = {}            # e.g. {"data": 8}
OPTIONS = {}             # decoder options; fix every one the protocol needs
STACK = ()               # usually empty
ANNOTATION = "<annotation class>"   # the class whose texts carry the messages
SAMPLERATE = 50e6
MAX_CLOCKS = 20_000_000  # the longest trace a correct hand-in may need, with margin
TAIL_CLOCKS = 10_000     # idle clocks after finish(): enough for the decoder to close the last frame

N_MESSAGES = 12


def messages(rng):
    """The test messages, drawn from rng only (random.Random). JSON-able:
    ints, strs, lists and dicts of them. TASK.md says what one message is."""
    raise NotImplementedError


def payload_bits(msg):
    """The information one message carries, in bits (TASK.md says how it is
    counted). The host may write at most ceil(bits / 8) + 4 words per message."""
    raise NotImplementedError


def expected(msgs):
    """The texts the decoder must show in ANNOTATION, in order, for msgs."""
    raise NotImplementedError


def limits(samples, msgs):
    """Timing limits from the public spec that the decoder does not check
    itself (TASK.md lists them, with the spec's section). Return a list of
    problems, empty if the trace meets every limit."""
    return []


def synth(msgs):
    """A known-good waveform for msgs, written from the spec (no firmware):
    a list of ints, one per clock, with the CHANNELS bits set."""
    raise NotImplementedError


def _broken_example(msgs):
    raise NotImplementedError


# At least two. Each must make the judge FAIL: a realistic mistake a
# programmer could make (a timing out of the spec's limits, a wrong bit
# order, a missing field, a wrong checksum ...), not just noise.
BROKEN = {
    # "name": function(msgs) -> samples,
}


# def peers(bench):
#     """Only if the protocol needs replies from the other side: attach
#     device models with bench.gpio(dev) (dev.step(wires) returns the pins
#     0-7 it pulls low, or (low, high)) or bench.ui(dev, bit)."""
