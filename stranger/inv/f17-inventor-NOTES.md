# f17 (ratio coding): inventor's notes

Two protocols. Both carry values only in the ratio of two durations, and both
accept any rate in a range of 1:4. The rate can also change between symbols,
because every symbol has its own reference and no calibration is held
between symbols. They differ in what the two durations are:

- f17a SEESAW, one wire: the two durations are the two runs of the same
  wire (LOW, then HIGH) of one cell. The value is the log-spaced class of
  HIGH/LOW.
- f17b NOTCH, two wires: the reference is a whole slot cut by FRAME edges,
  and the measured duration is from the slot start to the one MARK edge in
  that slot. The value is the fraction d/T (1/5 .. 4/5).

## f17a SEESAW

Nearest known protocols, and how SEESAW differs:
- PWM / duty-cycle bit codes (LED-strip one-wire codes, Dallas 1-Wire slots,
  NEC-style IR pulse-distance). These use a fixed bit period or an absolute
  mark and space, with 1 bit per period. In SEESAW the cell period is not
  fixed (4 or 7 units), nothing is absolute, and a cell carries 2 bits as
  one of four ratio classes spaced geometrically (1/3, 3/4, 4/3, 3). The
  classes are symmetric about 1 in log space. Low runs come before high
  runs, so the header high pulse closes the first cell's reference.
- SENT (SAE J2716). It sends a calibration pulse, then nibbles as absolute
  tick counts measured against that calibration. SEESAW has no calibration
  pulse, and each cell is measured only against itself.
- EPC Gen2 PIE. A Tari reference sets the length of the interval, and the
  value is 1 bit. SEESAW has no reference symbol, and it uses 4 ratio classes.
- Analog ratiometric PWM sensors. They carry a continuous duty cycle.
  SEESAW carries discrete classes with dead bands, plus framing and a check.

The check (seed 0xA5, rotate left 1, XOR each byte) is a simple choice made
for this protocol and is not taken from a standard.

## f17b NOTCH

Nearest known protocols, and how NOTCH differs:
- PPM (for example IrDA 4-PPM): 2 bits as one of four absolute chip
  positions inside a fixed-length symbol, on one wire. In NOTCH the symbol
  boundaries are on a separate wire (FRAME), each slot may be any length
  from 5 to 20 us independently, and the position is read as a fraction of
  the measured slot, so no clock is recovered.
- Data/strobe (IEEE 1355 / SpaceWire DS). It has two wires and exactly one
  of them toggles per bit, with 1 bit per bit time. In NOTCH both wires
  toggle in every slot, and the information is the timing ratio between
  them, not which wire toggled.
- SPI or other clock + data schemes. Those sample levels at clock edges. In
  NOTCH the level of MARK means nothing (it only alternates); only where its
  edge falls, as a fraction of the slot, carries data.
- SENT and PIE, as above: they use absolute durations or a calibration
  symbol. NOTCH has neither.

The message has a 4-bit addr, a 4-bit length N, and N bytes. The check is
x = 7x + v + 1 (mod 256) per 2-bit symbol. Multiplying by 7 is invertible
mod 256, so any single wrong symbol always changes the check.

## Design decisions

- Every acceptance rule is an integer inequality on sample counts. Edges and
  runs are defined from samples exactly. This lets a second decoder written
  from SPEC.md agree on every damaged capture. Off-by-one boundaries are
  stated with explicit <= or <.
- RATE_TOL is stated as 5 %, but neither receiver measures the rate. Only
  ratios and wide fixed bounds (40..999 samples per run for SEESAW,
  240..1040 per slot for NOTCH) are checked. As a result, the "scale_out"
  perturbation (±12.5 %) is accepted by design, with the correct messages.
  In my agreement runs it was the only kind of damage that was accepted.
- Gaps use a fixed length (>= 1000 low samples for SEESAW, > 1040 FRAME-low
  samples for NOTCH), not a ratio. A ratio-relative gap would force a
  decoder to keep rate state, and would make damaged captures harder for
  two decoders to agree on. The encoders leave at least 25 us (SEESAW) or
  32 us (NOTCH) between messages, and at least 20 us / 24 us at the end.
- Jitter budget: ±2 samples per edge plus rounding, so ±5 samples per run.
  At the smallest unit (SEESAW u = 50 samples, NOTCH T = 250 samples) the
  worst ratio is still well inside its window. The SEESAW windows are the
  nominal ratio ×/÷ 1.25. The NOTCH windows are ±0.06 T, and the worst case
  is about ±9 samples against ±15 allowed.
- Corners: nominal; fast (smallest unit, alternating worst-case jitter,
  shortest gaps); slow (largest unit, opposite jitter); wander (the unit
  alternates between the two extremes from cell to cell or slot to slot,
  which shows that per-symbol rate freedom works).
- On an error the decoders keep parsing, but they stop at a "cut off".
  Only accept or reject, and the messages of an accepted capture, have to
  agree, so recovery after an error is deliberately left unspecified.

## Unsure

- Whether a reviewer will consider SEESAW too close to "multi-level PWM".
  What I think distinguishes it is the ratio-only decision with no period
  and no calibration, the log-symmetric classes, and freedom of rate per
  cell.
- A truncation that falls exactly at a SEESAW message boundary, followed by
  idle, looks like a complete message, and correctly so. A truncation
  inside a message is caught by the cell-count rule (a multiple of 4) or by
  the check. A cut that happens to land on a byte boundary is caught only
  by the 8-bit check (1/256 chance it passes). NOTCH has the count field as
  well.
- I wrote a second decoder for each protocol from its SPEC.md alone (in
  .tmp/scratch, not handed in). It agreed with ref.py on all 82 / 85
  agreement cases.
