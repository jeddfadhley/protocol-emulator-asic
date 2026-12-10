"""Receive-round hidden test for <DECODER> (template: copy to stranger/<proto>/hidden.py).

Written by the examiner before any receive firmware for this protocol
exists. The programmer never sees this file. Fill in every name below; the
judge (stranger/kit/rxcommon.py) and the selftest (stranger/kit/selftest.py)
use exactly these names.

Clock: one sample per chip clock. SAMPLERATE is the chip clock in Hz:
50e6 unless the shortest test signal for N_MESSAGES messages would take more
than 40,000,000 clocks at 50 MHz (then the lowest round clock that fits; say
why in NOTES.md).

Signal bits: the signal enters the chip on input pins only. Bits 16-19 and
23 are ui_in[0..3] and ui_in[7] (inputs only; ui_in[4..6] are the host's SPI
pins and cannot be used); bits 0-7 are the uio pins, for signals beyond
five. CHANNELS maps the decoder's channel ids to these bits. The chip only
listens: nothing in the signal waits for or depends on a reply.
"""

DECODER = "<decoder id>"
CHANNELS = {}            # e.g. {"data": 16}   (ui_in[0])
OPTIONS = {}             # decoder options; fix every one the protocol needs
STACK = ()               # usually empty
ANNOTATION = "<annotation class>"   # the class whose texts carry the messages
SAMPLERATE = 50e6
TAIL_CLOCKS = 10_000     # idle clocks after the signal: enough for the decoder to close the last frame

N_MESSAGES = 12


def messages(rng):
    """The test messages, drawn from rng only (random.Random). JSON-able:
    ints, strs, lists and dicts of them. TASK.md says what one message is;
    the hand-in must return exactly this list (==), so a message holds only
    what the wire carries and a receiver can know."""
    raise NotImplementedError


def payload_bits(msg):
    """The information one message carries, in bits (TASK.md says how it is
    counted). It sets the host's read budget."""
    raise NotImplementedError


def expected(msgs):
    """The texts the decoder must show in ANNOTATION, in order, for the
    signal that carries msgs. Proves the signal: the programmer never sees
    these."""
    raise NotImplementedError


# The spec's tolerance corners, at least two: with corner=<name> stimulus()
# holds every timing parameter at that end of its allowed range (for example
# "fast": highest bit rate, shortest gaps; "slow": the opposite).
CORNERS = ["fast", "slow"]


def stimulus(msgs, rng, corner=None):
    """The signal a real sender of this protocol would put on the pins for
    msgs: a list of ints, one per clock, with the CHANNELS bits set, starting
    and ending in the idle state, built from the spec (no chip, no firmware).
    Every timing parameter the spec lets a sender vary (bit rate, duty,
    jitter, gaps between messages, optional idle lengths) is drawn from rng
    inside the spec's tolerance, per message or per edge as a real sender
    would vary; with corner=<one of CORNERS> each is held at that end
    instead. The first 1,000 samples at least are idle."""
    raise NotImplementedError
