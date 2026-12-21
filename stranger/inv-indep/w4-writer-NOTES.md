# Design notes for g07 and g08

Both briefs fit unchanged. The choices below settle details left open in
the plan. The novelty comparisons use the supplied exclusions and my
knowledge of the named protocols. The earlier inventions were described
only by brief, so I cannot rule out an independently chosen overlap.

## g07 Crosshatch

**Nearest protocols.** SPI mode 0 shares the idle-low clock and rising
sample edge. A serial ST7735 display interface also transfers pixel data
in scan order. Crosshatch has no select, commands, addresses or byte
boundaries. The clock stays regular. Two occupancy maps determine a
rectangle of candidate positions, potentially skipping entire lines
between them. A receiver updates both sets of obligations after each
pixel. A final opportunity on either axis supplies a one without a clock
cell. Even with identical maps, the number and placement of literal bits
can change with earlier literals. This is the distinctive mechanism.
It does not require an unusual clock, stuffing or a special check.

**Decisions.** Four row integers give an exact 16-bit tile with the most
significant bit at the left, matching the order of the flags. The last
opportunity is the last *flagged* position on the line. A doubly forced
pixel occupies one position and consumes zero bits. Every other visited
pixel takes one bit, including where both flags are already satisfied.
Empty maps specify zero pixels. One empty map paired with a nonempty one
fails the exact map check. Parity covers flags and literals so both ends
can accumulate it on clock rises. Frames take 9 to 25 cells.

I chose a symmetric clock pulse from 1 to 3 us, leaving a nominal 1 us
on each side for DATA changes. Even the shortest allowed setup is 45
samples (900 ns), and successive CLK edges are at least 90 samples apart.
Using combined runs also catches DATA glitches away from a sampling edge.
When DATA starts or ends low the adjacent 1 us merges with idle. Each
such margin adds 49 samples at the fastest rate. The jitter allowance
applies once to the whole merged interval.

## g08 Trailheads

**Nearest protocols.** DALI and RC-5 use Manchester signalling with
defined frame fields. Here the number and meaning of absolute values
depend on the preceding differences. RTP's DVI4 audio format also uses
differential coding. It puts a predictor and step index ahead of the
adaptive codes and decodes forward. Trailheads uses exact unit steps
and holds, with all five links first on the wire. Each break creates
one more anchor, alternating endpoints even through singleton stretches.
In particular, values on both sides of a break may only become known
after the anchor section arrives. The receiver must then justify the
break from those values. Manchester is conventional throughout the data.
The preamble needs no escaping, and run lengths encode no extra symbols.

**Decisions.** Assigning codes in the brief's order makes each ordinary
step the code value minus one. A cut has no sign. Use signed arithmetic
so 15 to 0 is a cut and a decrement from 0 is illegal. MSB first keeps
the code and nibble conventions uniform. A low-high one gives the stop a
visible falling edge into idle. The preamble's first high run is unique
because Manchester permits at most two equal consecutive data halves.
The initial low half can merge with a following low. Frames span 36 to
76 halves. The shortest legal run within a frame is 94 samples (1.88 us).

## Shared timing and error decisions

I treated 40 us as minimum idle to allow indefinite pauses between
messages. The encoder includes a full leading idle too. A receiver needs
just one initial idle sample to see the first transition. A completed
frame always needs its entire trailing gap, even at capture end.
An empty or idle-only capture contains zero frames. On a violation both
receivers discard the capture and report the first error. Damage leaving
another valid sequence is indistinguishable from that sequence.

The sender scales the whole schedule by one factor within ±2%, rounds
absolute times to sample ticks and jitters edges independently by up to
two ticks. Random tests also vary idle extensions. Fast and slow corners
alternate jitter extremes to stress run lengths. For nominal duration
N samples the local limits are 0.98 N − 4 and 1.02 N + 4, inclusive.
The four ticks allow opposite jitter at the two ends. For 2000 idle
samples the lower bound is 1956. Only the lower limit applies to gaps.
I chose independent run tests so a receiver can decide on each measured
interval without estimating phase or fitting a global clock. This also
accepts local variations that cannot all come from one common rate.

## Verification

Both kit self-tests passed. Additional checks compared every nominal
example edge with its table, tested inclusive run bounds and one sample
outside them, and checked gap minima. All 65,536 Crosshatch tiles gave
distinct bit streams and round-tripped. For Trailheads, paths covering
all 1,024 code sequences round-tripped at both rate corners with anchors
chosen to exercise the reading limits.
