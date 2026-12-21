# Even Halves: a 16-bit word balanced in two stages

## Wires

Wire 0 is CLK, idle 0. Wire 1 is DATA, idle 0. The sender drives both.
One sample every 20 ns, with wire k in bit k. An edge time is the index
of the first sample at the new level. Indices start at 0.

## Message

One JSON integer from 0 through 65535 inclusive (16 payload bits).
Write it as 16 bits including leading zeros. All fields, bytes and prefixes
are read most significant bit first. Weight means number of ones.

## Signalling

A frame has 30 cells of 4 us each. For cell i = 0 through 29, set DATA to
its bit at 4i us. Raise CLK at 4i+1 us and lower it at 4i+3 us. Read DATA
at each rising edge. Set DATA to 0 at 120 us. A set to the current level
produces no edge. Both lines then idle for 40 us, even on the last frame.
Consecutive frames start 160 us apart. Times here are relative to frame start.

## Framing

1. Find the smallest a in 0..15 for which complementing the first a bits
   of the original word gives weight 8. Make that change once.
2. Split the result into high and low bytes H and L. Find the smallest b
   in 0..7 for which exchanging the first b bits of H with the first b
   bits of L, preserving order, gives weight 4 in each. Make that exchange.
   In both searches zero means no change. Try candidates from the same
   input to that stage. A solution always exists since the weights move
   by at most one per step and a full prefix mirrors the starting weight.
3. Write a in four bits then b in three. Replace each 0 by 01 and each
   1 by 10, in that order on the wire. These 14 cells are the header.
   Follow with the resulting high byte then low byte, eight raw cells each.

Read consecutive groups of 30 rises starting at the first. Check all seven
pairs and both body weights. Decode a,b, exchange back using b, concatenate
and complement back using a. Repeat steps 1–3 on this recovered word and
require the entire received frame to match, including the earliest lengths.

## Timing tolerance

RATE_TOL = 0.02. All times scale together by 0.98..1.02. Each edge may
also move independently by ±40 ns (2 samples). Use this exact receiver test,
which allows independent interval variation and requires no common rate fit.

Rebuild the nominal edge list from the sampled bits using Signalling, merging
both wires in time order across all frames. Ignore leading idle length.
Require precisely the same sequence of wire changes and directions, with
no simultaneous changes. For each consecutive pair of edges, even across
frames, let d be their nominal separation in samples. Accept an observed
separation from d - d/50 - 4 through d + d/50 + 4 inclusive. For clarity,

| d | minimum | maximum |
|---|---|---|
| 50 | 45 | 55 |
| 100 | 94 | 106 |
| 2000 | 1956 | 2044 |
| 2050 | 2005 | 2095 |
| 2100 | 2054 | 2146 |

For capture length N and final edge index t, require N-t at least 1956
if the final edge is DATA returning low, or 2005 if it is CLK falling
(DATA already low). Extra trailing idle is unlimited.

## Errors

Empty or entirely idle captures give no messages and no error. Otherwise
require at least one initial idle sample, only sample values 0..3 and at
least one complete frame. Reject the whole capture on the first violation
of any rule, including partial groups, missing or extra edges, timing or
tail failure, illegal pairs, bad weights or nonminimal lengths. Report an
error and no messages. Never skip edges or resynchronize. A changed capture
satisfying all rules yields its decoded words in order without error.

## Example

For 4660 (hex 1234) weights at a = 0,1,2,3 are 5,6,7,8. This gives F2 34
(weights 5,3). Exchanging the leading 1 and 0 gives 72 B4 (4,4), so b = 1.
Header source 0011 001 gives 01011010010110, followed by 01110010 10110100.
Undoing b gives F2 34 and undoing a gives 12 34, with the same first hits.
For this word a = 5 also gives weight 8 (EA 34), and at a = 3 the choice
b = 6 also balances both bytes (36 F0). Reject both later choices even
with their corresponding headers and balanced bodies.
Nominal CLK rises at 1+4i and falls at 3+4i us for i = 0..29. DATA toggles
starting upward at these times in us relative to the same frame start
`4 8 12 20 24 28 36 40 44 52 60 72 80 84 88 92 96 104 108 112`.
Both wires stay low from the fall at 119 us through the gap ending at 160 us.
