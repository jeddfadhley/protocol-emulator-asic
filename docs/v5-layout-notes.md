# v5 layout notes (5-6 Dec 2026)

> **Historical.** Everything below the table is the working log from before the lock layout. Some of it
> is superseded: the lock layout signs off three PVT corners (not "typ only"), the IR-drop step runs
> again, and the "about 63 MHz" estimate was replaced by the 66 MHz static-timing result. The current
> numbers are in the table.

## Lock layout sign-off

gds run [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016)
on the lock commit `05ab6850` (`final/metrics.csv`, `58-openroad-stapostpnr/summary.rpt` and `max.rpt`,
and the resizer logs of the same run).

| Item | Value |
|---|---|
| Clock, constraints | 15.15 ns (66 MHz); template I/O constraints: 4 ns input and output delay, 6 fF load; no project SDC; 0.25 ns clock uncertainty; ±5% derate |
| Corners | three PVT corners (slow 1.08 V 125 °C, typical, fast), nominal RC extraction only; SRAM timing from the vendor Liberty |
| Setup slack | +0.617 ns slow, +1.796 ns typical, +2.269 ns fast; 0 violations, 0 slew, 0 capacitance |
| Hold slack | +0.110 ns fast, register to register; hold repaired at the slow corner only |
| Half-cycle paths (falling-edge launch) | worst pad `_45913_` to `uo_out[3]` +0.975 ns; 151 of the 1,000 worst slow-corner paths are internal falling-edge paths, worst `u_spi.sck_s[0]` to the packet RAM's `A_WEN` +0.759 ns; both assume a 50% duty cycle |
| Clock skew | 0.5 to 0.7 ns |
| Repair buffers | 13,079 cells, 159,898 µm², about 30% of standard-cell area; 3,818 hold buffers (2,316 of 2,430 flip-flop endpoints needed hold repair) and 3,958 placement-timing buffers |
| Fan-out | two max-fan-out violations at each corner against the project's own limit of 8 (no slew or capacitance violation) |
| Density | placement density setting 55% (60% and 65% did not route); timing-driven placement raised its own target to 60.5% (`GPL-0110`); utilisation 61.4% with macros, 53.0% of the area the macros leave |
| DRC, LVS, antenna | 0, 0, 0 (KLayout full deck; Netgen with cells and SRAMs as black boxes; [GDS read-back](layout-eq.md) checks the cell shapes and wiring) |
| Simulation | gate level with cell delays from the SDF: 178 of 178 chip tests at three corners at 50 MHz (run 48388480514) and 181 of 181 at 66 MHz (run 48442610619, a later test list). SRAM macros untimed, no wire (interconnect) delays, no setup/hold checks: these runs show the logic is right with cell delays, not that the layout meets a clock speed |

## Working log (historical)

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
- PSM-0069 was a false short. Under LibreLane dev8, PSM flagged each POWER stripe that crossed
  the LEF Metal4 OBS band between the VDD! and VDDARRAY! columns; gdstk shows no Metal4 there in
  either macro's GDS. For a while `RUN_IRDROP_REPORT` and `ERROR_ON_PDN_VIOLATIONS` were off. The
  lock layout uses notched macro LEFs (OBS removed only where the GDS has no metal), and both are
  back on (`src/config.json`, "ERROR_ON_PDN_VIOLATIONS" and "RUN_IRDROP_REPORT"): the PDN check and
  the IR-drop step run in the sign-off run 48342849016.
- IR drop is **not claimed**. The step that runs is vectorless, at 1.20 V, with no voltage-source
  file, so OpenROAD treats the block's Metal4 power stripes as ideal sources and the number only
  measures Metal1 rail drop to the nearest stripe; the SRAMs are abstracts, so drop inside the
  macro columns is not analysed. Its output is therefore not published as a result. A meaningful
  figure needs sources at the strap tops where Tiny Tapeout's straps land, 1.08 V and
  activity-based current. That analysis has since run (run 48443093657, commit `e5325367`, 26 sources per net at
  the strap tops, 1.08 V): worst drop 10.9 mV (1.01%) with real activity, 9.6 mV without
  ([signoff-extra.md](signoff-extra.md#3-static-ir-drop)).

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

## Pin and fetch timing estimate, 8 December 2026

The previous slow-corner route implied 56.5 MHz. Its longest paths ran from
engine 0's instruction SRAM to the pin registers. The revised RTL resolves
the higher-priority writers while engine 0 computes its write. Each engine
holds the rotated MOV, SET and side-set masks in 48 flip-flops. A write to
either pin configuration register updates the corresponding masks on that
edge. A computed jump still presents its target to the SRAM on the execution
clock.

On the GPIO release branch, `formal/speed_equiv.sh` compares against frozen
`v5-final` (65634bd). The miter checks OE and all driven pad data on both
halves of the clock, all four SRAM interfaces, and architectural register
updates. The original speed comparison is in commit 703b602. The inputs and
instruction words can change on every half clock.

| Path from engine 0 SRAM output | Original gate levels | Revised gate levels |
| --- | ---: | ---: |
| PIN_OUT | 51 | 27 |
| PIN_OE | 48 | 30 |
| PIN_LATE | 49 | 21 |
| Same SRAM's address inputs | 33 | 29 |

The counts are the longest connected paths in flattened Yosys 0.69+post
generic netlists. The original is `origin/v5` at `10a86d3`.
`tools/speed_depth.py` gives the synthesis command and counts each mapped
gate as one level. The revision adds 144 flip-flops and 902 combinational
cells in that mapping.

A slow-corner estimate for the whole chip is **about 63 MHz**. The original
fetch loop took 15.92 ns, and other SRAM-to-register paths took about
15.7 ns. The reduction in fetch depth is smaller than the reduction on the
pins. Placement, fanout and hold repair can change which path sets the
limit. An extracted setup and hold analysis is needed to establish the
operating frequency.
