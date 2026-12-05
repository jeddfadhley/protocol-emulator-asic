# On-chip recogniser, round 5 (final NN round): declarations (2026-12-05, committed before any round-5 training or evaluation)

Incumbent: vl48_len (83-16-7, 1,534 B, layout 2, t 16 / t_short 8). Round 4 showed that both selection sets measure negatives on one source (old VAL: 28 gpib + 3 stepper wires; VAL4: 10 caliper wires) and that TRAIN4-REAL was 1.4% negatives. Round 5 fixes negatives and selection only. Shape is frozen at 83-16-7, N_MIN 48, layout 2: no RAM-layout change. r4_cap is dropped (at vl48_len's thresholds it scores 1.00/.634/.71 on old VAL vs .985/.653/.81).

## Data
Negatives are grouped by source (top-level capture directory, generator, or bench session).
- Real, sigrok-dumps 0ad1347: the NEGATIVE directories (z80, hd44780, gpib, mcs48, graycode, stepper_motor, caliper); new control lines of captures already catalogued (probes named CS/SS/EN/RST/IRQ/INT/RTS/CTS/DIR/BUSY/WR/RD/strobe in the README or probe table), each inheriting its capture's split; parallel/display lines in vfd, led, lens_mounts, sdcard, nonstandard_eeproms where the README names them. OTHER (dcf77, morse, cec, ...) stays unscored. A negative wire whose windows are mostly degenerate (periodic) is not a negative: PERIODIC is correct for it (e.g. stepper STEP).
- Generated NEG5 (data.py, aug 4, UNKNOWN): gpio_toggle, parallel_bit, bounce_burst, random_burst, keyscan, quadrature and threshold_chatter. quadrature and threshold_chatter are held out of training.
- New PERIODIC sources (answering PERIODIC is right): servo (1-2 ms / 20 ms, sweeping), pwm_sweep.
- Bench (optional, owner, by 9 Dec; Basys 3 record.pasm dumps, 3 captures each): TRAIN: button bounce, slide switches, floating pin / finger hum. SEL5: rotary encoder, relay or motor noise. Not blocking. BENCH-TEST stays separate.
- Mix: generated = g3 + g4 with NEG3 + NEG5 at 25% of windows. Real = TRAIN4-REAL with IRDB capped at 3 entries per file (as rounds 1-3), real negatives repeated to 30% of real mass. Class weights 1.

## Splits
- SEL5 (every choice) = old VAL files + RESERVE (the 77 unseen files in old VAL directories) + the negative sources assigned to SEL5; all directory-disjoint from TRAIN.
- New negative sources: crc32(source + "|r5") % 3 == 0 -> SEL5, else TRAIN. gpib and stepper stay SEL5; caliper goes to TRAIN.
- SEL5 must hold >= 4 negative sources of >= 5 wires each; if not, add sources in hash order. Counts committed before training.
- Old VAL and VAL4 are reported beside SEL5 and choose nothing. FRESH-TEST, FRESH-IR and FRESH4 stay locked.

## Candidates (83-16-7, QAT, lr 3e-3, 40 + 30 epochs, seed 1; nothing else)
| name | what |
|---|---|
| vl48_len | incumbent, no retrain |
| w128_min32 | weights128.json, no retrain (re-declared from VARLEN.md) |
| r5_neg | fresh training on the data above |
| r5_ft | vl48_len warm start, 10 + 20 epochs, same data |
| r5_irall | r5_neg with every IRDB entry (tests the IRDB-flood explanation) |

## Selection
Chip windows, K = 5, voted. t and t_short from T_GRID3 with both >= 8. Largest SEL5 coverage subject to AwA >= .95, negatives pooled >= .80 and >= .60 in every negative source of >= 5 wires. Ties go to larger t. A retrained model replaces vl48_len only if its coverage is >= .03 higher; otherwise the incumbent is kept with its SEL5-chosen thresholds (PARAMS word only).

## Gates (unchanged; one final run)
One run with R3_FINAL=1 and R4_FINAL=1 on the selected model: sigrok FRESH-TEST + FRESH4 wires: AwA >= .95, coverage >= .70, negatives >= .80; FRESH-IR: AwA >= .95, coverage >= .70; weights <= 1,536 B; sim (128 runs) >= .95.
The sim gate is expected to be missed and will be reported as missed, not redefined. vl48_len scores .926 = .950 on trained sources and .847 on held-out generators; held-out sirc is 38% of all errors (.953 without it). Reported beside it: sim on trained and held-out sources separately, per-source errors, and the held-out NEG5 generators.

## Compute and stop rule
One nn-search run on GitHub (3 shards, ~25 min, free); evaluation locally. Expected: SEL5 negatives .80+ across sources at coverage .62-.70; sim unchanged ~.92.
No round 6, no reruns, no added candidates. The final run happens by 13 Dec (classifier data gate 14 Dec), whatever SEL5 shows. Artefacts are regenerated once (layout 2), then NN work stops. Firmware stage 3.4 proceeds against layout 2 from today.
