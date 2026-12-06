# v5 layout notes (5-6 Dec 2026)

## Stage 1 / 1b status
- RTL: stage 1 (SRAM macros) and 1b (9-bit PC/page/ljmp, wide DMA, PCn, BANK, FEATURES, hooks)
  are on `v5`. CI test (150-seed cosim, 135 chip tests, sw), formal (run.sh with the new
  pe_core check, NI with 13 vacuity checks) and mutation (all killed) pass. gds-quick on 1b is green.
- Full GDS: the first floorplan (macros spread out at x 12/754/1361, y 40) never finished detailed
  routing (~6,000 Metal4 shorts after 80 iterations; run 47543227927 hit 6 h).
- Fix (commit 86d4ea0, "F1"): macros side by side bottom-left, FS, y 3.78, x 12 + 67.44k (k 0/4/8),
  halo 17, density 65, SYNTH_STRATEGY "AREA 0" (the main lever: DELAY 4 adds ~4k buffers and
  overflows global routing), GRT_ADJUSTMENT 0.10, GRT_LAYER_ADJUSTMENTS [0,.35,.1,.1,0],
  GRT_ALLOW_CONGESTION 0.
  Run 47579846022: detailed routing took 43 min and finished with 0 violations. The run then stopped
  in OpenROAD.IRDropReport on PSM-0069.
- PSM-0069 is a false short. Since the flow moved to LibreLane dev8, PSM flags each POWER stripe
  that crosses the LEF Metal4 OBS band between the VDD! and VDDARRAY! columns. gdstk shows no
  Metal4 there in either macro's GDS. So: `RUN_IRDROP_REPORT false` and
  `ERROR_ON_PDN_VIOLATIONS false`, and the pdn_cfg.tcl wrapper only reports. LVS and precheck
  still check connectivity. The stripes run through the macro power columns (loom's method); the
  LEF is not edited. Full GDS run 47584410527 on 50696fa was still running when this was written.
  The int-ac nosignoff failure "PSM-0069 after routing" is the same IR-drop step (its route DRC is 0).

## Tier 0: global routing only, no overflow allowed (gds-sweep, to_step GlobalRouting)
| content | floorplan | density | cells | util | Metal3 | overflow |
|---|---|---|---|---|---|---|
| S1 (v5) | F1 | 65/70 | 16.1k | 0.31 | 20/19% | 0 |
| S1 | old spread | 65 | 16.1k | 0.32 | 24% | 0 |
| S1 | F1, DELAY 4 | 65 | 20.5k | 0.35 | 39% | 1,876 |
| A | F1 | 65/70 | 18.5k | 0.34 | 25/24% | 0 |
| C | F1 | 65/70 | 21.2k | 0.36 | 29/28% | 0 |
| A+C (int-ac) | F1 | 60/70 | 18.5k | 0.34 | 26/24% | 0 |
| B (4 macros) | F1 (12/282/552/821) | 65/70 | 23.4k | 0.43 | 38/37% | 0 |
| B | mirrored (k 8/12/16/20) | 65 | 23.5k | 0.43 | 36% | 0 |
| B | F1, DELAY 4 | 65 | 29.7k | 0.48 | 75% | 14,931 |
| A2+B+C (int-a2bc) | F1 | 60/70 | 29.6k | 0.49 | 52/54% | 3,223/6,349 |
| A2+B+C | mirrored | 60 | 29.6k | 0.49 | 52% | 0 |
| A+B+C (int-abc) | F1 | 60/70 | 31.0k | 0.50 | 59/52% | 2,950/1,158 |
| A+B+C | mirrored | 60 | 31.0k | 0.50 | 57% | 0 |

So with four macros the mirrored placement (bottom right) beats F1. int-abc has the mirrored
floorplan committed and is queued for nosignoff and gds-split overnight.

## Tier 1 / nosignoff
- int-ac (F1, 65): detailed route 0 DRC, 14 iterations, total 65 min. The run stopped at IR drop
  (now disabled). Setup slack: typ +4.41 ns, fast +4.81 ns, **slow -3.89 ns** (144 reg-to-reg
  paths, TNS -172). 16 max-cap and 19 max-slew violations.
- Still running when written: v5-b (F1), int-a2bc (mirrored), int-abc (mirrored).

## Open: slow corner
After routing, reg-to-reg slack drops from +7.7 ns typ (global-route estimate) to +5.2 ns, and to
-3.9 ns slow. The 16 max-cap violations appear at every corner; macro DOUT (limit 0.064 pF) is the
first suspect. Next: get the slow-corner max report from a full run's STAPostPNR. Try a buffer on
every macro output (as pemu2/wirelingo do), `PNR_CORNERS` including slow, or
RUN_POST_GRT_RESIZER_TIMING. The flow signs off typ only (TIMING_VIOLATION_CORNERS); v4 was
about 49.5 MHz at slow.

## Other
- 256x32 macro (416.64 x 118.78, more pins, +9% area) not adopted (owner: fallback only).
- Wirelingo (Apache-2.0) is a fallback reference only: AREA 0, GRT_ADJUSTMENT 0.1,
  CTS_APPLY_NDR none, GRT_MACRO_EXTENSION 2, pin buffers.
- Tang Nano 20K FPGA build misses 50 MHz (47.8 MHz) on the BRAM read path. ULX3S and Basys3 pass.
- Verilator: pe_sram's simulation array clears to 0 under VERILATOR.

## v5-pipe: fetch pipeline (option 5 of the speed plan), branch `v5-pipe`

**2026-12-06, targets declared before measuring** (gds-sweep run 47664065483,
nosignoff, densities 55 and 60, RTL `d67dc95`; judged only on routed `STAPostPNR`):
- The pipeline removes the SRAM clock-to-data (about 6.6 ns at slow) from every path that
  started at an instruction SRAM output. **Target: the worst routed slow-corner path that starts
  at an instruction SRAM is at >= -1.0 ns** (A+B+C without the pipeline: -5.80 ns), on both
  densities, and SRAM-start paths are no longer the worst class.
- Not a target of this branch: overall slow WNS. The host-bus decode paths (A+B+C: -6.78 ns,
  377 paths) are untouched here; `v5-speed` fixes them. Expected overall slow WNS on this branch
  alone: still about -5 to -8 ns, set by the host bus.
- Typical corner: no worse than the same density without the pipeline.

**2026-12-06, result of 47664065483:** both densities stopped at global routing (GRT-0116,
overflow 38 at 55 and at 60; 33.0k cells, utilisation 52.5%). No routed numbers. The slow figure
in that summary (-6.35) is the stale pre-route estimate and is not used. Rerun as 47670051720 with
`GRT_ALLOW_CONGESTION` (as `v5-speed` does), same targets.

**2026-12-06, result of 47670051720** (`GRT_ALLOW_CONGESTION`, 55 and 60): both passed global
routing with overflow 38 but detailed routing did not converge (43 violations from iteration 29
on) and both jobs were cancelled after about 3 h, before `STAPostPNR`. Still no routed numbers.
This is the merged v5's routing problem (33.2k cells, 52.6%), not specific to the pipeline (+~50
flip-flops). Next: one run on the home runner (47691499146, density 55, same overrides; it routed
`v5-speed` in about an hour), queued behind the `v5-speed` job.
- 2026-12-07: home run 47691499146 cancelled after about 3 h (owner approved, to free the home PC for the v5 sign-off run). No routed numbers for v5-pipe. The pipeline is shelved: v5-speed closed 50 MHz at slow without it.
