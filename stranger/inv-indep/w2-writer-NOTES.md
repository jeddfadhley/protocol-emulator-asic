# Design notes for g03 and g04

I kept both planned mechanisms, bit times and character schedules. The
briefs left the field packing, capture boundaries and tolerance model open.
The comparisons below use the exclusions and my existing knowledge. I
could compare with the earlier briefs only, since their specs are unavailable.

## g03 · Shingle Ring

The closest building blocks are UART 8N1 and parallel serial links carrying
striped or redundant traffic. Ordinary UART defines one character stream.
Striping distributes successive units across lanes. Redundant buses such
as the two channels of FlexRay can carry copies of a frame. Here both lanes
carry different, overlapping views of **one** value. Each carries all four
nibbles, in a different order. The half-bit stagger fixes how the streams
interleave, and every byte shares a nibble with each neighbor in a closed
ring. Even two individually perfect UART streams can fail the phase test
or any of the four joins. No bit is identified by which wire changes.
There is no separate checksum, and a mismatch gives no basis to pick a
correct copy.

I used an ordered array so the first LEFT start anchors A. Placing the
first nibble in bits 0..3 preserves both "first nibble first" and ordinary
LSB-first UART. A wire starts again after 44 µs, leaving one high bit
in addition to its stop. The last RIGHT stop ends at 66 + 40 = 106 µs.
The schedule thus specifies the otherwise easy-to-miss idle on LEFT too.

The 16 tests cover every value in each position. Constant 0 and 15 stress
long holds, constant 5 changes level at every cell boundary within a
character, and opposite one-hot walks expose order errors. The
remaining columns are independently shuffled. Broken senders complement
the closing copy of A, round the RIGHT phase up by half a bit, omit the
extra high bit on each lane, or omit the closing character entirely.

## g04 · Threaded Scan

UART supplies the characters. Modbus RTU is a close framing comparison
because it uses silent intervals and can return readings in register order.
It uses an address, function and CRC and does not encode a visit order in
successor fields. Token Ring passes access among live stations. Here a
single transmitter serializes a **description** of a tour. The four table
positions identify the owners and the four links plus the head reconstruct
the ordered payload. The XOR is ordinary bitwise XOR. Even without it, a
receiver has to traverse the table and detect early repeats and a wrong
return link. A permutation of links can still form two disjoint cycles.

I used [ID, reading] pairs to keep each observation together during
reordering. Both byte types put the ID first so the same split extracts
head or successor and XOR or reading. ID 0 is ordinary, with no reserved
end marker. A changed head on a valid cycle simply rotates the message.
Equal readings are legal, and offsetting bit errors can preserve XOR.
The 32-bit count charges all host fields conservatively. There are only
24 possible ID orders, so 29 bits suffice with a permutation index.

Each test includes all six directed cycles, multiple heads for the same
cycle, zero and full-scale readings, repeats, single bits and random
values. The broken signals include a wrong XOR seed, two disjoint pairs,
a fourth link to the second visit, and two stop cells between bytes.

## Timing and errors in both specs

I treated the stated 40 µs as required idle, allowing extra silence for
an unscheduled next message. Extra silence carries no information. The
capture must include the last required gap. There is no edge announcing
a stop that merges into idle, so the test uses the earliest feasible end
of the complete frame. A cut or substitution leaving another legal trace
is indistinguishable from sending that trace. I chose one fatal error and
no partial output to avoid guessing a resynchronization point.

One duration scale covers both wires and all frames. I chose the envelope
limits of ±2% and ±2 ticks per edge. A free frame origin lets the first
edge jitter as well. The random encoder draws a scale in millionths,
random leading idle, 0..2000 extra nominal ticks between frames and each
integer edge inside its exact window. The corners alternate opposite
jitter extremes with minimum gaps to test short and long runs together.

* The shortest same-wire interval is at least 200 × 0.98 − 4 = 192 ticks.
  In g03 the two grids differ by half a cell, giving at least 94 ticks
  across wires. These margins exceed 500 ns and 200 ns respectively.
* On either wire a legal internal run between edges spans at most ten
  cells. Its error is at most 44 ticks, so rounding uniquely recovers
  the cell count. On the merged timeline the longest internal edge
  spacing is at most 1800 × 1.02 + 4 = 1840 ticks. The last possible
  transition is at the start of the last stop. The next frame is at
  least 2200 × 0.98 − 4 = 2152 ticks away. This leaves room for the
  2000-tick split even with maximum drift and opposing jitter.
* Each edge constrains the frame origin to [t−2−sx, t+2−sx]. Comparing
  lower and upper endpoints within a frame gives the pairwise lower
  bounds in the specs and corresponding upper bounds. Propagating an
  earlier frame's lower endpoint forward by whole periods adds only upper
  bounds on scale, since P exceeds every local edge offset. The end of
  capture also gives only upper bounds. Thus the smallest candidate scale
  and earliest possible starts decide feasibility using integer arithmetic.
