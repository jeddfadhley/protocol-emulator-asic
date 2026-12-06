# On-chip recogniser, round 7: declarations (2026-12-06, committed before any round-7 training or evaluation)

Incumbent: **r6_ft** (weights_varlen.json, 83-16-7, t 32 / t_short 8; SEL6 AwA .984 / coverage .472 / negatives .81). Its main weakness is coverage: on the bursty new wires of SEL6 every model answered only 14-23%. Round 7 has three goals, in the owner's order: (1) raise coverage, (2) use the round-7 MANCH / PWMBIT / PERIODIC / negative data, (3) cap each real source's weight. Unchanged: FRESH-TEST, FRESH-IR and FRESH4 stay locked and are never loaded (R3_FINAL / R4_FINAL are never set); the gates; the final locked run is a separate step by 13 Dec. Code: `round7.py`; split `r7_split.json`.

Before this file was committed, only data were looked at: the split, chip-window counts per listening rule (no model, no prediction) and the TRAIN7-REAL counts below.

## Size budget: no bigger net
v5's packet RAM (docs/v5-stage-designs.md 3.4, onchip.py layout 2) is already full: model + PARAMS 0x000-0x30F (784 words), FEAT 83, HID 16, VOTES 7, SCRATCH 5, time-stamps 129 = 1,024 of 1,024 words. One more hidden neuron (83-17-7) needs 51 more model words (a 44-word hidden row and one more word in each of the 7 output rows) and one HID word; there is no room unless stage 7's second RAM is built, and stage 6 was chosen instead. It would also pass the 1,536 B weight gate (83-16-7 is 1,534 B; 83-17-7 about 1,630 B). MAC time is not the limit (about 3,000 clocks = 60 us per window; +1 neuron about +180 clocks). So the shape stays **83-16-7**.

## Data
- **Copyleft left out as a group (owner):** mvb, ds18b20, vidgrok, ccd-jeep, tuya (GPL), jeti (MPL), crsf (GPL), usbpd-lukasz (GPL). Their files are not opened in round 7 (the catalogue is built from the permissive sources only). Consequences, stated: no new ONEWIRE wire at all (ds18b20 was the only one); new PERIODIC only from mcs04's two clocks.
- **Used:** the 19 permissive round-7 sources (18 with wires): 33 MANCH, 2 PWMBIT, 2 PERIODIC, 15 NRZ + 1 hla-stream, 14 BUS, 81 negative wires (R7_DATA.md; catalogue rebuilt over these sources only: identical counts).
- **Split, fixed before training** (`r7_split.json`): crc32(source + "|r7") % 3 == 0 -> SEL7, else TRAIN. Then, for MANCH and PWMBIT (families with >= 2 sources), if one side holds none of the family's sources, that family's source with the smallest crc moves there; then SEL7 must hold a negative source of >= 5 wires (else the next TRAIN source with one moves). Applied: PWMBIT had both sources on SEL7, so **alientek moved to TRAIN**. Result:
  - SEL7 slice (9 sources): usbpd-saleae (MANCH 1), govee (PWMBIT 1), mcs04 (PERIODIC 2 clocks, negatives 5), adamshal (NRZ 2), gardtec (NRZ 4), g11-battery (NRZ 1), f-steff (NRZ 3), siddacious (BUS 6).
  - TRAIN slice (10 sources): usbpd-jimknopf (MANCH 12), usbpd-briansune (MANCH 3), bep-433 (MANCH 16), alientek (MANCH 1, PWMBIT 1, NRZ 5, BUS 1), mac-se (negatives 64), grbl (negatives 3), emotion (BUS 4, negatives 8), hla-stream (NRZ 1), gptechinno-i2c (BUS 2), lazysig (BUS 1, negative 1); wuxx-dslogic has no wire.
  - Checked: cataloguing the TRAIN sources alone gives exactly the TRAIN entries of the whole permissive catalogue (151 entries), and the same for SEL7 (27), so the duplicate rule does not leak across the split.
- **Per-source cap (owner goal 3):** in TRAIN7-REAL every round-6 and round-7 source contributes at most **CAP = 300** chip windows (before repeats); a source over the cap keeps 300 windows drawn by a generator seeded with crc32(source). Not capped: round 5's real data (sigrok TRAIN directories, VEVOR, every IRDB-TRAIN entry: r5_irall's / r6_ft's data; IRDB is one database of many brands, and its round-5 negatives are all under 300).
- **TRAIN7-REAL** = round 5's real5_all_48 (18,209 windows) + 3,103 new windows (round-6 TRAIN + round-7 TRAIN, after the cap). Capped: r6:scsi-pce 2,221 -> 300, r6:scottapotamas 1,073 -> 300, r6:edf 613 -> 300, r7:mac-se 1,205 -> 300. New windows by family after the cap: MANCH 321, NRZ 574, PERIODIC 526, PULSE 250, PWMBIT 20, UNKNOWN 1,412. (Round 6 trained on 5,267 new windows, 3,563 of them negatives, 2,221 from scsi-pce.) Windows as round 6 (N_MIN 48, <= 20 per wire, a pair's clock PERIODIC, negatives UNKNOWN with short ones x 2). Round-7 windows are cut from up to 20,000 edges per channel (round 6: 20 x 130 + 64), which only matters for wires with many sub-6-tick glitches (mac-se: 1,205 windows here vs 1,145 in R7_DATA.md).
- Mix as rounds 5-6: real positives x 20 (r7_ft_r40: x 40), real negatives repeated to 30% of the real mass; generated = round 5's (g3 + g4 + servo / pwm_sweep, NEG3 + NEG5 at 25%).

## Selection set
**SEL7 = SEL5 + the round-6 SEL6 slice + the round-7 SEL7 slice**, scored per wire with voting, as round 6. Negative sources: round 5's (z80, gpib, hd44780, stepper_motor, ctl:spi), r6:<source>, r7:<source>; the per-source floor applies to every source of >= 5 wires (r7:mcs04 has exactly 5). SEL5 and SEL6 were seen before (r6_ft's thresholds were chosen on SEL6); only the SEL7 slice is new, and it is small. Parts are reported separately.

Windows are rebuilt from the captures for every listening rule (below) with `round7.capture7`; rule L0 is exactly `onchip.capture` (checked on 3,000 random edge trains) and gives SEL7 window counts shown in "Counts".

## Part A: the model (under today's chip rule L0)
| name | what |
|---|---|
| r6_ft | incumbent, unchanged |
| r7_ft | r6_ft warm start, 10 + 20 epochs, TRAIN7-REAL (capped) |
| r7_irall | fresh training, r6_irall's recipe (40 + 30 epochs), same data |
| r7_ft_r40 | r6_ft warm start, 10 + 20 epochs, real positives x 40 (more weight on real windows, where coverage is lost) |

All 83-16-7, QAT, lr 3e-3, seed 1, trained once on GitHub (nn-search, 3 shards). No reruns, no added candidates.

**Selection (round 5's rule, on SEL7, rule L0):** per model, t and t_short from T_GRID3, both >= 8: the largest SEL7 coverage with AwA >= .95, pooled negatives >= .80 and >= .60 in every negative source of >= 5 wires (a mostly-degenerate negative wire answering PERIODIC counts as rejected); else the best AwA + negatives; ties to larger t. **Replacement:** the best retrained model (constraints met, then coverage) replaces r6_ft only if it meets every constraint and its SEL7 coverage is >= .03 above r6_ft's (at r6_ft's own SEL7 thresholds). Otherwise r6_ft stays and the artefacts are not changed.

## Part B: listening rules (coverage on bursty traffic)
Evaluated for the Part-A winner (and for r6_ft, reported). The models are trained on L0 windows only; Part B does not retrain.

| rule | capture | K | vote | firmware change it would need |
|---|---|---|---|---|
| L0 | today: N_MIN 48, abandon after 16 timeouts, run across a gap stored mod 2^16 | 5 | majority of the K windows (abstentions count against) | none |
| L1 | as L0 | 5 | **agree**: >= 2 answering windows of one class and no window answering another class (1 answer if the wire gave a single window); abstentions do not count against | vote segment only |
| L2 | as L0 | **7** | agree | vote + the window counter word (S_W sits at VOTES + 5 today; VOTES has room for 7) |
| L3 | **abandon after 64 timeouts** (longer listening) | 7 | agree | + the timeout counter in capture |
| L4 | **restart**: a timeout with < N_MIN runs stored drops them and the window starts again at the next edge (windows hold only gap-free bursts) | 7 | agree | + capture |
| L5 | **N_MIN 32** | 7 | agree | + one constant in capture (79 -> 95) |
| L6 | **join, saturated**: the run across a gap is stored as 65,535 instead of mod 2^16 | 7 | agree | + capture (store a stamp 65,535 after the last) |

Thresholds per rule chosen exactly as Part A. The best rule (constraints met, largest SEL7 coverage; ties to the earlier rule) is **recommended** only if its coverage is >= .03 above the same model's L0. A recommendation is a specification for the firmware owner (branch C); it changes no artefact here (the artefacts hold weights, t, t_short and K = 5, which today's firmware runs). Seven rules on one set is a multiple comparison: the recommended rule's SEL7 gain is optimistic, and the locked final run would be the honest check.

## What counts as a win
- Part A: a retrained model replacing r6_ft by the rule above. 
- Part B: a recommended rule by the rule above.
- Neither reaching the .70 coverage gate on SEL7 is expected; it will be reported as missed if missed.
Reported beside (choosing nothing): per-family answer rates, the three SEL7 parts, negatives per source, old VAL, VAL4, IRDB-VAL, simulation (round 5's sim set and generators).

## Artefacts
Only if Part A replaces r6_ft: recogniser.hex/.bin/.json, recogniser_vectors.json, weights_varlen.json (r6_ft kept as weights_r6_ft.json); then tests/test_nn.py and the recogniser vector tests. Part B changes nothing.

## Gates and final run (unchanged)
As ROUND5.md / ROUND6.md: sigrok FRESH-TEST + FRESH4: AwA >= .95, coverage >= .70, negatives >= .80; FRESH-IR AwA >= .95, coverage >= .70; weights <= 1,536 B; sim >= .95 (expected to be missed). Run once, separately, by 13 Dec; not here.

## Counts (no model)
`python3 -s -E -m pemu.nn.round7 counts DUMPS VEVOR` (chip windows, no model). SEL7 = 293 scored wires (SEL5 175, SEL6 slice 92, SEL7 slice 26: NRZ 10, BUS 6 + their 6 clocks, PERIODIC 2, MANCH 1, PWMBIT 1) + 212 negative wires (SEL5 154, SEL6 slice 53, r7:mcs04 5). Under L0 the SEL5 and SEL6 wire sets equal round 6's.

Windows over all of SEL7 (505 wires; K = 5 for L0 / L1, K = 7 otherwise):

| capture | K | windows | 128 runs | shorter | abandoned | wires with no window |
|---|---|---|---|---|---|---|
| c0 (L0, L1) | 5 | 1,728 | 947 | 610 | 171 | 47 |
| c0 (L2) | 7 | 2,235 | 1,292 | 731 | 212 | 47 |
| c64 (L3) | 7 | 2,226 | 1,299 | 796 | 131 | 48 |
| crs (L4) | 7 | 2,203 | 1,279 | 643 | 281 | 54 |
| c32 (L5) | 7 | 2,282 | 1,285 | 853 | 144 | 23 |
| csat (L6) | 7 | 2,235 | 1,292 | 731 | 212 | 47 |

Plainly: most wires already give their windows; abandoned windows are about 10%; N_MIN 32 halves the wires with no window (47 -> 23); 64 timeouts cut abandoned windows by about 40%; the restart rule abandons more. csat changes the stored gap runs only (same window counts as c0).

## Results (2026-12-06; declarations, split and code in 56e1893, before any of these)

Training on GitHub (nn-search run 47644209381, 3 shards, all green: r7_irall 581 s, r7_ft 766 s, r7_ft_r40 606 s including data generation). TRAIN7-REAL built in CI equal to the local build (18,209 + 3,103 windows, same per-source counts after the cap); real negatives 30.1% of the real mass. The only code change after the declarations: a guard in a log line of `evaluate_all` (no effect on any number).

Check: the evaluation code gives r6_ft exactly its round-6 SEL6 numbers (.984 / .472 / .81 at t 32 / t_short 8).

### Part A (rule L0, today's firmware)
| model | t / t_short | **SEL7 AwA / cov / neg** | SEL5 part | SEL6 slice | SEL7 slice | old VAL | VAL4 | IRDB-VAL AwA / cov | sim all / trained / held-out |
|---|---|---|---|---|---|---|---|---|---|
| **r6_ft (incumbent, stays)** | 32 / 8 | **.985 / .444 / .81** | 1.00 / .600 / .83 | .905 / .228 / .74 | 1.00 / .154 / 1.00 | 1.00 / .406 / .87 | 1.00 / .327 / 1.00 | .998 / .718 | .891 / .917 / .809 |
| r7_ft | 24 / 8 | .984 / .423 / .84 | .990 / .594 / .86 | .941 / .185 / .77 | 1.00 / .115 / 1.00 | 1.00 / .426 / .90 | 1.00 / .224 / 1.00 | .991 / .719 | .865 / .882 / .810 |
| r7_irall | 32 / 12 | .982 / .375 / .85 | .990 / .549 / .89 | .917 / .130 / .72 | 1.00 / .077 / 1.00 | .973 / .366 / .87 | 1.00 / .286 / 1.00 | .998 / .689 | .885 / .908 / .807 |
| r7_ft_r40 | 32 / 8 | .975 / .413 / .84 | 1.00 / .600 / .86 | .786 / .152 / .77 | 1.00 / .077 / 1.00 | 1.00 / .396 / .94 | 1.00 / .327 / 1.00 | .999 / .712 | .866 / .885 / .801 |

Every row meets the constraints (tightest: r6:gustavomurta 18-21 / 30). Per family, answered / correct of n (r6_ft; r7_ft): NRZ 70/69, 65/63 of 118; BUS 24/24, 21/21 of 71; PERIODIC 27/26, 22/22 of 78; MANCH 2/2, 5/5 of 11; ONEWIRE 6/6, 8/8 of 9; PULSE 1/1 of 1; PWMBIT 0, 2/2 of 5.

**Part A result: r6_ft stays.** The best retrained model, r7_ft, has SEL7 coverage .423, below r6_ft's .444 (it needed +.03). The new data did what it could for the weak families (r7_ft answers 5 of 11 MANCH and 2 of 5 PWMBIT wires, all correctly, against 2 and 0), and rejects more negatives (.84), but it answers fewer BUS / clock / NRZ wires, so total coverage fell. Fresh training (r7_irall) and doubling real positives (r7_ft_r40) were worse. Simulation also fell (.891 -> .865). **Artefacts: unchanged** (recogniser.hex/.bin/.json, recogniser_vectors.json, weights_varlen.json still hold r6_ft, t 32 / t_short 8); tests/test_nn.py passes (23).

### Part B (listening rules, r6_ft)
| rule | t / t_short | SEL7 AwA / cov / neg | SEL6 slice cov | SEL7 slice cov | answered of n: NRZ / BUS / PERIODIC / MANCH / ONEWIRE / PWMBIT |
|---|---|---|---|---|---|
| L0 (today) | 32 / 8 | .985 / .444 / .81 | .228 | .154 | 70 / 24 / 27 / 2 / 6 / 0 |
| L1 agree vote, K 5 | 32 / 8 | .987 / .512 / .82 | .359 | .192 | 75 / 30 / 32 / 4 / 8 / 0 |
| L2 + K 7 | 32 / 8 | .987 / .515 / .81 | .380 | .192 | 76 / 30 / 32 / 4 / 8 / 0 |
| L3 + 64 timeouts | 32 / 12 | .986 / .498 / .84 | .380 | .192 | 71 / 30 / 32 / 4 / 8 / 0 |
| L4 + restart at gaps | 32 / 8 | .993 / .488 / .83 | .359 | .192 | 71 / 30 / 31 / 2 / 8 / 0 |
| L5 + N_MIN 32 | 32 / 12 | .987 / .515 / .82 | .380 | .192 | 73 / 31 / 33 / 4 / 9 / 0 |
| **L6 + gap run saturated** | 32 / 8 | **.987 / .519 / .80** | .380 | .231 | 77 / 30 / 32 / 4 / 8 / 0 |

**Part B result: L6 is recommended by the declared rule** (+.075 coverage over L0, AwA .987), i.e. for the firmware: the "agree" vote, K = 7, and the run across a gap stored as 65,535. Stated plainly:
- Almost all of the gain is the vote rule alone: **L1 (vote change only, K = 5) gives .512 (+.068)** with the smallest firmware change (the vote segment) and slightly more negative margin (.82). K = 7 and the saturated gap add .007 between them, inside noise for 293 wires, and L6 sits exactly on the .80 negatives floor.
- On the bursty round-6 slice coverage rises from .228 to .36-.38: the windows were there, but one or two abstaining windows vetoed every wire under the majority rule.
- Longer listening (L3) and restart-at-gaps (L4) help less than the vote; N_MIN 32 halves the wires with no window but adds little coverage.
- Seven rules on one set: the gain is optimistic; the models were not retrained for any rule. Coverage stays far below the .70 gate on SEL7 under every rule.
- Nothing in Part B changes an artefact. The firmware (branch C) would have to change the vote (and, for L6, K and capture) before the recommended thresholds apply; until then the chip runs L0 with r6_ft, t 32 / t_short 8.

Full numbers: build/nn/round7/round7.json and eval.log; rerun: `python3 -s -E -m pemu.nn.round7 eval DUMPS IRDB VEVOR --weights DIR`. The final locked run (R3_FINAL=1, R4_FINAL=1, on r6_ft) stays a separate step by 13 Dec; it was not run.
