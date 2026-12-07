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

## v5-speed (branch `v5-speed`, 6 Dec 2026): closing 50 MHz at the slow corner
Plan: `private/v5-speed-plan.md` options 2, 3, 1, 4. Only ROUTED numbers are quoted here
(OpenROAD.STAPostPNR after detailed routing and RCX, corner nom_slow_1p08V_125C), read with
`tools/routed_sta.py`; CI summaries now print the same table and keep the per-corner reports.

### Baseline (merged v5 `b816fe1`, unchanged flow)
- Density 60 does not route: global-route overflow 838 (home run 47663633983); 52: overflow 26
  (47664531002). With `GRT_ALLOW_CONGESTION` at 55 it routes (home run 47665348548):
  slow **-7.50 ns**, TNS -1,603 ns, 650 failing endpoints; typ +2.91, fast +4.73; hold +0.64 /
  +0.29 / +0.09; slew violations 451 / 88 / 25, cap 75 / 78 / 80; utilisation 51.8%.

### Options 2 + 3 (RTL, no visible change), commit `8c7b02b`
- Claim: the host bus decode is registered (`pe_hostdec`, fed by the SPI slave's next-state values),
  so no write enable waits for an address compare; pin/flag host writes enter the merge last.
  `pe_line` computes both sample candidates from registers; the pin's edge only picks one. The
  plan allowed +1 clock in the line decoder; it was not needed, so the Line model is unchanged.
- Method: `formal/hostdec.v` proves the registered decode equals the plain decode in every clock;
  the refactored `pe_spi` and `pe_line` were proven equal to the old ones (k-induction miters, in
  the scratchpad); formal/run.sh, ni_run, ni_sanity (its stage-2 mutant had silently stopped
  building: fixed, and a mutant that does not build now fails), mac_run, pad proofs (xh, foot,
  pins, P, C, uart) and pad sanity pass; chip tests 146 pass 1 skip; cosim 9/9; pytest 725 pass.
- Measured (RTL only, old flow, density 55, sweep 47665495407 v4): slow **-6.78 ns** (from -7.50),
  TNS -782, failing 368 (from 650), slew violations 246; typ +3.42, fast +4.34; hold +0.64 /
  +0.30 / +0.11. Target was "host-bus paths gone": the count fell by 282; worst path not yet
  identified (that run predates the per-corner report upload).

### Option 1 (flow) - first attempt failed
- `PNR_CORNERS` (all three) together with `LAYERS_RC` stops at the first STA step: OpenROAD
  STA-0103 "-scene keyword required" (sweep 47665495407 v1-v3). Kept PNR_CORNERS, dropped
  LAYERS_RC, raised the repair margins instead (`a3059f6`); single-corner + LAYERS_RC is a sweep
  variant.
- The nightly batch's gds-quick on v5-* branches cancels a gds-quick already running on the same
  branch (run 47667852954 was cancelled that way); v5-speed measurements use gds-sweep and the
  home runner.

### Option 4b (executor), commit `a3059f6`
- The differential-pair rule's "is pin OUT_BASE written" tests are decided from the decoded
  instruction and registers, not from the finished 16-bit masks (on A+B+C's worst memory path
  that reduction and its fan-out cost about 3.4 ns at slow). A formal assertion checks the early
  decision equals the masks' own test (three planted mutants caught). Cosim 150 seeds 9/9, chip
  tests 146 pass 1 skip, formal/run.sh, ni_run/ni_sanity, pad proofs and pad sanity pass.

### Option 1 working: repair at the slow corner (6 Dec evening)
- Several `PNR_CORNERS` stop at STA-0103 even without LAYERS_RC (home run 47675973713, step
  31). So the repair works at the slow corner alone, with LAYERS_RC (MarcosAsh's values) and
  the SRAM pin buffers (173: 109 inputs, 64 outputs), slew limit 0.75 ns, fan-out 8, repeaters
  over 500 um, timing-driven placement, post-GRT timing repair, setup margins 1.0 / 0.5 ns.
- Target declared before the runs: slow >= 0 with zero macro-pin slew/cap violations.
- **Layout A**, home run 47685253497 (`445d1f4`, density 55, hold margins 0.35 / 0.3 at slow):
  slow **+2.13 ns**, typ +4.33, fast +4.75, no failing endpoint, TNS 0; hold +1.10 / +0.60 /
  +0.31; macro-pin slew/cap 0 at every corner; library slew/cap violations 0 (8 / 2 / 2 pins over
  our own 0.75 ns limit only); route DRC 0, antenna 0, LVS 0; global-route overflow 0;
  utilisation **61.1%** (std cells 52.7%; 14,346 repair buffers); flow 58 min. Worst slow path:
  `u_imem0` A_DOUT[13] -> pin_out[10] (about 48 cells; largest edge time on it 0.37 ns, against
  0.8-3.1 ns on A+B+C's worst path; x4/x8/x16 drivers now appear on its long nets).
- **Layout B**, sweep 47675987188 v2 (GitHub runner, `e45daf7` RTL = A's, density 55, default hold
  margins 0.1 / 0.05): slow **+2.89 ns**, typ +4.35, fast +4.77, no failing endpoint; hold +0.48 /
  +0.20 / **+0.05** (fast, tight); macro-pin violations 0; utilisation **56.9%**; flow 89 min.
  Worst slow path `u_imem0` A_DOUT[13] -> pin_oe[11].
- Cost: utilisation 52% -> 57-61%. The larger hold margin of layout A cost 4 points and is only
  needed for the fast-corner hold (+0.05 without it).
- A third layout (density 50, home run 47691419943) was cancelled to free the home runner for
  the pipe run and the full sign-off run of layout A (home run 47695327041, queued by the
  coordinator: DRC/LVS/precheck-level result).
- Not done (by choice, numbers already met): option 4's other items (OSR/ISR flags, next-address
  narrowing), option 1d/1e. Remaining worst path is memory -> pin registers.

## E4 trial (branch `v5-e4trial`, 6-7 Dec 2026): v5 + a fourth engine + a fifth SRAM
Layout measurement only, not the stage 6 feature (never merged). v5 at `f35601b` plus a
real fourth `pe_engine` (u_e3, its own `pe_line`, DMA channel 3, MAC owner 3, engine 3 at 0x50
with BANK.ENG, CTRL2[1], IMEM_SEL[3], merged last into the pin/flag tree) and `u_imem3`, a
512x16 at k = 4 (x = 281.76, FS), extending the mirrored row left (stage 6's x = 1091.04 is
imem2's slot since the mirrored row; the 33 um gap to u_imem0 is covered by the macro halo).
Config otherwise v5's. Lint clean; synthesis keeps 5 macros; chip tests 151 pass / 1 skip /
1 expected fail (engine 3 regs now read non-zero); recogniser lockstep passes.

Sweep 47711409499 (GitHub runners, nosignoff, all with GRT_ALLOW_CONGESTION):
| variant | stopped at | cells | util (std cells) | GRT overflow | detailed route |
|---|---|---|---|---|---|
| density 55 | watchdog at 180 min, in detailed routing | 52.5k | 78.8% (73.0%) | 5,308 | 139,871 violations after iteration 0 |
| density 58 | 8 min: post-CTS repair, DPL-0033 (2 cells overlap after legalisation) | 42.7k | 65.0% (55.3%) at CTS | - | - |
| density 52 | watchdog at 180 min, in detailed routing | 52.5k | 78.8% (72.9%) | 3,480 | 130,061 violations after iteration 0 |
No routed STAPostPNR numbers exist (no variant finished routing). Pre-route estimates
(STAMidPNR after post-GRT repair): slow +0.37 / +0.51 ns. For comparison v5 (layout A): overflow
0, route DRC 0, utilisation 61.1% (std cells 52.7%), slow +2.13 ns, 58 min.
Reading: global placement sits at 53.5% std-cell, but the post-GRT slew/timing repair on a
congested route adds about 10k cells (42.7k at CTS -> 52.5k), std-cells 73%. Far past stage 6's
gate (utilisation <= 52-54%, routing converges, CI layout <= 3.5 h). **No-go** on this floorplan
and repair recipe.
Home run 47724942473 (pemu-builds, density 55, GRT_ALLOW_CONGESTION, label e4trial-home):
still in detailed routing after more than 8 h (v5 with three engines routes in about 1 h on the
same machine); the owner approved stopping it. No routed result from it either.

## ENGINE-LITE trial (branch `v5-elite`, 7 Dec 2026): engine 3 lite + the IHP 64x16
Layout measurement only (never merged); memo `private/engine4-options.md` section 5 ("E4-64
lite"). v5 at `9cb8030` (its config, incl. GRT_ALLOW_CONGESTION, density 55, hold margins
0.35 / 0.3) plus the E4 trial RTL, with:
- `u_imem3` = `pe_sram #(.AW(6))` -> `RM_IHPSG13_1P_64x16_c2` (instance `u_core.u_imem3.g64.sram`)
  at the E4 slot (281.76, 3.78) FS; fetch/host-write use address bits [5:0] (pages alias).
  Vendored from IHP-Open-PDK `2bbec755` (sg13g2_sram; the cmos5l `sg13cmos5l_sram` directory is a
  symlink to it, so the macro exists at the pinned commit). `tools/sram_obs_notch.py`: all 16
  VDD!/VDDARRAY! gaps pass the GDS check; notched LEF written.
- Lite engine 3, core level only (`pe_engine.v` untouched): no `pe_line`, no DMA channel (pe_dma
  back to N = 3), never owns the MAC (cop_ready 1, cop_q 0).
- Pin/flag merge as a balanced tree: (0,1) and (2,3) pairs, then the two pairs.
Checks: lint adds only unused-signal warnings from the cuts; generic Yosys synthesis keeps all 5
macros under the config's names (33.0k generic cells); chip tests 151 pass / 1 skip / 1 expected
fail (`test_power_up_quiet`: engine 3 registers read non-zero, the model has three engines).

Home run 47824134906 (pemu-builds, nosignoff, label elite, overrides {}): started 12:50 UTC,
cancelled by the coordinator at 15:15 (2 h 25 min; v5 routes in about 1 h on this machine),
in detailed routing (step 47). No routed STAPostPNR numbers. Partial metrics:
| point | std cells | std-cell util |
|---|---|---|
| global placement | 39.7k | 48.8% |
| CTS | 41.3k | 51.9% |
| post-CTS timing repair | 48.4k | 63.7% |
| post-GRT repair (final) | 50.5k | 67.6% (73.8% total) |
Global route: overflow 4,460 total (max 10 H / 10 V), usage 62.6%, wire 4.13 m. Detailed route:
iteration 0 took 48.5 min and ended with 91,423 violations (mostly Metal2 spacing); cut during
iteration 1. Pre-route estimates (STAMidPNR-3): slow setup +0.82 ns, typ +0.16 ns; hold not yet
repaired at fast/typ (-0.45 / -0.51 ns, as in v5 before routing), 64 slow-corner slew violations.
Compared with the full E4 trial (overflow 3.5-5.3k, 73% std cells, 130-140k violations after
iteration 0) the lite cuts and the 64x16 help a little but not enough: every stop criterion of the
memo fires (overflow > 1,000, > 50k violations after iteration 0, std cells > 65%, cut-off).
**Stop: no fourth engine** (owner decision 7 Dec). The 64x16 itself integrated cleanly (notch
check, PDN connected, 5 macros placed); its DRC/LVS/precheck were never reached.
