# On-chip recogniser, round 8: knowledge distillation (declarations, 2026-12-06, committed before any round-8 training or evaluation)

Incumbent: **r6_ft** (weights_varlen.json, 83-16-7, t 32 / t_short 8). Round 7 (ROUND7.md): r6_ft stays; on SEL7 it scores AwA .985 / coverage .444 / negatives .81 under today's vote rule **L0** (majority of K = 5 windows) and .987 / .512 / .82 under the **L1** "agree" vote (>= 2 answering windows of one class, none of another; abstentions do not count against), which another agent is now adding to v5's firmware. Round 8 asks one question: can a large network trained on the home PC's GPU (the **teacher**) teach the chip's fixed small network (the **student**) to answer more wires, without new data?

Unchanged: FRESH-TEST, FRESH-IR and FRESH4 stay locked and are never loaded (R3_FINAL / R4_FINAL are never set); the gates; the final locked run is a separate owner step by 13 Dec. No bench recordings. Code: `round8.py`; GPU job: `nn-gpu.yaml` in the private repo jeddfadhley/pemu-builds (self-hosted runner home-pc, Docker `--gpus all`, image `pytorch/pytorch:2.5.1-cuda12.4-cudnn9-runtime`), which checks out this public repository at a given ref and uploads its results as an artifact. No token or secret is in the workflow; the runner is not attached to this repository.

## The student (fixed by the chip)
83-16-7, the same 83 chip features (onchip.extract), the same QAT and integer export as rounds 5-7 (train.forward / train.export: int8 weights, power-of-two scales, hidden layer floor + clamp 0..255), weights <= 1,536 B (83-16-7 is 1,534 B). v5's RAM is full (ROUND7.md), so the student cannot grow. Every student is scored only through the bit-exact integer path: IntMLP.infer_np on onchip.extract features, as rounds 5-7, **and** checked window by window against `onchip.infer` on the packed RAM image (`onchip.pack`) over every SEL7 window (class and margin must be identical; any mismatch disqualifies the student).

## Data (identical to round 7's r7_ft)
- Generated: round 5's `generated5` (g3 + g4 + servo / pwm_sweep; NEG3 + NEG5 at 25%).
- Real: **TRAIN7-REAL** exactly as round 7 (round 5's real5_all + round-6 TRAIN + round-7 permissive TRAIN sources; copyleft sources left out as in round 7; per-source cap **300** chip windows). Mix: real positives x 20, real negatives repeated to 30% of the real mass.
- Split: round 7's `r7_split.json` and SEL7, unchanged. Neither teacher nor student ever sees a SEL5 / SEL6 / SEL7 / VAL / FRESH capture in training; the GPU job fetches only TRAIN sources (`round7.prepare_ci` path).
- The GPU job rebuilds both sets itself and checks they are identical (feature for feature) to round 7's.

## Teachers (trained on the GPU; never on chip)
Both teachers see the same rows, labels and repeats as the student. A teacher may use richer inputs; the student only ever sees the 83 chip features.
- **TA, feature teacher**: MLP 83 -> 512 -> 512 -> 256 -> 7 (ReLU, dropout 0.1) on the 83 chip features (standardised).
- **TB, sequence teacher**: the window's **raw run sequence** (up to 128 runs; per run: log2 of the run, log2 relative to the window's median run, the line level, a valid flag) through a 1-D CNN (4 conv layers, 64 channels, kernel 5, dilations 1 / 2 / 4 / 8, ReLU; masked mean + max pooling), concatenated with the 83 chip features, then 256 -> 256 -> 7. Its raw runs are those the chip feature extractor was given for that window (recorded during the rebuild; a feature vector shared by two windows keeps the first one's runs).
- Training (both): AdamW, lr 1e-3 (cosine), weight decay 1e-4, batch 2,048, **10 epochs**, mixed precision, class weights as the student's (balanced, cw_power 1), seed 1.
- **Cross-fitting (no teacher grades its own homework):** the unrepeated rows (generated then real, in round 7's order) are cut into blocks of 512; block i is in fold i mod 4. Each teacher is 4 networks, one per fold, each trained on the other 3 folds. A row's soft target comes from the network that never saw it ("out-of-fold"). A teacher's own scores (below) use the mean logits of its 4 networks.

## Distillation
Student loss = **alpha T^2 KL(q_T || p_T) + (1 - alpha) CE(label)**, with temperature **T = 4**, **alpha = 0.7**, q_T = softmax(teacher out-of-fold logits / T), p_T = softmax(student logits / T); both terms use the student's class weights. In the QAT phase the student's logits are the integer model's (as round 7). Everything else as round 7: lr 3e-3 then 1e-3, batch 512, seed 1, l2 1e-4.

## Candidates (83-16-7; at most these three, each trained once)
| name | teacher | start | epochs (float + QAT) |
|---|---|---|---|
| d8_a | TA | r6_ft warm start | 10 + 20 |
| d8_b | TB | r6_ft warm start | 10 + 20 |
| d8_b_fresh | TB | fresh (r6_irall's recipe) | 40 + 30 |

r6_ft is scored beside them unchanged.

## Selection and replacement (on SEL7, under L0 and L1)
- Per model and per rule (L0, L1: capture c0, K = 5), t and t_short from T_GRID3, both >= 8, chosen by round 7's rule: the largest SEL7 coverage with AwA >= .95, pooled negatives >= .80 and >= .60 in every negative source of >= 5 wires (a mostly-degenerate negative wire answering PERIODIC counts as rejected); else the best AwA + negatives; ties to larger t.
- Best student: meets every constraint under both rules first, then the larger L1 SEL7 coverage (the firmware is moving to L1).
- **Replacement:** the best student replaces r6_ft only if (1) it meets every constraint under L0 **and** under L1, (2) its SEL7 coverage is >= r6_ft's + **.03** under L0 **and** under L1 (r6_ft at its own thresholds for each rule; round 7: .444 and .512), (3) weights <= 1,536 B and shape 83-16-7, (4) the bit-exact check passes. Otherwise r6_ft stays and no artefact changes. Keeping the incumbent is a valid result.
- Emitted thresholds (only on replacement): the L1 pair if it also meets every constraint under L0; otherwise the L0 pair (stated).

## Reported beside (choosing nothing)
Teachers TA and TB on SEL7 under L0 and L1 (margin = min(255, floor(8 (z1 - z2))), the student's 1/8-logit unit; thresholds by the same rule; they cannot run on the chip); out-of-fold accuracy on the training rows; per-family answer rates; SEL5 / SEL6 / SEL7 parts; negatives per source; old VAL, VAL4, IRDB-VAL (students, at their L0 thresholds); simulation (round 5's sim set; students and teachers). GPU job time per step.

## Compute and honesty
- One smoke run (`--smoke`: a few thousand rows, 1 epoch; plumbing only; its outputs are never scored on SEL7), then **one** full run. A run that fails for an infrastructure reason (runner, network, out of memory) is rerun unchanged; nothing is rerun because of a result. Each GPU job is kept under about 2 hours; layout jobs on the same runner come first.
- Selection is local: `python3 -s -E -m pemu.nn.round8 eval DUMPS IRDB VEVOR --weights DIR [--emit]`.

## Artefacts
Only on replacement: recogniser.hex/.bin/.json, recogniser_vectors.json, weights_varlen.json (r6_ft kept as weights_r6_ft.json), then tests/test_nn.py and the recogniser vector tests. Not merged into v5 here (another agent owns v5's recogniser firmware).

## Gates and final run (unchanged)
As ROUND5-7: sigrok FRESH-TEST + FRESH4: AwA >= .95, coverage >= .70, negatives >= .80; FRESH-IR AwA >= .95, coverage >= .70; weights <= 1,536 B; sim >= .95 (expected to be missed). Run once, separately, by 13 Dec; not here.

## Results (2026-12-06; declarations 2dd68f5 and code 273094c before any of these)

**GPU job** (pemu-builds nn-gpu, home-pc, RTX 2070 SUPER, torch 2.5.1+cu124): smoke run 47654952053 (13.5 min, plumbing only, never scored; it also built and cached the training set on the PC: 13 min), then the one full run **47657004384: 24 min** in all (data from cache 3 s, teacher TA 2.3 min, teacher TB 15 min, three students 5.6 min on the CPU in parallel). Two earlier attempts failed before any training for infrastructure reasons and were rerun unchanged: the Docker daemon dropped during the first image pull (the runner went offline and came back), and a checkout was blocked by root-owned bytecode the container had left in the shared workspace (workflow fixed: chown before checkout and after the container, no bytecode). Checks passed in the job: TRAIN7-REAL rebuilt with raw runs = round 7's (21,312 real rows, every one with its raw runs), generated rows = round5.generated5 (2,151,327), the student's matrix = r7_ft's, numpy teacher = torch teacher (max logit difference 6e-6 / 8e-6).

Teachers, out-of-fold accuracy on the training rows (all / real): **TA .911 / .903, TB .943 / .901.**

| model | L0: t / ts, SEL7 AwA / cov / neg | L1: t / ts, SEL7 AwA / cov / neg | answered of n under L0 (L1): NRZ 118 / BUS 71 / PERIODIC 78 / MANCH 11 / ONEWIRE 9 / PWMBIT 5 | sim all / held-out |
|---|---|---|---|---|
| **r6_ft (incumbent, stays)** | 32 / 8, **.985 / .444 / .81** | 32 / 8, **.987 / .512 / .82** | 70 / 24 / 27 / 2 / 6 / 0 (75 / 30 / 32 / 4 / 8 / 0) | .891 / .809 |
| d8_a (TA, warm) | 96 / 16, .962 / .266 / .86 | 96 / 96, 1.00 / .007 / .99 | 43 / 14 / 15 / 2 / 3 / 0 (0 / 0 / 0 / 0 / 1 / 0) | .885 / .813 |
| d8_b (TB, warm) | 128 / 16, .951 / .352 / .83 | 128 / 24, .959 / .331 / .84 | 61 / 18 / 21 / 2 / 0 / 0 (54 / 18 / 21 / 2 / 1 / 0) | .879 / .814 |
| d8_b_fresh (TB, fresh) | 128 / 24, .967 / .311 / .90 | 96 / 48, 1.00 / .106 / .94 | 74 / 7 / 8 / 1 / 0 / 0 (28 / 0 / 0 / 1 / 1 / 0) | .909 / .828 |
| teacher TA (not for the chip) | 96 / 12, .955 / .304 / .82 | 64 / 16, .960 / .341 / .81 | 45 / 18 / 21 / 1 / 3 / 0 (45 / 19 / 23 / 5 / 7 / 0) | .941 / .830 |
| teacher TB (not for the chip) | 128 / 8, .991 / .399 / .82 | 128 / 8, .956 / .464 / .81 | 72 / 21 / 21 / 2 / 0 / 0 (77 / 24 / 23 / 6 / 5 / 0) | .956 / .850 |

Students beside (L0 thresholds): old VAL d8_a .970 / .327 / .94, d8_b 1.00 / .317 / .84, d8_b_fresh 1.00 / .267 / .90 (r6_ft 1.00 / .406 / .87); VAL4 coverage .204 / .245 / .286 (r6_ft .327); IRDB-VAL .706-.710 (r6_ft .718). Every student is 1,534 B and **bit-exact**: 0 mismatches between IntMLP.infer_np and onchip.infer on the packed RAM image over all 1,494 SEL7 windows (r6_ft too).

**Result: r6_ft stays.** The best student by the declared rule, d8_b, meets every constraint under both rules but its SEL7 coverage is **.092 below** r6_ft's under L0 and **.181 below** under L1 (it needed +.03 above under both). **Artefacts: unchanged** (r6_ft, t 32 / t_short 8); tests/test_nn.py passes (23).

Stated plainly:
- **The teachers themselves do not beat r6_ft on SEL7.** The sequence teacher TB (about 180,000 parameters, raw runs) answers .399 / .464 (L0 / L1) of SEL7's wires against r6_ft's .444 / .512, though it is clearly better on simulation (.956: the first model of any round above the .95 sim gate, and held-out generators .850 vs .809). So the coverage gap on real traffic is not mainly the student's 16 hidden neurons: it is what the training data teach about real captures. A student cannot learn more than its teacher knows, and here the teachers know less about SEL7 than r6_ft (whose thresholds were chosen on SEL6, part of SEL7, which favours it somewhat).
- Distillation also made the students' margins less useful: they needed much higher thresholds (96-128) to pass the negatives floors, and under L1 two of them collapsed to almost no answers.
- What did improve: simulation (d8_b_fresh .909 vs .891, TB .956) and pooled negatives (d8_b_fresh .90). Neither counts for selection.
- One full run, three students, no reruns because of a result. Full numbers: build/nn/round8/round8.json and the job artifact nn-gpu-r8; rerun locally: `python3 -s -E -m pemu.nn.round8 eval DUMPS IRDB VEVOR --weights DIR/weights --teachers DIR`. The final locked run (R3_FINAL=1, R4_FINAL=1, on r6_ft) stays a separate owner step by 13 Dec; it was not run.
