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

## Counts and notes (2026-12-05, committed before any round-5 training or evaluation)
Code: `round5.py` (catalogue, split, data, candidates, evaluation), `data.py` (NEG5, servo, pwm_sweep), `ci_search.py` (`{"r5": NAME}` configs).
`python3 -m pemu.nn.round5 counts DUMPS VEVOR` (metadata only).

**Deviation (parallel/display lines).** Every vfd, lens_mounts (sony_emount), sdcard and nonstandard_eeproms capture, and led/hub75, sits in a round-3 FRESH-TEST directory, which stays locked (this file, "Splits"). The other led directories (ws281x, ws2801, ws281x_rgbw, ws2812b_neopixel24, 5050rgbset_led_strip) name no parallel or display line in their READMEs (5050: R/G/B PWM, an EEPROM's SDA/SCL, an IR receiver). So this source adds no wire.

**Deviation (z80 reader).** Both z80/kc85 captures have unitsize 5, which `sigrok_dumps.edges` could not read (every earlier round silently dropped them). round5 turns on `sigrok_dumps.WIDE_UNITS` (samples widened to 64 bits); it stays off elsewhere, so earlier sets and the locked FRESH-TEST (whose sdcard and one midi capture are also unitsize 5) read exactly as before. No TRAIN capture has an odd unitsize.

Readings of the declaration (fixed now):
- Source = the NEGATIVE directory's name as declared (z80, hd44780, gpib, mcs48, graycode, stepper_motor, caliper); control lines are grouped as `ctl:<top-level directory>` and inherit their capture's split (old VAL / RESERVE -> SEL5, round-4 TRAIN -> TRAIN; VAL4, OLD-TEST, FRESH, FRESH4 captures: not used). The hash applies to the NEGATIVE sources other than gpib / stepper_motor / caliper. A source's files keep a locked split where they have one (OLD-TEST, FRESH, FRESH4); all its other files (TRAIN, old VAL, RESERVE, VAL4) take the source's split.
- Control-line probe names: CS, SS, NSS, EN, RST, RESET, IRQ, INT, RTS, CTS, DIR, BUSY, WR, RD, STROBE, STB, with a leading n or /, a trailing # / _N / n, or a prefix ("3_CS#", "Sender PAN1321 RTS#"); channels already labelled in the capture are skipped, and avr_pdi (its "reset" is PDI_CLK) is excluded.
- A negative wire whose voted windows are mostly degenerate counts as rejected when it answers "not sure" or PERIODIC.
- Generated mix: g3 + g4 as in round 4 (each source once) plus servo and pwm_sweep (aug 4, seed 73,000,000, 1,000 bases x 65 windows: as many as a g3 + g4 source); NEG3 (from g3 + g4) and the five trained NEG5 generators (aug 4, same seed, plus short windows as NEG3) subsampled to equal shares that make 25% of all generated windows.
- Real mix: TRAIN windows (<= 20 per wire, as round 4) + IRDB-TRAIN (first 3 raw entries per file; r5_irall: every entry); positives x 20 (as r4_len); negative windows (short ones x 2 as before) repeated by one factor so they are 30% of the real mass.
- w128_min32 runs at N_MIN 32, but N_MIN is frozen at 48, so it is reported and cannot be emitted. The incumbent is evaluated at N_MIN 48.
- Sim: round 3's 128-run set (SIM_SEED, 40 x 10 per source; rebuilt per source, identical to sim128.npz) split into trained and held-out (data.HELD_OUT) sources, per-source errors; NEG5 + servo + pwm_sweep on seed 74,000,000 (40 x 10), argmax accuracy.

Counts (metadata; files / wires; a pair = one BUS wire + its clock):

| split | labelled (sigrok) | negatives by source |
|---|---|---|
| SEL5 | 162 files: NRZ 136, BUS 34, MANCH 10, ONEWIRE 9, PULSE 1, PWMBIT 1 | gpib 6 / 96, z80 2 / 68, hd44780 7 / 44, stepper_motor 6 / 35, ctl:spi 8 / 12 (CS, CS#, INT, RESET#); mcs48 (hash SEL5) has only an OLD-TEST file |
| TRAIN | round 4's TRAIN, unchanged: sigrok NRZ 273, BUS 150, PERIODIC 33, PULSE 12, ONEWIRE 5, MANCH 1; VEVOR 13 files (NRZ 26) | caliper 11 / 22, graycode 5 / 28, ctl:uart 42 / 162 (RTS#, CTS#), ctl:spi 65 / 65, ctl:i2c 12 / 12 (INT#), ctl:nfc 4 / 8, ctl:sle44xx 4 / 4 (RST) |
| not used | VAL4 (reported), OLD-TEST, FRESH, FRESH4, RESERVE outside SEL5: none | caliper OLD-TEST 2 + FRESH4 1, hd44780 OLD-TEST 2 + FRESH4 1, mcs48 OLD-TEST 1 |

Hash: z80, hd44780, mcs48 -> SEL5; graycode -> TRAIN. SEL5 holds 5 negative sources of >= 5 wires (no source added). Wires a capture actually yields (>= 16 runs, chip windows at N_MIN 48; read after this table was fixed, before training): SEL5 175 scored wires + 154 negative wires (z80 58, gpib 41, hd44780 33, stepper_motor 15, ctl:spi 7): still 5 sources of >= 5. TRAIN-REAL: 4,124 chip windows (sigrok 2,375 labelled + 224 negative: ctl:spi 88, graycode 124, ctl:nfc 12; caliper, ctl:uart, ctl:i2c, ctl:sle44xx give no complete window; VEVOR 29; IRDB 1,496), 18,209 with every IRDB entry.
Seen before: six SEL5 negative files (gpib hp1631d / hp33120a, stepper_motor grbl_cnc 1 / 3; z80 kc85 x2, unreadable then) were in round-3 TRAIN-REAL, which vl48_len and weights128 trained on; round-4 VAL4's caliper negatives are now TRAIN, so VAL4's negatives score says nothing for the round-5 models. Both favour the incumbent / are stated, not fixed.

## Results (2026-12-05; declarations in a06e3ae, counts and code in 2794577, both before any of these)

Training on GitHub (nn-search run 47568203815, 3 shards, all green: r5_neg 206 s, r5_ft 72 s, r5_irall 194 s of training). Generated: 2,151,327 windows, NEG3 + NEG5 = 25.0%. Real: 4,124 windows (18,209 with every IRDB entry), negatives repeated to 30.0% of the real mass (111,401 / 513,837 rows after repeats). TRAIN-REAL in CI matched the local build (counts identical).

SEL5 at N_MIN 48 (w128_min32: 32): 175 scored wires + 154 negative wires (z80 58, gpib 41, hd44780 33, stepper_motor 15, ctl:spi 7). Thresholds chosen on SEL5 per row (t, t_short >= 8); old VAL, VAL4 and IRDB-VAL at the same thresholds, reported only.

| model | t / t_short | **SEL5 AwA / cov / neg** | neg per source: z80 / gpib / hd44780 / stepper / ctl:spi | old VAL AwA / cov / neg | VAL4 AwA / cov / neg | IRDB-VAL AwA / cov | sim 128: all / trained / held-out |
|---|---|---|---|---|---|---|---|
| vl48_len (incumbent) | 48 / 8 | .965 / .491 / .81 | 38/58 .66, 39/41, 28/33, 13/15, 7/7 | 1.00 / .396 / .90 | 1.00 / .306 / 1.00 | .992 / .716 | .926 / .950 / .847 |
| w128_min32 (N_MIN 32) | 16 / 24 | .989 / .509 / .81 | 35/58 .60, 40/41, 30/33, 12/15, 7/7 | .983 / .584 / .90 | 1.00 / .306 / .80 | .994 / .737 | .917 / .959 / .781 |
| r5_neg | 24 / 8 | .980 / .577 / .81 | 42/58 .72, 37/41, 28/33, 11/15, 7/7 | 1.00 / .455 / .74 | 1.00 / .286 / 1.00 | .988 / .688 | .905 / .928 / .827 |
| r5_ft | 48 / 12 | .963 / .463 / .86 | 44/58 .76, 38/41, 32/33, 11/15, 7/7 | .974 / .376 / .84 | 1.00 / .286 / 1.00 | .998 / .681 | .899 / .921 / .828 |
| **r5_irall (winner)** | **32 / 8** | **.981 / .611 / .85** | 43/58 .74, 39/41, 29/33, 13/15, 7/7 | 1.00 / .416 / .84 | 1.00 / .306 / 1.00 | .992 / .726 | .865 / .897 / .761 |

Every row meets the SEL5 constraints (AwA >= .95, pooled negatives >= .80, every source >= .60); z80 is the weakest source throughout. Winner by the declared rule: **r5_irall** (t 32, t_short 8), SEL5 coverage .611 against the incumbent's .491 at its own SEL5 thresholds (+.120 >= .03). Per family (n, answered, correct): NRZ (96, 69, 67), BUS (29, 14, 14), PERIODIC (29, 14, 14), MANCH (10, 2, 2), ONEWIRE (9, 7, 7), PULSE (1, 1, 1), PWMBIT (1, 0, 0).

Generators (sim, argmax right; NEG5 right = UNKNOWN): vl48_len / r5_irall: gpio_toggle 1.00 / 1.00, parallel_bit .45 / .70, bounce_burst .23 / .61, random_burst .90 / .95, keyscan .07 / .62, held-out quadrature .22 / .71, held-out threshold_chatter .94 / .93, servo .96 / .98, pwm_sweep .85 / .89.

Sim errors (of 12,000 windows): vl48_len 888 (sirc 339 held-out, clock_burst 101, square 90, dshot 43 held-out); r5_irall 1,615 (sirc 388 held-out, square 257, dshot 162 held-out, clock_burst 113, pwm_fixed 92). The sim gate (>= .95) is missed by every model, as expected; the winner is the worst of the five on sim (.865) - the price of the IRDB flood and negative weighting the SEL5 rule does not see. Stated plainly:
- SEL5 coverage rose (.491 -> .611) with negatives held across all five sources, but coverage is still far below the .70 gate on this harder set (old VAL files + RESERVE).
- The IRDB-flood explanation is not supported: r5_irall (every IRDB entry) has the best SEL5 coverage, not the worst; it costs simulation instead (.865 vs .905 for r5_neg).
- old VAL negatives fall for r5_neg (.74); the winner keeps .84.
- VAL4 negatives (caliper) are TRAIN for the round-5 models, so VAL4's 1.00 says nothing for them.

**Artefacts: changed** (layout 2, 83-16-7, N_MIN 48): recogniser.hex/.bin/.json, recogniser_vectors.json and weights_varlen.json now hold r5_irall with t 32 / t_short 8; the previous vl48_len weights are kept as weights_vl48_len.json. tests/test_nn.py passes (19). Full table: build/nn/round5/round5.json; rerun: `python3 -m pemu.nn.round5 eval DUMPS IRDB VEVOR --weights DIR`. The final run (R3_FINAL=1, R4_FINAL=1 on r5_irall) is a separate step, by 13 Dec.
