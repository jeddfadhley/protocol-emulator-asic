# Notes for g09 and g10

Both briefs fit as written. I kept their physical signalling and message
transformations. The choices below fill in details left open in PLAN.txt.
The comparisons are from prior knowledge and EXCLUDED.md. I cannot establish
priority over unpublished designs or check the earlier implementations.

## g09 · Even Halves

**Nearest relatives.** The idle-low clock and rising-edge sampling resemble
SPI mode 0. Here there is no chip select, the clock has a fixed position in
each cell and 30 rises carry a single coded word. The first transformation
is Knuth's prefix inversion for balanced codes. The header uses complementary
pairs, like Manchester symbols, on an already clocked link. In contrast to
8b/10b, no running disparity or alternate code table is needed.

The key combination is a whole-word balance followed by a balance between
its halves. Swapping equal prefixes preserves the first result. The lengths
are instructions for recovering the word. A weight check alone would accept
several representations of some words. Requiring the first solution at both
stages makes the representation unique. This distinguishes the design from
the earlier odd-check and novel-clocking briefs. The novelty claim is for the
combination, and each balancing operation has familiar coding-theory roots.

**Decisions.** A single unsigned integer and MSB-first order make "prefix"
consistent for a word, a byte and the binary length fields. Zero-length
prefixes are essential. If the initial weight is w, a full inversion gives
16-w and the walk changes by one per bit. It hits 8 before step 16, including
step zero if already balanced. The high byte then walks from weight h to
8-h in steps of at most one, so it hits 4 before step 8. Neither length needs
an escape value. The body carries raw bits to preserve its two exact weights.

I chose the falling edge at 3 us for a symmetric clock and returned DATA
low at the end of cell 30. Both changes are unambiguous even at the timing
limits. Comparing consecutive edges in the combined schedule checks DATA
placement as well as CLK and the gap. The shortest allowed separation of
any two transitions is 45 samples (900 ns), including across wires.

Both extreme words use inversion length 8. A 16-message test including
both can cover 15 distinct inversion lengths, so the generator varies the
omitted length and covers all eight exchange lengths. The broken senders
include two that choose later solutions while retaining the correct weights.
For example, equal AA bytes allow every exchange length with a = 0.

## g10 · Patch Panel

**Nearest relatives.** UART 8N1 provides the character format. DMX512 also
uses ordered positions over asynchronous serial, with a break and addressed
channel values. USB-MIDI event packets have cable numbers that identify
virtual cables across packets. Here each position is a physical endpoint
and each label exists for exactly two records within one frame. Its second
use finds a mate and supplies the remaining setting bits. No break, channel
value per slot, persistent cable number, parity or sum byte is required.

The label stream is a restricted growth string for a set partition with all
blocks of size two. First-encounter numbering removes the 4! arbitrary
renamings of each pairing. Enforcing multiplicity allows crossing and nested
connections alike. The earlier time-slot and checksum briefs do not specify
this pairing rule or the division of a single value between its endpoints.

**Decisions.** Number sockets from zero and give the lower socket first in
each triple. Sorting by that socket fixes the JSON order even when mates
arrive in reverse order. There are 7 choices of mate for the first free
socket, then 5, 3 and 1. Rounding up log2(105) gives seven bits for the
matching, hence 23 with the settings. I put the earlier socket in the low
nibble so conventional LSB-first 8N1 sends it first. The label occupies the
upper two bits of each nibble, leaving the setting half in the low bits.
Only labels constrain data validity. Changing a setting alone can yield
another valid message, so the broken senders target order, counts and framing.

A final stop and ten idle bits can merge with eight high data bits. Checking
the whole run avoids guessing where those bits end. Even the 18- and 19-bit
windows are disjoint (3676 maximum versus 3720 minimum). The final high
is measured against the remaining slots with no upper limit, since extra
capture time at idle carries no information.

## Shared timing and capture decisions

The reference draws one duration multiplier in steps of 0.0001 across
0.98..1.02, rounds absolute edge times to the nearest sample and adds
independent jitter of up to two samples. Gaps use the same schedule.
Fast and slow corners alternate opposite jitter extremes. The encoder
provides 40 us nominal leading padding and treats capture end as a virtual
edge after the last gap. Even 16 slow frames plus padding take under 166,000
samples for either protocol.

The exact receiver windows admit the full rate range plus four samples for
opposing edge errors. All nominal intervals are multiples of 50 samples,
so their scaled limits land on integers. I allow independent variation
within each measured window to keep validation local and deterministic.
The two-percent allowance keeps even the longest UART runs distinguishable.

One initial idle sample suffices to see the first edge. The final gap must
be present to its minimum observable length. Idle-only input is valid.
A cut followed by idle can be indistinguishable from a shorter valid
transmission, particularly during a high UART run. Both receivers judge
only the observed samples, with no external frame count. Any detected
violation rejects the entire capture to avoid ambiguity about partial output.
