# Classifier round 2: declarations (written 2026-12-05, before any round-2 evaluation)

Round 1 (commit 6f9281f) failed its gate: real sigrok-dumps TEST 72.9%, sim 89.8%.
Round-1 TEST results (confusion matrices) have therefore been seen; nothing
in round 2 is tuned on TEST. TEST is used once, in the final run below.

## Data splits (unchanged from round 1)
- sigrok-dumps: VAL = directories with crc32(dirname) % 3 == 0, TEST = the rest
  (`test_nn.split`). PER_DIR 4 files per directory, 2 windows of up to 1,022 runs
  per wire, CLKDIV "auto".
- Flipper IRDB raw entries: IRDB-VAL / IRDB-TRAIN by brand directory (round 1).
  Reported, not used for selection.
- Simulation: training seeds train.TRAIN_SEED; evaluation seeds SIM_SEED (as round 1).

## Families (frozen)
Defined by what edge timing can show, one wire:

| family | timing signature | sources |
|---|---|---|
| NRZ | runs are integer multiples (1..~10) of one bit time, data-dependent | UART, DMX, S.BUS, LIN, CAN, USB-LS, PRBS, raw NRZ |
| MANCH | runs are 1 or 2 half-bits, both levels | Manchester, RC-5/6, DALI, S/PDIF (biphase) |
| PULSE | one level has one fixed width, the other carries the data | NEC, SIRC, IrDA, SENT, Wiegand |
| PWMBIT | fixed bit period, two duty values per bit | WS2812, DShot |
| ONEWIRE | short/long low slots in a fixed slot, reset pulses | 1-Wire |
| PERIODIC | one period, fixed or slowly varying duty: clocks, PWM | SCK/SCL, PWM, servo |
| UNKNOWN | none of the above (noise, bounce) | |

Two wires: BUS when either wire is PERIODIC and the other has >= 4 runs.

## Inherently unidentifiable recordings and how they are scored
A recording whose timing is strictly periodic cannot show its family: an LED
strip sending all-zero bits, an idle DMX universe, silent S/PDIF, a UART sending
0x55. Rule, mechanical, from the words only (`evaluate.degenerate`): a
recording with N >= 16 runs is DEGENERATE when at least 90% of runs j >= 2 have
|lg8(r_j) - lg8(r_{j-2})| <= 2 (every run equals the run two before it to ~19%).
Scoring: for a DEGENERATE recording labelled F, answering F or PERIODIC is
correct. The number of degenerate recordings per family is reported.

## Metrics
- answer = a family other than UNKNOWN, not abstained. abstain = margin below
  the threshold, a hybrid disagreement, or UNKNOWN.
- accuracy-when-answering (AwA) = correct answers / answers; coverage = answers /
  scored recordings; overall = correct answers / scored recordings.
- scored recordings: single wires of a family, bus clock wires (as PERIODIC) and
  bus pairs (as BUS).
- negatives (no line code) rejected = abstain or UNKNOWN.

## Gate (declared)
On real sigrok-dumps TEST, CLKDIV auto:
1. AwA >= 95% and coverage >= 70%.
2. negatives rejected >= 80%.
On simulation (uniform data content, every single-wire source incl. held-out
generators, 1,022-run recordings, SIM_SEED):
3. family accuracy without abstention >= 95%.
Size: weights <= 1.5 KB (1,536 bytes incl. biases and shifts).

## Ablations (cumulative, each measured on VAL only)
- A0: round-1 winner (64-16-16-7, re-scored with the rules above; 1,551 B, over budget: reference only)
- A0s: round-1 32-16-7 (718 B)
- A1: + unit-multiple features (estimate the unit, histogram of run / unit, fit residuals)
- A2: + capture augmentation round 2 (coarser samplers, short captures, long idle,
  more glitches, partial frames)
- A3: + hybrid: autodetect's rule fitters on the first 127 runs confirm or contradict
- final: the A-variant with the highest VAL coverage at VAL AwA >= 95%
  (ties: fewer MACs), evaluated once on TEST.

Thresholds: margin threshold t (and, for the hybrid, t_confirmed) from the grid
{0, 8, 16, 24, 32, 48, 64, 96, 128}, chosen on sigrok VAL as the largest coverage with
VAL AwA >= 95% (if none reaches 95%, the highest AwA).
Network sizes: D-16-7 and D-16-16-7 for each feature set, only those <= 1.5 KB.

Baseline: the pure rule-based autodetect (autodetect.classify on the first 127
runs, classify2 for pairs; protocol -> family; "unknown" = abstain) on the same
TEST split.

## Addendum after the VAL run (2026-12-05, before the TEST run)
VAL results (sigrok VAL, 143 scored + 37 negative recordings) are in the commit
message / report. The declared selection picked A2 base+unit 51-16-16-7 at t = 8
(VAL AwA 0.973, coverage 0.79, but negatives rejected only 0.35, and sim 0.921).
No VAL operating point of any variant meets coverage >= 70% together with
negatives >= 80% (best: coverage ~0.40 at AwA >= 0.95 and negatives >= 0.81).
The primary result stays the declared rule. A secondary operating point is
added (thresholds chosen on VAL for AwA >= 95% AND negatives rejected >= 80%)
and reported beside it on TEST. Nothing else changes.

## Result (the one TEST run, 2026-12-05): FAIL
Winner by the declared rule: A2 base+unit 51-16-16-7 (1,343 B, 1,184 MACs,
23.7 us at one MAC per clock), threshold t = 8 chosen on VAL.

| variant | bytes | sim | VAL AwA / cov / neg | TEST AwA / cov / overall / neg |
|---|---|---|---|---|
| rules only (autodetect, 127 runs) | - | - | .731 / .47 / .84 | .673 / .43 / .29 / .80 |
| round-1 64-16-16-7 | 1551 | .898 | 1.00 / .76 / .16 | .912 / .76 / .69 / .38 |
| round-1 32-16-7 | 718 | .916 | .960 / .52 / .65 | .927 / .49 / .46 / .64 |
| A1 +unit 51-16-7 | 1022 | .905 | .967 / .43 / .68 | .924 / .44 / .40 / .82 |
| A1 +unit 51-16-16-7 | 1343 | .904 | 1.00 / .35 / .78 | .964 / .38 / .37 / .82 |
| A2 +aug 51-16-7 | 1022 | .887 | .978 / .62 / .62 | .926 / .64 / .59 / .70 |
| **A2 +aug 51-16-16-7 (winner)** | 1343 | .921 | .973 / .79 / .35 | **.893 / .78 / .69 / .44** |
| A3 winner + rules | 1343 | .921 | .990 / .69 / .32 | .880 / .67 / .59 / .52 |
| secondary: winner, AwA>=95% & neg>=80% on VAL, NN (t=48) | | | 1.00 / .28 / .89 | .941 / .19 / .18 / .92 |
| secondary: same, hybrid (t=48, tc=8) | | | 1.00 / .40 / .81 | .960 / .35 / .33 / .88 |

Gate: AwA .893 < .95 FAIL; coverage .776 >= .70 pass; negatives .44 < .80 FAIL;
sim .921 < .95 FAIL; bytes pass. No operating point meets AwA, coverage and
negatives together on VAL or TEST.
Full output: python3 sw/tests/test_nn.py round2 <sigrok-dumps> <irdb> (R2_FINAL=1 shows TEST).
