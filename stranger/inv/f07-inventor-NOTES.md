# f07 notes: two clockless two-wire protocols

Both protocols are transition-signalled: no wire is a clock, and what counts is
which wire(s) changed and in what order, not the levels and not the timing.
Timing appears only as limits (a minimum spacing between changes, a silence that
ends a frame, and in TRITOGGLE how close two edges must be to count as
simultaneous), because the envelope asks for tolerances and timing errors.

## f07a TRITOGGLE: ternary toggle events, 3 bits per 2 events

Each event toggles P, Q, or **both at once**: a trit. Two trits (9 values) carry
3 bits (values 0..7). The ninth value, (both, both), is the end mark, which data
can never produce at a pair boundary. One "homing" event after the end mark puts
both wires back to 0; it is only there when needed, and the receiver can tell
whether it is needed from the wire levels. CRC-8 (poly 0x31) over the bytes.

Nearest known protocols and how it differs:
- Two-phase dual-rail / "transition signalling" (toggle wire 0 for a 0, wire 1
  for a 1) and Wiegand (pulse on D0 or D1): binary, one wire per event, never
  both. TRITOGGLE's simultaneous toggle of both wires is a third symbol, so it is
  ternary and packs bits in 3-bit groups into trit pairs.
- Data-strobe encoding (IEEE 1355 / SpaceWire DS) and LEDR: exactly one wire
  changes per bit, and the bit is read from the data wire's level. In TRITOGGLE
  levels carry no data and one or two wires change per symbol.
- LETS / 1-of-N transition codes: they use more than two wires and one
  transition per symbol. TRITOGGLE stays on two wires and gets the third symbol
  from simultaneous changes (accepting a 400 ns skew window).
- MIPI C-PHY (3-phase symbols on three wires, with a clock folded in): a
  different family (three wires, three levels, a symbol on every unit interval).
- 3b2t-style packings exist in multi-level PAM line codes (e.g. 3 bits on two
  ternary symbols), but those are level codes with a clock, not toggle events.
  Here the packing is applied to change events, and the unused ninth code is the
  frame delimiter.

Decisions:
- A "both" event allows skew up to 20 samples (400 ns). The sender's skew comes
  only from jitter (at most 80 ns), so the margin is 320 ns (>= 200 ns). Two
  edges on different wires 21..39 samples apart are an error (they would be two
  events closer than the 40-sample minimum), so there is no grey zone.
- Event spacing is free between 1.2 and 3.0 us and may change at every event:
  the receiver does not recover any rate. Accept window 0.8-4.0 us, frame end
  > 4 us, frames >= 10 us apart (sender uses 20-40 us). RATE_TOL 5 %.
- An event's time is that of its first edge; the minimum spacing is measured
  start to start. Grouping edges into events is a greedy scan, written out
  exactly, so that two decoders group damaged signals the same way.
- Padding: 0..2 zero bits to reach a multiple of 3; the receiver recomputes
  the byte count as floor(3K/8) and rejects a remainder over 2.
- Messages are 1-16 bytes (8-128 payload bits). Empty messages are not allowed;
  the minimum frame therefore has 2 bytes (data + CRC).

## f07b SEESAW: alternating bursts, burst length is a base-4 digit

The wires take turns. Each turn is a burst of 1-4 toggles on one wire; the
count minus 1 is a base-4 digit. The change of wire separates digits, so inside
a frame nothing depends on time except a minimum spacing. A burst of 5 or 6
toggles is the end; two such end bursts (one per wire, parity chosen so each
wire ends at 0) close the frame. The first burst is always on wire A.
Message: 4-bit tag + 0-14 data bytes; CRC-8 (poly 0x1D, init 0xFF) over tag and
data.

Nearest known protocols and how it differs:
- Pulse dialling / pulse-count signalling: digits as numbers of pulses, but on
  one line, separated by pauses (timing). SEESAW separates digits by switching
  wire, not by time, so a digit boundary is delay-insensitive.
- Two-phase dual-rail transition signalling and Wiegand: one event per bit, the
  wire chosen by the bit value. In SEESAW the wire carries no value at all; it
  alternates by rule, and the value is the burst length. (Written as a sequence
  of wire names, SEESAW is a run-length code: runs of length 1-4 are digits,
  runs of 5-6 are the end. I know no published two-wire link that does this.)
- Data-strobe / LEDR: exactly one transition per bit and bit from the data
  wire's level; SEESAW uses 1-4 transitions per 2 bits and ignores levels
  except to check the wires end at 0.
- Quadrature (A/B) encoders: two wires changing one at a time, but they convey
  a direction per step, not counted bursts.
- TRITOGGLE (f07a): fixed-size ternary events with simultaneous changes and a
  homing event; SEESAW never changes both wires at once (that is an error), uses
  variable-length symbols, and its end marker is a long burst. They differ in
  symbol alphabet, delimiting and end-of-frame mechanism, not just constants.

Decisions:
- Every edge is 1.0 us after the previous one (nominal); RATE_TOL 3 %. The
  receiver accepts 0.6-3.0 us between consecutive edges; > 3 us ends a frame;
  frames must be >= 10 us apart (sender uses 20-50 us).
- Two edges in the same sample (or < 30 samples apart) are an error, so the
  order of edges, and so the bursts, are always well defined in a valid capture.
- Two end bursts rather than one, so both wires return to idle at the end of
  every frame (needed because a frame may be the last one). The lengths (5 if
  the wire is at 1, 6 if at 0) are fully determined, so they also act as a
  check on the burst parity.
- The first burst must be on wire A: this catches crossed wires directly.

## Unsure of / judgement calls

- Whether the reviewer will see SEESAW as "two-phase dual-rail plus a run-length
  line code". I think the mapping (value = run length, wire = turn) is a
  substantive difference: no bit is ever bound to a wire.
- Whether a 400 ns skew window for TRITOGGLE's "both" event counts as
  delay-insensitive enough for the family. The family text says "one or both
  wires", so simultaneous changes are allowed; the window is needed for any
  physical receiver.
- Both decoders return no message for a frame with an error and still report
  the error; the capture is then invalid. Only accept/reject and the accepted
  messages are compared, so this choice does not affect agreement.
- The wide timing windows mean many damaged copies with stretched runs or a
  scaled rate are still valid if the edge order is intact. That is intended
  (clockless), and both decoders agree on it.
- I wrote an independent second decoder for each protocol from its SPEC.md
  alone (scratch/dec2_a.py, scratch/dec2_b.py) and ran the organiser's
  agreement() from kit/invcommon.py: AGREE, 0 failures, for both.
