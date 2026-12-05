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
