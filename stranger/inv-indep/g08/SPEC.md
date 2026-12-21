# Trailheads — six readings with alternating endpoint anchors

## Wires

Wire 0 is DATA, driven only by the sender, idle low.
Each sample at 50 MHz is one level (0 or 1) lasting 20 ns.

## Message

One JSON array of exactly six integers from 0 through 15, in reading
order. All values are independent, giving 6 × 4 = 24 payload bits.

## Signalling

One half lasts 2 us. After the preamble use Manchester throughout.
Bit 0 is high then low, bit 1 is low then high, one half per level.
Send each field most significant bit first. Pack everything contiguously.
Adjacent equal levels merge, even across field boundaries.

## Framing

Start with three high halves then one low half. For readings x[0..5],
send five two-bit codes in increasing i from 0 through 4. Use the
ordinary signed difference x[i+1] − x[i] without wraparound.

    difference   -1    0   +1   absolute value >= 2
    code         00   01   10           11 (cut)

A cut separates its two readings. Split at every cut to obtain consecutive
stretches (one plus the number of cuts). After **all** codes send one
absolute four-bit anchor per stretch, in left-to-right stretch order.
Number stretches from 1. Anchor odd stretches at their first reading
and even stretches at their last. A singleton uses its only reading
and still counts for alternation. With no cuts send just x[0] as anchor.

For odd stretches add successive differences moving right from the anchor.
For even stretches move left, subtracting the differences in reverse order.
Require every reading in 0..15 and absolute difference at least 2 across
every cut. Append one parity bit equal to the XOR of the ten code bits and
all anchor bits, then one mandatory stop bit 1 (low, high). Exclude
preamble and stop from parity. Return low for at least 40 us after the
stop, including after the last frame.

## Timing tolerance

RATE_TOL = 0.02. Allow a common duration factor from 0.98 through 1.02
and independent edge jitter of ±40 ns (±2 samples). The following local
tests are definitive, inclusive and independent. Do not fit a common rate.

Require at least one initial low sample before the first rise, with no
other leading time test. Work in maximal runs of equal samples. Every
low run of at least 1956 samples after activity is a gap ending a frame,
with no upper limit. Require this gap even at capture end.
In each frame, from its first rise up to but excluding its terminating
gap, expand runs as follows.

* The first high run must last 290–310 samples and yields three halves.
* Each later run of either level must last 94–106 samples for one half
  or 192–208 for two halves. No other lengths qualify.

Consume the four preamble halves (the low may share a run with the first
data half). Pair all remaining halves from left to right. Each pair must
be 10 or 01 in level order. Require exactly 10 + 4 × (1 + cuts) + 2
pairs for the five codes, anchors, parity and stop together.

## Errors

Empty or entirely idle input gives no messages and no error. Otherwise
reject the whole capture on the first violation, returning no messages
and an error. Reject invalid levels, timing, preamble, Manchester pairs,
length, reading range, unnecessary cuts, odd parity over codes plus
anchors plus parity bit, wrong stop, stray activity or truncation
(including a short final gap). No resynchronization. On success return
the six-element arrays in frame order and no errors.

## Example

`[2,3,3,11,10,9]` gives differences +1, 0, +8, -1, -1. Send codes
`10 01 11 00 00`, then anchors `0010 1001` (2 on the left, 9 on the
right). From 9 subtract -1 twice to recover 10 then 11. The cut spans
3 to 11. Four code ones plus three anchor ones give parity 1, then stop 1.
Nominal DATA edges in us from capture start, initially low, end at 168 us.

    rises  40 50 56 62 66 70 76 80 84 88 92  98 106 112 118 122 126
    falls  46 54 58 64 68 74 78 82 86 90 94 102 110 114 120 124 128
