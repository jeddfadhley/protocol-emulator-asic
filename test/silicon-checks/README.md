# Silicon checks, 21-22 December 2026

These checks ran on my home PC's private runner, so their run pages are not public. Everything they
produced is in this folder, published 22 December. Nothing in the design changed: every run reads the
lock layout of gds run 48342849016 (`gds.txt` in each result folder).

[PREREG.md](PREREG.md) is the pre-registration as written before the runs, with its one amendment
(section 3, made before the reflex rerun). It says PRIVATE because the runs started in a private repository.

| Check | Pass rule (PREREG.md) | Result |
|---|---|---|
| 1. Hold margin, static timing: 3 corners x 5 wire-RC scales x derates | internal hold slack >= 0 at every corner and RC scale with 0.10 derate | **PASS.** Smallest internal hold slack at 0.10 derate: +0.075 ns (fast corner, RC 0.8). At the fast corner it first goes negative at 0.20 derate. Input-port hold is negative, as already published: every data input enters a two-flop synchroniser. [results/sta/](results/sta/) |
| 2a. The 17 qualifying programs and the branching UART control, gate level with wire delays, timing checks and the four SRAMs timed: typ, slow, fast | 17 of 17 at every corner, the control moves edges, 0 SRAM violations, every cell violation power-up or first-stage synchroniser | **Typ and fast: PASS. Slow: deviation.** At slow, 17 of 17 pass, the control moves 263 edges and there are 0 SRAM violations, but the classifier failed 18 violations whose log lines were cut (scope lost). Matching each to the same event in the 11 December run (`recover_cut.py`, written after this result) puts all 18 on first-stage synchroniser flip-flops. [results/claim-slow/](results/claim-slow/) |
| 2b. Chip tests, SRAMs timed: slow and fast | every selected test passes, 0 SRAM violations, violations in allowed classes | **FAIL.** 48 of 48 shards per corner loaded all four SRAMs, with 0 SRAM violations. One test failed at each corner: `test_reflex_latency_band` (an unknown value on `uo_out`; shard 46 in [slow/](results/chip/slow/) and [fast/](results/chip/fast/), every other result file has no failure). Every shard also logs a few hold violations before reset is released; these power-up warnings stay an open item. [results/chip/](results/chip/) |
| 3. Reflex-only follow-up: slow and fast | edited run: minimum > 60 ns and 16 ns < band <= 20.1 ns; controls fail on the unknown value; four SRAMs loaded; no other new violation | **PASS.** With timing checks removed from the 16 first-stage synchroniser flip-flops only: slow 61.304-81.140 ns (band 19.836 ns), fast 60.528-80.476 ns (band 19.948 ns). Both controls fail as predicted. The leftover violations are the power-up ones 2b logged in every shard. [results/reflex-slow/](results/reflex-slow/summary.md), [results/reflex-fast/](results/reflex-fast/summary.md) |

The reflex job's run shows "failure" because its summary script marks the power-up lines FAIL. The
pre-registered rule excludes them.

What this does not show: a simulator cannot model metastability, so removing timing checks from the
first-stage flip-flops is a modelling choice, not evidence about silicon. The 2b verdict stays FAIL.
Scaled RC is a uniform approximation, and the SRAM timing shell is my model built from the flow's own
numbers, not a vendor model (PREREG.md, "Limits known before the runs").
