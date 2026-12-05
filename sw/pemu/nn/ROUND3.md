# Classifier round 3: declarations (written 2026-12-05, committed before any round-3 training or evaluation)

Rounds 1 and 2 failed their gates (ROUND2.md). The old sigrok-dumps TEST split has
been looked at twice; it is now **OLD-TEST** and is reported only for continuity.

## Data sets
| set | contents | use |
|---|---|---|
| TRAIN-SIM | generated (data.py), >= 1M recordings, seeds from train.TRAIN_SEED | training |
| TRAIN-REAL | sigrok-dumps directories of the old TEST split with crc32(dirname + "\|r3") % 2 == 0, all windows; official Flipper IRDB TRAIN brands (round 1-2 split) | training |
| VAL | sigrok-dumps old VAL directories (crc32(dirname) % 3 == 0); official IRDB VAL brands | every choice: ablations, hyperparameters, thresholds, voting |
| OLD-TEST | the other half of the old TEST directories (crc32(dirname + "\|r3") % 2 == 1) | reported for continuity only; seen before |
| **FRESH-TEST** | sigrok-dumps directories never evaluated in rounds 1-2 (`sigrok_dumps.FRESH_*`, 128 files listed with SHA-256 in `round3_fresh_files.txt`); **FRESH-IR**: UberGuidoZ/Flipper-IRDB (CC0 1.0) raw entries whose brand directory is not an official-IRDB brand and whose timing string is not in the official database (10,259 entries in 3,475 files of 276 brands; sorted file list SHA-256[:16] = ed0606b0603c378a; first 3 raw entries per file, labelled by the round-1 rule in irdb.label) | **the gate; loaded once, in the final run** |
| BENCH-TEST | reserved for the owner's own recordings (record.pasm word dumps or .sr files, labelled by the owner), evaluated separately with the frozen final model, never trained on | later |

FRESH-TEST is locked in code: `sigrok_dumps.fresh_catalogue()` and
`irdb.fresh_dataset()` raise unless `R3_FINAL=1`. Before the final run only the file
list and hashes were computed (no recordings, no features, no predictions).
FRESH-TEST labels come from probe and directory names only (as rounds 1-2).
Excluded from FRESH-TEST because record.pasm cannot record them at 50 MHz (bit time
under 6 clocks): AC'97, LPC, FlexRay, USB full speed, ARM trace, the 100 MHz SQI capture.
FRESH negatives (no line code): misc/demo random_8ch_short, display/seven_segment segment lines.
FRESH-TEST has no PWMBIT recordings and few ONEWIRE / MANCH ones (stated, not fixed).

## Families (frozen, as round 2)
NRZ, MANCH, PULSE, PWMBIT, ONEWIRE, PERIODIC, UNKNOWN (an explicit trained class); BUS
for two wires (either wire PERIODIC, the other >= 4 runs). PRBS stays in NRZ.
Degenerate recordings (round 2 rule: >= 90% of runs equal the run two before within
2/8 octave): answering the family or PERIODIC is correct. Unchanged.

## Multi-snapshot protocol (declared)
A wire is recorded K = 5 times in a row (consecutive windows of up to 1,022 runs from
the same capture; fewer if the capture runs out, at least 1). Each window gives an
answer (its class if margin >= t and not UNKNOWN) or abstains. The wire's answer is the
class with votes > K_avail / 2 (abstentions count against); otherwise the wire
abstains. Pairs: the same, per window pair. The gate is scored **per wire** with
voting; single-window numbers are reported beside it.

## Gate (unchanged from round 2)
On FRESH-TEST (sigrok part and FRESH-IR pooled as recordings-per-wire; each IR entry
is one wire with K = 1), CLKDIV auto, voted per wire:
1. accuracy-when-answering >= 95% and coverage >= 70%;
2. negatives rejected >= 80%;
3. simulation (uniform data, the round-2 single-wire sources incl. held-out generators,
   1,022 runs, SIM_SEED): family accuracy without abstention >= 95%;
4. weights <= 1.5 KB (the MLP budget; a sequence model would be <= 4 KB, but is only
   chosen if it clearly wins on VAL - see below).

## Steps (each measured on VAL; cumulative unless stated)
a. broader realistic-mess augmentation; b. real data in training; c. many more
negatives + UNKNOWN class; d. 2-3 rounds of hard-example mining on generated pools
(never on FRESH-TEST, never on VAL); e. >= 1M generated windows; f. QAT end to end;
g. small hyperparameter search (lr, width, feature blocks, class weights) on VAL;
h. optional tiny sequence model; i. multi-snapshot voting.
Selection: the variant and threshold t (grid 0..128) with the largest VAL coverage at
VAL AwA >= 95% and VAL negatives rejected >= 80% (voted per wire); ties -> fewer MACs.
Then one run with R3_FINAL=1.

## Amendment 1 (2026-12-05, before any round-3 result was produced)
Pooling FRESH-IR (~10,000 IR entries) with the sigrok FRESH wires (~150) would make
the gate almost entirely an IR test. Amended: gate items 1 and 2 must hold on the
**sigrok FRESH-TEST wires** (voted per wire); FRESH-IR is reported separately and must
also reach AwA >= 95% with coverage >= 70% (it has no negatives). Likewise selection
uses sigrok VAL (voted per wire), with IRDB-VAL reported beside it. A wire counts as
degenerate when most of its windows are.
