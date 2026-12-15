# Examiner notes: stepper_motor (Round 5)

## Spec
STEP/DIR has no standards-body spec; it is defined by driver datasheets. I use
the TI DRV8825 datasheet, SLVSA73F (from memory, no network):
- 7.6 Timing Requirements: f_STEP max 250 kHz; t_WH(STEP) min 1.9 us;
  t_WL(STEP) min 1.9 us; t_SU(STEP) (DIR/MODE setup to STEP rising) min 650 ns;
  t_H(STEP) (DIR/MODE hold after STEP rising) min 650 ns. Plus the timing figure.
- 8.3 Feature Description: one microstep per STEP rising edge; DIR level
  selects the direction.
Not sure: the exact section numbers differ between revisions of the datasheet
(older revisions call the table "Timing Requirements" under section 6/7). The
values are the well-known DRV8825 ones. DRV8825 was chosen because it is the
most common STEP/DIR driver (RepRap/3D-printer boards) and its limits are
stricter than the A4988's (1 us / 1 us / 200 ns), so a transmitter that meets
them also drives the A4988.

## Settings
- Decoder options: unit = steps (the device's own unit; mm would need a
  mechanics-dependent steps_per_mm), steps_per_mm left at default (unused).
- Pins: STEP = 8 (uo_out[0]), DIR = 9 (uo_out[1]); only the chip drives them.
- DIR polarity: high = positive. The datasheet does not say which way is
  "positive" (it depends on the motor wiring); the decoder counts up on DIR
  high, so I fixed that and said so in TASK.md.
- Clock 50 MHz: the longest trace is ~3 M clocks, far under 40 M.

## Annotation class: position
Speed texts carry only the time between pulses (not message content, since
the step rate is free within the limits) and say nothing about direction.
Position texts carry every step's direction and the count of every move. The
decoder labels the span between two rising edges with the position after the
first, so the last step of the last move is never labeled; limits() therefore
also checks (DRV8825 8.3, every rising edge is a step) that the number of
rising edges equals sum |n| and the last edge has the right DIR. A missing
last step is in fact already visible in the texts (one fewer text); the
direction of the very last step is only caught by limits().

## Messages
One message = signed relative move, |n| 1..1023 (sign + 10-bit magnitude =
11 payload bits -> 6 host words). 10-14 moves per test; each test has +1, -1,
a full-scale +-1023, a 256..1022 move, short (2-9), medium moves, at least one
reversal and one same-direction pair. The sum of |n| is capped at 6000 (by
halving large non-extreme moves) to bound the trace.

## Clock budget
The step rate is free (the spec only gives a maximum). I state a nominal
100 kHz; MAX_CLOCKS = 8,000,000 >= 2.6 x (6000 steps x 500 clocks) and leaves
room for setup and host latency. TAIL_CLOCKS = 10,000 (200 us); the decoder
closes nothing at the end anyway (a label is emitted at the next rising edge).
The minimum rate is not a spec limit, so limits() does not check it; only
MAX_CLOCKS bounds it.

## Limits (all DRV8825 SLVSA73F 7.6, tested at 20 ns resolution, no margin)
STEP high >= 1.9 us (95 clocks), STEP low >= 1.9 us between pulses, rising to
rising >= 4 us (250 kHz), no DIR change within 650 ns before (setup) or after
(hold) any rising edge (>= 33 clocks, since 32 x 20 ns = 640 ns < 650 ns).
Not checked: nENBL/nSLEEP/RESET timings (t_ENBL, t_WAKE): those pins are not
part of the test.

## synth
1000 idle clocks with DIR at the first direction, then per step 250 clocks
high, 250 low (100 kHz); a DIR change is placed 125 clocks (2.5 us) before the
rising edge of the first step of a reversed move (and 2.5 us after the last
fall); 10,000 clocks of tail.

## Broken waveforms
- short_pulse: 1 us STEP pulses (A4988 minimum used on a DRV8825): t_WH.
- too_fast: 98 high + 97 low = 3.9 us period (~256 kHz); each half meets
  1.9 us, only f_STEP is violated.
- dir_with_step: DIR changed on the same clock as the STEP rising edge
  (decoder still reads the new DIR, so only t_SU catches it).
- dir_inverted: DIR polarity swapped: texts differ.
- last_step_lost: off-by-one, final pulse missing.
