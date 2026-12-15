# On-chip recogniser, round 8: the one FRESH4 run (rule written 2026-12-12, committed and pushed before FRESH4 is opened)

FRESH4 (ROUND4.md) is the only test set no model, threshold or rule has ever been scored on. This file fixes, before the run, what is scored, how, and what counts as the result. The owner approved the run. One run; no reruns to improve a score; nothing is tuned afterwards. FRESH-TEST and FRESH-IR (R3_FINAL) are **not** part of this run and stay locked. Code: `round8.py`.

## Rule (not edited after the run)

**Model: what the chip ships.** `recogniser.json` / `recogniser.hex` (layout 2, 784 words), checked by `python3 -s -E -m pemu.nn.round8 check`:
- `recogniser.json` SHA-256 `27a4c3ebbb2e39a7972b448f4aa1f8a8e44fff435beeb4e9167a1183bf0b7012`; `recogniser.hex` SHA-256 `81c6ef3b3dfda1d56e2008de5ee48baf0dfd7dda6f1d5f1dadba4772de092722`.
- It is **r6_ft** (ROUND6.md, kept by ROUND7.md): `onchip.pack(weights_varlen.json, t 32, t_short 8, K 5)` equals the hex word for word (`weights_varlen.json` SHA-256 `9be111c94fc8976606c23c5432769887fabc409e161733664b40a483b4d17158`, meta name r6_ft). 83-16-7, 1,534 B.
- PARAMS: t = 32 (128-run windows), t_short = 8 (shorter windows), K = 5, N_MIN 48, abandon after 16 timeouts. Thresholds are taken from the image; nothing is chosen on FRESH4.
- Every window is inferred with `onchip.infer` on the hex image (the bit-exact reference the firmware is tested against; 80 of 80 `recogniser_vectors.json` windows reproduced). The numpy path (`IntMLP.infer_np` on weights_varlen.json) is computed beside it and agrees on all 80 vectors; in the run it must agree on every FRESH4 window before any score is computed, otherwise the run stops with no score (a harness fault).

**Listening rule: what the shipped firmware runs.** Capture = `onchip.capture` (round 7's c0: N_MIN 48, 16 timeouts, run across a gap mod 2^16), cut from each recording exactly as round 7 cuts SEL5 (`round7._file_job`, auto CLKDIV, up to 20,000 edges per channel, first K = 5 windows). Vote = `onchip.vote`, the firmware's vote segment (test_recogniser_fw.py `test_vote_l1_*`): round 7's L1 "agree" rule, the wire answers a class when every answering window names it **and at least 2 windows answer**. A recording that ends before 5 windows gives fewer windows; on the chip the line would then go idle and the missing windows would be abandoned ("not sure"), so a wire needs 2 agreeing windows from its recording. This differs from round 7's L1 scoring, which lets a wire that gave a single window answer with 1; that figure is reported beside, not as the result.

**Set.** FRESH4 = the 40 files in `round4_fresh4_files.txt` (SHA-256 of the list `4d9ce0c7edfda7d80c7e809741f7188d9f190a00a9325feef42cec5de9ae5f47`): 39 sigrok-dumps files at `0ad13477abc959d37fc9a5acbd23901c371c9c76`, 1 VEVOR-TV-Lift-in-Apple-Home file at `5983a62122a24f0b9dbf3994c3a7ea0b1e47ca04`. Both repositories are shallow clones of those commits. The runner loads FRESH4 only through `round4.fresh4_catalogue` (needs R4_FINAL=1), checks that the catalogue's FRESH4 files equal the list and that every file matches its recorded SHA-256[:16], and stops otherwise. Checked now (metadata and hashes only, no window cut, no model): 40 of 40 files match.

**Labels: rounds 4 / 5 unchanged** (`round5.catalogue5`, which takes round 4's labels and round 5's negative sources; the FRESH4 split is round 4's hash). From metadata, before the run:

| family | wires | files |
|---|---|---|
| BUS (pairs; each also gives its clock as a PERIODIC wire) | 26 | dac/ad5626 1, i2c (24aa025uid 3, mlx90614 2, ad5258 5, 8564je 3), sht7x 1, sle4442 1, spi (allmodes 6, nes_gamepad 1, nrf24l01 2, spiflash 1) |
| PERIODIC (single) | 6 | led/5050rgbset_led_strip 2 files x R/G/B |
| PWMBIT | 1 | led/ws2812b_neopixel24 (DATA_IN) |
| NRZ | 24 | uart (counter 2, hello_world 1, kern 1, pan1321 5 files x 4) 22; VEVOR 13_button_sweep D1, D3 2 |
| negatives (UNKNOWN) | 8 | caliper/caliper0.55mm (DATA, CLK) 2, display/hd44780 customcharacter (RS, E, D4-D7) 6 |

So at most 83 scored wires (26 BUS + 32 PERIODIC + 1 PWMBIT + 24 NRZ) and 8 negative wires from 2 sources. MANCH, PULSE and ONEWIRE have no FRESH4 wire.

**Excluded or not scored, decided now.** No FRESH4 file is excluded by hand. Two mechanical rules, the same as every round: a wire is scored only if its recording holds >= 16 runs (varlen.wires); a file the reader cannot open gives no wire. Both lists are written into the result. Label notes from file names, not acted on: `spi_0x5a_cpol0_cpha0_trigger_clk_falling_incomplete` is a truncated SPI transfer (kept, BUS); `nes_gamepad_generated/south.sr` is a generated, not recorded, capture (kept, BUS); in `led_strip_red_press_off` some colour lines may be static (they then fall to the 16-run rule).

**Metrics** (thresholds t 32 / t_short 8; `round8.score`, the round-7 `score7` with the shipped vote):
- AwA = correct / answered over the scored wires; coverage = answered / scored wires; negatives rejected = negative wires answering "not sure" / negative wires. As rounds 5 and 7, a wire whose windows are mostly degenerate (strictly periodic) is right (scored wire) or rejected (negative) when it answers PERIODIC; a pair's BUS answer is the host-side combination of its clock and data windows (varlen.preds), as in every round.
- Per family: n / answered / correct; negatives per source: n / rejected.
- Single-window figures: every captured window (first 5 per wire, abandoned ones as abstentions) as its own answer (round 4's "1 window" column, varlen.score single=True).
- Wilson 95% intervals beside AwA, coverage and negatives (small n).
- Reported beside, choosing nothing: round 7's L1 scoring (a single-window wire may answer with 1), L0 majority vote, window counts, and **secondary negatives**: the control lines of the FRESH4 sigrok captures by round 5's CTRL probe-name rule (from metadata: 8564je INT# x 3, sle4442 RST, SPI CS / CS# x 9, pan1321 CTS# / RTS# x 20; 33 lines), scored as negatives on their own, not in the gate.

**Gate (ROUND5.md "Gates"), FRESH4 part:** AwA >= .95, coverage >= .70, negatives rejected >= .80, on the shipped vote; each reported PASS / FAIL, and the gate passes only if all three do. ROUND5.md's final gate pools sigrok FRESH-TEST with FRESH4 and adds FRESH-IR; those sets are not run here, so this verdict covers FRESH4 only. Weights 1,534 B <= 1,536 B (pass, known); the simulation gate (>= .95) is known missed (r6_ft .891, ROUND7.md) and is not part of this run.

**Result of record.** The first complete scored run (`R4_FINAL=1 python3 -s -E -m pemu.nn.round8 run DUMPS VEVOR`, from the commit that carries this file) is the result. It writes `round8_fresh4_result.json` (every wire's windows and answers) and refuses to run if that file exists. A crash before scores print is a harness fault: the harness may be fixed and the run repeated, labelled as such in the result. Any rerun after scores have printed is forbidden. No model, threshold, label or rule changes because of the result.

## Pre-run check of the runner (no FRESH4 file read)
`selftest` runs the same pipeline on non-FRESH4 data (R4_FINAL unset):
- **SEL5** (183 files; 2 unreadable "no_samplerate" files, as before): under the L0 majority vote it gives **1.000 / .600 / .831**, exactly round 7's published r6_ft SEL5 part (ROUND7.md Part A: 1.00 / .600 / .83), so the windows, wires, inference and scoring reproduce round 7. Round 7's L1 scoring: 1.000 / .640 / .838. Shipped vote (2 agreeing windows): 1.000 / **.400** (70 of 175) / .961. The gap is wires whose recording gives a single window (137 of 329 SEL5 wires): round 7's L1 and L0 let them answer with one window; the chip cannot.
- **VAL4** (30 files, including 4 VEVOR files): L0 1.000 / .327 (16 of 49), equal to round 7's VAL4 coverage for r6_ft; shipped vote 0 of 49 answered (25 of 49 wires give one window; no wire gives two agreeing answers).
- onchip.infer and numpy agreed on every window of both sets.

These are expected to make FRESH4's shipped-vote coverage well below .70; that is the honest chip figure and stays the result.

## Result (2026-12-12; the run of record)

Rule and runner committed in `7fc05bb` and pushed to `origin/fresh4-final` at 12:29:44 UTC (checked with `git ls-remote`); the run started from that commit, with a clean tree, at 12:29:48 UTC and finished in 4 s. Command: `R4_FINAL=1 python3 -s -E -m pemu.nn.round8 run DUMPS VEVOR` (DUMPS = sigrok-dumps at 0ad1347, VEVOR = VEVOR-TV-Lift-in-Apple-Home at 5983a62, shallow clones). First and only run: no crash, no rerun. Every wire's windows and answers: `round8_fresh4_result.json`. The `check` step inside the run passed (r6_ft, t 32 / t_short 8, K 5; hex = pack(weights_varlen.json); onchip = numpy on the vectors), the 40 files matched their SHA-256, and onchip.infer and numpy agreed on every FRESH4 window.

**Coverage.** 40 files, 61 catalogue rows, 0 unreadable. Scored: **69 wires** (BUS 24, PERIODIC 28 = 24 clocks + 4 LED lines, NRZ 16, PWMBIT 1) + **8 negative wires**; 212 windows (97 of 128 runs, 86 shorter, 29 abandoned); 8 wires gave no window. Not scored by the 16-run rule (14 of the 83 wires catalogued from metadata): nes_gamepad south (BUS + clock), spiflash 0x20 (BUS + clock), 8 NRZ lines, 2 lines of led_strip_red_press_off. Of the 33 control lines (secondary negatives) none reached 16 runs, so there is no secondary negatives figure.

**Shipped vote (onchip.vote, 2 agreeing windows), t 32 / t_short 8: the result.**

| metric | value | Wilson 95% | gate | verdict |
|---|---|---|---|---|
| AwA | **.545** (6 of 11) | .28-.79 | >= .95 | **FAIL** |
| coverage | **.159** (11 of 69) | .09-.26 | >= .70 | **FAIL** |
| negatives rejected | **.875** (7 of 8) | .53-.98 | >= .80 | PASS |
| **FRESH4 gate** | | | all three | **FAIL** |

Per family (n, answered, correct): BUS 24, 5, 3; PERIODIC 28, 6, 3; NRZ 16, 0, 0; PWMBIT 1, 0, 0. MANCH, PULSE, ONEWIRE: no FRESH4 wire. Negatives per source (n, rejected): caliper 2, 2; hd44780 6, 5.

Reported beside (choose nothing):

| scoring | AwA | coverage | negatives |
|---|---|---|---|
| round 7's L1 (1 window enough for a 1-window wire) | .821 (23 of 28) | .406 (28 of 69) | .500 (4 of 8) |
| L0 majority | .950 (19 of 20) | .290 (20 of 69) | .625 (5 of 8) |
| single window (200 windows; negatives over 20) | .778 | .270 | .750 |

Single window per family (windows, answered, correct): BUS 76, 22, 17; PERIODIC 90, 26, 19; NRZ 29, 5, 5; PWMBIT 5, 1, 1.

**What happened, from the per-wire file:**
- All 5 wrong answers are one confusion: on the Melexis MLX90614 (2 files) and Sensirion SHT7x I2C-like buses the clock windows are classed PWMBIT with enough margin, so 3 clock wires answer PWMBIT and 2 bus wires answer "PWMBIT + UNKNOWN". Every correct answer is an I2C or SPI bus or its clock (24AA025UID, AD5258, AD5626).
- No NRZ wire answers under the shipped vote: the sigrok UART recordings are short (most give 1 window), and windows that do exist mostly sit under the thresholds. The VEVOR 13_button_sweep lines never fill a 48-run window (every window abandoned).
- Most missed bus wires name the right family in every window, but with margins under t = 32 on full 128-run windows, so fewer than 2 windows answer (e.g. AD5258 read_once: margins 10-19; 8564je continuous read: 1 of 5 windows over 32).
- The one negative not rejected is an HD44780 line answering PERIODIC with two 128-run windows (margins 39, 45). Round 7's L1 would have accepted 3 more HD44780 lines on single windows (ONEWIRE, ONEWIRE, PULSE).

**Limits, stated plainly.**
- Small n: 69 scored wires from 38 files, 11 answers, 8 negative wires from 2 sources. The intervals above are wide; the AwA and coverage failures are clear nonetheless (both upper bounds are below the gate).
- FRESH4 is narrow: BUS / clock lines are 52 of 69 scored wires; no MANCH, PULSE or ONEWIRE; one PWMBIT wire; NRZ is UART from one sigrok directory family plus one VEVOR file.
- The recordings are finite. The shipped vote needs 2 agreeing windows from what the recording holds; a live wire on the chip would keep sending, so short captures (most NRZ files) understate what the chip would answer on continuous traffic. Round 7's L1 column shows that bound (.406 coverage), and it too fails the gate.
- This is the FRESH4 part of ROUND5.md's final gate only. FRESH-TEST and FRESH-IR were not run and stay locked.
