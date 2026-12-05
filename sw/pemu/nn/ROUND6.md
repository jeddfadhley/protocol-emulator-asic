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
