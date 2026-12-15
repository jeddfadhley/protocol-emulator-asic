# f15 (edge direction) — inventor's notes

Two protocols: f15a TURNSTILE (one wire) and f15b STAIRWALK (two wires).
Both were designed so the receiver reads meaning from the *direction* of an
edge (rise or fall) and from the *spacing* of edges, never from "the level at
a sampling instant". Neither needs a clock grid: no bit cells, no sampling points.

## f15a TURNSTILE

One wire, idle low. After a START rise, every edge is either a DATA edge
(preceded by 2U or 3U, U = 1 us) or a TURN edge (preceded by 1U). A data edge
carries 2 bits: its direction (rise = 1) and the interval before it (3U = 1).
A turn edge exists only so that the next data edge can repeat the previous
direction. A closing fall (1U) returns the line low if needed. Check byte: rotate-left-xor, seed 0x5A.

Nearest known protocols and how it differs:
- Manchester / biphase-L (IEEE 802.3 10BASE-T): also "direction of an edge = bit" with
  extra edges to allow repeats. But Manchester has a fixed bit cell, data edges
  at fixed mid-cell points, 1 bit per data edge, and the extra edges are told apart only by
  the cell grid. TURNSTILE has no grid: data edges are 2U or 3U after the
  previous edge, that spacing is a *second* data bit, and turn edges are told
  apart by their own short spacing. Symbol time varies from 2U to 4U.
- Biphase-mark / FM0, Miller, differential Manchester: meaning is presence or
  absence of a transition in a cell, not its direction; all are cell-based.
- Pulse-interval / pulse-position codes (PIE as in RFID, PPM, IR remote
  pulse-distance codes): data in the spacing between edges (or between pulses
  of one polarity) only; direction carries nothing. TURNSTILE combines spacing
  with direction in one quaternary symbol per edge, and its "turn" edges are a
  separate, short, data-less class.
- PWM / duty-cycle codes (WS2812-style, 1-Wire slots): data in the length of
  a high time inside a fixed period. Not the case here.

## f15b STAIRWALK

Two wires seen as one 3-step staircase (height = number of wires high). Rest
is height 1 (wires opposite). Each symbol is an excursion: an outbound edge UP
or DOWN (the wire able to make it is forced), then a return edge either on the
same wire (pulse) or the other (cross). 2 bits: direction and path. Long-dwell
excursions OPEN (up pulse) and CLOSE (down, path chosen to restore the rest levels) a message.
Which wire is high at rest is not assumed: the receiver takes it from the
capture, so swapped wires decode the same (deliberate: "decodable without
knowing the line's starting level"). Check byte: (17N + sum k*b_k) mod 256.

Nearest known protocols and how it differs:
- Data-Strobe (IEEE 1355 / SpaceWire) and LEDR / two-phase dual-rail:
  exactly one wire toggles per bit and the bit is the *level* of the data
  wire. STAIRWALK toggles two edges per symbol, the meaning is the direction
  of the first edge and whether the second is on the same wire; levels per se mean nothing.
- Quadrature (A/B incremental encoder) signals: any two-wire edge sequence can
  be described as Gray steps, and a CROSS is two steps the same way, a PULSE a
  step and back. But a quadrature line carries a position count, not framed data;
  STAIRWALK uses the step-and-return shape (pulse vs cross) as an information
  bit and frames with long dwells. I judged this a different protocol, not a
  renamed one, but it is the comparison a reviewer is most likely to make.
- Wiegand (pulses on D0 or D1): presence of a pulse on one of two wires, idle
  both high; no direction meaning, no crossing returns.
- AMI / bipolar codes (3 levels on one pair): data in presence of a mark with
  alternating polarity; STAIRWALK's height is a byproduct of two binary wires
  and direction is the data, not a violation-checked alternation.

## How the two differ in substance

TURNSTILE: one wire, variable symbol duration, the second bit is in the
*spacing*, data/turn edges are distinguished by spacing. STAIRWALK: two
wires, fixed cadence (spacing only frames the message), the second bit is in
the *topology* of the return edge (same wire or other wire), framing by dwell length.
Different checks as well (rotate-xor vs weighted sum).

## Design decisions

- Absolute timing with fixed integer windows (in 20 ns samples), not rate
  estimation: two independent receivers then agree exactly on every damaged
  capture, including scaled ones. Windows: nominal x (1 +- 3 %) + 4 samples of
  edge-to-edge jitter + 1 sample of quantisation, rounded outward a little
  (T 42..58, A 90..110, B 138..162; gap >= 400; senders use >= 800).
- Edge time = index of first sample with the new level; intervals are exact
  integer differences. Every rule is a pass/fail condition, so ordering of
  checks does not matter for accept/reject.
- A capture is "cut off" if fewer than 400 samples follow the last edge.
- Message JSON = list of 1..15 bytes (max 120 payload bits); one check byte.
- STAIRWALK: both wires changing in the same sample is an error (the
  direction of the step would be undefined). The rest state comes from the
  first sample; each message must end at it.
- TURNSTILE keeps a fixed idle (low) and rejects a capture starting high:
  its data edge meaning is absolute direction, which needs no knowledge of
  the starting level to read, but the START edge must be a rise.

## Unsure

- Whether a reviewer will call STAIRWALK a quadrature variant (see above).
- Damaged copies scaled by 2.5 x RATE_TOL are sometimes *accepted* (when the
  random-timing capture was already off-rate the other way, the net error
  lands inside the windows). That is consistent with the spec windows, so two
  spec-following receivers agree; I preferred exact windows to a rate check.
- STAIRWALK accepts wires-swapped captures by design; a strict implementer
  might expect rejection, so the spec says it explicitly.

Scratch files (dmg.py, example.py, agree.py, stress.py, dec2_a.py, dec2_b.py)
are in scratch/: second decoders written from each SPEC.md alone and a stress
run; 0 disagreements over the agreement set and 960 extra damaged captures.
