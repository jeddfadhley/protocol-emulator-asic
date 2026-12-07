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

## v5-clock (branch `v5-clock`, 7 Dec 2026): clock skew and repair margins, trial only
Plan: `private/floorplan-redesign.md` section 4 (runs 0-3). Branch from `v5` `ba097e2`; never
merged as is. Home-PC runs, mode nosignoff. Numbers are routed STAPostPNR unless marked.

### Run 0: what the v5 sign-off run (47713031585, `f35601b`, density 55) already shows
Read from its logs artifact (no new layout).

| Step | Std cells | All (incl. macros) |
|---|---|---|
| global placement | 39.0% | 49.9% |
| CTS | 41.5% | 51.9% |
| post-CTS timing repair | **51.1%** | 59.8% |
| final (after routing) | 52.7% | 61.1% |

- **Where the area goes.** Post-CTS repair found *no setup violation* even with its 1.0 ns margin
  (RSZ-0098), and post-GRT repair none with 0.5 ns. All of post-CTS growth is **hold repair at the
  slow corner with the 0.35 ns margin: 2,294 endpoints, 5,807 hold buffers, +15.1% cell area
  (about 9.6 points of std-cell utilisation)**. The rest: repair_design 772 (after placement) +
  882 (after global routing) buffers, CTS 383 clock buffers, 173 SRAM pin buffers, 4 late hold
  buffers, 2,476 tie cells. So the memo's premise (setup repair is the snowball) does not hold
  for v5: the setup margins cost nothing here, and the lever on area is the hold margin.
- **Global routing:** Metal3 58.9%, Metal2 60.3%, Metal4 11.9%; 12 extra congestion iterations,
  then overflow 0. Detailed routing iteration 0: 30,093 violations, 0 after 7 iterations.
- **Room for an SRAM clock advance:** CTS gives the four macros their own clock net (4 sinks) and
  balances it to the 2,219-sink register tree with four delay buffers: slow corner, A_CLK at
  1.29 ns (port 0.18, after the first delay buffer 0.47) against about 1.22 ns at the flops.
  So about 0.8 ns can be taken away. Worst slow path *into* an SRAM from a register: +8.33 ns
  (to `u_pram`); the SRAM -> same SRAM fetch-address loop (+3.27 ns, `u_imem0`) keeps its
  launch and capture on the same clock and does not change. Worst path *starting* at the packet
  RAM: +5.64 ns. Worst overall stays `u_imem0` A_DOUT -> pin_out[10], +2.13 ns.
- Memo's stop rule (worst path into an SRAM pin < 1 ns at slow): not triggered. Continue.
- What follows for runs 1-2: the clock trick can only buy *setup* slack, which v5 does not spend
  area on; run 2's setup-margin cut should save nothing, its hold-margin cut is what can.

## Run 3b: packet RAM +512 (branch `v5-pram`, 7 Dec 2026, measurement build)
Plan: `private/floorplan-redesign.md` section 4, run 3b. Branch from `v5-clock` `b43a6ba`
(its flow settings unchanged). Not for merge as is: a layout measurement of using more area.

- **RTL.** A second packet RAM SRAM, `u_core.u_pram_hi` (pe_sram AW 9, a
  RM_IHPSG13_1P_512x16_c2_bm_bist), at 0x400-0x5FF; address bit 10 picks it. The port's read
  data is a 2:1 mux on a flop that remembers which SRAM was read last (`pram_hi_q`), so with no
  address above 0x3FF the port is exactly v5's. Widened to 11 bits: RAM_ADDR, each DMA channel's
  ADDR (DMAn_ADDR [10]; channel state 23 -> 24 bits), the MAC's PA/PB/PW and INC/RD address.
  An address stays in its part: 0x3FF + 1 = 0 (as in v5), 0x5FF + 1 = 0x400; a written
  0x600-0x7FF is 0x400-0x5FF. FEATURES [7:6] = 1 (1,536 words): 0x005F. Only visible change for
  old software: a value with bit 10 set written to RAM_ADDR / DMAn_ADDR / a MAC pointer used to
  mean bit 10 clear.
- **Layout.** `[1360.80, 515.52]` N, straight above `u_pram` (same x, so the same stripes run
  through both macros' power columns), signal pins down toward the core. Top edge
  515.52 + 191.34 = 706.86 = the last row's top in the v5 DEFs (rows 3.78-706.86, die 710.64,
  int-abc tier-0 DEF and the v5 main DEF); gap to `u_pram` (top 340.24) 175.28 um. Two
  PDN_MACRO_CONNECTIONS lines added; halo is global (FP_MACRO_HORIZONTAL_HALO), nothing else
  per macro.
- **Risks to read in the run:** the macro select (pram_a[10]) now gates every packet RAM
  WEN/REN, and the read mux sits on every path out of the packet RAM (DMA -> TX FIFO, MAC,
  RAM_DATA). Routing: the top-right corner (x 1360-1600, y 515-707) was std-cell area; its
  cells and the right-edge rows (x 1614-1721) now squeeze between the two RAM macros.
- **Dispatch (not run yet):**
  `gh workflow run home-gds.yaml -R jeddfadhley/pemu-builds -f ref=v5-pram -f mode=nosignoff -f label=pram-3b`
  Read it against run 2's numbers with the table in the plan (section 4).
