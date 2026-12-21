# Protocol design notes

Both designs keep the mechanisms and nominal times in the plan. The briefs
left the message representation, some edge placements and the receiver's
tolerance tests open. The choices below make those rules reproducible.

## g05 · Last Standing

**Closest relatives.** SPI mode 0 and synchronous shift registers also
sample serial data on rising clock edges. Here the pulse train stays
regular and there is no select line. The decoder learns both the owner
of each cell and the position of parity from previous data. The earlier
clocking brief concerned changing how clocks carry information. All
information about retirement here comes from D.

Ordinary unary coding gives a count n as n ones and a zero. Last Standing
interleaves four such sequences by depth, removes finished indices and
reverses the traversal after each round. A zero can therefore change
the identity of several later bits. The pulse-counting and prefix-code
briefs are also close. There is no burst or contiguous codeword per count.
For example [1,0,0,0] and [0,1,0,0] produce identical clocks and parity
but retire different indices in the first round.

**Choices.** The array is in physical index order. Round zero goes upward
to give the first cell to index zero. Reversing the surviving list gives
the same order as scanning descending indices on odd rounds and ascending
ones on even rounds, including after ties. A count of seven still sends
its terminal zero. There are exactly four zeros in the round data and
the sum of the counts gives the number of ones. Parity therefore also
equals the sum of the counts modulo two.

The brief fixed the rise. I chose a symmetric clock with a fall at +3 us,
a data update at cell start and return to zero at the end of parity.
The shortest nominal clock run is 2 us and data run is 4 us. Even the
shorter one lasts at least 1.86 us under the timing rule. Data changes
are at least 0.88 us from the nearest clock edge.

Cases include isolated survivors at every index, ties and opposite
length extremes. Faults cover omitted or inverted parity, narrow pulses
and a sender that keeps counts of seven for an extra round.

## g06 · Common Read

**Closest relatives.** SPI usually has one sampling clock. In I2S and
TDM audio a word-select or frame signal identifies slots on a common bit
clock. Here A and B each take actual data samples on every rise, with
different periods, phases, bit counts and parity domains. Both run for
the frame. The merged schedule has one payload setting that serves two
reads and contributes to two checks. This also differs from the earlier
one-wire slotted-channel brief and from a strobe sampling parallel data.
The edges of both clocks are prescribed independently of the message.

**Choices.** Of the ten and six reads, removing initial zeros and parity
leaves eight and four. One bit is common, leaving seven private A bits,
three private B bits and one shared bit. Separate JSON fields avoid two
potentially inconsistent copies. Private bits run most significant first
within each row. I treated the two initial zeros as idle, requiring no
setup edge before frame start. For the common bit I used the earlier rise
to schedule the update, keeping D unchanged until the next distinct read's
setup. I interpreted 120 us as the whole frame including the reset at
115 us, so the next frame starts no earlier than nominal time 160 us.

The shortest nominal data run is 3 us, between the settings for 21 and
24 us or 81 and 84 us. It stays at least 2.84 us. Clock runs are at least
6 us nominal. The closest cross-wire spacing is 400 ns, leaving at least
0.98 × 400 − 100 = 292 ns. No change to the planned setup was necessary.

Tests include all-zero data, the common bit alone, long held levels and
both parity outcomes on each clock. Faults include dropping D between
two correct common reads, omitting the common contribution to A parity,
odd B parity, short B highs and postponing the reset to frame end.

## Shared timing and error decisions

I interpreted “all durations together” as one scale for a capture, so a
receiver cannot choose a fresh rate for each interval. An edge gets 40 ns
jitter plus half a sample for quantization. For a fixed scale, each edge
allows an interval of frame origins of radius 2.5 ticks. These intervals
have a common point exactly when every pair overlaps. This gives the
five-tick pair bounds in the specs. Integer comparisons keep endpoints
inclusive even for rates with no exact floating-point representation.

I treated 40 us as a minimum because a sender may have to wait for its
next message. The gap tests use observable clock edges even when D never
moves. Their nominal distances include the clock offsets on either side
of the gap, with the same five-tick allowance. Capture end is the boundary
after its last sample. A 20 us all-low run separates groups unambiguously
because even the longer internal clock lows are much shorter. The separate
gap tests still reject early restarts and short tails.

The reference sender adds 0 through 20 us of optional idle to the minimum
in random trials. It uses one scale, rounds absolute edge times and jitters
each transition. Fast and slow trials use opposite alternating edge errors
to stress short and long intervals. Even 16 maximum frames with the extra
idle take under 160,000 samples in either reference sender.

I chose whole-capture rejection with one diagnostic on the first detected
fault. Damage that leaves a complete legal waveform is indistinguishable
from a genuine transmission, including loss of entire frames in idle.
The decoder has no external message count. Novelty comparisons use the
supplied exclusions and known formats. The earlier hidden designs were
unavailable for direct comparison.
