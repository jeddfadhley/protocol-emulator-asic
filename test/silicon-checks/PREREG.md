# Silicon checks, 21 Dec 2026: pre-registration

Written before any run of these checks. PRIVATE (pemu-builds, branch silicon-checks).
Answers the Tiny Tapeout mock judge (round 21 Dec, J2): hold margin thin and only at
the flow's own corners; SRAMs untimed in every gate-level run; wire delays plus timing
checks only at the typical corner.

Nothing in the design changes. Every run reads the lock layout of public gds run
48342849016 (lock commit 05ab685): netlist sha256 3b48a100..., nom SPEF 5932ed24...,
nom SDFs typ 01972e23..., slow 8d5cdb40..., fast 766f044f... (same files as
docs/signoff-extra.md and docs/gl-claim.md). Tests and harnesses come from public
main at c6c5c786, plus the files in `overlay/` (new: test/sram_timed.py,
test/sram_timed_ctl.v, signoff/hold_sweep.tcl, signoff/spef_scale.py; changed:
test/sdf.mk gains an opt-in SRAM_TIMED variable, default behaviour unchanged).
All jobs run on the owner's home runner ([self-hosted, home-pc]).

## 1. Hold-margin sweep (static timing)

- Tool: OpenSTA in the LibreLane 3.1.0rc1 container (the layout's own).
- PVT corners: slow (1.08 V, 125 C), typ, fast (1.32 V, -40 C; SRAM fast Liberty is -55 C),
  stdcell Liberty from IHP-Open-PDK e73adb40, SRAM Liberty from macro/.
- RC: the flow extracted one RC corner only (GDS_logs final/spef has `nom` only), so RC
  variation is modelled by scaling every SPEF resistance and capacitance by
  0.8, 0.9, 1.0, 1.1, 1.2 (signoff/spef_scale.py).
- Constraints: signoff/chronium_signoff.sdc at 50 MHz, 50 % duty, template 4 ns pads,
  0.25 ns clock uncertainty. On-chip variation derate D in {0.05 (the SDC's own), 0.10,
  0.15, 0.20, 0.30}: early 1-D, late 1+D on cells and wires.
- Reported per (corner, RC, D): worst hold slack of internal paths (flip-flop or SRAM
  clock pin to flip-flop data pin or SRAM input), of the paths into SRAM inputs, of
  input ports (min input delay 0), of output ports; worst setup slack of internal paths;
  the number of internal endpoints with hold slack below u for u = 0, 0.05, 0.10, 0.15,
  0.20, 0.30, 0.50 ns (extra hold uncertainty u lowers every slack by exactly u, so the
  worst internal slack is the uncertainty break point).
- Sanity check (must hold, or the setup is wrong and nothing else is reported as a
  result): at RC 1.0 and D 0.05, input and output hold equal docs/signoff-extra.md
  (slow -1.372 / 1.560, typ -0.998 / 0.924, fast -0.784 / 0.558 ns).
- PASS (H1): internal hold slack >= 0 at all 3 corners x 5 RC scales with D = 0.10.
  Also stated, not pass/fail: the RC scale and derate at which internal hold first goes
  negative ("break point"), and the endpoint counts. Input-port hold is reported only
  (known negative; every data input enters a two-flop synchroniser).
- Expectation written down now: the flow's own report gives +0.110 ns at fast; the
  margin is smallest at fast, low RC, high derate.

## 2. Gate-level simulation with the four SRAMs timed

- The SRAM macros run as shells (test/sram_timed.py) around the vendor behavioural core.
  From the corner's own SDF each shell takes: the clock-to-DOUT delay of each bit (rise
  and fall), the wire delay into each macro input pin, and every SETUP, HOLD and WIDTH
  limit for the functional port with its COND. A violation prints
  "SRAM timing violation: ...". Window per pin: [clk - max(setup, 0), clk + hold); a
  negative setup limit is treated as 0 (stricter). Checks report and count; they do not
  corrupt data (so the count is the criterion). The SDF given to Icarus loses the macro
  cells (as before) and the wire entries into macro pins (now applied by the shell).
- Control (must pass at every corner before its runs count): test/sram_timed_ctl.v
  on the generated shells: read-back correct with DOUT delayed by the SDF value (> 0.5 ns),
  no violation on legal timing, and a planted hold (A_ADDR), setup (A_WEN) and width
  (A_CLK) violation are each reported. Every simulation log must show the four
  "SRAM timing loaded" lines.
- Simulator: Icarus from git master 7a93fe4a (as gl-claim / gl-timed wires mode),
  WIRES=yes: cell and wire delays from the SDF, cells' setup/hold/width checks on.
  Clock 20 ns (50 MHz).
- 2a. The claim harness (test/test_gl_claim.py, test/gl_claim.py, unchanged): the 17
  qualifying programs and the branchy-UART control, 8 patterns each, corners typ, slow,
  fast. PASS: the pass rule of docs/gl-claim.md (17 of 17 at every corner, 0 off-grid
  edges; the control moves edges at every corner), AND 0 SRAM timing violations, AND
  every cell "Timing violation" in the two known classes (power-up, first 2 ns; the
  input synchroniser's first stage u_core.sync1 at reset release).
- 2b. The chip tests (test/test.py, every test the gl-timed plan selects except the three
  long BERT tests, as before), corners slow and fast (typ too if the runner has time).
  PASS: every selected test passes at each corner, AND 0 SRAM timing violations, AND
  every cell timing violation and SDF message falls in a class that gl-timed.yaml's
  merge step already allows (its classifier is run unchanged).
- Anything else is reported as a failure, with the log. A job lost to the runner may be
  rerun unchanged (noted); the criteria above do not change after the first result.

## Limits known before the runs

- One RC extraction corner exists; scaled RC is a uniform approximation, not a
  min/max extraction. Derate is a flat OCV, not POCV/AOCV.
- The SRAM shell is our model built from the SDF numbers the flow derived from IHP's
  Liberty; it is not a vendor-timed model and has no internal timing. COND is sampled
  at the clock edge. BIST port only checked to stay disabled.
- Simulation shows no metastability, noise, crosstalk or IR effects.

## 3. Reflex-only follow-up (before the rerun)

Hypothesis. A random edge on `ui_in[3]` violates setup/hold at the first
synchroniser flop. Its model's notifier injects X, which reaches `uo_out`.
The original slow and fast shard logs both show a hold violation on
`_47605_` shortly before the X. This experiment cannot measure metastability
resolution in silicon and does not change the verdict of 2b.

Run only `test_reflex_latency_band` at slow and fast with the same 20 ns
clock, wires and timed SRAMs as 2b. Compare the original SRAM-adjusted SDF
with a copy missing only the selected flops' TIMINGCHECK blocks.

- `[reflex-only]` requires D paths from inputs through buffers, inverters
  and delay cells only, including all five example scopes. This stops
  before simulation on the pinned layout. Zero flops qualify.
- With the additional tag `[sync1-reset]`, select only the 16 `u_core.sync1`
  bits. Require D = corresponding pin AND rst_n through buffers/delays,
  including `_47595_` (uio_in[1]) and `_47605_` (ui_in[3]). The four other
  example scopes are internal state and must keep their checks.

PASS requires both corners to pass the edited test's own assertions
(minimum > 60 ns and 16 ns < band width <= 20.1 ns), both controls to fail
converting X on `uo_out` to int, four timed SRAMs loaded per run, no SRAM
violation, and no non-first-stage timing violation in either variant except
the power-up ones that 2b logged in every shard, passing or not (same
instance and check, before reset is released). Those are listed in the
summary and stay an open item of 2b; any other or new one fails this run.
An edited failure means the edit was insufficient. A different control
outcome means the original failure was not reproduced in isolation.
(Amended before the run, 22 Dec: the first draft also failed on the
power-up warnings that every passing 2b shard shows.)
