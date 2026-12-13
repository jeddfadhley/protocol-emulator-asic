# Follow-up 1 to the counted ni-all run: results

Rule: `formal/niall/FOLLOWUP-1.md` (commit `93f1734d`, written before the run). Verdicts as `RULES.md`
(amendments 1-3) with that file's limits: 450 min per program, 120 min per induction step, ladder 6, 12,
24, 48, 96, 192, 384 half clocks.

**Result: 0 of 8 newly proved. 0 counterexamples. All 8 stay UNKNOWN (not proved).**
Including the follow-up: **9 of 17 proved** (9 in the counted run + 0 in follow-up 1), 8 UNKNOWN, 0 FAIL.
The counted result (run 48915501079: 9 PASS, 8 UNKNOWN, 0 FAIL) is unchanged.

## The run

- Private build repo `pemu-builds`, workflow `ni-followup`, run **48994381802**, dispatched once
  (12 Dec 2026 15:55 UTC; last job ended 13 Dec 07:42 UTC). It is the only run of that workflow, so it is
  the result of record. Job status "success" means only that the jobs finished; the verdicts below are
  read from each program's `<program>.json` and solver logs in the run's artefacts.
- Checked out public commit `93f1734d` (this branch). Pre-checks, from the job logs, all passed for all 8:
  `src/` equals `v5-final` (`f730c7fc`); Yosys 0.71+234 (git sha1 0cf34cb68), Yices 2.8.0 (OSS CAD Suite
  2026-12-11); each starting harness `h0.v` sha256 equals the declared one. No ERROR, no job timeout,
  no attempt dispatched again.
- Launcher printed `ladder (6, 12, 24, 48, 96, 192, 384) IND_MIN 120 budget 450` for every program.
- Owner's PC: 14 cores, 23 GB host RAM, Docker `ubuntu:24.04`, container cap 10 GiB (`--memory=10g
  --memory-swap=10g`), 2 runners, 2 programs per container. Pairs as declared: vga_pixels + pdm_mic and
  vga_plasma + spi_fast first (12 Dec 15:56 to 23:11 UTC), then vga_sync + reflex and spi_master +
  prbs_tx.

## Per program

k is in half clocks. "BMC passed to" is the deepest base case (BMC from reset with every remaining
assertion, claim included) that passed. Times are seconds of `run.py` (wall) and of solver steps.

| program | verdict | BMC from reset passed to | deepest induction | why stopped | claim-only BMC (clocks) | helpers dropped (all "not inductive") | solver s | wall s | peak RSS, largest process | cover |
|---|---|---:|---|---|---|---:|---:|---:|---:|---|
| pdm_mic | UNKNOWN | 384 | k=192 failed (`claim_opp_pos`, `h_e0_out_mask`, `h_ev0`); k=384 out of time | induction step at 384 hit the 120-min step limit (7200 s); ladder ends at 384 | PASSED, depth 78 (no counterexample) | 7 | 16809.6 | 16836.6 | 3.9 GiB | PASSED |
| prbs_tx | UNKNOWN | 384 | k=192 failed (`claim_opp_pos`); k=384 out of time | induction step at 384 hit the 120-min step limit (7200 s); ladder ends at 384 | PASSED, depth 78 (no counterexample) | 6 | 12755.7 | 12783.6 | 4.0 GiB | PASSED |
| reflex | UNKNOWN | 192 | k=192 failed (`claim_opp_pos`) | base case at 384 ran out of the 450-min limit (18165 s; no violation in the steps checked, last step started: 366) | not run (base-case timeout path) | 5 | 25779.0 | 25810.7 | 3.8 GiB | PASSED |
| spi_fast | UNKNOWN | 384 | k=192 failed (`claim_opp_oe`, `h_e0_oe_mask`); k=384 out of time | induction at 384 ran out of the 450-min limit (3796 s) | not run in effect: 1 s left, TIMEOUT at depth 78 | 11 | 25789.3 | 25820.7 | 4.8 GiB | PASSED |
| spi_master | UNKNOWN | 192 | k=192 failed (`claim_opp_pos`) | base case at 384 ran out of the 450-min limit (9057 s; last step started: 183) | not run (base-case timeout path) | 10 | 25782.5 | 25814.1 | 3.7 GiB | PASSED |
| vga_sync | UNKNOWN | 192 | k=192 failed (`claim_opp_pos`) | base case at 384 ran out of the 450-min limit (13394 s; last step started: 251) | not run (base-case timeout path) | 28 | 25695.4 | 25820.2 | 4.0 GiB | PASSED |
| vga_pixels | UNKNOWN | 48 | k=48 failed 7 times on helpers (dropped); 8th try out of time | induction at 48 (36 helpers dropped) ran out of the 450-min limit (1814 s); never reached 96 | not run in effect: 1 s left, TIMEOUT at depth 91 | 36 | 25781.5 | 25887.7 | 1.4 GiB | PASSED |
| vga_plasma | UNKNOWN | 96 | k=96 failed (`h_e1_stalled`, `h_e1_wake`, dropped); retry out of time | induction at 96 (50 helpers dropped) ran out of the 450-min limit (3684 s) | not run in effect: 1 s left, TIMEOUT at depth 91 | 50 | 25801.4 | 25938.9 | 2.5 GiB | PASSED |

A claim assertion failing an induction step is not a counterexample: the step starts from an arbitrary
state, not from reset. Every BMC from reset in this run passed or ran out of time; none failed.

Final harness sha256 per program (the last harness the ladder built; `<program>.json` records it for the
five that reached the claim-only BMC):

| program | final harness | sha256 |
|---|---|---|
| pdm_mic | k384_d7.v | 93f150eb0d76f84dac8c4b36a145f9145e1a3efc482eaf9b8e1f210bc8b8cacf |
| prbs_tx | k384_d6.v | b8aa033c0fea9bd519a93fe8b881146a43b28c7457f404874a0d8e4ce9b0f9ab |
| reflex | k384_d5.v | d8af7b94433cba74fba6b6c23fb6c8f0ddf7e4d029b97996190033a92126d144 |
| spi_fast | k384_d11.v | 4ec4d2cf72faf888103b847a197f00856a5f443c41f920b503127da2f953567d |
| spi_master | k384_d10.v | b0395aeb1ab0c49fd51bd78679b3d14162501d6513452aa2de9b0592d53893d8 |
| vga_sync | k384_d28.v | 01e9d0b90a4f6ef69a78826571dbcbdea476b6b937be4aeaef8ec5b8cc95f9ad |
| vga_pixels | k48_d36.v | 2c217338eac67cf7ee5119cd246163cb896eb940e6db03a88aca5b305b0feca0 |
| vga_plasma | k96_d50.v | a8881d0209dbee78f2f1d01b4e567c45bd706404bacf84c1f589705cf140a9d3 |

Dropped helpers (all dropped as not inductive from k = 12 on; none false from reset):

- pdm_mic: h_e0_rx_count, h_e0_done, h_e0_fetch, h_e0_delay, h_e0_pc, h_e0_stalled, h_pages
- prbs_tx: h_e0_rx_count, h_e0_done, h_e0_fetch, h_e0_stalled, h_e0_pc, h_e0_to_cnt
- reflex: h_e0_done, h_e0_fetch, h_e0_pc, h_e0_stalled, h_e0_to_cnt
- spi_fast: h_e0_rx_count, h_e0_done, h_e0_fetch, h_e0_pc, h_e0_stalled, h_e0_to_cnt, h_pages, h_e0_delay,
  h_e0_isr_cnt, h_ev0, h_e0_wake
- spi_master: h_e0_rx_count, h_e0_annul, h_e0_done, h_e0_fetch, h_pages, h_e0_stalled, h_e0_pc,
  h_e0_isr_cnt, h_e0_to_cnt, h_e0_jump
- vga_sync (28): h_e0_y_pc62, h_e0_y_pc63, h_e0_y_pc25, h_e0_y_pc51, h_e0_y_pc18, h_e0_y_pc15, h_e0_y_pc17,
  h_e0_y_pc61, h_e0_y_pc60, h_e0_y_pc56, h_e0_y_pc59, h_e0_fetch, h_e0_jump, h_e0_y_pc34, h_e0_y_pc47,
  h_e0_y_pc48, h_e0_y_pc35, h_e0_y_pc16, h_e0_y_pc43, h_e0_y_pc26, h_e0_y_pc53, h_e0_y_pc27, h_e0_y_pc37,
  h_e0_pc, h_e0_y_pc39, h_e0_delay, h_pages, h_ev0
- vga_pixels (36): h_e0_y_pc48, h_e0_y_pc49, h_e0_y_pc63, h_e0_y_pc62, h_e0_fetch, h_e0_jump, h_e0_y_pc38,
  h_e0_y_pc41, h_e0_y_pc60, h_e0_y_pc46, h_e0_y_pc61, h_e0_y_pc52, h_e1_done, h_e0_y_pc18, h_e0_y_pc15,
  h_e0_y_pc40, h_e0_y_pc25, h_e0_y_pc28, h_e0_y_pc59, h_e0_y_pc58, h_e0_y_pc57, h_e0_y_pc33, h_e0_y_pc54,
  h_e1_fetch, h_e0_y_pc56, h_e0_y_pc14, h_e0_y_pc36, h_e0_y_pc26, h_e0_pc, h_e0_delay, h_e0_x, h_pages,
  h_e0_jump_addr, h_flags, h_ev0, h_e0_osr_cnt
- vga_plasma (50): h_e0_y_pc63, h_e0_y_pc60, h_e0_y_pc62, h_e0_y_pc31, h_e0_y_pc61, h_e0_y_pc57,
  h_e0_y_pc45, h_e0_y_pc59, h_e0_y_pc22, h_e0_y_pc58, h_e0_y_pc56, h_e0_y_pc54, h_e0_y_pc34, h_e0_y_pc46,
  h_e0_y_pc53, h_e0_y_pc55, h_e0_y_pc52, h_e0_y_pc51, h_e0_y_pc49, h_e0_y_pc25, h_e0_y_pc44, h_e0_y_pc50,
  h_e0_y_pc36, h_e0_y_pc48, h_e0_y_pc39, h_e0_y_pc47, h_e0_y_pc35, h_e0_y_pc37, h_e0_y_pc23, h_e0_y_pc42,
  h_e0_y_pc18, h_e0_y_pc40, h_e0_y_pc17, h_e0_fetch, h_e0_jump, h_e0_y_pc41, h_e0_y_pc26, h_e0_y_pc24,
  h_e0_y_pc43, h_e0_y_pc33, h_e0_pc, h_e0_delay, h_flags, h_pages, h_e1_done, h_e1_fetch, h_e1_annul,
  h_e0_x, h_e1_stalled, h_e1_wake

Every solver step (tag, depth, status, seconds, failed lines) is in each program's `<program>.json` in the
run's artefacts (`niall-<program>`, and all eight in `niall-all`).

## Deviations and things the pre-registration expected that did not happen

1. **The ladder did not replay the counted run.** `FOLLOWUP-1.md` expected the six programs not stopped
   by a timeout to pass through the counted run's final harness at k = 96 ("the solver is deterministic
   with the same tools"). None of the 8 did: no harness in this run has the counted run's final sha256.
   Starting harness, tools and scripts were identical (checked), but from an early induction step the
   solver returned a different counterexample, so the greedy helper-drop rule dropped different helpers.
   First differing step (step number in the program's step list; counted run's failed lines vs this
   run's):
   pdm_mic step 6, k12_d3.ind ([104, 111, 112, 117, 118, 127] vs [111, 112, 117, 118, 126, 127, 129, 99]);
   prbs_tx step 5, k12_d1.ind ([123] vs [111, 123]); reflex step 5, k12_d2.ind ([114, 121] vs [114, 120, 121]);
   spi_fast step 6, k12_d3.ind ([110, 117] vs [103, 110, 116, 117]); spi_master step 5, k12_d1.ind
   ([122, 128] vs [112, 122, 124]); vga_sync, vga_pixels, vga_plasma step 2, k6_d0.ind ([270] vs [235],
   [334] vs [304], [325] vs [315]). So the counted run's results do not reproduce step for step on
   this machine. The cause was not investigated. The verdicts are not affected: both runs give UNKNOWN for
   all 8. One consequence: vga_pixels got less far than in the counted run (induction at 48 here; the
   counted run reached an induction step at 96).
2. **The claim-only BMC did not run in effect for 6 of 8.** `FOLLOWUP-1.md` says "then the same
   claim-only BMC". `run.py` (unchanged) gives that search only the time left before the 20-min cover
   reserve. spi_fast, vga_pixels and vga_plasma reached it with that time used up, so it got a 1-second
   timeout and stopped at step 6. reflex, spi_master and vga_sync stopped on a base-case timeout, and on
   that path `run.py` sets UNKNOWN without running the claim-only BMC. The counted run's claim-only BMCs
   for these programs found no counterexample (vga_pixels: ran out of time at depth 91 clocks). This
   follow-up adds no claim-only search for those 6. It adds deeper BMCs from reset instead (table: 192 or
   384 half clocks, every remaining assertion including the claim; 48 and 96 for the two vga engine-1
   programs).
3. **Memory.** For all 4 containers the cgroup's `memory.peak` reads 10737418240 bytes, exactly the
   10 GiB cap. That figure includes the page cache. The largest single process per program was 1.4 to
   4.8 GiB (table, from `/usr/bin/time`). No solver step was killed: every step ended PASSED, FAILED or
   by `run.py`'s own timeout, and every job exited 0. The rule asked for peak memory per program; the
   container figure is per pair, so the per-program figure given is the largest-process RSS.
4. **Wall time.** pdm_mic and prbs_tx finished early (4 h 41 min and 3 h 33 min): the ladder ended at 384
   and that induction step hit its 120-min limit. The other six used the whole 430 minutes before the
   cover reserve.

## Limits of this result

- UNKNOWN means not proved. It is not evidence of a fault: no BMC from reset found a violation in this
  run or in the counted run. It is not a proof either.
- For all 6 programs that reached k = 192, the last induction step at 192 still failed on a claim
  assertion (`claim_opp_pos`, or `claim_opp_oe` for spi_fast), as at 96. A longer ladder alone did not
  close induction. That suggests the remaining helper set does not exclude unreachable states in which
  the two chips' pin opportunities already differ; more depth would likely not fix it. That is a reading
  of the logs, not tested here.
- Bounded evidence this run adds, from reset, for all data, under the harness's environment: no claim
  violation within 384 half clocks (192 clocks) for pdm_mic, prbs_tx and spi_fast; within 192 half clocks
  for reflex, spi_master and vga_sync; 96 for vga_plasma and 48 for vga_pixels. This is a bounded check,
  not a proof, and it is not a new verdict category under the rule.
- Different machine from the counted run (owner's PC, WSL2, Docker); solver seconds are not comparable
  with the counted run's.
- Under the pre-registration this follow-up runs once. It is not rerun.
