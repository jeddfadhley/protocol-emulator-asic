# Per-program timing proofs: results of the counted run

This page is the results file that [`formal/niall/RULES.md`](../formal/niall/RULES.md) promises.
The rules were written before the run and are not edited here.

| | |
|---|---|
| Run | [48915501079](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079), 12 Dec 2026, one GitHub-hosted job per program |
| Commit | `6ad9b957` on branch `ni-all`. Every job checked that `src/` is `v5-final`'s (`f730c7fc`) |
| Tools | Yosys 0.71+234, yosys-smtbmc, Yices 2.8.0 |
| Budget | 300 minutes per program, 30 minutes per induction step, ladder k = 6, 12, 24, 48, 96 half clocks |
| Result | 9 PASS, 8 UNKNOWN, 0 FAIL, 0 ERROR |

## What the result means

Nine configurations are proved for all data and runs of any length.
Two of the nine are hand-shortened variants of other programs in the nine: `irda_tx_min` of `irda_tx`, and `uart_tx_min` of `uart_tx`.
So the nine cover seven distinct programs.

Eight configurations are not proved. No counterexample from reset was found for any of them.

- **Six stopped at the end of the ladder, not at a time limit**: `pdm_mic`, `prbs_tx`, `reflex`, `spi_fast`, `spi_master` and `vga_sync`.
  Their induction step failed at every depth up to k = 96, and at k = 96 it failed on a claim assertion.
  Each job used 9 to 66 minutes of its 300-minute budget. `pdm_mic` finished in 521 s and `spi_fast` in 653 s.
  More solver time would not change these six. The claim as stated is not k-inductive up to 96 half clocks with the helper invariants that survived. A proof needs stronger invariants or another method.
- **Two stopped on the per-step time cap**: `vga_pixels` and `vga_plasma`.
  Their induction step failed at every depth up to k = 48. The step at k = 96 was still running when its 30-minute cap ended it.
  Each job used about 3 of its 5 budgeted hours.

An induction-step failure is not a counterexample to the claim. The solver starts the step from any state that satisfies the assertions for k half clocks, reachable or not.
For each UNKNOWN the rules then search for a real counterexample from reset, with the claim assertions only.
Seven searches finished and found none, to the depth in the second table.
The search for `vga_pixels` did not finish. Its 40-minute cap ended it while the solver checked step 88 of 91, with no counterexample in the steps before.

## Verdicts

The first base case and every later one passed. No helper invariant was false from reset. Every dropped helper was dropped as not inductive.
The reachability cover passed for all 17.

| Program | Verdict | k that closed | Induction | Helpers dropped | Solver s | Wall s | Cover | Harness sha256 | Log |
|---|---|---|---|---:|---:|---:|---|---|---|
| `dac` | PASS | 6 | induction closed at k = 6 (10 s) | 0 | 21 | 24 | passed | `06ccc1f2ff0d` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433527) |
| `dshot` | PASS | 6 | induction closed at k = 6 (25 s) | 0 | 37 | 40 | passed | `17a4b24791fc` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433593) |
| `i2s` | PASS | 6 | induction closed at k = 6 (23 s) | 0 | 37 | 41 | passed | `a736cba6015a` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433518) |
| `irda_tx` | PASS | 6 | induction closed at k = 6 (28 s) | 0 | 48 | 51 | passed | `88050f8fec49` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433512) |
| `irda_tx_min` | PASS | 6 | induction closed at k = 6 (18 s) | 0 | 33 | 36 | passed | `51b464dbb8b8` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433533) |
| `pdm_mic` | UNKNOWN | none to 96 | induction step failed at every k to 96; at k = 96 on `claim_opp_oe` (183 s) | 11 | 504 | 521 | passed | `a7f7a68f86c4` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433564) |
| `prbs_tx` | UNKNOWN | none to 96 | induction step failed at every k to 96; at k = 96 on `claim_opp_pos` (877 s) | 5 | 1102 | 1118 | passed | `12e21a5277d5` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433601) |
| `reflex` | UNKNOWN | none to 96 | induction step failed at every k to 96; at k = 96 on `claim_opp_pos` (239 s) | 4 | 1145 | 1160 | passed | `cb376e37ce0c` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433774) |
| `sd_cmd` | PASS | 6 | induction closed at k = 6 (26 s) | 0 | 36 | 39 | passed | `c21a7e21bc4a` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433536) |
| `spi_fast` | UNKNOWN | none to 96 | induction step failed at every k to 96; at k = 96 on `claim_opp_pos` (149 s) | 6 | 638 | 653 | passed | `a556c10a38bb` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433619) |
| `spi_master` | UNKNOWN | none to 96 | induction step failed at every k to 96; at k = 96 on `claim_opp_pos` (359 s) | 10 | 2040 | 2055 | passed | `bed6cf21bb79` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433568) |
| `uart_tx` | PASS | 6 | induction closed at k = 6 (18 s) | 0 | 34 | 37 | passed | `44313eddac57` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433594) |
| `uart_tx_min` | PASS | 6 | induction closed at k = 6 (17 s) | 0 | 29 | 32 | passed | `79403a6c60f1` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433846) |
| `vga_pixels` | UNKNOWN | none to 96 | induction step failed at every k to 48; the k = 96 step ran out of its 30-minute cap (1800 s) | 57 | 11369 | 11478 | passed | `860edbf7ee4b` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433530) |
| `vga_plasma` | UNKNOWN | none to 96 | induction step failed at every k to 48; the k = 96 step ran out of its 30-minute cap (1800 s) | 46 | 10151 | 10237 | passed | `b72ecb7d1c2b` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433553) |
| `vga_sync` | UNKNOWN | none to 96 | induction step failed at every k to 96; at k = 96 on `claim_opp_pos` (664 s) | 54 | 3815 | 3919 | passed | `e9636c80d5f7` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433579) |
| `ws2812` | PASS | 6 | induction closed at k = 6 (17 s) | 0 | 34 | 38 | passed | `03d21ef441d2` | [job](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079/job/150441433595) |

Solver seconds are in each job log. Wall seconds, harness hashes and helper names are in the result files below.

## The eight UNKNOWN programs, step by step

Each cell names the assertions on which the last induction step at that depth failed.
From k = 12 a step that failed on helpers only was retried without them, so the last step at a depth names a claim.

| Program | k = 6 | k = 12 | k = 24 | k = 48 | k = 96 | Claim-only search from reset |
|---|---|---|---|---|---|---|
| `pdm_mic` | `h_e0_rx_count` | `h_e0_out_mask`, `h_ev0`, `claim_opp_pos` | `h_e0_out_mask`, `h_ev0`, `claim_opp_pos` | `h_e0_oe_mask`, `claim_opp_oe` | `h_e0_oe_mask`, `claim_opp_oe` | no counterexample to depth 78 clocks (8 s) |
| `prbs_tx` | `h_e0_rx_count` | `claim_opp_pos` | `claim_opp_pos` | `claim_opp_pos` | `claim_opp_pos` | no counterexample to depth 78 clocks (10 s) |
| `reflex` | `h_e0_fetch`, `h_e0_done` | `claim_opp_pos` | `claim_opp_pos` | `claim_opp_pos` | `claim_opp_pos` | no counterexample to depth 78 clocks (536 s) |
| `spi_fast` | `h_e0_rx_count` | `claim_opp_pos` | `claim_opp_pos` | `claim_opp_pos` | `claim_opp_pos` | no counterexample to depth 78 clocks (173 s) |
| `spi_master` | `h_e0_rx_count` | `h_e0_pc`, `h_e0_to_cnt`, `h_e0_stalled`, `claim_opp_pos` | `claim_opp_pos` | `claim_opp_pos` | `claim_opp_pos` | no counterexample to depth 78 clocks (629 s) |
| `vga_pixels` | `h_e0_y_pc63` | `claim_opp_pos`, `h_e1_out_mask` | `claim_opp_pos`, `h_e1_out_mask`, `h_ev1` | `claim_opp_pos` | time cap (1800 s) | not finished: 40-minute cap (2400 s) |
| `vga_plasma` | `h_e0_y_pc63` | `claim_opp_oe`, `h_e0_oe_mask` | `claim_opp_pos`, `h_e0_out_mask` | `claim_opp_oe`, `h_e0_oe_mask` | time cap (1800 s) | no counterexample to depth 91 clocks (270 s) |
| `vga_sync` | `h_e0_y_pc63` | `claim_opp_pos`, `h_e0_out_mask` | `claim_opp_oe`, `h_e0_oe_mask` | `claim_opp_pos`, `h_e0_out_mask` | `claim_opp_pos`, `h_e0_out_mask` | no counterexample to depth 80 clocks (193 s) |

<details><summary>Helper invariants dropped as not inductive</summary>

- `pdm_mic` (11): `h_e0_rx_count`, `h_e0_done`, `h_e0_fetch`, `h_e0_delay`, `h_e0_isr_cnt`, `h_e0_pc`, `h_e0_stalled`, `h_e0_to_cnt`, `h_pages`, `h_e0_wake`, `h_ev0`
- `prbs_tx` (5): `h_e0_rx_count`, `h_e0_done`, `h_e0_fetch`, `h_e0_pc`, `h_e0_stalled`
- `reflex` (4): `h_e0_done`, `h_e0_fetch`, `h_e0_pc`, `h_e0_stalled`
- `spi_fast` (6): `h_e0_rx_count`, `h_e0_done`, `h_e0_fetch`, `h_e0_pc`, `h_e0_stalled`, `h_e0_osr_cnt`
- `spi_master` (10): `h_e0_rx_count`, `h_e0_annul`, `h_e0_out_mask`, `h_e0_done`, `h_e0_fetch`, `h_e0_pc`, `h_e0_stalled`, `h_e0_to_cnt`, `h_e0_jump`, `h_e0_jump_addr`
- `vga_pixels` (57): `h_e0_y_pc38`, `h_e0_y_pc63`, `h_e0_y_pc46`, `h_e0_y_pc62`, `h_e0_y_pc61`, `h_e0_y_pc25`, `h_e0_y_pc60`, `h_e0_y_pc59`, `h_e0_y_pc52`, `h_e0_y_pc58`, `h_e0_y_pc57`, `h_e0_y_pc14`, `h_e0_y_pc50`, `h_e1_done`, `h_e1_fetch`, `h_e0_y_pc33`, `h_e0_y_pc19`, `h_e0_y_pc21`, `h_e0_y_pc56`, `h_e0_y_pc55`, `h_e0_y_pc18`, `h_e0_y_pc36`, `h_e0_y_pc54`, `h_e0_y_pc51`, `h_e0_y_pc53`, `h_e0_y_pc49`, `h_e0_y_pc48`, `h_e0_y_pc47`, `h_e0_y_pc45`, `h_e0_y_pc20`, `h_e0_y_pc44`, `h_e0_y_pc43`, `h_e0_y_pc34`, `h_e0_y_pc42`, `h_e0_y_pc41`, `h_e0_y_pc22`, `h_e0_y_pc26`, `h_e0_y_pc24`, `h_e0_y_pc40`, `h_e0_y_pc39`, `h_e0_y_pc37`, `h_e0_y_pc35`, `h_e0_jump`, `h_e0_y_pc32`, `h_e0_y_pc31`, `h_e0_y_pc30`, `h_e0_y_pc29`, `h_e0_fetch`, `h_e0_y_pc28`, `h_e1_pc`, `h_e1_stalled`, `h_e1_wake`, `h_pages`, `h_e1_osr_cnt`, `h_e1_tx_count`, `h_e1_to_cnt`, `h_e1_delay`
- `vga_plasma` (46): `h_e0_y_pc62`, `h_e0_y_pc63`, `h_e0_y_pc59`, `h_e0_y_pc57`, `h_e0_y_pc60`, `h_e0_y_pc22`, `h_e0_y_pc61`, `h_e0_y_pc58`, `h_e0_fetch`, `h_e0_jump`, `h_e0_y_pc56`, `h_e0_y_pc55`, `h_e0_y_pc39`, `h_e0_y_pc54`, `h_e0_y_pc45`, `h_e0_y_pc21`, `h_e0_y_pc30`, `h_e0_y_pc18`, `h_e0_y_pc52`, `h_e1_done`, `h_e1_fetch`, `h_e0_y_pc38`, `h_e0_y_pc35`, `h_e0_y_pc36`, `h_e0_y_pc53`, `h_e0_y_pc34`, `h_e0_y_pc49`, `h_e0_y_pc37`, `h_e0_y_pc50`, `h_e0_y_pc25`, `h_e0_y_pc40`, `h_e0_y_pc19`, `h_e0_y_pc51`, `h_e0_pc`, `h_e0_jump_addr`, `h_e0_delay`, `h_e0_x`, `h_ev0`, `h_e0_annul`, `h_e0_wake`, `h_flags`, `h_e1_annul`, `h_e0_y_pc48`, `h_e0_y_pc20`, `h_e0_to_cnt`, `h_pages`
- `vga_sync` (54): `h_e0_y_pc61`, `h_e0_y_pc45`, `h_e0_y_pc47`, `h_e0_y_pc26`, `h_e0_y_pc14`, `h_e0_fetch`, `h_e0_jump`, `h_e0_y_pc63`, `h_e0_y_pc40`, `h_e0_y_pc15`, `h_e0_y_pc58`, `h_e0_y_pc62`, `h_e0_y_pc60`, `h_e0_y_pc32`, `h_e0_y_pc53`, `h_e0_y_pc18`, `h_e0_y_pc33`, `h_e0_y_pc38`, `h_e0_y_pc41`, `h_e0_y_pc22`, `h_e0_y_pc25`, `h_e0_y_pc16`, `h_e0_y_pc59`, `h_e0_y_pc50`, `h_e0_y_pc57`, `h_e0_y_pc56`, `h_e0_y_pc42`, `h_e0_y_pc31`, `h_e0_y_pc54`, `h_e0_y_pc51`, `h_e0_y_pc17`, `h_e0_y_pc37`, `h_e0_y_pc55`, `h_e0_y_pc27`, `h_e0_y_pc39`, `h_e0_y_pc43`, `h_e0_y_pc49`, `h_e0_y_pc52`, `h_e0_y_pc48`, `h_e0_y_pc19`, `h_e0_y_pc46`, `h_e0_y_pc28`, `h_e0_y_pc36`, `h_e0_y_pc23`, `h_e0_pc`, `h_e0_y_pc44`, `h_e0_y_pc35`, `h_e0_y_pc34`, `h_e0_y_pc30`, `h_flags`, `h_e0_y_pc21`, `h_e0_delay`, `h_pages`, `h_ev0`

</details>

## Files

- [`formal/niall/`](../formal/niall/): the rules, the harness generator and the runner, as at commit `6ad9b957`.
- [`docs/ni-all-results/`](ni-all-results/): one JSON file per program, written by `formal/niall/run.py` in the run. Each lists every solver step with its status and seconds.
- The workflow file `.github/workflows/ni-all.yaml` stays on branch `ni-all`. It starts on a push to that branch, so `main` does not carry it.

The run's own summary job printed "(0 programs reported)" and uploaded nothing.
Each `prove` job had uploaded its result inside a `niall-out/` folder, so the summary job looked one folder too high.
The 17 per-program artifacts were complete. The JSON files here are copied from them unchanged, and the verdict, k and solver seconds in each match the last line of its job log.

To rebuild the summary table from these files:

```
python3 formal/niall/table.py docs/ni-all-results --counted true
```

To rerun one program (needs OSS CAD Suite; `dac` takes under a minute):

```
NI_PAD_ONLY=none formal/ni_pad.sh
cd formal && python3 niall/run.py dac --out ../niall-out --budget-min 300
```

## Limits

A certificate covers one program in one configuration, on RTL pads. Pad delay and glitches are the gate-level test's subject.
The eight UNKNOWN programs rest on the timing tool and the general pad proof, whose premise is that branch and wait decisions agree.
