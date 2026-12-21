# Common Read: two clock streams share a data wire and one payload bit

## Wires

Wire 0 is clock A, wire 1 is clock B and wire 2 is data D.
All are sender-driven, idle low. Sample every 20 ns (one tick), wire k in
bit k, other bits zero. Edges use the first index at the new level.

## Message

A JSON object with exactly three integers, a in 0..127, b in 0..7 and s
in 0..1, e.g. `{"a":83,"b":2,"s":1}`. Payload is 7 + 3 + 1 = 11 bits.

## Signalling

All times below are nominal us from frame start. A rises at 12i and
falls at 12i + 6 for i = 0..9. B rises at 1 + 20j and falls at 11 + 20j
for j = 0..5. Read D at each rise. Subscript 0 denotes the least
significant bit. Read the rows from left to right.

    A rise    0  12  24  36  48  60  72  84  96 108
    A reads   0  a6  a5  a4  a3   s  a2  a1  a0  pA
    B rise    1  21  41  61  81 101
    B reads   0  b2  b1   s  b0  pB

Keep D low for both initial zeros. For all later reads set D to the
indicated bit 0.4 us before the rise, except that the pair at 60 and 61
uses just one setting at 59.6. Hold each setting until the next one in
time across both rows. Thus D holds s throughout [59.6,71.6) us.
Reset D low at 115 us. Same-level settings make no edge. No other
transitions are allowed, even between reads.

## Framing

pA is the XOR of the first nine A reads and pB the XOR of the first five
B reads. Each row including parity has even weight. Count s once in each.
End the frame at 120 us. Leave at least 40 us further idle after every
frame including the last. Longer idle is unrestricted.

Assume idle immediately before sample 0. Allow any leading idle, even none.
Group the edges into frames by splitting at each run of at least 1000
all-low samples between active samples. The edge entering such a run belongs
to the earlier frame. Shorter internal low runs stay inside the group.
This grouping threshold is fixed. Check the actual idle requirement below.

## Timing tolerance

RATE_TOL = 0.02. Use one real duration multiplier f in [0.98, 1.02] for
the entire capture. Match each group's complete ordered sequence of edges
(wire and direction) to the nominal waveform for its decoded message.
Within a frame each edge may deviate from its scaled time by 2.5 ticks
(40 ns jitter plus 10 ns sampling allowance), with a free common time origin.
Use these exact inclusive tests in ticks (50 ticks/us).

* For **every pair** of edges in the same frame, even on different wires,
  let d be their positive nominal separation and h their measured separation.
  Require (h - 5)/d <= f <= (h + 5)/d. This accounts for both edges' errors.
* From the last A fall to the next frame's first A rise require at least
  `2300 * f - 5` ticks (46 us from 114 to 160). For the last frame measure
  instead to index N, the capture length, with the same bound. These are
  the entire gap tests.

Intersect all bounds on f, including gaps, before deciding. A single point
suffices. Do not round bounds or fit each interval at a different rate.

## Errors

Return the messages in order and no problems on success. Empty or entirely
idle captures are valid with no messages. Reject the entire capture with
no messages and a problem on any violation, including an invalid sample,
simultaneous edges, extra or missing edges, wrong initial zeros, unequal
shared reads, failure to hold D, either parity failure, no common timing
fit, insufficient idle or a cut-off frame (including ending high on any
wire). Never skip a damaged group.

## Example

For `{"a":83,"b":2,"s":1}`, a = 1010011 and b = 010 in binary.
A has 4 + 1 ones before parity, so pA = 1. B has 1 + 1, so pB = 0.
Times below are nominal us from frame start. All wires start low.

    A rises    0  12  24  36  48  60  72  84  96 108
    A falls    6  18  30  42  54  66  78  90 102 114
    B rises    1  21  41  61  81 101
    B falls   11  31  51  71  91 111
    D rises   11.6  35.6  59.6  83.6 107.6
    D falls   20.6  47.6  71.6 100.6 115

Keep all wires low from 115 until at least 160 us.
