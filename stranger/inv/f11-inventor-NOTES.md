# f11 (announced rate): inventor's notes

Two protocols, both standard-library Python references in `f11a/ref.py` and
`f11b/ref.py`; both pass `python3 kit/selftest.py`. Written without
consulting anything outside this directory; "nearest known protocols" below
is from memory.

## f11a STAIRCASE-RUNS (1 wire)

Idle-low line. An 8-4-2-2 unit "staircase" (high, low, high, low; 16 U)
announces the unit U (40..160 samples, chosen per message). After it, every
run of either level is one base-4 digit, (v+2) U long; a 6 U high end pulse
closes the message. Digits: N-1 (2 digits), data bytes (4 digits each), a
CRC-8/0x07 over [N-1, data].

Nearest known protocols and how it differs:
- SAE J2716 SENT: a calibration pulse sets the tick, then nibbles are coded
  as falling-edge-to-falling-edge periods of 12..27 ticks with a fixed low
  pulse. STAIRCASE-RUNS has no fixed-width pulse: *every run of both levels*
  carries a digit (2 bits per edge), the training is a four-run geometric
  staircase whose sum (not a single pulse) is the reference, and there is a
  length prefix, a fixed end pulse and a CRC-8 instead of SENT's status nibble,
  CRC-4 and pause pulse.
- LIN (break + 0x55 sync for auto-baud, then UART): LIN data is NRZ UART
  bits with start/stop; here there are no bit cells at all, only run lengths.
- Consumer IR (NEC/RC-5 style): fixed absolute timings, information in
  one level's width or in Manchester cells; no learned unit.
- RLL disk codes / pulse-interval modulation: these constrain run lengths
  of a clocked bit stream; here a run is a symbol by itself, and the
  clock is learned from the staircase each message.

## f11b SKEW-PAIR (2 wires)

Both wires idle high. A quadrature "announce" (A falls, B falls, A rises,
B rises, 4 U apart; 12 U) gives U (50..150 samples). Then cells every 6 U:
in each cell both wires toggle exactly once; which wire toggles first
(1 bit) and the lag of the other wire, 1..4 U (2 bits), carry 3 bits. Even
cell count so both wires return high. Bit stream: N (4 bits), data, CRC-8
(poly 0x31, init 0xFF) over [N, data], zero padding.

Nearest known protocols and how it differs:
- Data-strobe encoding (IEEE 1355 / SpaceWire DS): exactly one of two wires
  toggles per bit and timing carries nothing. In SKEW-PAIR both wires toggle
  in every cell and the information is in *which wire leads and by how many
  learned units* - an inter-wire delay code; it cannot be decoded without
  the learned unit.
- Quadrature encoder signals: the announce looks like one quadrature cycle,
  but quadrature only carries direction/count, not data.
- MIPI C-PHY (3-wire transition coding): symbols are state transitions
  sampled at one instant; no lag-time coding, no rate training.
- Pulse-position modulation: PPM places one pulse in a slot on one wire;
  here the "position" is the skew between two wires and the cell anchor
  is the lead edge itself, so every cell re-synchronises.

f11a vs f11b in substance: one wire versus two; the symbol is a run
length on one wire versus the order and skew of edges on two wires; a
staircase whose summed length gives the unit versus a two-wire quadrature
announce; f11b has fixed-period cells anchored on lead edges, f11a has no
cells at all.

## Design decisions (and why)

- Every receiver decision is an integer inequality on sample counts
  (`|64n - 4kS| <= S`, `|48d - 4kS| <= S`) with S measured from fixed
  training edges, so that two decoders written from the spec make the same
  call on any damaged capture, with no rounding to disagree about. The window
  is +-U/4. Worst error inside tolerance is about 6-8 samples, against a
  window of at least 9.7 (f11a) or 12.1 (f11b) samples.
- The rate range is checked on S with widened integer bounds (600..2700,
  570..1870) that cover the nominal range, +-3 % rate and +-2-sample jitter.
- Because the rate is learned, a whole capture scaled by +-7.5 % is usually
  still valid (a different but allowed rate). This is intended; only
  messages pushed outside the S bounds are rejected.
- Gaps: an absolute >= 1000 samples (20 us) between messages, measured edge
  to edge. No requirement before the first message (the capture only has
  to start at idle level).
- Structure is length-driven: the receiver always knows how many runs or
  cells remain, so "cut off" is simply "edges ran out". A capture is
  valid only if every edge belongs to a well-formed message.
- After the first error a receiver may stop; the spec only fixes *whether*
  the capture is valid and, if valid, the messages.
- f11b ordering of simultaneous edges on two wires (wire A first) is fixed
  in the spec so damaged captures with coincident edges decode the same way.
- Payload limits: f11a 1..16 bytes (128 bits); f11b 0..15 bytes (120 bits),
  as its 4-bit count field holds 0..15.
- JSON forms deliberately differ: f11a a bare list, f11b `{"data": [...]}`.

## Unsure

- Whether a reviewer considers f11a too close to SENT, as both code values
  as durations in a learned tick. I think the both-level digit runs, the
  staircase reference and the framing make it a different protocol, but it
  is the closest call.
- "Nominal" corner: an announced-rate protocol has no single nominal rate;
  I used the mid-range unit (80 / 100 samples) with no jitter and 40 us gaps.
- Sender jitter is modelled as +-2 samples per edge (the envelope's
  minimum); the receiver windows tolerate about twice that.
- I checked agreement with a second decoder of my own written from each
  SPEC.md (in `scratch/`), using the kit's agreement check plus a fuzz of
  stacked damage. It is not a truly independent reader.
