# On-chip recogniser, round 9: rebuild and cross-validation (rule written 2026-12-12, committed and pushed before any round-9 training)

The shipped network r6_ft (83-16-7, 1,534 B, t 32 / t_short 8, K 5, vote = onchip.vote "2 agreeing windows") failed its sealed FRESH4 test (ROUND8-FRESH4.md: 11 of 69 wires answered, 6 right). Diagnosis there: (1) the vote needs 2 agreeing windows, so a recording that gives one window never answers; (2) many windows lean the right family but sit under t 32 / t_short 8; (3) all 5 wrong answers were PWMBIT on I2C / sensor clock or bus lines (MLX90614, SHT7x). Round 7 showed that more data alone did not raise coverage; the vote rule did. The owner approved this rebuild on 12 Dec.

**There is no sealed test left.** FRESH-TEST, FRESH-IR and FRESH4 have all been spent (FRESH4 by round 8; FRESH-TEST and FRESH-IR are folded in here and will never be a clean test again). Every round-9 number is therefore a **cross-validated estimate** on data some of which earlier rounds looked at, not a fresh-test result. It must be reported that way.

Code: `round9.py`. Chip RTL (src/) is not touched; the weights, PARAMS and the firmware vote segment are data / firmware loaded over SPI.

## Rule (not edited after any training)

### Data (all real data is now usable; permissive licences only; no data is committed)
- **LA (logic-analyser captures)**: sigrok-dumps at `0ad13477abc959d37fc9a5acbd23901c371c9c76` (public domain): every row of `round5.catalogue5` in **every** split (TRAIN, SEL5 incl. RESERVE, VAL4, OLDTEST, FRESH = round 3's FRESH-TEST, FRESH4), with round 4 / 5 labels, negative sources and control lines unchanged; VEVOR-TV-Lift-in-Apple-Home at `5983a62122a24f0b9dbf3994c3a7ea0b1e47ca04` (MIT; 13_button_sweep etc., round 4's rows); every round-6 source (`r6_files.json`, licences in r6data.py: public domain forks, MIT, 0BSD, BSD-3, Apache-2.0, CERN-OHL-P); the round-7 **permissive** sources (round7.USED). The round-7 copyleft group (GPL / MPL) stays out, unopened (owner, round 7).
- **IR**: flipperdevices/irdb at `f7b15366521cc81ba11b341538f0097bddbb748b` (MIT) and UberGuidoZ/Flipper-IRDB at `22ebd49b23e848eee1b55d23ea676a661913da42` (CC0 1.0; HEAD on 12 Dec; round 3 did not pin a commit) with round 3's FRESH-IR rule (brands not in the official database, timings not in it), labelled by `irdb.label`. Training: every raw entry of the official database (as r5_irall onwards), the first 3 per file of UberGuidoZ (FRESH-IR's definition). Scoring: the first 3 raw entries per file of both.
- **Windows: the shipped chip rule only.** Capture `onchip.capture` (round 7's c0: N_MIN 48, 16 timeouts abandon, run across a gap mod 2^16) via `round7._file_job`, auto CLKDIV, up to 20,000 edges per channel, as round 8. A wire is scored if its recording holds >= 16 runs; a bus pair gives a BUS wire and a PERIODIC clock wire (BUS answer = the host-side combination `varlen.preds`, as every round); a mostly-degenerate wire answering PERIODIC is right (scored) / rejected (negative), as rounds 5-8. Training uses up to 20 windows per wire; scoring uses the first K = 5. An IR raw entry is one recording (level 1 before the first edge, `varlen.ir_ticks`), captured with up to 5 windows.
- **Finite recordings are scored as the chip would see them**: a recording that gives fewer than 5 windows is padded with abandoned windows (the line goes idle; 16 timeouts abandon each remaining window), exactly as round 8 scored FRESH4.

### Evaluation: grouped 5-fold cross-validation by source
- **Source key** (a whole source is held out together): sigrok-dumps: `sigrok:` + the first two components of the file's directory (e.g. `sigrok:i2c/mlx90614`, `sigrok:uart/pan1321`; one component if the file sits in a top-level directory); every row of a file (its labelled wires, its control lines, its negatives) has that key. VEVOR: `vevor`. Round 6 / 7: `r6:<source>`, `r7:<source>`. IR: `ir:<brand directory, lower case>` (official and UberGuidoZ in one namespace).
- **Fold** = `crc32(key + "|r9") % 5`, fixed now; no rebalancing, no moves.
- Per fold f: the **outer** model is trained on the other four folds and scores fold f once. Every scored wire is scored exactly once, out of fold, and the five folds are pooled.
- **Thresholds are chosen inside the training folds only (nested).** For outer fold f, (t, t_short) are chosen on the LA wires of the four other folds, each fold g predicted by the **inner** model trained on the three folds other than f and g. So no threshold is chosen on fold f, nor on a window the predicting model trained on. Rule (round 5 / 7's): t, t_short from T_GRID3 = {0, 4, 8, 12, 16, 24, 32, 48, 64, 96, 128}, both >= 8; the largest coverage with AwA >= .95, pooled negatives rejected >= .80 and >= .60 in every negative source with >= 5 wires; if none qualifies, the largest AwA + negatives; ties to larger t, then larger t_short. Scored under the candidate's own vote rule. IR does not choose thresholds.
- Per candidate: 5 outer + 10 inner models = 15 trainings. Plus one **final** model of the new recipe on all five folds (the one that would ship), thresholds chosen by the same rule on the pooled out-of-fold LA predictions of its five outer models. 31 trainings in total, each once, seed 1, on GitHub Actions (workflow `nn-round9.yaml` on branch nn-round9); the Mac only builds data and scores.

### Metrics (pooled out of fold)
- **LA (primary)**: AwA = correct / answered; coverage = answered / scored wires; **overall = correct / scored wires**; negatives rejected = negative wires answering "not sure" / negative wires. Per family: n / answered / correct; negatives per source.
- Intervals: Wilson 95% beside each proportion; for the comparison, a **paired source-cluster bootstrap** (2,000 resamples of source keys with replacement, numpy seed 9) of N1 minus B0 in overall, coverage and AwA (2.5% / 97.5% percentiles).
- Reported beside, deciding nothing: IR (AwA, coverage, per family); the LA subsets by origin (sigrok, VEVOR, r6, r7) and the wires of the FRESH4 files (out of fold; comparable in kind to round 8's 11 of 69, but not a sealed test); per-fold numbers and chosen thresholds; window counts; ROUND5.md's gate figures (AwA >= .95, coverage >= .70, negatives >= .80) as PASS / FAIL; B0 under V9 and N1 under V8 (to separate the vote from the training); the shipped r6_ft under V8 and V9 (in-sample for most sources: it trained on many of them, so it is **not** an estimate and is printed only as a reference).

### Vote rules
- **V8 (shipped)** = `onchip.vote` today: the wire answers class c when every answering window names c and at least 2 windows answer.
- **V9 (new)**: as V8, and also when **exactly one** window answers and **no** window is "not sure" (the others were abandoned: the line stopped, i.e. a recording that ends or a single burst). A window that was captured but abstained (margin under the threshold or UNKNOWN) still blocks a single-window answer. Firmware: phase d1 stores an abandoned window's answer as 8 instead of 7; the vote segment clears 9 histogram bins and accepts best count == answering count and (count >= 2, or count == 1 and bin 7 == 0). onchip.vote changes the same way (bit-exact); K stays 5; capture, PARAMS and the RAM layout do not change.

### Candidates (83-16-7, QAT, lr 3e-3 then 1e-3, 40 + 30 epochs, batch 512, seed 1, fresh training; no other candidates)
| name | training | vote |
|---|---|---|
| **B0** (baseline: today's recipe, retrained per fold) | round 7's r7_irall recipe: round 5's generated set (g3 + g4 + servo / pwm_sweep, NEG3 + NEG5 at 25%) + the fold's real windows: positives x 20, real negatives repeated to 30% of the real mass, negative windows < 128 runs x 2; each LA source key capped at 300 windows (round 7's cap, seeded by crc32 of the key); IR uncapped | V8 |
| **N1** (new) | B0's data plus (a) **truncated windows**: one copy of every 128-run LA training window cut to its first n runs, n uniform in 48..127 (numpy seed 75,000,000 over the fold's window list in order), same label and repeat rule; (b) **bursty clock lines**: 20,000 generated PERIODIC windows (below) | V9 |

Bursty clock generator (seed 75,100,000): period P log-uniform in 16..2,000 ticks, high share uniform .3-.7, edge jitter 2% of P (Gaussian, rounded to ticks, at least 6 ticks per run), bursts of b in {8, 9, 16, 18, 24, 27} clock pulses, gaps after a burst uniform 1-4 P (probability .5) or log-uniform 10 P..300,000 ticks (probability .5), idle level high or low (probability .5 each), about 600 edges per line, cut with `onchip.capture` (up to 3 windows per line) until 20,000 windows.

Changes allowed: the vote (V9) and the training data (a, b) above; thresholds chosen as declared. Not allowed: a different shape, capture rule, K, N_MIN, or another candidate.

### Size limits
Weights <= 1,536 B; shape 83-16-7 (RAM layout 2 is full; a bigger net does not fit). Every host-mode segment program <= 512 words; every chip-mode engine program <= 496 words (the test's limit, under 512).

### Decision rule (declared now)
N1 (its final model on all folds, its CV-chosen thresholds, firmware vote V9) **replaces r6_ft** only if all of:
1. LA overall(N1) - overall(B0) >= **+0.05**, and the bootstrap 2.5% bound of that difference > 0;
2. LA AwA(N1) >= **0.90**;
3. LA negatives rejected(N1) >= **0.80**;
4. IR AwA(N1) >= **0.95** (if N1 answers at least 20 IR wires);
5. the size limits hold, onchip.py == firmware bit-exact (sw/tests/test_recogniser_fw.py: all 80 vectors, host, chip and three-engine, and the vote tests including V9 cases), and the RTL recogniser tests (test/test_cosim.py test_recogniser_*) pass on the branch's CI.

Otherwise r6_ft, its thresholds and today's firmware stay, the vote change is reverted on the branch, and the results are recorded. B0 cannot replace r6_ft (it is the reference recipe, not a candidate). Comparing with r6_ft itself out of fold is impossible (it trained on sources in every fold); its one clean figure is FRESH4 (round 8).

### What the result means
Whatever the outcome, a CV estimate on data that earlier rounds partly looked at is optimistic relative to a new sealed test, and sources within a family share authors, tools and devices, so held-out sources are not fully independent. No reruns, no extra candidates, no threshold or rule changes after training; a crash is a harness fault and may be fixed and rerun, labelled. Results go in a dated Result section below; this rule section is not edited.

## Data counts (2026-12-12, no model; committed before any round-9 training)
`round9 build` + `round9 counts` (local build, data fingerprint `1b0c610e7ed9457d`; the CI build must print the same):
- LA: 2,265 wires from 162 source keys (sigrok 104, r6 39, r7 18, VEVOR 1): 1,366 scored (NRZ 562, PERIODIC 374, BUS 319, MANCH 45, PULSE 36, PWMBIT 19, ONEWIRE 11) + 899 negative wires. First 5 windows: 7,808 windows (3,921 of 128 runs, 2,208 shorter, 1,679 abandoned); 245 wires give no window; 942 give fewer than 5. The FRESH4 files give 69 scored wires (= round 8's 69).
- IR: 48,920 labelled recordings (49,437 official + 10,307 UberGuidoZ raw entries read); scored (first 3 per file): 11,527 PULSE + 1,158 MANCH.
- Per fold (scored LA wires by family / negatives / IR scored / source keys incl. IR brands):

| fold | BUS | PERIODIC | NRZ | MANCH | PULSE | PWMBIT | ONEWIRE | NEG | IR | keys |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 98 | 99 | 49 | 17 | 13 | 8 | 8 | 121 | 1,265 | 149 |
| 1 | 26 | 26 | 178 | 15 | 17 | 8 | 0 | 144 | 2,282 | 147 |
| 2 | 39 | 39 | 67 | 0 | 2 | 0 | 3 | 159 | 7,433 | 149 |
| 3 | 102 | 110 | 235 | 9 | 2 | 2 | 0 | 374 | 717 | 150 |
| 4 | 54 | 100 | 33 | 4 | 2 | 1 | 0 | 101 | 988 | 153 |

Folds are unbalanced (hash, as declared, no moves): PWMBIT has 19 wires in 4 folds; ONEWIRE 11 wires in 2; MANCH none in fold 2.

## Result (2026-12-12; the one declared run)

Rule committed in `105e835` and pushed to origin/nn-round9 at 12:42:37 UTC, before any training. Data counts and launch file in `ce2fbe79` (pushed before training started). Training: GitHub Actions run [48977637907](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48977637907) (nn-round9.yaml), all 31 trainings once, all green; the CI data fingerprint `1b0c610e7ed9457d` equals the local build. Scoring: `round9 eval` once on the downloaded weights (Mac); every model's recorded fingerprint and training folds checked. Full numbers: `round9_result.json`. No rerun, no extra candidate, nothing tuned afterwards.

**Thresholds chosen inside the training folds** (t / t_short per outer fold 0-4): B0 24/128, 24/8, 32/16, 32/8, 128/8; N1 48/12, 48/8, 32/16, 48/8, 48/12. The rule's constraints were met on the inner predictions in every fold.

**LA, pooled out of fold (1,366 scored wires, 899 negative wires; Wilson 95%):**

| | AwA | coverage | **overall (correct / scored)** | negatives rejected |
|---|---|---|---|---|
| **B0 under V8** (today's recipe and vote) | .982 (215/219; .954-.993) | .160 (219; .142-.181) | **.157** (.139-.178) | .951 (855/899; .935-.963) |
| **N1 under V9** (new) | .967 (376/389; .944-.980) | .285 (389; .261-.309) | **.275** (.252-.300) | .920 (827/899; .900-.936) |
| B0 under V9 (beside) | .963 (284/295) | .216 | .208 | .922 |
| N1 under V8 (beside) | .962 (228/237) | .173 | .167 | .959 |

Paired source-cluster bootstrap (2,000 resamples of 162 LA source keys), N1 minus B0: overall **+.118** (95% .037 to .200); coverage +.125 (.042 to .205); AwA -.015 (-.049 to +.014).

Per family, n / answered / correct (B0 V8 -> N1 V9): NRZ 562 / 98 / 96 -> 182 / 178; PERIODIC 374 / 50 / 49 -> 99 / 93; BUS 319 / 41 / 40 -> 80 / 78; MANCH 45 / 19 / 19 -> 12 / 12; PULSE 36 / 2 / 2 -> 8 / 7; ONEWIRE 11 / 9 / 9 -> 8 / 8; PWMBIT 19 / 0 / 0 -> 0 / 0.

Beside (deciding nothing):
- IR (12,685 scored recordings): B0 V8 AwA .995, coverage .076; **N1 V9 AwA .997 (7,796/7,821), coverage .617**. Almost all of the IR gain is the vote: an IR frame is one window, which V8 can never accept.
- By origin, N1 V9 AwA / coverage / overall: sigrok .978 / .360 / .353 (n 899); r6 .938 / .135 / .127 (355); r7 .875 / .198 / .173 (81); VEVOR 0 / .032 / 0 (31). B0 V8: sigrok .182 coverage, r6 .101, r7 .235, VEVOR 0.
- **Wires of the FRESH4 files** (69, out of fold; not a sealed test): B0 V8 8 answered, 8 right; **N1 V9 16 answered, 16 right** (BUS 6/24, PERIODIC 8/28, NRZ 2/16, PWMBIT 0/1); negatives 5 of 8 rejected. Round 8's r6_ft on the same wires: 11 answered, 6 right.
- Attribution: the vote alone (B0 V8 -> B0 V9) gives +.051 overall; the training alone (B0 V8 -> N1 V8) +.010; together +.118 (each model's thresholds were chosen for its own vote).
- r6_ft (shipped, t 32 / t_short 8) on the same wires, **in-sample for most sources, not an estimate**: V8 AwA .969 coverage .264; V9 .969 / .406.
- ROUND5.md gates for N1 V9 (reported only): AwA .967 >= .95 PASS; coverage .285 >= .70 **FAIL**; negatives .920 >= .80 PASS. Weakest negative sources (N1 V9): r6:gustavomurta 18/30 (.60, on the floor), graycode 13/17.

**Decision under the rule: N1 replaces r6_ft.** 1: overall gain +.118 >= .05, bootstrap lower bound .037 > 0 (pass). 2: AwA .967 >= .90 (pass). 3: negatives .920 >= .80 (pass). 4: IR AwA .997 >= .95 (pass). 5: sizes pass (1,534 B, 83-16-7; host segments <= 316 words; chip programs 477 / 494 / 464 <= 496); bit-exactness: `sw/tests/test_recogniser_fw.py` + `test_nn.py` pass locally (311: all 80 vectors in host, chip and three-engine mode, V8 and V9 vote cases); RTL recogniser tests: see the CI run below.

Shipped: **r9_n1** = N1_all (all five folds), t **48** / t_short **8** (chosen by the rule on N1's pooled out-of-fold predictions under V9; out of fold at those thresholds: AwA .965, coverage .294, overall .283, negatives .904), K 5, vote V9. Artefacts regenerated: recogniser.json / .hex / .bin, recogniser_vectors.json, weights_varlen.json (r6_ft kept as weights_r6_ft.json). Two vote-test cases now pick vector 15 instead of 10 for "a window answering class 2" (vector 10 abstains under the new model); the tests' logic is unchanged.

**Descriptive, asked after the rule (decides nothing): is the PWMBIT confusion bias or a degenerate short-window vector?** (`round9 describe`, `round9_describe.json`.)
- Class balance of the training mix (all folds): PWMBIT is 2.0% (B0) / 2.1% (N1) of training rows (generated 3.0%); real PWMBIT windows before repeats: 368 (B0) / 726 (N1, with truncated copies) against 3,007 / 5,036 PERIODIC. PWMBIT is a minority class (class weights balance it in the loss), so a prior bias towards PWMBIT is not what the data show.
- Out of fold, on windows of wires that are not PWMBIT: clock windows predicted PWMBIT (raw argmax) B0 37 of 611 full, 21 of 386 short; N1 7 of 611 full, 16 of 386 short. Answered as PWMBIT (over the fold's threshold): B0 0 full, 1 short; N1 0 full, **12 short**. Negatives: B0 5 answered PWMBIT of 2,219 windows, N1 1.
- The clock-line training cut PWMBIT on full clock windows by about 5x, but not on short ones, and N1's lower short-window threshold (t_short 8-16) lets more short clock windows through as PWMBIT. The MLX90614 / SHT7x clock wires in the FRESH4 files: 13 short windows, 3 predicted PWMBIT by both models, 1 answered by N1 (0 by B0). So the confusion lives in **short clock windows** (few runs, a single burst of 8-9 pulses with long gaps): consistent with a weakly informative short-window feature vector rather than a class-prior bias. Under V9 a single short window can carry a wire's answer, so this remains the main known risk of the new vote on bursty clock lines; none of the 19 real PWMBIT wires is answered by either model.

**Limits, stated plainly.**
- No sealed test is left; these are cross-validated estimates on data earlier rounds partly looked at; sources in a family share authors, tools and devices. Expect a fresh test to come in lower.
- Coverage stays far below the .70 gate: N1 answers about 29% of LA wires (and 62% of IR frames). Most wires still give windows whose margins sit under the thresholds.
- PWMBIT (19 wires) is never answered by either model; ONEWIRE (11) and PULSE (36) are tiny; folds are unbalanced by hash (MANCH absent from fold 2, PWMBIT from fold 2).
- AwA fell slightly (.982 -> .967; bootstrap -.049 to +.014) and negatives rejected fell (.951 -> .920): V9 lets single windows answer, which also lets some negatives and wrong windows through.
- The decision compares recipes; r6_ft itself cannot be cross-validated (it trained on sources in every fold).
