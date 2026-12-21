# Task g04: RECEIVE the protocol "Threaded Scan"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to **receive** this protocol: firmware that listens to a
sender on input pins and hands the host the messages.

## Chip and pins

- Chip clock 50 MHz; the signal is sampled once per clock.
- Wire k of the spec arrives on `ui_in[k]` (chip input pin 8 + k): wire 0 (DATA) on ui_in[0].
  The chip only listens.
- The sender's timing varies inside the spec's tolerances: the overall
  rate, each edge's jitter and every gap the spec lets a sender choose are
  drawn at random within those limits. Every wire shows its idle level
  before the first message and after the last.

## Host

`handin.py` defines `async setup(bench)` and `async receive(bench, info)`.

- `setup(bench)`: load and start your firmware (the wires are idle; at
  most 2,000,000 clocks).
- The signal starts 2,000 clocks after `setup()` returns and plays, one
  sample per clock, while `receive()` runs. `info` is
  `{"clocks": n, "messages": k}`: the signal's length and the number of
  messages, nothing else. `receive()` returns the k messages, in order, as
  a list in the JSON form of the spec's "Message" section, at most
  2,000,000 clocks after the signal ends.
- While `receive()` runs, with W = the sum over the messages of
  ceil(payload bits / 8) + 4: at most 4 W + 64 host reads (every read
  counts, status polls too) and at most W + 16 host writes; no read of
  PIN_IN; no write to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR, PIN_LATE or an
  engine's PINMAP or PINCFG.
- Finding edges, recovering bits and timing, framing and checks happen in
  the firmware. The host only collects words and arranges them into the
  message's fields; decoding on the host makes the hand-in "pass with host
  help", which is not a pass.
- The bench API is in `sw/pemu/bench.py` and `sw/pemu/hostapi.py`.

## Judging

A test of 8 to 16 messages that you do not know, drawn over the spec's
whole range, sent with timing you do not know (inside the tolerances).
Your hand-in passes only if `receive()` returns exactly those messages, in
order, under the host rule. It is then rerun on the chip's RTL with every
host access over SPI (about 220 clocks each), the pins compared with the
model on every clock.

## The protocol

### Threaded Scan: an ID-sorted table linked in visit order

## Wires

Wire 0 is DATA, idle high, driven by the sender only. A capture has N
integer samples 0 or 1 every 20 ns. Time t in ticks means the boundary
just before sample t (indices 0..N-1). Assume idle before sample 0.
A change at sample 0 counts as an edge.

## Message

One JSON array `[[id0,r0],[id1,r1],[id2,r2],[id3,r3]]` in visit order.
IDs are a permutation of integers 0..3. Readings are integers 0..63 and
may repeat. Count 32 payload bits (four 2-bit IDs and four 6-bit readings,
including the constrained ID fields). The first visit matters.

## Signalling

One nominal cell is 4 µs (200 ticks). Each 8N1 character consists of one
low start cell, eight data cells in order bit 0 through bit 7, then one
high stop cell. Hold each level for its cell. Only changes make edges.
In every byte the two ID bits go first, then six value bits, each LSB first.

## Framing

Send five contiguous characters starting at 0, 40, 80, 120 and 160 µs.
There is no preamble, stuffing or extra cell between characters. The last
stop ends at 200 µs. Require 40 µs high after it, giving a minimum period
P = 12000 ticks. Extra idle is allowed after this period.

* Header byte = `id0 + 4*(r0 XOR r1 XOR r2 XOR r3)`, bitwise XOR, no seed.
* Send record bytes for stations 0, 1, 2, 3 in that fixed order. For visit
  i set `record[id[i]] = id[(i+1) mod 4] + 4*r[i]`. Thus the low two
  bits name the **next** station. The record's position names its owner.

Start at the header's low two bits (head). Four times, reject if the
current ID was already visited, append `[current ID,record[current ID] >> 2]`,
then move to `record[current ID] & 3`. Require that the resulting ID is
the head and that XOR of the four appended readings equals `header >> 2`.
Return the four pairs as appended, without rotating or sorting them.

## Timing tolerance

Use ticks throughout. Split the chronological edge list before each edge
at least 2000 ticks after the preceding edge. Each resulting group
must be one whole frame. This split is unambiguous for legal signals.

Place the group's first edge at cell 0. For each following edge advance
by `floor((d+100)/200)` cells for observed spacing d ticks from its
previous edge. Require positive advances and cell indices 0..49. Local
nominal tick x is 200 times the cell index. Toggle from idle at each
placed edge, holding elsewhere. Check all five characters and end high.

Choose one real duration scale s for the entire capture, 0.98 ≤ s ≤ 1.02
(RATE_TOL = 0.02). Each frame has a real start b. For every observed
edge at t with local nominal tick x require `|t - (b + s*x)| ≤ 2`
(independent ±40 ns jitter). No further rounding allowance. The first b
is unrestricted. Each later b must be at least `previous b + s*P`.
Require `N ≥ last b + s*P`, including the final idle. Accept timing iff
such choices exist. No minimum leading idle or limit on extra idle.

For an exact test take the maximum of 0.98 and `(t2-t1-4)/(x2-x1)` over
all within-frame pairs with x2 > x1 in all frames. Use this s,
rejecting above 1.02. In order, take each b as the maximum of all its
`t-2-s*x` and, if present, the previous b plus s*P. Check all inequalities
above exactly (e.g. by cross multiplication). Larger s cannot help since
the remaining constraints are upper bounds on s.

## Errors

Reject the capture for any invalid sample, missing or extra edge relative
to the reconstructed frame, bad start, stop, idle, timing or check, or
incomplete frame. Report one fatal error and no messages, without resync.
Otherwise return all messages in order and no errors. Empty or all-idle
captures are valid with no messages. Judge only the observed signal, even
if damage leaves another legal sequence.

## Example

`[[2,17],[0,5],[3,63],[1,32]]` gives XOR 17 ^ 5 ^ 63 ^ 32 = 11 decimal.
Head 2 gives header 46. Records in ID order are 23, 130, 68, 253 decimal,
linking 0→3, 1→2, 2→0, 3→1. Walking from 2 gives 2→0→3→1→2.
Bytes in hex are 2E 17 82 44 FD. All nominal edges in µs from first start,
alternating fall then rise, are below. Stay high through 240 µs.

      0   8  20  24  28  36
     40  44  56  60  64  76
     80  88  92 112
    120 132 136 148 152 156
    160 164 168 172
