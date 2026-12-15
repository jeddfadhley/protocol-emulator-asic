# On-chip recogniser, round 6 (declared exception): declarations (2026-12-05, committed before any round-6 training or evaluation)

Round 5 said "no round 6". The owner approved a hunt for more real data and, if it found enough (>= ~300 new real wires from >= 15 independent sources), one declared round 6. R6_DATA.md found 858 labelled wires (571 negative) from 39 sources, so this round runs. Unchanged: the final locked run by 13 Dec; FRESH-TEST, FRESH-IR and FRESH4 stay locked and untouched (no round-6 file is in a FRESH directory; R3_FINAL / R4_FINAL are never set); the gates; shape 83-16-7, N_MIN 48, layout 2.

Incumbent: r5_irall (weights_varlen.json, t 32 / t_short 8; SEL5 AwA .981 / coverage .611 / negatives .85).

## Data
- New real data: R6_DATA.md (code `r6data.py`, files and SHA-256 in `r6_files.json`, readers `captures.py`). Sources are the unit of the split; each is its own new directory.
- Split of the new sources (fixed in `r6_split.json` before any training): crc32(source + "|r6") % 3 == 0 -> SEL6, else TRAIN. The SEL6 slice must hold >= 2 negative sources of >= 5 wires and >= 30 positive wires; if not, TRAIN sources move to SEL6 in hash order. Result (no source moved): SEL6 slice = usb4vc, gustavomurta, ti-usbpd, hutscape, soypat, rc-light, caesium, dp3364s; the other 31 sources are TRAIN.
- Counts from `r6data.counts` (wires with >= 16 runs / chip windows <= 20 per wire): SEL6 slice: BUS 36 / 444, NRZ 12 / 113, PWMBIT 3 / 60, PERIODIC 5 / 63, negatives 53 / 901 (gustavomurta 30, usb4vc 13, dp3364s 7, ti-usbpd 1, soypat 1, hutscape 1). TRAIN slice: NRZ 176 / 1029, BUS 32 / 385, PULSE 15 / 250, PERIODIC 8 / 40, negatives 518 / 3563 (scsi-pce 232, batteryless 100, edf 61, oma68k 59, scottapotamas 31, eventos 13, ble-sync 8, others <= 4).
- TRAIN6-REAL = round 5's TRAIN-REAL with every IRDB entry (r5_irall's real data, `real5_all_48.npz`) + every chip window (<= 20 per wire) of the new TRAIN sources: labelled wires their family, a pair's clock wire PERIODIC, negatives UNKNOWN (windows < 128 runs x 2), exactly as round 5. Mix as round 5: positives x 20, real negatives repeated to 30% of the real mass; generated = round 5's (g3 + g4 + servo / pwm_sweep, NEG3 + NEG5 at 25%).
- The weak families gain little: no new MANCH or ONEWIRE wire exists; PWMBIT gains 3 wires, all in SEL6 by the hash (so none is trained on). Stated, not fixed.

## Selection set
SEL6 = SEL5 (round 5's: old VAL files + RESERVE + its negative sources; 175 scored wires + 154 negative wires) + the SEL6 slice of the new sources (chip windows, K = 5, voted, N_MIN 48). Negative sources: round 5's (z80, gpib, hd44780, stepper_motor, ctl:spi) plus `r6:<source>`. Old VAL, VAL4, IRDB-VAL and simulation are reported beside and choose nothing; SEL5 and the new slice are also reported separately.

## Candidates (83-16-7, QAT, lr 3e-3, seed 1; at most 3)
| name | what |
|---|---|
| r5_irall | incumbent, unchanged weights |
| r6_irall | r5_irall's recipe (fresh training, 40 + 30 epochs, every IRDB entry) on TRAIN6-REAL |
| r6_ft | r5_irall warm start, 10 + 20 epochs, same data |

## Selection rule (round 5's, on SEL6)
Per model: t and t_short from T_GRID3, both >= 8; the largest SEL6 coverage with AwA >= .95, pooled negatives >= .80 and >= .60 in every negative source of >= 5 wires (a mostly-degenerate negative wire answering PERIODIC counts as rejected); else the best AwA + negatives; ties to larger t. A retrained model replaces r5_irall only if it meets every constraint and its SEL6 coverage is >= .03 above r5_irall's (at r5_irall's own SEL6-chosen thresholds). Otherwise r5_irall stays and the artefacts are not changed at all (t 32 / t_short 8 stay; the SEL6 thresholds of the incumbent are reported only).

## Artefacts
Regenerated only if a retrained model replaces r5_irall (recogniser.hex/.bin/.json, recogniser_vectors.json, weights_varlen.json; r5_irall kept as weights_r5_irall.json). If they change, branch C must rerun its vector test.

## Gates and final run (unchanged)
The final run (R3_FINAL=1, R4_FINAL=1) on the selected model stays a separate step by 13 Dec; it is NOT run in this round. Gates as ROUND5.md (sigrok FRESH-TEST + FRESH4: AwA >= .95, coverage >= .70, negatives >= .80; FRESH-IR AwA >= .95, coverage >= .70; weights <= 1,536 B; sim >= .95, expected to be missed).

## Compute
One nn-search run on GitHub (`{"r6": NAME, "name": NAME}`, 2 shards; `ci_search prepare` fetches only the TRAIN sources' files, SHA-256 checked, and never opens a SEL6 source). Evaluation locally (<= 4 processes): `python3 -s -E -m pemu.nn.round6 eval DUMPS IRDB VEVOR --weights DIR [--emit]`. No reruns, no added candidates.

## Results (2026-12-05; declarations, split and code in 1fc766a, before any of these)

Training on GitHub (nn-search run 47581557381, 2 shards, all green: r6_irall 710 s, r6_ft 776 s including data generation). TRAIN6-REAL in CI equal to the local build: 23,476 windows = round 5's 18,209 + 5,267 new (NRZ 1,029, PERIODIC 425, PULSE 250, negatives 3,563 from 10 sources: scsi-pce 2,221, edf 613, scottapotamas 393, fw-reference 80, oma68k 77, ble-sync 54, eventos 52, therealdreg 26, flipper-spi 17, ghecko 17, 74hc595 13); negatives repeated to 29.9% of the real mass.

SEL6 at N_MIN 48: 267 scored wires (SEL5 175 + new 92: BUS 36, their clocks 36, NRZ 12, PERIODIC 5, PWMBIT 3) + 207 negative wires (SEL5 154 + new 53: gustavomurta 30, usb4vc 13, dp3364s 7, ti-usbpd / soypat / hutscape 1 each). Thresholds chosen on SEL6 per row; the other sets at the same thresholds, reported only.

| model | t / t_short | **SEL6 AwA / cov / neg** | SEL5 part | new part | negatives per source (z80, gpib, hd44780, stepper, ctl:spi, r6:gustavomurta, r6:usb4vc, r6:dp3364s) | old VAL | VAL4 | IRDB-VAL AwA / cov | sim 128: all / trained / held-out |
|---|---|---|---|---|---|---|---|---|---|
| r5_irall (incumbent) | 128 / 8 | .964 / .416 / .86 | .980 / .560 / .87 | .846 / .141 / .83 | 45/58, 39/41, 30/33, 13/15, 7/7, 22/30, 12/13, 7/7 | 1.00 / .347 / .87 | 1.00 / .265 / 1.00 | .992 / .714 | .865 / .897 / .761 |
| r6_irall | 128 / 8 | .972 / .397 / .86 | .978 / .526 / .87 | .929 / .152 / .83 | 49/58, 38/41, 28/33, 13/15, 6/7, 22/30, 12/13, 7/7 | 1.00 / .347 / .87 | 1.00 / .245 / 1.00 | .998 / .715 | .895 / .924 / .801 |
| **r6_ft (winner)** | **32 / 8** | **.984 / .472 / .81** | 1.00 / .600 / .83 | .905 / .228 / .74 | 45/58, 37/41, 28/33, 13/15, 5/7, 18/30, 11/13, 7/7 | 1.00 / .406 / .87 | 1.00 / .327 / 1.00 | .998 / .718 | .891 / .917 / .809 |

Every row meets the SEL6 constraints. Winner by the declared rule: **r6_ft** (t 32, t_short 8): SEL6 coverage .472 against r5_irall's .416 at its own SEL6 thresholds (+.056 >= .03). Its tightest constraint is r6:gustavomurta at exactly .60 (18/30). Per family on SEL6 (n, answered, correct): NRZ (108, 68, 67), BUS (65, 23, 23), PERIODIC (70, 26, 25), MANCH (10, 2, 2), ONEWIRE (9, 6, 6), PULSE (1, 1, 1), PWMBIT (4, 0, 0).

Generators (sim, argmax right; NEG5 right = UNKNOWN), r5_irall / r6_ft: parallel_bit .70 / .64, bounce_burst .61 / .54, random_burst .95 / .94, keyscan .62 / .47, held-out quadrature .71 / .68, threshold_chatter .93 / .93, servo .98 / .97, pwm_sweep .89 / .97, gpio_toggle 1.00 / 1.00.

Stated plainly:
- The new SEL6 slice is hard: every model answers only 14-23% of its wires (bursty traffic: many windows close short or are abandoned), and its negatives (a ROM reader's address lines, keyboard-matrix lines) need t = 128 for r5_irall and r6_irall to pass the per-source rule. On SEL6 as a whole all three stay far below the .70 coverage gate.
- r6_ft gains coverage mostly on the SEL5 part (.600 at t 32, where r5_irall itself had .611 on SEL5 alone in round 5) and on the new BUS / clock wires; it rejects fewer negatives (.81 pooled, gustavomurta at the .60 floor). The +.056 is real by the rule, but the margin over the constraints is thin.
- No model answers any PWMBIT wire; the new data added no MANCH or ONEWIRE wire.
- Simulation improves with the new data (.865 -> .891 for the winner) but stays below the .95 gate, as expected.

**Artefacts: changed** (layout 2, 83-16-7, N_MIN 48, t 32 / t_short 8 as before): recogniser.hex/.bin/.json, recogniser_vectors.json and weights_varlen.json now hold r6_ft; r5_irall is kept as weights_r5_irall.json. tests/test_nn.py passes (21). **Branch C must rerun its vector test.** Full table: build/nn/round6/round6.json; rerun: `python3 -s -E -m pemu.nn.round6 eval DUMPS IRDB VEVOR --weights DIR`. The final locked run (R3_FINAL=1, R4_FINAL=1, now on r6_ft) stays a separate step by 13 Dec; it was not run.

## After the stage 3 merge (6 Dec 2026): the end-to-end UART demo
The on-chip end-to-end scenario (`sw/pemu/nn/scenario.py`, an 8N1 UART line at 160 clocks per bit)
is **not recognised with r6_ft**: all five windows answer NRZ but with margins 2-28, below t = 32,
so 0 of 5 windows count and the chip says "not sure" (with round 7's L1 vote too). The previous
model r5_irall recognised it (3 of 5 windows over the threshold, decoded as UART). The firmware is
not the cause: the chip's result word equals `onchip.py`'s for exactly the windows it captured,
with both models. **Owner decision (6 Dec): r6_ft stays the shipped model; no weight swap.** The
decoder-path tests (`test_end_to_end`, RTL `test_recogniser_end_to_end`) therefore run on
r5_irall, rebuilt from the committed `weights_r5_irall.json`; `test_end_to_end_shipped` checks
r6_ft against the reference. Any demo of the full listen-identify-decode chain with the shipped
weights must use a signal r6_ft recognises, and say so.
