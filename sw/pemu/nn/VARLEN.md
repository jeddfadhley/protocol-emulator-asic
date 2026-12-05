# Variable-length on-chip windows (v5 stage 3.4, VARLEN-PLAN.md)

## Declarations (written 2026-12-05, committed before any variant below was trained or evaluated)

VAL / TRAIN only; FRESH-TEST and FRESH-IR stay locked (`R3_FINAL` is never set).
OLD-TEST is reported for continuity only. Code: `varlen.py`, `onchip.capture`,
`sigrok_dumps.recordings(nmin=...)`.

**Chip window (the spec the data follow).** A window starts at an edge and closes at
128 runs, or when 65,536 ticks pass without an edge and >= N_MIN runs are stored.
With fewer runs stored a timeout is counted, the run across the gap is stored mod
2^16 and capture goes on; after 16 timeouts the window is abandoned (a "not sure"
vote). The next window starts at the next edge. A capture that runs out with fewer
than N_MIN runs gives no window (as WIN128.md: the recording ended, not the chip);
with >= N_MIN it closes as a timeout. Pulses under 6 ticks are dropped first. CLKDIV
auto, ranged on the first 128 runs. Pairs: the data wire's edges inside the clock
window's time span (same CLKDIV). IRDB entries: one frame, K = 1, the first window
(entries of fewer than N_MIN runs abstain).

**Features.** `onchip.extract` = `features.extract(ext=True, unit=True)` bit for bit
for every N in 16..128 (tested for 32..128): k = msb(N), m = N >> (k - 4),
R = (16384 + m) // (2m) (serial divide), scale = MULA R / MUL count / RES with
S = k + 1 - s + CLAMP8; f[31] = N >> 2.

**Thresholds.** t for a full window (N = 128), t_short for N < 128 (PARAMS word
t | t_short << 8, layout version 2).

**Training data** (per N_MIN): generated windows, 500 bases x 65 augmentations per
source (R3_SEED, aug 3, NEG3 as UNKNOWN), N uniform in N_MIN..128, plus 20 more
NEG3 windows per base with N in N_MIN..127 (short negatives); TRAIN-REAL = every
chip window of the TRAIN directories (bus clocks PERIODIC, negatives UNKNOWN;
negative windows < 128 runs x 2 more) and the first chip window of each IRDB-TRAIN
entry, x 20.

**Variants** (83-16-7, base+pair+unit, <= 1,536 B, QAT, lr 3e-3, class weights 1,
epochs 40 + 30, seed 1):
1. `vl32_len`: N_MIN 32, f[31] = N >> 2
2. `vl32_const`: N_MIN 32, f[31] constant (trained as 32; its weights folded into
   the biases, so the chip's N >> 2 is ignored exactly)
3. `vl48_len`: N_MIN 48, f[31] = N >> 2
4. `vl48_const`: N_MIN 48, f[31] constant
5. one round of hard-example mining (generated pool, MINE_SEED, N uniform in
   N_MIN..128) on the best of 1-4, warm start, epochs 10 + 20.

**Selection** (round 3's rule on chip-VAL, voted per wire, K = 5): over t x t_short
in T_GRID3 x T_GRID3 (0, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128), the largest VAL
coverage with AwA >= 0.95 and negatives rejected >= 0.80; else the best AwA +
negatives; ties -> smaller t, then smaller t_short. Each variant is scored on the
chip windows of its own N_MIN. Reported beside it, not used: t_short = t, single
window, IRDB-VAL single frames, simulation on 128-run windows (the gate, >= 0.95)
and on N_MIN..128-run windows, OLD-TEST, and weights128.json (no retrain) on the same
windows. Gates restated: AwA >= .95, coverage >= .70, negatives >= .80, sim >= .95.

## Results (2026-12-05; declarations committed in 1e8b42f before any of these)

Chip-VAL: sigrok VAL 101 wires + 31 negative wires, voted per wire, K = 5, gap-cut
windows. N_MIN 32: 436 windows (233 of 128 runs, 187 shorter, 16 abandoned), 4 wires
with no window. N_MIN 48: 420 (238, 152, 30 abandoned), 12 wires with no window.
IRDB-VAL: 1,844 entries, one frame each (1,580 / 1,360 give a window at 32 / 48).
Training: 1.17M generated windows per N_MIN; TRAIN-REAL 2,001 / 1,722 windows (1,754 /
1,496 IRDB frames) x 20. Mining on vl48_len: pool error .162, 13,087 hard windows.

| model | N_MIN | t / t_short | VAL AwA / cov / neg | t_short = t | 1 window | IRDB-VAL AwA / cov | sim 128 | sim N_MIN..128 | OLD-TEST |
|---|---|---|---|---|---|---|---|---|---|
| weights128 (no retrain; not a candidate) | 32 | 8 / 24 | .958 / .713 / .87 | t 16: .985 / .663 / .81 | .919 / .715 / .79 | .993 / .738 | .917 | .898 | .884 / .576 / .63 |
| weights128 (no retrain; not a candidate) | 48 | 12 / 12 | .971 / .673 / .81 | t 12: same | .935 / .691 / .70 | .986 / .715 | .917 | .906 | .851 / .612 / .70 |
| vl32_len | 32 | 16 / 16 | .984 / .624 / .81 | t 16: same | .940 / .602 / .65 | .992 / .778 | .921 | .911 | .941 / .612 / .81 |
| vl32_const | 32 | 4 / 24 | .983 / .584 / .81 | t 24: 1.00 / .337 / .90 | .933 / .702 / .64 | .999 / .703 | .907 | .898 | .931 / .527 / .81 |
| **vl48_len (winner)** | **48** | **16 / 8** | **.985 / .653 / .81** | t 16: .983 / .594 / .84 | .981 / .602 / .62 | .993 / .728 | .926 | .912 | .904 / .630 / .89 |
| vl48_const | 48 | 24 / 8 | 1.00 / .535 / .87 | t 16: 1.00 / .525 / .81 | 1.00 / .510 / .73 | 1.00 / .721 | .910 | .909 | .944 / .327 / .89 |
| vl48_len_m1 (mining) | 48 | 16 / 12 | .984 / .624 / .81 | t 16: .984 / .604 / .81 | .977 / .616 / .64 | .992 / .703 | .930 | .920 | .947 / .570 / .85 |

(1-window and OLD-TEST at the row's t / t_short.) Winner by the declared rule:
**vl48_len**, N_MIN = 48, t = 16, t_short = 8; per family (n, answered, correct): BUS
(19, 9, 9), MANCH (10, 7, 6), NRZ (44, 34, 34), ONEWIRE (7, 6, 6), PERIODIC (19, 9, 9),
PULSE (1, 1, 1), PWMBIT (1, 0, 0).

Against the gates (VAL, not the gate set): AwA .985 >= .95 pass; coverage .653 < .70
**fail**; negatives .81 >= .80 pass (by one wire); sim (128 runs) .926 < .95 **fail**.
Coverage rose from .495 (128-run windows only, WIN128.md) to .653.

Stated plainly: retraining did not beat the old weights on coverage. weights128.json
evaluated on the new windows (N_MIN 32, t 8 / t_short 24) reaches .958 / .713 / .87 on
VAL, the only row that clears AwA, coverage and negatives together; it was declared as a
comparison, not a candidate, so it was not chosen. Choosing it now would be a choice
made after seeing VAL; whether to adopt it (re-declared, e.g. as a candidate in a next
round) is the owner's call. Every retrained variant traded coverage for AwA (.98+): the
uniform-N training seems to make margins smaller on real windows. Mining raised
simulation (.926 -> .930) but lowered VAL coverage.

Artefacts (layout version 2, from weights_varlen.json = vl48_len; `onchip.N_MIN` = 48):
recogniser.hex / .bin / .json (PARAMS word 0x308 = t | t_short << 8 = 0x0810),
recogniser_vectors.json (80 windows, 48..128 runs, one of 128 and one shorter per
source). weights128.json kept unchanged as the previous version (layout 1, t = 12).
Full table: build/nn/varlen/varlen.json; rerun: `python3 -m pemu.nn.varlen DUMPS IRDB [--emit]`.
