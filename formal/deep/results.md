# Per-property solver results

Depth is the SMTBMC `-t` argument. A BMC depth of N checks steps 0 through N−1. The number in parentheses on an induction pass is the actual number of predecessor transitions needed. A cover lists the witness steps. A timed-out BMC lists only the count of steps completed before the current query. Times are wall seconds for the reported attempts, including trace writing. The attempt ledger includes earlier retries.

The NI pin, physical-pad, UART pad, clock rewrite, speed and new host SPI proofs step in half clocks unless their runner selects a full-clock cover or mutation. The pad footprint uses full clocks with arbitrary initial state. Mutation failures describe the deliberately changed harness or design. Induction failures start from arbitrary states. A passing induction step on a mutant with a failing reset base leaves that mutant refuted.

## run.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| hierarchy-asic | structural | PASS | depth-independent | 2.762 | — | `proc; check -assert` on the real top. |
| hierarchy-lutram | structural | PASS | depth-independent | 5.116 | — | `proc; check -assert` on the real top. |
| `pe_fifo` (Yosys SAT) | bmc | 20 PASS | — | 2.196 | — | Independent reset BMC, 100 assertion instances imported across 20 states. [SAT log](../build/fifo-sat-20.log) |
| `pe_fifo` (Yosys SAT) | bmc | — | 64 PASS | — | 57.364 | Independent reset BMC, 320 assertion instances imported across 64 states. [SAT log](../build/fifo-sat-64.log) |
| `pe_fifo` (Yosys SAT) | bmc | — | 128 TIME | — | 173.136 | Independent reset BMC, 640 assertion instances imported across 128 states. [SAT log](../build/fifo-sat-128.log) |
| `pe_mac` (Yosys SAT) | bmc | — | 64 BUILD ERROR | — | 0.095 | Preprocessing stopped before SAT. The normalized run applies async2sync before lowering clocked assertions. [Log](../build/pe_mac-sat-64.log) |
| `pe_core` (Yosys SAT) | bmc | 8 BUILD ERROR | — | 1.298 | — | Preprocessing stopped before SAT. The normalized run applies async2sync before lowering clocked assertions. [Log](../build/pe_core-sat-8.log) |
| `pe_engine` (Yosys SAT) | bmc | 20 BUILD ERROR | — | 0.430 | — | Preprocessing stopped before SAT. The normalized run applies async2sync before lowering clocked assertions. [Log](../build/pe_engine-sat-20.log) |
| `pe_mac` (Yosys SAT) | bmc | — | 64 TIME | — | 115.216 | Independent reset BMC, 1152 assertion instances imported across 64 states. [SAT log](../build/pe_mac-sat-64-normalized.log) |
| `pe_core` (Yosys SAT) | bmc | 8 TIME | — | 158.177 | — | Independent reset BMC, 2968 assertion instances imported across 8 states. [SAT log](../build/pe_core-sat-8-normalized.log) |
| `pe_engine` (Yosys SAT) | bmc | 20 TIME | — | 185.359 | — | Independent reset BMC, 1780 assertion instances imported across 20 states. [SAT log](../build/pe_engine-sat-20-normalized.log) |
| `pe_fifo` | bmc | 20 PASS | 64 TIME (21 checked) | 25.854 | 32.017 | FIFO occupancy, pointers and arbitrary tracked-word ordering |
| `pe_fifo` | ind | 20 PASS (k=1) | 64 PASS (k=1) | 0.571 | 0.253 | FIFO occupancy, pointers and arbitrary tracked-word ordering |
| `pe_engine` | bmc | 20 STOPPED (8 checked) | 64 TIME (7 checked) | 119.696 | 32.051 | Engine execution, FIFOs, divider, fetch, trap, CRC and flag invariants |
| `pe_engine` | ind | 20 PASS (k=2) | 64 PASS (k=2) | 9.370 | 8.932 | Engine execution, FIFOs, divider, fetch, trap, CRC and flag invariants |
| `pe_dma` | bmc | 20 PASS | 64 PASS | 1.522 | 8.048 | DMA priority, FIFO safety, exclusivity, legacy window and channel advance |
| `pe_dma` | ind | 20 PASS (k=3) | 64 PASS (k=3) | 0.143 | 0.249 | DMA priority, FIFO safety, exclusivity, legacy window and channel advance |
| `pe_mac` | bmc | 20 PASS | 64 PASS | 7.726 | 28.908 | Sequencer, owner, result, RAM request and pointer invariants |
| `pe_mac` | ind | 20 PASS (k=3) | 64 PASS (k=3) | 0.452 | 0.415 | Sequencer, owner, result, RAM request and pointer invariants |
| `pe_line` | bmc | 20 PASS | 64 PASS | 0.313 | 6.077 | Recovery phase, thresholds, samples, events and sticky flags |
| `pe_line` | ind | 20 PASS (k=2) | 64 PASS (k=2) | 0.210 | 0.229 | Recovery phase, thresholds, samples, events and sticky flags |
| `f_hostdec` | bmc | 20 PASS | 64 PASS | 0.155 | 0.720 | Registered host strobes match combinational decode |
| `f_hostdec` | ind | 20 PASS (k=3) | 64 PASS (k=3) | 0.103 | 0.139 | Registered host strobes match combinational decode |
| `pe_core` | bmc | 8 TIME (4 checked) | 16 TIME (4 checked) | 32.059 | 32.027 | Core fetch and SRAM arbitration, pad controls, engine/DMA/MAC/line subproperties |
| `pe_core` | ind | 8 PASS (k=3) | 16 PASS (k=3) | 202.282 | 27.637 | Core fetch and SRAM arbitration, pad controls, engine/DMA/MAC/line subproperties |

## ni_run.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `ni_decisions` (Yosys SAT) | bmc | — | 12 PASS | — | 24.375 | Independent reset BMC, 180 assertion instances imported across 12 states. [SAT log](../build/ni_decisions-sat-12.log) |
| `ni_straight` (Yosys SAT) | bmc | — | 12 PASS | — | 21.666 | Independent reset BMC, 216 assertion instances imported across 12 states. [SAT log](../build/ni_straight-sat-12.log) |
| `ni_decisions` | bmc | 6 PASS | 12 TIME (6 checked) | 14.017 | 32.026 | Engine timing NI with matched control decisions |
| `ni_decisions` | ind | 6 PASS (k=1) | 12 PASS (k=1) | 1.749 | 1.772 | Engine timing NI with matched control decisions |
| `ni_straight` | bmc | 6 PASS | 12 PASS | 14.540 | 27.904 | Engine timing NI for the restricted program class |
| `ni_straight` | ind | 6 PASS (k=1) | 12 PASS (k=1) | 1.210 | 1.087 | Engine timing NI for the restricted program class |

## ni_pad.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `ni_xh_equiv` | bmc | 11 PASS | 22 TIME (11 checked) | 30.312 | 200.016 | Clock rewrite vs clk2fflogic, original combined miter |
| `ni_xh_equiv` | ind | — | 16 TIME (at k=16) | — | 32.029 | Clock rewrite vs clk2fflogic, original combined miter |
| `ni_xh_mut` | bmc | 11 CEX @6 | 22 CEX @6 | 3.625 | 3.665 | Moving the falling-edge register to the rising edge makes the rewritten pin path sample data half a clock early. Witness: rst_n=0. `ni_xh_equiv: ni_xh_equiv.v:100.7-100.78`. [VCD](../build/evidence/ni_xh_mut.bmc.new.1%25.vcd) |
| `ni_pad_foot` | bmc | 2 PASS | 12 PASS | 2.284 | 22.742 | ISA footprint contains every actual engine write |
| `ni_pad_foot` | ind | 2 PASS (k=1) | 12 PASS (k=1) | 4.058 | 4.224 | ISA footprint contains every actual engine write |
| `ni_pins` | bmc | 6 PASS | 12 PASS | 0.148 | 0.291 | Half-clock pad transitions and output enables |
| `ni_pins` | ind | 6 PASS (k=3) | 12 PASS (k=3) | 0.143 | 0.151 | Half-clock pad transitions and output enables |
| `ni_pins` | cover | 16 PASS @6 | 32 PASS @6 | 0.136 | 0.136 | Half-clock pad transitions and output enables |
| `ni_pad_P` | bmc | 8 TIME (7 checked) | 16 TIME (9 checked) | 390.015 | 680.016 | Two-chip physical-pad timing under matched decisions The deeper run discharged all eight original reset states and began the step-8 query at 408 s (native log resolution, 1 s). |
| `ni_pad_P` | ind | 8 PASS (k=4) | 16 PASS (k=4) | 666.192 | 578.567 | Two-chip physical-pad timing under matched decisions |
| `ni_pad_P` | cover | 12 PASS @6 | 24 PASS @6 | 2.980 | 2.950 | Two-chip physical-pad timing under matched decisions |
| `ni_pad_C` | bmc | 8 PASS | 16 TIME (5 checked) | 325.560 | 32.019 | Two-chip physical-pad timing for the restricted program class |
| `ni_pad_C` | ind | 8 TIME (at k=4) | 16 PASS (k=4) | 1250.016 | 1165.302 | Two-chip physical-pad timing for the restricted program class |
| `ni_uart` | bmc | 6 PASS | 12 PASS | 0.850 | 1.467 | UART physical-pad timing across private bytes |
| `ni_uart` | ind | 6 TIME (at k=3) | 12 PASS (k=3) | 32.046 | 9.640 | UART physical-pad timing across private bytes |
| `ni_uart_cov` | cover | 20 PASS @16 | 64 PASS @16 | 7.484 | 7.519 | A UART push is consumed |
| `ni_release` | bmc | — | 24 PASS | — | 4.968 | OE release on each of eight pins, data value and direction-only stability |
| `ni_release` | ind | — | 24 PASS (k=3) | — | 0.400 | OE release on each of eight pins, data value and direction-only stability |
| `ni_release` | cover | — | 24 PASS @6,7,7 | — | 0.795 | OE release on each of eight pins, data value and direction-only stability |
| `xh_cell` | bmc | — | 24 PASS | — | 0.171 | Clock rewrite, structural certificate plus arbitrary-D register induction |
| `xh_cell` | ind | — | 24 PASS (k=1) | — | 0.132 | Clock rewrite, structural certificate plus arbitrary-D register induction |
| `ni_pad_P_flat` | ind | — | 16 TIME (at k=4) | — | 180.021 | Original pad assertions with the two copies flattened and optimized together. |
| `ni_pad_P_flat` | bmc | — | 6 PASS | — | 46.520 | Original pad assertions with the two copies flattened and optimized together. |
| `ni_pad_C_flat` | ind | — | 16 TIME (at k=4) | — | 180.028 | Original pad assertions with the two copies flattened and optimized together. |
| `ni_pad_C_flat` | bmc | — | 6 PASS | — | 26.125 | Original pad assertions with the two copies flattened and optimized together. |
| `ni_uart_flat` | ind | — | 12 PASS (k=3) | — | 14.899 | Original pad assertions with the two copies flattened and optimized together. |
| `ni_uart_flat` | bmc | — | 6 PASS | — | 0.393 | Original pad assertions with the two copies flattened and optimized together. |
| `ni_release_all_pins` | bmc | — | 24 PASS | — | 0.909 | Each of the eight pins has a direction-only release cover and a concurrent data-change cover, as well as the asserted release value. |
| `ni_release_all_pins` | ind | — | 24 PASS (k=3) | — | 0.110 | Each of the eight pins has a direction-only release cover and a concurrent data-change cover, as well as the asserted release value. |
| `ni_release_all_pins` | cover | — | 24 PASS @6,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7,7 | — | 1.381 | Each of the eight pins has a direction-only release cover and a concurrent data-change cover, as well as the asserted release value. |
| `ni_pad_P_k6` | ind | — | 6:16 TIME (at k=6) | — | 230.022 |  |
| `ni_pad_C_k6` | ind | — | 6:16 TIME (at k=6) | — | 230.023 |  |
| `ni_pad_P_short` | ind | — | 2 IND-FAIL | — | 2.427 | Short induction diagnostic on original assertions, with arbitrary starting state. Witness: chg_a=0x7fff, chg_b=0x7fff, chg_oe=0x0, opp_neg_q=0x0. `ni_pad: ni_pad.v:279.824-279.878`. [VCD](../build/evidence/ni_pad_P_short.ind.new.1%25.vcd) |
| `ni_pad_P_strong` | ind | — | 3 TIME (at k=2) | — | 60.015 | Original pad conjunction strengthened with clock phase, pin encoding, flush and per-engine mask invariants. |
| `ni_pad_P_strong` | bmc | — | 5 PASS | — | 1.656 | Original pad conjunction strengthened with clock phase, pin encoding, flush and per-engine mask invariants. |
| `ni_pad_C_short` | ind | — | 2 IND-FAIL | — | 2.861 | Short induction diagnostic on original assertions, with arbitrary starting state. Witness: chg_a=0x7fff, chg_b=0x7fff, chg_oe=0x0, opp_neg_q=0x0. `ni_pad: ni_pad.v:279.824-279.878`. [VCD](../build/evidence/ni_pad_C_short.ind.new.1%25.vcd) |
| `ni_pad_C_strong` | ind | — | 3 TIME (at k=2) | — | 60.017 | Original pad conjunction strengthened with clock phase, pin encoding, flush and per-engine mask invariants. |
| `ni_pad_C_strong` | bmc | — | 5 PASS | — | 1.407 | Original pad conjunction strengthened with clock phase, pin encoding, flush and per-engine mask invariants. |
| `ni_pad_P_step_control` | step | — | 6:7 TIME | — | 48.020 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_P_step_opportunities` | step | — | 6:7 TIME | — | 48.019 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_P_step_engine1_decisions` | step | — | 6:7 TIME | — | 48.019 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_P_step_engine0_decisions` | step | — | 6:7 TIME | — | 48.019 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_P_step_engine2_decisions` | step | — | 6:7 TIME | — | 48.018 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_P_step_pins` | step | — | 6:7 TIME | — | 48.018 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_P_step_engine1_state` | step | — | 6:7 TIME | — | 48.019 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_P_step_engine2_state` | step | — | 6:7 TIME | — | 48.017 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_P_step_engine0_state` | step | — | 6:7 TIME | — | 48.017 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_wake_class` | step | — | 6:7 TIME | — | 48.017 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_shift_counts` | step | — | 6:7 TIME | — | 48.018 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_cancel` | step | — | 6:7 TIME | — | 48.017 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_control` | step | — | 6:7 TIME | — | 48.017 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_opportunities` | step | — | 6:7 TIME | — | 48.016 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_engine1_decisions` | step | — | 6:7 TIME | — | 48.017 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_pins` | step | — | 6:7 TIME | — | 48.016 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_engine0_decisions` | step | — | 6:7 TIME | — | 48.018 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_engine2_decisions` | step | — | 6:7 TIME | — | 48.018 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_engine1_state` | step | — | 6:7 TIME | — | 48.018 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_engine2_state` | step | — | 6:7 TIME | — | 48.017 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_C_step_engine0_state` | step | — | 6:7 TIME | — | 48.015 | Exploratory six-predecessor query. The SMTBMC metadata kept every original assertion active alongside the selected group. |
| `ni_pad_P_local_helpers_state` | step | — | 2:3 PASS | — | 0.926 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_helpers_masks` | step | — | 2:3 PASS | — | 1.632 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_config` | step | — | 2:3 PASS | — | 0.902 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng0_config` | step | — | 2:3 PASS | — | 0.960 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng1_config` | step | — | 2:3 PASS | — | 0.955 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng2_config` | step | — | 2:3 PASS | — | 1.011 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng0_pc` | step | — | 2:3 PASS | — | 0.940 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng1_pc` | step | — | 2:3 PASS | — | 0.945 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng2_pc` | step | — | 2:3 PASS | — | 0.943 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng0_wait` | step | — | 2:3 PASS | — | 0.928 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng1_wait` | step | — | 2:3 PASS | — | 0.943 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng2_wait` | step | — | 2:3 PASS | — | 0.952 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng0_decision` | step | — | 2:3 PASS | — | 1.210 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng1_decision` | step | — | 2:3 PASS | — | 1.166 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_eng2_decision` | step | — | 2:3 PASS | — | 1.006 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_fetch` | step | — | 2:3 PASS | — | 1.000 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_opportunity` | step | — | 2:3 PASS | — | 24.021 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_local_pads` | step | — | 2:3 TIME | — | 35.015 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_helpers_state` | step | — | 2:3 PASS | — | 0.902 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_helpers_masks` | step | — | 2:3 PASS | — | 2.044 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_config` | step | — | 2:3 PASS | — | 0.894 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng0_config` | step | — | 2:3 PASS | — | 0.958 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng1_config` | step | — | 2:3 PASS | — | 0.961 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng2_config` | step | — | 2:3 PASS | — | 0.955 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng0_pc` | step | — | 2:3 PASS | — | 0.912 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng1_pc` | step | — | 2:3 PASS | — | 0.898 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng2_pc` | step | — | 2:3 PASS | — | 0.915 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng0_wait` | step | — | 2:3 PASS | — | 0.895 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng1_wait` | step | — | 2:3 PASS | — | 0.898 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng2_wait` | step | — | 2:3 PASS | — | 0.898 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng0_decision` | step | — | 2:3 PASS | — | 1.101 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng1_decision` | step | — | 2:3 PASS | — | 1.112 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_eng2_decision` | step | — | 2:3 PASS | — | 0.964 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_counts` | step | — | 2:3 PASS | — | 1.045 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_cancel` | step | — | 2:3 PASS | — | 0.899 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_wake` | step | — | 2:3 PASS | — | 0.905 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_fetch` | step | — | 2:3 PASS | — | 0.951 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_opportunity` | step | — | 2:3 PASS | — | 14.973 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_C_local_pads` | step | — | 2:3 TIME | — | 35.133 | Two-predecessor preservation query with checked clock, flush, pin and cached-mask invariants. Final-state assumptions use only earlier discharged groups. |
| `ni_pad_P_bit_glue` | step | — | 1 PASS | — | 0.773 | Arbitrary-state proof that the 13 pin groups imply all five original pad assertions. |
| `ni_pad_P_bit_rise_data_0` | step | — | 2:3 PASS | — | 1.795 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_rise_data_3` | step | — | 2:3 PASS | — | 1.782 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_rise_data_6` | step | — | 2:3 PASS | — | 1.746 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_rise_data_9` | step | — | 2:3 PASS | — | 1.647 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_rise_data_12` | step | — | 2:3 PASS | — | 1.651 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_fall_data_0` | step | — | 2:3 PASS | — | 1.096 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_fall_data_3` | step | — | 2:3 PASS | — | 1.149 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_fall_data_6` | step | — | 2:3 PASS | — | 1.125 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_fall_data_9` | step | — | 2:3 PASS | — | 1.107 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_fall_data_12` | step | — | 2:3 PASS | — | 1.139 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_rise_oe` | step | — | 2:3 PASS | — | 2.344 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_fall_oe` | step | — | 2:3 PASS | — | 0.897 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_bit_fall_sample` | step | — | 2:3 PASS | — | 0.912 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_glue` | step | — | 1 PASS | — | 0.727 | Arbitrary-state proof that the 13 pin groups imply all five original pad assertions. |
| `ni_pad_C_bit_rise_data_0` | step | — | 2:3 PASS | — | 1.539 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_rise_data_3` | step | — | 2:3 PASS | — | 1.578 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_rise_data_6` | step | — | 2:3 PASS | — | 1.661 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_rise_data_9` | step | — | 2:3 PASS | — | 1.727 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_rise_data_12` | step | — | 2:3 PASS | — | 1.694 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_fall_data_0` | step | — | 2:3 PASS | — | 1.081 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_fall_data_3` | step | — | 2:3 PASS | — | 1.082 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_fall_data_6` | step | — | 2:3 PASS | — | 1.168 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_fall_data_9` | step | — | 2:3 PASS | — | 1.079 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_fall_data_12` | step | — | 2:3 PASS | — | 1.086 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_rise_oe` | step | — | 2:3 PASS | — | 2.202 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_fall_oe` | step | — | 2:3 PASS | — | 0.901 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_C_bit_fall_sample` | step | — | 2:3 PASS | — | 0.907 | Two-predecessor proof of this physical-pin group under the checked local invariants. |
| `ni_pad_P_group_control` | step | — | 6:7 PASS | — | 9.847 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_P_group_opportunities` | step | — | 6:7 TIME | — | 48.017 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_P_group_engine1_decisions` | step | — | 6:7 PASS | — | 1.567 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_P_group_engine0_decisions` | step | — | 6:7 PASS | — | 1.828 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_P_group_engine2_decisions` | step | — | 6:7 PASS | — | 1.595 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_P_group_pins` | step | — | 6:7 TIME | — | 48.018 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_P_group_engine1_state` | step | — | 6:7 PASS | — | 2.160 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_P_group_engine2_state` | step | — | 6:7 PASS | — | 1.707 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_P_group_engine0_state` | step | — | 6:7 PASS | — | 2.374 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_wake_class` | step | — | 6:7 PASS | — | 1.217 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_shift_counts` | step | — | 6:7 PASS | — | 1.382 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_cancel` | step | — | 6:7 PASS | — | 1.188 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_control` | step | — | 6:7 PASS | — | 9.264 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_opportunities` | step | — | 6:7 TIME | — | 48.018 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_engine1_decisions` | step | — | 6:7 PASS | — | 1.771 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_pins` | step | — | 6:7 TIME | — | 48.018 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_engine0_decisions` | step | — | 6:7 PASS | — | 1.894 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_engine2_decisions` | step | — | 6:7 PASS | — | 1.764 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_engine1_state` | step | — | 6:7 PASS | — | 1.827 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_engine2_state` | step | — | 6:7 PASS | — | 2.004 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_pad_C_group_engine0_state` | step | — | 6:7 PASS | — | 1.850 | Six-predecessor preservation. Checks only the named final group against the full original predecessor conjunction. |
| `ni_xh_mut` | ind | — | 22 TIME (at k=19) | — | 9.019 | Moving the falling-edge register to the rising edge makes the rewritten pin path sample data half a clock early. |

## speed_equiv.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| Shipping vs unchanged gold | BMC + induction | 5 BUILD ERROR | 16 BUILD ERROR | 13.78 | 17.027 | Miter cannot pair the shipping Manchester pending-result register. Neither solver was entered. |
| `speed_common_line` | bmc | 5 TIME (1 checked) | 16 TIME (1 checked) | 32.032 | 32.013 | Comparison scoped to the common shipping Manchester decoder. Old/new are bounds of the scoped miter. |
| `speed_common_line` | ind | 5 PASS (k=3) | 16 TIME (at k=3) | 81.714 | 32.027 | Comparison scoped to the common shipping Manchester decoder. Old/new are bounds of the scoped miter. |
| `speed_initial` | bmc | — | 1 PASS | — | 1.019 | Original common-decoder miter at reset, with the original initialization constraints. |
| `speed_registers` | bmc | — | 12 TIME (5 checked) | — | 45.053 | All retained state pairs and all nine shipping mask values satisfy their asserted relation. |
| `speed_registers` | ind | — | 12 PASS (k=1) | — | 59.782 | All retained state pairs and all nine shipping mask values satisfy their asserted relation. |
| `speed_outputs` | bmc | — | 1 PASS | — | 123.264 | All 618 original output comparisons under the separately proved relation at an arbitrary state (--noinit). |
| `speed_init_final` | bmc | — | 1 PASS | — | 0.830 | Original common-decoder miter at reset, with the original initialization constraints. |
| `speed_regs_final` | bmc | — | 4 PASS | — | 2.216 | All retained state pairs and all nine shipping mask values satisfy their asserted relation. |
| `speed_regs_final` | ind | — | 12 PASS (k=1) | — | 29.787 | All retained state pairs and all nine shipping mask values satisfy their asserted relation. |
| `speed_all_outputs_final` | bmc | — | 1 PASS | — | 50.146 | All 618 original output comparisons under the separately proved relation at an arbitrary state (--noinit). |

## manchester_spec.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `man` | bmc | 128 PASS | 256 TIME (211 checked) | 46.074 | 165.012 | Manchester ISA 2.6 outputs and refinement relation |
| `man_base` | bmc | 3 PASS | 12 PASS | 0.116 | 1.675 | Manchester short reset base |
| `man` | ind | 3 PASS (k=1) | 12 PASS (k=1) | 0.167 | 0.197 | Manchester ISA 2.6 outputs and refinement relation |
| `man` | cover | 104 PASS @5,5,100 | 208 PASS @5,5,100 | 6.339 | 6.329 | Manchester ISA 2.6 outputs and refinement relation |

## mac_run.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `mac_ct` | bmc | 12 PASS | 24 PASS | 3.793 | 7.696 | Two-copy MAC constant time |
| `mac_ct` | ind | 12 PASS (k=2) | 24 PASS (k=2) | 0.217 | 0.164 | Two-copy MAC constant time |
| `mac_run_len_data` | bmc | 12 CEX @2 | 24 CEX @2 | 0.133 | 0.132 | Different RUN operands can load different remaining lengths. Witness: ph_a=1, ph_b=3. `mac_ct: build/mac_run_len_data.v:87.7-87.82`. [VCD](../build/evidence/mac_run_len_data.bmc.new.1%25.vcd) |
| `mac_inc_skip` | bmc | 12 CEX @4 | 24 CEX @4 | 0.284 | 0.292 | A saturated RAM operand skips the INC write in one sequencer. Witness: busy_a=0, busy_b=1. `mac_ct: mac_ct.v:87.7-87.82`. [VCD](../build/evidence/mac_inc_skip.bmc.new.1%25.vcd) |
| `mac_mul_zero` | bmc | 12 CEX @2 | 24 CEX @2 | 0.133 | 0.135 | A zero multiply operand shortens one tail. Witness: tl_a=1, tl_b=2. `mac_ct: mac_ct.v:87.7-87.82`. [VCD](../build/evidence/mac_mul_zero.bmc.new.1%25.vcd) |
| `mac_skip_read` | bmc | 12 CEX @7 | 24 CEX @7 | 1.434 | 1.399 | The A8 packing mutant skips a read according to a private data bit. Witness: req_a=0, req_b=1. `mac_ct: mac_ct.v:84.7-84.46`. [VCD](../build/evidence/mac_skip_read.bmc.new.1%25.vcd) |
| `mac_give_data` | bmc | 12 CEX @2 | 24 CEX @2 | 0.132 | 0.132 | Allowing different GIVE operands permits different owners. Witness: own_a=1, own_b=0. `mac_ct: build/mac_give_data.v:91.7-91.46`. [VCD](../build/evidence/mac_give_data.bmc.new.1%25.vcd) |
| `mac_busy_cmd` | bmc | 12 CEX @3 | 24 CEX @3 | 0.185 | 0.175 | Issuing a command while busy breaks the sequencer relation assumed of the engine interface. Witness: rst_n=1. `mac_ct: build/mac_busy_cmd.v:85.57-85.82`. [VCD](../build/evidence/mac_busy_cmd.bmc.new.1%25.vcd) |
| `mac_run_len_data` | ind | — | 24 IND-FAIL | — | 0.862 | Different RUN operands can load different remaining lengths. Witness: ph_a=3, ph_b=1. `mac_ct: build/mac_run_len_data.v:87.7-87.82`. [VCD](../build/evidence/mac_run_len_data.ind.new.1%25.vcd) |
| `mac_inc_skip` | ind | — | 24 IND-FAIL | — | 1.027 | A saturated RAM operand skips the INC write in one sequencer. Witness: busy_a=0, busy_b=1. `mac_ct: mac_ct.v:87.7-87.82`. [VCD](../build/evidence/mac_inc_skip.ind.new.1%25.vcd) |
| `mac_mul_zero` | ind | — | 24 IND-FAIL | — | 0.884 | A zero multiply operand shortens one tail. Witness: tl_a=2, tl_b=1. `mac_ct: mac_ct.v:87.7-87.82`. [VCD](../build/evidence/mac_mul_zero.ind.new.1%25.vcd) |
| `mac_skip_read` | ind | — | 24 IND-FAIL | — | 1.054 | The A8 packing mutant skips a read according to a private data bit. Witness: req_a=1, req_b=0. `mac_ct: mac_ct.v:84.7-84.46`. [VCD](../build/evidence/mac_skip_read.ind.new.1%25.vcd) |
| `mac_give_data` | ind | — | 24 IND-FAIL | — | 1.038 | Allowing different GIVE operands permits different owners. Witness: own_a=1, own_b=3. `mac_ct: build/mac_give_data.v:91.7-91.46`. [VCD](../build/evidence/mac_give_data.ind.new.1%25.vcd) |
| `mac_busy_cmd` | ind | — | 24 IND-FAIL | — | 1.050 | Issuing a command while busy breaks the sequencer relation assumed of the engine interface. Witness: rst_n=1. `mac_ct: build/mac_busy_cmd.v:85.57-85.82`. [VCD](../build/evidence/mac_busy_cmd.ind.new.1%25.vcd) |

## prog/run.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `uart_tx_spec` | bmc | 110 TIME (33 checked) | 220 TIME (46 checked) | 32.023 | 32.031 | UART TX, 8N1 waveform and queue |
| `uart_tx_spec` | ind | — | 16 IND-FAIL | — | 0.712 | UART TX, 8N1 waveform and queue Witness: cyc=48, expect=1. `uart_tx_spec: prog/uart_tx_spec.v:112.29-112.52`. [VCD](../build/evidence/uart_tx_spec.ind.new.1%25.vcd) |
| `uart_tx_spec` | cover | 110 TIME (at cover step 95) | 220 PASS @95 | 75.020 | 10.862 | UART TX, 8N1 waveform and queue |
| `eth_tx_spec` | bmc | 135 PASS | 270 PASS | 25.286 | 13.184 | Ethernet TX Manchester frame and TP_IDL |
| `eth_tx_spec` | ind | — | 16 IND-FAIL | — | 1.790 | Ethernet TX Manchester frame and TP_IDL Witness: cyc=37. `eth_tx_spec: prog/eth_tx_spec.v:143.18-143.38`. [VCD](../build/evidence/eth_tx_spec.ind.new.1%25.vcd) |
| `eth_tx_spec` | cover | 135 TIME (at cover step 126) | 270 TIME (at cover step 115) | 75.022 | 32.019 | Ethernet TX Manchester frame and TP_IDL |
| `ws2812_spec` | bmc | 280 TIME (58 checked) | 560 TIME (92 checked) | 32.020 | 32.021 | WS2812 colour pulses and idle |
| `ws2812_spec` | ind | — | 16 IND-FAIL | — | 0.779 | WS2812 colour pulses and idle Witness: cyc=18, ph=0. `ws2812_spec: prog/ws2812_spec.v:99.24-99.45`. [VCD](../build/evidence/ws2812_spec.ind.new.1%25.vcd) |
| `ws2812_cover` | cover | 255:280 TIME (at cover step 260) | 255:560 PASS @260 | 75.027 | 7.649 | WS2812 colour pulses and idle |
| `spi_master_spec0` | bmc | 90 TIME (31 checked) | 180 TIME (41 checked) | 32.042 | 32.020 | SPI master mode-0 transfers and FIFO data |
| `spi_master_spec0` | ind | — | 16 IND-FAIL | — | 1.570 | SPI master mode-0 transfers and FIFO data Witness: cyc=57. `spi_master_spec: prog/spi_master_spec.v:193.7-193.36`. [VCD](../build/evidence/spi_master_spec0.ind.new.1%25.vcd) |
| `spi_master_spec1` | bmc | 150 PASS | 300 PASS | 19.527 | 22.242 | SPI master mode-0 transfers and FIFO data |
| `spi_master_spec1` | ind | — | 16 IND-FAIL | — | 1.568 | SPI master mode-0 transfers and FIFO data Witness: cyc=152. `spi_master_spec: prog/spi_master_spec.v:188.27-188.51`. [VCD](../build/evidence/spi_master_spec1.ind.new.1%25.vcd) |
| `spi_master_spec2` | bmc | 215 PASS | 430 PASS | 30.900 | 15.204 | SPI master mode-0 transfers and FIFO data |
| `spi_master_spec2` | ind | — | 16 IND-FAIL | — | 2.915 | SPI master mode-0 transfers and FIFO data Witness: cyc=255. `spi_master_spec: prog/spi_master_spec.v:183.7-183.49`. [VCD](../build/evidence/spi_master_spec2.ind.new.1%25.vcd) |
| `spi_master_spec3` | bmc | 285 PASS | 570 PASS | 77.689 | 25.671 | SPI master mode-0 transfers and FIFO data |
| `spi_master_spec3` | ind | — | 16 IND-FAIL | — | 1.653 | SPI master mode-0 transfers and FIFO data Witness: cyc=142. `spi_master_spec: prog/spi_master_spec.v:193.7-193.36`. [VCD](../build/evidence/spi_master_spec3.ind.new.1%25.vcd) |
| `spi_master_cover0` | cover | 70:90 TIME (at cover step 78) | 70:180 PASS @79 | 75.017 | 3.334 | SPI master mode-0 transfers and FIFO data |
| `spi_master_cover1` | cover | 135:150 TIME (at cover step 136) | 135:300 PASS @142 | 75.019 | 5.451 | SPI master mode-0 transfers and FIFO data |
| `spi_master_cover2` | cover | 200:215 TIME (at cover step 201) | 200:430 PASS @206 | 75.022 | 7.426 | SPI master mode-0 transfers and FIFO data |
| `spi_master_cover3` | cover | 265:285 TIME (at cover step 265) | 265:570 PASS @270 | 75.024 | 8.767 | SPI master mode-0 transfers and FIFO data |
| `uart_rx_spec` | bmc | 365 TIME (90 checked) | 730 TIME (200 checked) | 32.022 | 32.036 | UART RX data, stop bit and jitter |
| `uart_rx_spec` | ind | — | 16 IND-FAIL | — | 0.903 | UART RX data, stop bit and jitter Witness: cyc=278. `uart_rx_spec: prog/uart_rx_spec.v:140.22-140.44`. [VCD](../build/evidence/uart_rx_spec.ind.new.1%25.vcd) |
| `uart_rx_cover1` | cover | 343:365 TIME (at cover step 343) | 343:730 PASS @343 | 75.025 | 5.143 | UART RX data, stop bit and jitter |
| `uart_rx_cover0` | cover | 343:365 TIME (at cover step 343) | 343:730 PASS @343 | 75.025 | 5.176 | UART RX data, stop bit and jitter |
| `i2c_master_spec` | bmc | 185 PASS | 370 PASS | 43.561 | 68.685 | I²C master transfer, open drain, ACK and stretching |
| `i2c_master_spec` | ind | — | 16 IND-FAIL | — | 2.174 | I²C master transfer, open drain, ACK and stretching Witness: cyc=18. `i2c_master_spec: prog/i2c_master_spec.v:175.14-175.27`. [VCD](../build/evidence/i2c_master_spec.ind.new.1%25.vcd) |
| `i2c_master_once` | bmc | 235 TIME (65 checked) | 470 TIME (114 checked) | 32.013 | 32.017 | I²C master transfer, open drain, ACK and stretching |
| `i2c_master_once` | ind | — | 16 IND-FAIL | — | 1.885 | I²C master transfer, open drain, ACK and stretching Witness: cyc=19. `i2c_master_spec: prog/i2c_master_spec.v:177.9-177.33`. [VCD](../build/evidence/i2c_master_once.ind.new.1%25.vcd) |
| `i2c_master_cover` | cover | 140:150 TIME (at cover step 140) | 140:300 PASS @146 | 75.018 | 6.035 | I²C master transfer, open drain, ACK and stretching |
| `irda_tx_spec` | bmc | 345 PASS | 690 PASS | 71.652 | 49.242 | IrDA two-byte SIR waveform |
| `irda_tx_spec` | ind | — | 16 IND-FAIL | — | 0.814 | IrDA two-byte SIR waveform Witness: cyc=143, led=0, expect=0, ph=0, slot=9. `irda_tx_spec: prog/irda_tx_spec.v:129.25-129.42`. [VCD](../build/evidence/irda_tx_spec.ind.new.1%25.vcd) |
| `irda_tx_cover` | cover | 339:345 TIME (at cover step 339) | 339:690 PASS @339 | 75.026 | 4.985 | IrDA two-byte SIR waveform |
| `sent_rx_spec` | bmc | 80 TIME (58 checked) | 160 TIME (55 checked) | 95.013 | 32.021 | SENT edge intervals and bounded delivery |
| `sent_rx_spec` | ind | — | 16 IND-FAIL | — | 1.162 | SENT edge intervals and bounded delivery Witness: cyc=145. `sent_rx_spec: prog/sent_rx_spec.v:115.9-115.28`. [VCD](../build/evidence/sent_rx_spec.ind.new.1%25.vcd) |
| `sent_rx_spec` | cover | 30:80 PASS @50 | 30:160 PASS @50 | 62.969 | 6.850 | SENT edge intervals and bounded delivery |
| `uart_tx_spec_flat_stock` | cover | 110 PASS @95 | — | 10.593 | — | UART TX, 8N1 waveform and queue Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `eth_tx_spec_flat_stock` | bmc | 135 PASS | — | 4.514 | — | Ethernet TX Manchester frame and TP_IDL Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `ws2812_cover_flat_stock` | cover | 255:280 PASS @260 | — | 7.522 | — | WS2812 colour pulses and idle Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `spi_master_spec1_flat_stock` | bmc | 150 PASS | — | 2.919 | — | SPI master mode-0 transfers and FIFO data Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `spi_master_spec2_flat_stock` | bmc | 215 PASS | — | 4.898 | — | SPI master mode-0 transfers and FIFO data Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `spi_master_spec3_flat_stock` | bmc | 285 PASS | — | 7.638 | — | SPI master mode-0 transfers and FIFO data Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `spi_master_cover0_flat_stock` | cover | 70:90 PASS @79 | — | 3.297 | — | SPI master mode-0 transfers and FIFO data Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `spi_master_cover1_flat_stock` | cover | 135:150 PASS @142 | — | 5.320 | — | SPI master mode-0 transfers and FIFO data Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `spi_master_cover2_flat_stock` | cover | 200:215 PASS @206 | — | 7.279 | — | SPI master mode-0 transfers and FIFO data Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `spi_master_cover3_flat_stock` | cover | 265:285 PASS @270 | — | 8.661 | — | SPI master mode-0 transfers and FIFO data Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `uart_rx_cover1_flat_stock` | cover | 343:365 PASS @343 | — | 5.085 | — | UART RX data, stop bit and jitter Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `uart_rx_cover0_flat_stock` | cover | 343:365 PASS @343 | — | 5.054 | — | UART RX data, stop bit and jitter Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `i2c_master_spec_flat_stock` | bmc | 185 PASS | — | 10.536 | — | I²C master transfer, open drain, ACK and stretching Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `i2c_master_cover_flat_stock` | cover | 140:150 PASS @146 | — | 5.973 | — | I²C master transfer, open drain, ACK and stretching Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `irda_tx_spec_flat_stock` | bmc | 345 PASS | — | 13.371 | — | IrDA two-byte SIR waveform Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `irda_tx_cover_flat_stock` | cover | 339:345 PASS @339 | — | 4.941 | — | IrDA two-byte SIR waveform Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `sent_rx_spec_flat_stock` | cover | 30:80 PASS @50 | — | 6.608 | — | SENT edge intervals and bounded delivery Original horizon and all original assertions and covers, with the memory-mapped encoding. |
| `eth_tx_spec_late_cover` | cover | 118:135 TIME (at cover step 127) | — | 52.019 | — | Ethernet TX Manchester frame and TP_IDL |
| `uart_tx_spec_witness_at` | cover | 95:96 TIME (at cover step 95) | — | 34.014 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `eth_tx_spec_witness_at` | cover | 134:135 TIME (at cover step 134) | 134:270 PASS @134 | 34.017 | 2.415 | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `ws2812_cover_witness_at` | cover | 260:261 TIME (at cover step 260) | — | 34.022 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `spi_master_cover0_witness_at` | cover | 79:80 PASS @79 | — | 31.705 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `spi_master_cover1_witness_at` | cover | 142:143 TIME (at cover step 142) | — | 34.018 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `spi_master_cover2_witness_at` | cover | 206:207 TIME (at cover step 206) | — | 34.020 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `spi_master_cover3_witness_at` | cover | 270:271 TIME (at cover step 270) | — | 34.021 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `uart_rx_cover1_witness_at` | cover | 343:344 TIME (at cover step 343) | — | 34.022 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `uart_rx_cover0_witness_at` | cover | 343:344 TIME (at cover step 343) | — | 34.026 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `i2c_master_cover_witness_at` | cover | 146:147 TIME (at cover step 146) | — | 34.017 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `irda_tx_cover_witness_at` | cover | 339:340 TIME (at cover step 339) | — | 34.026 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |
| `sent_rx_spec_witness_at` | cover | 50:51 PASS @50 | — | 29.824 | — | Original combined engine and protocol model, with cover queries beginning at a known candidate step. All reset and transition constraints from step zero are retained. |

## superopt/run.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `uart_tx_min_spec` | bmc | 110 CEX @14 | 220 PREUNSAT | 0.853 | 0.093 | Original six-bit combinational fetch harness. At step 13 PC=0 selects next address 1 and word 0xe700 with no push. At 14 the line falls with an empty monitor queue. The mapped legacy model has inconsistent assumptions at step 1. The exact original model is rerun below. Witness: cyc=14, expect=0. `uart_tx_min_spec: superopt/uart_tx_min_spec.v:108.21-108.40`. [VCD](../build/evidence/uart_tx_min_spec.bmc.old.1%25.vcd) |
| `uart_tx_min_spec` | ind | — | 16 IND-FAIL | — | 0.222 | Original six-bit combinational fetch harness. At step 13 PC=0 selects next address 1 and word 0xe700 with no push. At 14 the line falls with an empty monitor queue. Witness: cyc=58, expect=0. `uart_tx_min_spec: superopt/uart_tx_min_spec.v:111.29-111.52`. [VCD](../build/evidence/uart_tx_min_spec.ind.new.1%25.vcd) |
| `uart_tx_min_spec` | cover | 110 TIME (at cover step 93) | 220 UNCOVERED | 75.019 | 7.882 | Original six-bit combinational fetch harness. At step 13 PC=0 selects next address 1 and word 0xe700 with no push. At 14 the line falls with an empty monitor queue. |
| `uart_tx_min_v5` | bmc | — | 220 TIME (92 checked) | — | 300.016 | Optimized UART TX program, 8N1 waveform |
| `uart_tx_min_v5` | ind | — | 16 IND-FAIL | — | 3.468 | Optimized UART TX program, 8N1 waveform Witness: cyc=41, expect=0. `uart_tx_min_spec: prog/uart_tx_spec.v:119.21-119.40`. [VCD](../build/evidence/uart_tx_min_v5.ind.new.1%25.vcd) |
| `uart_tx_min_v5` | cover | — | 220 PASS @95 | — | 37.993 | Optimized UART TX program, 8N1 waveform |
| `uart_tx_min_legacy_direct` | bmc | — | 220 CEX @14 | — | 0.960 | Original six-bit combinational fetch harness. At step 13 PC=0 selects next address 1 and word 0xe700 with no push. At 14 the line falls with an empty monitor queue. Witness: cyc=14, expect=0. `uart_tx_min_spec: superopt/uart_tx_min_spec.v:108.21-108.40`. [VCD](../build/evidence/uart_tx_min_legacy_direct.bmc.new.1%25.vcd) |
| `uart_tx_min_legacy_direct` | ind | — | 16 IND-FAIL | — | 6.684 | Original six-bit combinational fetch harness. At step 13 PC=0 selects next address 1 and word 0xe700 with no push. At 14 the line falls with an empty monitor queue. Witness: cyc=41, expect=1. `uart_tx_min_spec: superopt/uart_tx_min_spec.v:109.29-109.52`. [VCD](../build/evidence/uart_tx_min_legacy_direct.ind.new.1%25.vcd) |
| `uart_tx_min_legacy_direct` | cover | — | 220 TIME (at cover step 93) | — | 90.021 | Original six-bit combinational fetch harness. At step 13 PC=0 selects next address 1 and word 0xe700 with no push. At 14 the line falls with an empty monitor queue. |

## deep/run.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `dma_window` | bmc | — | 64 PASS | — | 20.751 | Independent three-channel DMA transfer address and remaining-count model |
| `dma_window` | ind | — | 12 PASS (k=1) | — | 0.394 | Independent three-channel DMA transfer address and remaining-count model |
| `dma_window` | cover | — | 128 PASS @3,3,4,4,4 | — | 0.406 | Independent three-channel DMA transfer address and remaining-count model |
| `spi_words` | bmc | — | 64 PASS | — | 0.629 | Independent host SPI command/word count and read/write commitment |
| `spi_words` | ind | — | 12 PASS (k=1) | — | 0.202 | Independent host SPI command/word count and read/write commitment |
| `spi_words` | cover | — | 128 TIME (at cover step 83) | — | 50.034 | Write, read, and CS abort just before the last bit. |
| `spi_words_rated` | cover | — | 375:420 PASS @389,397,399 | — | 3.718 | Write, read, and CS abort just before the last bit. |
| `spi_payload` | ind | — | 12 PASS (k=1) | — | 0.083 | Reassembled command direction, seven-bit burst address, streaming-port holds and full 16-bit write data |
| `spi_payload` | bmc | — | 64 PASS | — | 1.003 | Reassembled command direction, seven-bit burst address, streaming-port holds and full 16-bit write data |
| `spi_burst` | cover | — | 630:670 PASS @653,653,655,655 | — | 7.474 | Two-word register read/write address wrap and fixed FIFO/RAM streaming addresses at SCK = clk/8 |

## deep/spi_readback.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `spi_readback_rated` | bmc | — | 320 PASS | — | 1.126 | Unbounded read burst at SCK = clk/8, arbitrary 16-bit bus data; MISO and the prefetch, load and commit strobes are checked. |
| `spi_readback_rated` | ind | — | 32 IND-FAIL | — | 0.281 | Unbounded read burst at SCK = clk/8, arbitrary 16-bit bus data; MISO and the prefetch, load and commit strobes are checked. The 32-state arbitrary-start step loses command alignment. At cap 192 the original fixed-rate model proves the property at k=130. Witness: rst_n=1. `spi_readback: deep/spi_readback.v:50.7-50.56`. [VCD](../build/evidence/spi_readback_rated.ind.new.1%25.vcd) |
| `spi_readback_words_rated` | cover | — | 900:930 PASS @909 | — | 1.696 | Unbounded read burst at SCK = clk/8, arbitrary 16-bit bus data; MISO and the prefetch, load and commit strobes are checked. Three RAM words 0xa55a, 0x0f31 and 0xc087 are received in order. |
| `spi_readback_read` | bmc | — | 1024 PASS | — | 11.055 | Unbounded read burst at SCK = clk/8, arbitrary 16-bit bus data; MISO and the prefetch, load and commit strobes are checked. |
| `spi_readback_read` | ind | — | 192 PASS (k=130) | — | 2.066 | Unbounded read burst at SCK = clk/8, arbitrary 16-bit bus data; MISO and the prefetch, load and commit strobes are checked. |
| `spi_readback_words_read` | cover | — | 900:930 PASS @909 | — | 1.671 | Unbounded read burst at SCK = clk/8, arbitrary 16-bit bus data; MISO and the prefetch, load and commit strobes are checked. Three RAM words 0xa55a, 0x0f31 and 0xc087 are received in order. |
| `spi_readback_variable_variable` | bmc | — | 96 PASS | — | 0.563 | Arbitrary SCK high and low durations of at least four system clocks, including indefinite stalls. Checked RAM prefetch, load and commit strobes and every MISO bit. |
| `spi_readback_variable_variable` | ind | — | 32 PASS (k=8) | — | 0.191 | Arbitrary SCK high and low durations of at least four system clocks, including indefinite stalls. Checked RAM prefetch, load and commit strobes and every MISO bit. |
| `spi_readback_words_variable_variable` | cover | — | 913:930 PASS @913 | — | 5.832 | Arbitrary SCK high and low durations of at least four system clocks, including indefinite stalls. Checked RAM prefetch, load and commit strobes and every MISO bit. Three RAM words 0xa55a, 0x0f31 and 0xc087 are received in order. |
| `spi_readback_variable_variable_edges` | bmc | — | 320 PASS | — | 64.995 | Arbitrary SCK high and low durations of at least four system clocks, including indefinite stalls. Checked RAM prefetch, load and commit strobes and every MISO bit. Host edges may launch on either system-clock edge. |
| `spi_readback_variable_variable_edges` | ind | — | 32 PASS (k=8) | — | 0.298 | Arbitrary SCK high and low durations of at least four system clocks, including indefinite stalls. Checked RAM prefetch, load and commit strobes and every MISO bit. Host edges may launch on either system-clock edge. |
| `spi_readback_words_variable_variable_edges` | cover | — | 913:930 PASS @913,913 | — | 6.380 | Arbitrary SCK high and low durations of at least four system clocks, including indefinite stalls. Checked RAM prefetch, load and commit strobes and every MISO bit. Host edges may launch on either system-clock edge. Three RAM words 0xa55a, 0x0f31 and 0xc087 are received in order. |

## deep/irda_tail.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `irda_tail_final` | bmc | — | 366 PASS | — | 2.370 | Two back-to-back arbitrary frames, 3/16 pulse widths and final idle. The completed base and step use irda_tail_final. |
| `irda_tail_final` | ind | — | 16 PASS (k=2) | — | 0.209 | Two back-to-back arbitrary frames, 3/16 pulse widths and final idle. The completed base and step use irda_tail_final. |
| `irda_tail_final_deep_bmc` | bmc | — | 690 PASS | — | 3.181 | Two back-to-back arbitrary frames, 3/16 pulse widths and final idle. The completed base and step use irda_tail_final. |

## deep/terminal.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `ws2812_tail_protocol` | bmc | — | 281 PASS | — | 168.946 | One 24-bit colour, exact pulse widths and inductive low idle. |
| `ws2812_tail_protocol` | ind | — | 16 PASS (k=1) | — | 0.267 | One 24-bit colour, exact pulse widths and inductive low idle. |
| `spi_tail1_protocol` | bmc | — | 161 PASS | — | 15.407 | Two back-to-back arbitrary bytes, fixed divider 1, mode-0 protocol and terminal state. |
| `spi_tail1_protocol` | ind | — | 16 PASS (k=1) | — | 0.271 | Two back-to-back arbitrary bytes, fixed divider 1, mode-0 protocol and terminal state. |
| `spi_tail2_protocol` | bmc | — | 231 PASS | — | 29.681 | Two back-to-back arbitrary bytes, fixed divider 2, mode-0 protocol and terminal state. |
| `spi_tail2_protocol` | ind | — | 16 PASS (k=1) | — | 0.244 | Two back-to-back arbitrary bytes, fixed divider 2, mode-0 protocol and terminal state. |
| `spi_tail3_protocol` | bmc | — | 301 PASS | — | 51.392 | Two back-to-back arbitrary bytes, fixed divider 3, mode-0 protocol and terminal state. |
| `spi_tail3_protocol` | ind | — | 16 PASS (k=1) | — | 0.350 | Two back-to-back arbitrary bytes, fixed divider 3, mode-0 protocol and terminal state. |
| `i2c_tail_spec_protocol` | bmc | — | 196 PASS | — | 33.459 | Original I²C protocol and idle invariant under the runner’s clock stretch contract. |
| `i2c_tail_spec_protocol` | ind | — | 16 PASS (k=1) | — | 0.336 | Original I²C protocol and idle invariant under the runner’s clock stretch contract. |
| `i2c_tail_once_protocol` | bmc | — | 246 TIME (149 checked) | — | 210.084 | Original I²C protocol and idle invariant under the runner’s clock stretch contract. |
| `i2c_tail_once_protocol` | ind | — | 16 PASS (k=1) | — | 0.393 | Original I²C protocol and idle invariant under the runner’s clock stretch contract. |
| `ws2812_tail_flat` | ind | — | 16 PASS (k=1) | — | 0.088 | One 24-bit colour, exact pulse widths and inductive low idle. |
| `spi_tail1_flat` | ind | — | 16 PASS (k=1) | — | 0.092 | Two back-to-back arbitrary bytes, fixed divider 1, mode-0 protocol and terminal state. |
| `spi_tail2_flat` | ind | — | 16 PASS (k=1) | — | 0.097 | Two back-to-back arbitrary bytes, fixed divider 2, mode-0 protocol and terminal state. |
| `spi_tail3_flat` | ind | — | 16 PASS (k=1) | — | 0.095 | Two back-to-back arbitrary bytes, fixed divider 3, mode-0 protocol and terminal state. |
| `uart_rx_tail_flat` | ind | — | 16 PASS (k=1) | — | 0.099 | One jittered arbitrary frame, good or bad stop bit, followed by idle. |
| `i2c_tail_spec_flat` | ind | — | 16 PASS (k=1) | — | 0.133 | Original I²C protocol and idle invariant under the runner’s clock stretch contract. |
| `i2c_tail_once_flat` | ind | — | 16 PASS (k=1) | — | 0.138 | Original I²C protocol and idle invariant under the runner’s clock stretch contract. |
| `ws2812_tail_flat` | bmc | — | 296 PASS | — | 9.160 | One 24-bit colour, exact pulse widths and inductive low idle. |
| `spi_tail1_flat` | bmc | — | 176 PASS | — | 0.568 | Two back-to-back arbitrary bytes, fixed divider 1, mode-0 protocol and terminal state. |
| `spi_tail2_flat` | bmc | — | 246 PASS | — | 0.916 | Two back-to-back arbitrary bytes, fixed divider 2, mode-0 protocol and terminal state. |
| `spi_tail3_flat` | bmc | — | 316 PASS | — | 1.316 | Two back-to-back arbitrary bytes, fixed divider 3, mode-0 protocol and terminal state. |
| `uart_rx_tail_flat` | bmc | — | 416 PASS | — | 63.035 | One jittered arbitrary frame, good or bad stop bit, followed by idle. |
| `i2c_tail_spec_flat` | bmc | — | 211 PASS | — | 4.139 | Original I²C protocol and idle invariant under the runner’s clock stretch contract. |
| `i2c_tail_once_flat` | bmc | — | 261 PASS | — | 74.389 | Original I²C protocol and idle invariant under the runner’s clock stretch contract. |
| `spi_tail1_flat_deep_bmc` | bmc | — | 300 PASS | — | 1.950 | Two back-to-back arbitrary bytes, fixed divider 1, mode-0 protocol and terminal state. |
| `spi_tail2_flat_deep_bmc` | bmc | — | 430 PASS | — | 3.245 | Two back-to-back arbitrary bytes, fixed divider 2, mode-0 protocol and terminal state. |
| `spi_tail3_flat_deep_bmc` | bmc | — | 570 PASS | — | 4.868 | Two back-to-back arbitrary bytes, fixed divider 3, mode-0 protocol and terminal state. |
| `ws2812_tail_flat_deep_bmc` | bmc | — | 560 PASS | — | 30.797 | One 24-bit colour, exact pulse widths and inductive low idle. |
| `i2c_tail_spec_flat_deep_bmc` | bmc | — | 370 PASS | — | 10.836 | Original I²C protocol and idle invariant under the runner’s clock stretch contract. |
| `i2c_tail_once_flat_deep_bmc` | bmc | — | 470 PASS | — | 118.264 | Original I²C protocol and idle invariant under the runner’s clock stretch contract. |
| `uart_rx_tail_flat_deep_bmc` | bmc | — | 730 PASS | — | 139.661 | One jittered arbitrary frame, good or bad stop bit, followed by idle. |

## deep/uart_induct.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| Both ROMs | scope | — | — | — | — | The final `*_uart2` cases include the asserted TRAP and PAGE configuration. |
| `uart_tx_relation_uart2` | bmc | — | 32 PASS | — | 3.669 | Two arbitrary bytes at arbitrary clocks, complete serial waveform and asserted reachable state relation. |
| `uart_tx_relation_uart2` | ind | — | 16 PASS (k=1) | — | 0.178 | Two arbitrary bytes at arbitrary clocks, complete serial waveform and asserted reachable state relation. |
| `uart_tx_min_relation_uart2` | bmc | — | 32 PASS | — | 2.702 | Two arbitrary bytes at arbitrary clocks, complete serial waveform and asserted reachable state relation. |
| `uart_tx_min_relation_uart2` | ind | — | 16 PASS (k=1) | — | 0.177 | Two arbitrary bytes at arbitrary clocks, complete serial waveform and asserted reachable state relation. |
| `uart_tx_relation_uart2_deep_bmc` | bmc | — | 220 TIME (153 checked) | — | 230.010 | UART TX, 8N1 waveform and queue |
| `uart_tx_min_relation_uart2_deep_bmc` | bmc | — | 220 TIME (172 checked) | — | 230.010 | Optimized UART TX program, 8N1 waveform |

## deep/sent_induct.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| SENT | scope | — | — | — | — | The final `sent_relation3` case also asserts the receive FIFO pointer relation. |
| `sent_relation3` | bmc | — | 40 PASS | — | 1.639 | Arbitrary SENT line satisfying the stock pulse and edge spacing assumptions. Relates PC, timestamp and pending intervals to seven delayed edge flags. |
| `sent_relation3` | ind | — | 20 PASS (k=8) | — | 11.054 | Arbitrary SENT line satisfying the stock pulse and edge spacing assumptions. Relates PC, timestamp and pending intervals to seven delayed edge flags. |
| `sent_relation3_deep_bmc` | bmc | — | 160 PASS | — | 61.302 | Arbitrary SENT line satisfying the stock pulse and edge spacing assumptions. Relates PC, timestamp and pending intervals to seven delayed edge flags. |

## deep/spi_master_induct.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `spi_rel1` | bmc | — | 36 PASS | — | 5.221 | Arbitrary host push times, arbitrary peer delays and bytes, divider zero, mode-0 waveform and received bytes. |
| `spi_rel1` | ind | — | 16 PASS (k=3) | — | 0.228 | Arbitrary host push times, arbitrary peer delays and bytes, divider zero, mode-0 waveform and received bytes. |
| `spi_rel1_deep_bmc` | bmc | — | 180 TIME (125 checked) | — | 285.010 | Arbitrary host push times, arbitrary peer delays and bytes, divider zero, mode-0 waveform and received bytes. |

## deep/eth_link.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `eth_link2` | bmc | — | 144 PASS | — | 0.547 | Arbitrary 18-bit frame followed by periodic five-clock normal link pulses. |
| `eth_link2` | ind | — | 16 PASS (k=1) | — | 0.131 | Arbitrary 18-bit frame followed by periodic five-clock normal link pulses. |
| `eth_link2_deep_bmc` | bmc | — | 270 PASS | — | 1.286 | Arbitrary 18-bit frame followed by periodic five-clock normal link pulses. |

## ni_sanity.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `ni_t1_no_done` | bmc | 12 CEX @1 | 24 CEX @1 | 0.823 | 0.833 | Without equal completion decisions, one engine can stall while its peer advances. Witness: done_a=1, done_b=0. `ni_timing: build/ni_t1_no_done.v:177.7-177.28`. [VCD](../build/evidence/ni_t1_no_done.bmc.new.1%25.vcd) |
| `ni_t1_no_jump` | bmc | 12 CEX @1 | 24 CEX @1 | 0.806 | 0.855 | Dropping equal taken-branch decisions lets instruction streams diverge. Witness: jump_a=1, jump_b=0. `ni_timing: build/ni_t1_no_jump.v:177.7-177.28`. [VCD](../build/evidence/ni_t1_no_jump.bmc.new.1%25.vcd) |
| `ni_t2_wait` | bmc | 12 CEX @1 | 24 CEX @1 | 0.818 | 0.804 | An allowed WAIT can observe different pin values and complete in only one copy. Witness: done_a=1, done_b=0. `ni_timing: build/ni_t2_wait.v:192.7-192.52`. [VCD](../build/evidence/ni_t2_wait.bmc.new.1%25.vcd) |
| `ni_t2_condjmp` | bmc | 12 CEX @1 | 24 CEX @1 | 0.799 | 0.797 | A conditional jump can branch on private data. Witness: jump_a=0, jump_b=1. `ni_timing: build/ni_t2_condjmp.v:192.7-192.52`. [VCD](../build/evidence/ni_t2_condjmp.bmc.new.1%25.vcd) |
| `ni_t2_skipjmp` | bmc | 12 CEX @2 | 24 CEX @2 | 1.257 | 1.399 | A data-dependent SKIP can cancel the following jump in only one copy. Witness: jump_a=0, jump_b=1. `ni_timing: build/ni_t2_skipjmp.v:192.7-192.52`. [VCD](../build/evidence/ni_t2_skipjmp.bmc.new.1%25.vcd) |
| `ni_t2_block` | bmc | 12 CEX @2 | 24 CEX @2 | 2.136 | 2.132 | Blocking PUSH/PULL can stall on different FIFO occupancies. Witness: done_a=0, done_b=1. `ni_timing: build/ni_t2_block.v:192.7-192.52`. [VCD](../build/evidence/ni_t2_block.bmc.new.1%25.vcd) |
| `ni_t2_autopull` | bmc | 12 CEX @2 | 24 CEX @2 | 1.247 | 1.215 | An automatic pull can wait for a different FIFO occupancy. Witness: done_a=1, done_b=0. `ni_timing: build/ni_t2_autopull.v:192.7-192.52`. [VCD](../build/evidence/ni_t2_autopull.bmc.new.1%25.vcd) |
| `ni_t2_movpc` | bmc | 12 CEX @1 | 24 CEX @1 | 0.825 | 0.821 | MOV PC can select different targets from different data. Witness: tm_a=0, tm_b=0. `ni_timing: build/ni_t2_movpc.v:177.7-177.28`. [VCD](../build/evidence/ni_t2_movpc.bmc.new.1%25.vcd) |
| `ni_v5_freeze` | bmc | 12 CEX @1 | 24 CEX @1 | 0.968 | 1.016 | Different instruction-port freezes suppress the engine tick in only one copy. Witness: tm_a=0, tm_b=0. `ni_timing: build/ni_v5_freeze.v:187.7-187.32`. [VCD](../build/evidence/ni_v5_freeze.bmc.new.1%25.vcd) |
| `ni_v5_page_tgt` | bmc | 12 CEX @1 | 24 CEX @1 | 0.831 | 0.816 | Matching the jump decision alone permits different page-qualified targets. Witness: tm_a=0, tm_b=0. `ni_timing: build/ni_v5_page_tgt.v:177.7-177.28`. [VCD](../build/evidence/ni_v5_page_tgt.bmc.new.1%25.vcd) |
| `ni_v5_skippage` | bmc | 12 CEX @3 | 24 CEX @3 | 2.827 | 2.861 | A SKIP can cancel PAGE on only one side, changing a later target. Witness: tm_a=2, tm_b=2. `ni_timing: build/ni_v5_skippage.v:193.7-193.30`. [VCD](../build/evidence/ni_v5_skippage.bmc.new.1%25.vcd) |
| `ni_v5_mac` | bmc | 12 CEX @1 | 24 CEX @1 | 0.790 | 0.806 | A MAC instruction can wait on a different ready signal. Witness: done_a=0, done_b=1. `ni_timing: build/ni_v5_mac.v:192.7-192.52`. [VCD](../build/evidence/ni_v5_mac.bmc.new.1%25.vcd) |
| `ni_false_claim` | bmc | 12 CEX @2 | 24 CEX @2 | 2.149 | 2.100 | The TIME counter advances on a tick, violating the planted TIME=0 assertion. Witness: tm_a=1, tm_b=1. `ni_timing: build/ni_false_claim.v:181.7-181.29`. [VCD](../build/evidence/ni_false_claim.bmc.new.1%25.vcd) |
| `pe_engine_s2_race` | bmc | 6 CEX @4 | 12 CEX @4 | 2.561 | 2.604 | A simultaneous status clear suppresses a new timeout in the mutated event latch. Witness: rst_n=1, pc=1, instr=32921, timed_out=0. `pe_engine: build/pe_engine_s2_race.v:1100.9-1100.27`. [VCD](../build/evidence/pe_engine_s2_race.bmc.new.1%25.vcd) |
| `pe_engine_s2_crc16` | bmc | 6 CEX @0 | 12 CEX @0 | 0.212 | 0.215 | The mutant shifts the hidden high CRC bit into the 16-bit result. Witness: rst_n=0, pc=463, instr=16481, timed_out=0. `pe_engine: build/pe_engine_s2_crc16.v:1054.27-1054.76`. [VCD](../build/evidence/pe_engine_s2_crc16.bmc.new.1%25.vcd) |
| `pe_line_s5_race` | bmc | 6 CEX @4 | 12 CEX @4 | 0.090 | 0.090 | The mutant gives write-one-to-clear priority over a simultaneous new line event. Witness: rst_n=0, rx_clk=1, stat=0. `pe_line: build/pe_line_s5_race.v:299.26-299.42`. [VCD](../build/evidence/pe_line_s5_race.bmc.new.1%25.vcd) |
| `pe_line_s5_clk` | bmc | 6 CEX @4 | 12 CEX @4 | 0.096 | 0.104 | The mutant makes a non-sample edge eligible to toggle RX_CLK. Witness: rst_n=0, rx_clk=0, stat=0. `pe_line: build/pe_line_s5_clk.v:292.36-292.64`. [VCD](../build/evidence/pe_line_s5_clk.bmc.new.1%25.vcd) |
| `ni_t1_no_done` | ind | — | 24 TIME (at k=16) | — | 9.013 | Without equal completion decisions, one engine can stall while its peer advances. |
| `ni_t1_no_jump` | ind | — | 24 TIME (at k=10) | — | 9.012 | Dropping equal taken-branch decisions lets instruction streams diverge. |
| `ni_t2_wait` | ind | — | 24 TIME (at k=14) | — | 9.013 | An allowed WAIT can observe different pin values and complete in only one copy. |
| `ni_t2_condjmp` | ind | — | 24 TIME (at k=16) | — | 9.013 | A conditional jump can branch on private data. |
| `ni_t2_skipjmp` | ind | — | 24 TIME (at k=18) | — | 9.011 | A data-dependent SKIP can cancel the following jump in only one copy. |
| `ni_t2_block` | ind | — | 24 TIME (at k=17) | — | 9.013 | Blocking PUSH/PULL can stall on different FIFO occupancies. |
| `ni_t2_autopull` | ind | — | 24 TIME (at k=9) | — | 9.012 | An automatic pull can wait for a different FIFO occupancy. |
| `ni_t2_movpc` | ind | — | 24 TIME (at k=6) | — | 9.011 | MOV PC can select different targets from different data. |
| `ni_v5_freeze` | ind | — | 24 TIME (at k=16) | — | 9.012 | Different instruction-port freezes suppress the engine tick in only one copy. |
| `ni_v5_page_tgt` | ind | — | 24 TIME (at k=11) | — | 9.012 | Matching the jump decision alone permits different page-qualified targets. |
| `ni_v5_skippage` | ind | — | 24 TIME (at k=9) | — | 9.012 | A SKIP can cancel PAGE on only one side, changing a later target. |
| `ni_v5_mac` | ind | — | 24 TIME (at k=10) | — | 9.013 | A MAC instruction can wait on a different ready signal. |
| `ni_false_claim` | ind | — | 24 TIME (at k=9) | — | 9.011 | The TIME counter advances on a tick, violating the planted TIME=0 assertion. |
| `pe_engine_s2_race` | ind | — | 12 IND-FAIL | — | 1.563 | A simultaneous status clear suppresses a new timeout in the mutated event latch. Witness: rst_n=1, pc=339, instr=25472, timed_out=0. `pe_engine: build/pe_engine_s2_race.v:1100.9-1100.27`. [VCD](../build/evidence/pe_engine_s2_race.ind.new.1%25.vcd) |
| `pe_engine_s2_crc16` | ind | — | 12 IND-FAIL | — | 1.246 | The mutant shifts the hidden high CRC bit into the 16-bit result. Witness: rst_n=1, pc=0, instr=32705, timed_out=0. `pe_engine: build/pe_engine_s2_crc16.v:1054.27-1054.76`. [VCD](../build/evidence/pe_engine_s2_crc16.ind.new.1%25.vcd) |
| `pe_line_s5_race` | ind | — | 12 IND-FAIL | — | 0.110 | The mutant gives write-one-to-clear priority over a simultaneous new line event. Witness: rst_n=0, rx_clk=0, stat=0. `pe_line: build/pe_line_s5_race.v:299.26-299.42`. [VCD](../build/evidence/pe_line_s5_race.ind.new.1%25.vcd) |
| `pe_line_s5_clk` | ind | — | 12 IND-FAIL | — | 0.109 | The mutant makes a non-sample edge eligible to toggle RX_CLK. Witness: rst_n=0, rx_clk=1, stat=0. `pe_line: build/pe_line_s5_clk.v:292.36-292.64`. [VCD](../build/evidence/pe_line_s5_clk.ind.new.1%25.vcd) |

## ni_pad_sanity.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `p_no_cfg` | bmc | 10 CEX @1 | 20 CEX @1 | 1.702 | 1.647 | Unmatched configuration writes can produce different timing state. Witness: rst_n=1. `ni_pad: ni_pad.v:251.7-251.84`. [VCD](../build/evidence/p_no_cfg.bmc.new.1%25.vcd) |
| `p_no_cancel` | bmc | 10 CEX @4 | 20 CEX @4 | 22.948 | 23.082 | Omitting the SKIP cancellation decision permits one copy to execute what the other annulled. Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/p_no_cancel.bmc.new.1%25.vcd) |
| `p_no_jmp` | bmc | 10 CEX @3 | 20 CEX @3 | 4.171 | 4.327 | Removing the jump condition permits different next PCs. Witness: rst_n=1. `ni_pad: ni_pad.v:252.958-252.989`. [VCD](../build/evidence/p_no_jmp.bmc.new.1%25.vcd) |
| `p_no_wait` | bmc | 10 CEX @2 | 20 CEX @2 | 2.646 | 2.591 | Omitting the WAIT condition permits different completion times. Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_no_wait.bmc.new.1%25.vcd) |
| `p_no_wake` | bmc | 10 CEX @3 | 20 CEX @3 | 5.833 | 5.692 | Removing the wake predicate permits a stalled WAIT to complete in just one copy. Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_no_wake.bmc.new.1%25.vcd) |
| `p_wake_gate` | bmc | 10 CEX @3 | 20 CEX @3 | 5.814 | 5.733 | The reversed wake gate omits the predicate when the ordinary condition has yet to complete. Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_wake_gate.bmc.new.1%25.vcd) |
| `p_no_rxfull` | bmc | 10 TIME (4 checked) | 20 TIME (4 checked) | 24.019 | 24.028 | Omitting RX-full permits different blocking push outcomes. Directed replay `p_no_rxfull_fixed_inputs` fails at step 8 (3.119 s). |
| `p_no_txempty` | bmc | 10 TIME (4 checked) | 20 TIME (4 checked) | 24.023 | 24.031 | Omitting TX-empty permits different blocking pull outcomes. Directed replay `p_no_txempty_fixed_inputs` fails at step 5 (2.244 s). |
| `p_rx_gate` | bmc | 10 TIME (4 checked) | 20 TIME (4 checked) | 24.017 | 24.047 | The gate compares RX fullness on the wrong side of the automatic push threshold. Directed replay `p_rx_gate_fixed_inputs` fails at step 8 (3.132 s). |
| `p_no_target` | bmc | 10 CEX @2 | 20 CEX @2 | 2.527 | 2.431 | Matching the jump decision without its target permits different fetch addresses. Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/p_no_target.bmc.new.1%25.vcd) |
| `p_bad_shadow` | bmc | 10 CEX @4 | 20 CEX @4 | 21.022 | 20.677 | The faulty shadow lets a cancelled SKIP arm another cancellation. Witness: a_e0_out_mask=0xffff, a_fe0=0x3. `ni_pad: ni_pad.v:252.1063-252.1114`. [VCD](../build/evidence/p_bad_shadow.bmc.new.1%25.vcd) |
| `p_false` | bmc | 10 CEX @1 | 20 CEX @1 | 1.526 | 1.531 | An actual early-write opportunity violates the planted zero-opportunity assertion. Witness: rst_n=1. `ni_pad: ni_pad.v:258.7-258.34`. [VCD](../build/evidence/p_false.bmc.new.1%25.vcd) |
| `h_no_late` | bmc | 14 TIME (5 checked) | 28 TIME (5 checked) | 24.030 | 24.024 | The footprint omits a late MOV write, so a falling-edge data transition escapes the predicted mask. Directed replay `h_no_late_fixed_inputs` fails at step 12 (4.540 s). |
| `h_no_diff` | bmc | 14 TIME (5 checked) | 28 TIME (5 checked) | 24.019 | 24.030 | The footprint omits a differential mirror pin. Directed replay `h_no_diff_fixed_inputs` fails at step 11 (4.232 s). |
| `h_no_side` | bmc | 14 TIME (6 checked) | 28 TIME (6 checked) | 24.018 | 24.016 | A side-set data transition escapes the footprint after the side mask is cleared. Directed replay `h_no_side_fixed_inputs` fails at step 11 (4.192 s). |
| `h_no_sidedir` | bmc | 14 TIME (6 checked) | 28 TIME (6 checked) | 24.014 | 24.029 | A side-set direction change is missing from the predicted OE mask. Directed replay `h_no_sidedir_fixed_inputs` fails at step 11 (4.220 s). |
| `h_no_host` | bmc | 14 CEX @3 | 28 CEX @3 | 2.151 | 2.151 | A host pin-value write changes a pad with no matching opportunity. Witness: chg_a=0x10, chg_b=0x10, chg_oe=0x0, opp_pos_q=0x0. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h_no_host.bmc.new.1%25.vcd) |
| `h_diff_replaces` | bmc | 14 TIME (6 checked) | 28 TIME (6 checked) | 24.022 | 24.020 | Suppressing the early mirror opportunity loses a side-set write when SKIP cancels a late write. Directed replay `h_diff_replaces_fixed_inputs` fails at step 13 (6.586 s). |
| `h_never_late` | bmc | 14 CEX @6 | 28 CEX @6 | 15.449 | 14.772 | The late-write register causes a real falling-edge data transition. Directed replay `h_never_late_replay` fails at step 14 (9.244 s). Witness: chg_a=0x4000, chg_b=0x0, chg_oe=0x0. `ni_pad: ni_pad.v:279.824-279.857`. [VCD](../build/evidence/h_never_late.bmc.new.1%25.vcd) |
| `h_b_pads` | bmc | 14 CEX @5 | 28 CEX @5 | 3.670 | 4.006 | Independent PINMAP on copy B moves its output to a different physical pin. Directed replay `h_b_pads_fixed_inputs` fails at step 11 (4.239 s). Witness: a_e0_pinmap=34048, b_e0_pinmap=1280. `ni_pad: ni_pad.v:252.583-252.650`. [VCD](../build/evidence/h_b_pads.bmc.new.1%25.vcd) |
| `c_condjmp` | bmc | 10 CEX @3 | 20 CEX @3 | 2.352 | 2.292 | The unrestricted program can branch on private data. Directed replay `c_condjmp_fixed_inputs` fails at step 3 (1.622 s). Witness: rst_n=1. `ni_pad: ni_pad.v:252.958-252.989`. [VCD](../build/evidence/c_condjmp.bmc.new.1%25.vcd) |
| `c_pcwrite` | bmc | 10 CEX @2 | 20 CEX @2 | 1.649 | 1.596 | A computed PC write can redirect the two copies differently. Directed replay `c_pcwrite_fixed_inputs` fails at step 3 (1.628 s). Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/c_pcwrite.bmc.new.1%25.vcd) |
| `c_skip_ctl` | bmc | 10 CEX @4 | 20 CEX @4 | 6.951 | 6.304 | A SKIP can cancel a control operation on just one side. Directed replay `c_skip_ctl_fixed_inputs` fails at step 4 (1.994 s). Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/c_skip_ctl.bmc.new.1%25.vcd) |
| `c_skip_shift` | bmc | 10 TIME (5 checked) | 20 TIME (5 checked) | 24.012 | 24.013 | A SKIP can cancel a shift on just one side, changing subsequent timing state. Directed replay `c_skip_shift_fixed_inputs` fails at step 5 (2.314 s). |
| `c_reg_wake` | bmc | 10 CEX @3 | 20 CEX @3 | 1.976 | 1.903 | An unrestricted wake condition can depend on a private register. Directed replay `c_reg_wake_fixed_inputs` fails at step 4 (1.954 s). Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/c_reg_wake.bmc.new.1%25.vcd) |
| `c_no_env` | bmc | 10 CEX @2 | 20 CEX @2 | 1.439 | 1.435 | The two executions can observe different environment decisions. Directed replay `c_no_env_fixed_inputs` fails at step 2 (1.300 s). Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/c_no_env.bmc.new.1%25.vcd) |
| `f_no_late` | bmc | 2 CEX @1 | 12 CEX @1 | 0.689 | 0.681 | The one-chip footprint excludes a late data bit that the engine really writes. Witness: a_e0_out_mask=0xc007, a_fe0=0xc007. `ni_pad: ni_pad.v:134.80-134.138`. [VCD](../build/evidence/f_no_late.bmc.new.1%25.vcd) |
| `f_no_diff` | bmc | 2 CEX @1 | 12 CEX @1 | 0.669 | 0.679 | The one-chip footprint excludes the differential mirror of a data write. Witness: rst_n=0. `ni_pad: ni_pad.v:135.12-135.71`. [VCD](../build/evidence/f_no_diff.bmc.new.1%25.vcd) |
| `f_no_side` | bmc | 2 CEX @1 | 12 CEX @1 | 0.663 | 0.668 | The one-chip footprint omits a side-set data mask. Witness: rst_n=0. `ni_pad: ni_pad.v:135.147-135.188`. [VCD](../build/evidence/f_no_side.bmc.new.1%25.vcd) |
| `f_no_sidedir` | bmc | 2 CEX @1 | 12 CEX @1 | 0.689 | 0.676 | The one-chip footprint omits a side-set direction mask. Witness: rst_n=0. `ni_pad: ni_pad.v:135.147-135.188`. [VCD](../build/evidence/f_no_sidedir.bmc.new.1%25.vcd) |
| `n_no_e1` | bmc | 12 CEX @5 | 24 CEX @5 | 0.128 | 0.127 | The early data opportunity loses engine 1's contribution. Witness: pad_chg=0x40fe, oe_chg=0x0, early_q=0x3fff, late_q=0x0, oe_q=0xff. `ni_pins: ni_pins.v:98.9-98.53`. [VCD](../build/evidence/n_no_e1.bmc.new.1%25.vcd) |
| `n_no_host` | bmc | 12 CEX @5 | 24 CEX @5 | 0.129 | 0.130 | The early data opportunity loses the host's contribution. Witness: pad_chg=0x40fe, oe_chg=0x0, early_q=0x3fff, late_q=0x0, oe_q=0xff. `ni_pins: ni_pins.v:98.9-98.53`. [VCD](../build/evidence/n_no_host.bmc.new.1%25.vcd) |
| `n_no_oe1` | bmc | 12 CEX @5 | 24 CEX @5 | 0.136 | 0.134 | An engine 1 direction change falls outside the reduced OE mask. Witness: pad_chg=0x40fe, oe_chg=0x80, early_q=0x7fff, late_q=0x0, oe_q=0x7f. `ni_pins: ni_pins.v:99.9-99.47`. [VCD](../build/evidence/n_no_oe1.bmc.new.1%25.vcd) |
| `n_late_early` | bmc | 12 CEX @6 | 24 CEX @6 | 0.140 | 0.140 | An actual late write lands on the falling edge after its predicted opportunity was moved to the rising edge. Witness: pad_chg=0x80, oe_chg=0x0, early_q=0x7fff, late_q=0x0, oe_q=0xff. `ni_pins: ni_pins.v:102.9-102.52`. [VCD](../build/evidence/n_late_early.bmc.new.1%25.vcd) |
| `n_no_e2` | bmc | 12 CEX @5 | 24 CEX @5 | 0.128 | 0.127 | The early data opportunity loses engine 2's contribution. Witness: pad_chg=0x40fe, oe_chg=0x0, early_q=0x3fff, late_q=0x0, oe_q=0xff. `ni_pins: ni_pins.v:98.9-98.53`. [VCD](../build/evidence/n_no_e2.bmc.new.1%25.vcd) |
| `n_no_e2_late` | bmc | 12 CEX @6 | 24 CEX @6 | 0.157 | 0.153 | The late data opportunity loses engine 2's contribution. Witness: pad_chg=0x80, oe_chg=0x0, early_q=0x7fff, late_q=0x100, oe_q=0xff. `ni_pins: ni_pins.v:102.9-102.52`. [VCD](../build/evidence/n_no_e2_late.bmc.new.1%25.vcd) |
| `n_no_oe2` | bmc | 12 CEX @5 | 24 CEX @5 | 0.137 | 0.137 | An engine 2 direction change falls outside the reduced OE mask. Witness: pad_chg=0x40fe, oe_chg=0x80, early_q=0x7fff, late_q=0x0, oe_q=0x7f. `ni_pins: ni_pins.v:99.9-99.47`. [VCD](../build/evidence/n_no_oe2.bmc.new.1%25.vcd) |
| `p_no_imem_sel` | bmc | 10 CEX @2 | 20 CEX @2 | 1.451 | 1.454 | Unmatched IMEM_SEL writes can freeze different engines on a program write. Witness: a_imem_sel=5, b_imem_sel=4. `ni_pad: ni_pad.v:249.7-249.82`. [VCD](../build/evidence/p_no_imem_sel.bmc.new.1%25.vcd) |
| `p_no_bank` | bmc | 10 CEX @2 | 20 CEX @2 | 1.414 | 1.424 | Unmatched bank selection directs later engine-register writes to different engines. Witness: a_bank=1, b_bank=3. `ni_pad: ni_pad.v:251.7-251.84`. [VCD](../build/evidence/p_no_bank.bmc.new.1%25.vcd) |
| `p_no_ctrl2` | bmc | 10 CEX @2 | 20 CEX @2 | 1.380 | 1.395 | Independent CTRL2 values can enable or pulse engine 2 differently. Witness: rst_n=1. `ni_pad: ni_pad.v:248.7-248.78`. [VCD](../build/evidence/p_no_ctrl2.bmc.new.1%25.vcd) |
| `p_no_page` | bmc | 10 TIME (5 checked) | 20 CEX @5 | 24.013 | 23.826 | Ignoring PAGE in the decision vector lets a cancelled page change escape the comparison. Directed replay `p_no_page_fixed_inputs` fails at step 5 (2.306 s). Witness: rst_n=1. `ni_pad: ni_pad.v:252.342-252.373`. [VCD](../build/evidence/p_no_page.bmc.new.1%25.vcd) |
| `p2_no_dec` | bmc | 10 CEX @2 | 20 CEX @2 | 1.412 | 1.399 | Independent engine 2 decisions can move its timing state. Directed replay `p2_no_dec_fixed_inputs` fails at step 2 (1.304 s). Witness: rst_n=1. `ni_pad: ni_pad.v:254.1013-254.1054`. [VCD](../build/evidence/p2_no_dec.bmc.new.1%25.vcd) |
| `h2_no_e2` | bmc | 14 CEX @5 | 28 CEX @5 | 3.494 | 3.518 | An engine 2 write escapes the reduced early pad opportunity. Directed replay `h2_no_e2_fixed_inputs` fails at step 13 (4.915 s). Witness: chg_a=0xfff, chg_b=0xfff, chg_oe=0x0, opp_pos_q=0x0. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h2_no_e2.bmc.new.1%25.vcd) |
| `p_no_mac` | bmc | 10 CEX @2 | 20 CEX @2 | 1.464 | 1.446 | Omitting MAC readiness allows only one copy to finish a MAC instruction. Directed replay `p_no_mac_fixed_inputs` fails at step 2 (1.320 s). Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_no_mac.bmc.new.1%25.vcd) |
| `c_mac` | bmc | 10 CEX @2 | 20 CEX @2 | 1.478 | 1.486 | The program class now admits MAC waits on different ready signals. Directed replay `c_mac_fixed_inputs` fails at step 2 (1.289 s). Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/c_mac.bmc.new.1%25.vcd) |
| `p_line_view` | bmc | 10 CEX @2 | 20 CEX @2 | 1.410 | 1.426 | The condition predictor reads the global pins instead of an engine's decoder-adjusted view. Directed replay `p_line_view_fixed_inputs` fails at step 3 (1.619 s). Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/p_line_view.bmc.new.1%25.vcd) |
| `p_crc_fcs` | bmc | 10 CEX @3 | 20 CEX @3 | 2.800 | 2.804 | Ignoring FCS bit reversal/complement predicts the wrong CRC-sourced jump target. Directed replay `p_crc_fcs_fixed_inputs` fails at step 4 (1.919 s). Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/p_crc_fcs.bmc.new.1%25.vcd) |
| `u_short_start` | bmc | 20 CEX @17 | 64 CEX @17 | 5.956 | 5.951 | Copy B's shortened UART start instruction changes the timing of its next pin opportunity. Witness: a_opp_pos=0, b_opp_pos=256. `ni_uart: ni_uart.v:144.7-144.78`. [VCD](../build/evidence/u_short_start.bmc.new.1%25.vcd) |
| `p_no_rxfull_replay` | bmc | — | 20 CEX @8 | — | 4.956 | Omitting RX-full permits different blocking push outcomes. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_no_rxfull_replay.bmc.new.1%25.vcd) |
| `p_no_txempty_replay` | bmc | — | 20 CEX @5 | — | 3.533 | Omitting TX-empty permits different blocking pull outcomes. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_no_txempty_replay.bmc.new.1%25.vcd) |
| `p_rx_gate_replay` | bmc | — | 20 CEX @8 | — | 5.348 | The gate compares RX fullness on the wrong side of the automatic push threshold. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_rx_gate_replay.bmc.new.1%25.vcd) |
| `h_no_late_replay` | bmc | — | 28 CEX @14 | — | 8.486 | The footprint omits a late MOV write, so a falling-edge data transition escapes the predicted mask. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x1, chg_b=0x1, chg_oe=0x0, opp_neg_q=0x0. `ni_pad: ni_pad.v:279.824-279.878`. [VCD](../build/evidence/h_no_late_replay.bmc.new.1%25.vcd) |
| `h_never_late_replay` | bmc | — | 28 CEX @14 | — | 9.244 | The late-write register causes a real falling-edge data transition. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x1, chg_b=0x1, chg_oe=0x0. `ni_pad: ni_pad.v:279.824-279.857`. [VCD](../build/evidence/h_never_late_replay.bmc.new.1%25.vcd) |
| `h_no_diff_replay` | bmc | — | 28 CEX @11 | — | 6.809 | The footprint omits a differential mirror pin. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x2, chg_b=0x2, chg_oe=0x0, opp_pos_q=0x1. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h_no_diff_replay.bmc.new.1%25.vcd) |
| `h_no_side_replay` | bmc | — | 28 CEX @11 | — | 6.743 | A side-set data transition escapes the footprint after the side mask is cleared. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x1, chg_b=0x1, chg_oe=0x0, opp_pos_q=0x0. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h_no_side_replay.bmc.new.1%25.vcd) |
| `h_no_sidedir_replay` | bmc | — | 28 CEX @11 | — | 6.836 | A side-set direction change is missing from the predicted OE mask. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x0, chg_b=0x0, chg_oe=0x1, opp_pos_q=0x0. `ni_pad: ni_pad.v:279.749-279.791`. [VCD](../build/evidence/h_no_sidedir_replay.bmc.new.1%25.vcd) |
| `h_diff_replaces_replay` | bmc | — | 28 CEX @13 | — | 11.433 | Suppressing the early mirror opportunity loses a side-set write when SKIP cancels a late write. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x0, chg_b=0x2, chg_oe=0x0, opp_pos_q=0x0. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h_diff_replaces_replay.bmc.new.1%25.vcd) |
| `h_b_pads_replay` | bmc | — | 28 CEX @11 | — | 6.819 | Independent PINMAP on copy B moves its output to a different physical pin. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_pinmap=0, b_e0_pinmap=16. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h_b_pads_replay.bmc.new.1%25.vcd) |
| `h2_no_e2_replay` | bmc | — | 28 CEX @13 | — | 7.902 | An engine 2 write escapes the reduced early pad opportunity. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x1, chg_b=0x1, chg_oe=0x0, opp_pos_q=0x0. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h2_no_e2_replay.bmc.new.1%25.vcd) |
| `c_condjmp_replay` | bmc | — | 20 CEX @3 | — | 2.149 | The unrestricted program can branch on private data. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.958-252.989`. [VCD](../build/evidence/c_condjmp_replay.bmc.new.1%25.vcd) |
| `c_pcwrite_replay` | bmc | — | 20 CEX @3 | — | 1.923 | A computed PC write can redirect the two copies differently. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/c_pcwrite_replay.bmc.new.1%25.vcd) |
| `c_skip_ctl_replay` | bmc | — | 20 CEX @4 | — | 2.339 | A SKIP can cancel a control operation on just one side. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/c_skip_ctl_replay.bmc.new.1%25.vcd) |
| `c_skip_shift_replay` | bmc | — | 20 CEX @5 | — | 2.840 | A SKIP can cancel a shift on just one side, changing subsequent timing state. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:262.7-262.76`. [VCD](../build/evidence/c_skip_shift_replay.bmc.new.1%25.vcd) |
| `c_reg_wake_replay` | bmc | — | 20 CEX @4 | — | 2.327 | An unrestricted wake condition can depend on a private register. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/c_reg_wake_replay.bmc.new.1%25.vcd) |
| `c_no_env_replay` | bmc | — | 20 CEX @2 | — | 1.600 | The two executions can observe different environment decisions. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/c_no_env_replay.bmc.new.1%25.vcd) |
| `p_no_page_replay` | bmc | — | 20 CEX @5 | — | 2.739 | Ignoring PAGE in the decision vector lets a cancelled page change escape the comparison. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.342-252.373`. [VCD](../build/evidence/p_no_page_replay.bmc.new.1%25.vcd) |
| `p_no_mac_replay` | bmc | — | 20 CEX @2 | — | 1.593 | Omitting MAC readiness allows only one copy to finish a MAC instruction. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_no_mac_replay.bmc.new.1%25.vcd) |
| `c_mac_replay` | bmc | — | 20 CEX @2 | — | 1.604 | The program class now admits MAC waits on different ready signals. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/c_mac_replay.bmc.new.1%25.vcd) |
| `p_crc_fcs_replay` | bmc | — | 20 CEX @4 | — | 2.231 | Ignoring FCS bit reversal/complement predicts the wrong CRC-sourced jump target. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/p_crc_fcs_replay.bmc.new.1%25.vcd) |
| `p_line_view_replay` | bmc | — | 20 CEX @3 | — | 1.967 | The condition predictor reads the global pins instead of an engine's decoder-adjusted view. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.958-252.989`. [VCD](../build/evidence/p_line_view_replay.bmc.new.1%25.vcd) |
| `p2_no_dec_replay` | bmc | — | 20 CEX @2 | — | 1.580 | Independent engine 2 decisions can move its timing state. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:254.886-254.949`. [VCD](../build/evidence/p2_no_dec_replay.bmc.new.1%25.vcd) |
| `p_no_rxfull_fixed_inputs` | bmc | 10 CEX @8 | 20 CEX @8 | 3.119 | 3.144 | Omitting RX-full permits different blocking push outcomes. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_no_rxfull_fixed_inputs.bmc.new.1%25.vcd) |
| `p_no_txempty_fixed_inputs` | bmc | 10 CEX @5 | 20 CEX @5 | 2.244 | 2.244 | Omitting TX-empty permits different blocking pull outcomes. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_no_txempty_fixed_inputs.bmc.new.1%25.vcd) |
| `p_rx_gate_fixed_inputs` | bmc | 10 CEX @8 | 20 CEX @8 | 3.132 | 3.152 | The gate compares RX fullness on the wrong side of the automatic push threshold. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_rx_gate_fixed_inputs.bmc.new.1%25.vcd) |
| `h_no_late_fixed_inputs` | bmc | 14 CEX @12 | 28 CEX @12 | 4.562 | 4.540 | The footprint omits a late MOV write, so a falling-edge data transition escapes the predicted mask. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x1, chg_b=0x1, chg_oe=0x0, opp_neg_q=0x0. `ni_pad: ni_pad.v:279.824-279.878`. [VCD](../build/evidence/h_no_late_fixed_inputs.bmc.new.1%25.vcd) |
| `h_no_diff_fixed_inputs` | bmc | 14 CEX @11 | 28 CEX @11 | 4.232 | 4.252 | The footprint omits a differential mirror pin. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x2, chg_b=0x2, chg_oe=0x0, opp_pos_q=0x1. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h_no_diff_fixed_inputs.bmc.new.1%25.vcd) |
| `h_no_side_fixed_inputs` | bmc | 14 CEX @11 | 28 CEX @11 | 4.192 | 4.267 | A side-set data transition escapes the footprint after the side mask is cleared. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x1, chg_b=0x1, chg_oe=0x0, opp_pos_q=0x0. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h_no_side_fixed_inputs.bmc.new.1%25.vcd) |
| `h_no_sidedir_fixed_inputs` | bmc | 14 CEX @11 | 28 CEX @11 | 4.262 | 4.220 | A side-set direction change is missing from the predicted OE mask. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x0, chg_b=0x0, chg_oe=0x1, opp_pos_q=0x0. `ni_pad: ni_pad.v:279.749-279.791`. [VCD](../build/evidence/h_no_sidedir_fixed_inputs.bmc.new.1%25.vcd) |
| `h_diff_replaces_fixed_inputs` | bmc | 14 CEX @13 | 28 CEX @13 | 6.586 | 6.610 | Suppressing the early mirror opportunity loses a side-set write when SKIP cancels a late write. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x0, chg_b=0x2, chg_oe=0x0, opp_pos_q=0x0. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h_diff_replaces_fixed_inputs.bmc.new.1%25.vcd) |
| `h_b_pads_fixed_inputs` | bmc | 14 CEX @11 | 28 CEX @11 | 4.269 | 4.239 | Independent PINMAP on copy B moves its output to a different physical pin. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_pinmap=0, b_e0_pinmap=16. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h_b_pads_fixed_inputs.bmc.new.1%25.vcd) |
| `h2_no_e2_fixed_inputs` | bmc | 14 CEX @13 | 28 CEX @13 | 4.915 | 4.946 | An engine 2 write escapes the reduced early pad opportunity. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: chg_a=0x1, chg_b=0x1, chg_oe=0x0, opp_pos_q=0x0. `ni_pad: ni_pad.v:279.684-279.738`. [VCD](../build/evidence/h2_no_e2_fixed_inputs.bmc.new.1%25.vcd) |
| `c_condjmp_fixed_inputs` | bmc | 10 CEX @3 | 20 CEX @3 | 1.637 | 1.622 | The unrestricted program can branch on private data. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.958-252.989`. [VCD](../build/evidence/c_condjmp_fixed_inputs.bmc.new.1%25.vcd) |
| `c_pcwrite_fixed_inputs` | bmc | 10 CEX @3 | 20 CEX @3 | 1.628 | 1.642 | A computed PC write can redirect the two copies differently. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/c_pcwrite_fixed_inputs.bmc.new.1%25.vcd) |
| `c_skip_ctl_fixed_inputs` | bmc | 10 CEX @4 | 20 CEX @4 | 1.994 | 2.001 | A SKIP can cancel a control operation on just one side. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/c_skip_ctl_fixed_inputs.bmc.new.1%25.vcd) |
| `c_skip_shift_fixed_inputs` | bmc | 10 CEX @5 | 20 CEX @5 | 2.341 | 2.314 | A SKIP can cancel a shift on just one side, changing subsequent timing state. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:262.7-262.76`. [VCD](../build/evidence/c_skip_shift_fixed_inputs.bmc.new.1%25.vcd) |
| `c_reg_wake_fixed_inputs` | bmc | 10 CEX @4 | 20 CEX @4 | 1.993 | 1.954 | An unrestricted wake condition can depend on a private register. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/c_reg_wake_fixed_inputs.bmc.new.1%25.vcd) |
| `c_no_env_fixed_inputs` | bmc | 10 CEX @2 | 20 CEX @2 | 1.315 | 1.300 | The two executions can observe different environment decisions. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=1, b_e0_done=0. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/c_no_env_fixed_inputs.bmc.new.1%25.vcd) |
| `p_no_page_fixed_inputs` | bmc | 10 CEX @5 | 20 CEX @5 | 2.306 | 2.312 | Ignoring PAGE in the decision vector lets a cancelled page change escape the comparison. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.342-252.373`. [VCD](../build/evidence/p_no_page_fixed_inputs.bmc.new.1%25.vcd) |
| `p_no_mac_fixed_inputs` | bmc | 10 CEX @2 | 20 CEX @2 | 1.327 | 1.320 | Omitting MAC readiness allows only one copy to finish a MAC instruction. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/p_no_mac_fixed_inputs.bmc.new.1%25.vcd) |
| `c_mac_fixed_inputs` | bmc | 10 CEX @2 | 20 CEX @2 | 1.289 | 1.306 | The program class now admits MAC waits on different ready signals. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: a_e0_done=0, b_e0_done=1. `ni_pad: ni_pad.v:252.886-252.949`. [VCD](../build/evidence/c_mac_fixed_inputs.bmc.new.1%25.vcd) |
| `p_crc_fcs_fixed_inputs` | bmc | 10 CEX @4 | 20 CEX @4 | 1.919 | 1.936 | Ignoring FCS bit reversal/complement predicts the wrong CRC-sourced jump target. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.1013-252.1054`. [VCD](../build/evidence/p_crc_fcs_fixed_inputs.bmc.new.1%25.vcd) |
| `p_line_view_fixed_inputs` | bmc | 10 CEX @3 | 20 CEX @3 | 1.645 | 1.619 | The condition predictor reads the global pins instead of an engine's decoder-adjusted view. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:252.958-252.989`. [VCD](../build/evidence/p_line_view_fixed_inputs.bmc.new.1%25.vcd) |
| `p2_no_dec_fixed_inputs` | bmc | 10 CEX @2 | 20 CEX @2 | 1.304 | 1.307 | Independent engine 2 decisions can move its timing state. Reset-reachable fixture on the original mutant with additional host/input constraints. Witness: rst_n=1. `ni_pad: ni_pad.v:254.886-254.949`. [VCD](../build/evidence/p2_no_dec_fixed_inputs.bmc.new.1%25.vcd) |
| `p_no_cfg` | ind | — | 20 TIME (at k=20) | — | 9.019 | Unmatched configuration writes can produce different timing state. |
| `p_no_cancel` | ind | — | 20 TIME (at k=14) | — | 9.017 | Omitting the SKIP cancellation decision permits one copy to execute what the other annulled. |
| `p_no_jmp` | ind | — | 20 TIME (at k=13) | — | 9.016 | Removing the jump condition permits different next PCs. |
| `p_no_wait` | ind | — | 20 TIME (at k=20) | — | 9.016 | Omitting the WAIT condition permits different completion times. |
| `p_no_wake` | ind | — | 20 TIME (at k=13) | — | 9.017 | Removing the wake predicate permits a stalled WAIT to complete in just one copy. |
| `p_wake_gate` | ind | — | 20 TIME (at k=20) | — | 9.019 | The reversed wake gate omits the predicate when the ordinary condition has yet to complete. |
| `p_no_rxfull` | ind | — | 20 TIME (at k=12) | — | 9.016 | Omitting RX-full permits different blocking push outcomes. |
| `p_no_txempty` | ind | — | 20 TIME (at k=14) | — | 9.016 | Omitting TX-empty permits different blocking pull outcomes. |
| `p_rx_gate` | ind | — | 20 TIME (at k=12) | — | 9.017 | The gate compares RX fullness on the wrong side of the automatic push threshold. |
| `p_no_target` | ind | — | 20 TIME (at k=20) | — | 9.018 | Matching the jump decision without its target permits different fetch addresses. |
| `p_bad_shadow` | ind | — | 20 TIME (at k=13) | — | 9.017 | The faulty shadow lets a cancelled SKIP arm another cancellation. |
| `p_false` | ind | — | 20 TIME (at k=20) | — | 9.018 | An actual early-write opportunity violates the planted zero-opportunity assertion. |
| `h_no_late` | ind | — | 24 TIME (at k=23) | — | 9.021 | The footprint omits a late MOV write, so a falling-edge data transition escapes the predicted mask. |
| `h_no_diff` | ind | — | 24 TIME (at k=4) | — | 9.012 | The footprint omits a differential mirror pin. |
| `h_no_side` | ind | — | 24 TIME (at k=24) | — | 9.019 | A side-set data transition escapes the footprint after the side mask is cleared. |
| `h_no_sidedir` | ind | — | 24 TIME (at k=19) | — | 9.018 | A side-set direction change is missing from the predicted OE mask. |
| `h_no_host` | ind | — | 24 TIME (at k=13) | — | 9.017 | A host pin-value write changes a pad with no matching opportunity. |
| `h_diff_replaces` | ind | — | 24 TIME (at k=4) | — | 9.013 | Suppressing the early mirror opportunity loses a side-set write when SKIP cancels a late write. |
| `h_never_late` | ind | — | 24 TIME (at k=22) | — | 9.020 | The late-write register causes a real falling-edge data transition. |
| `h_b_pads` | ind | — | 24 TIME (at k=22) | — | 9.018 | Independent PINMAP on copy B moves its output to a different physical pin. |
| `c_condjmp` | ind | — | 20 TIME (at k=12) | — | 9.017 | The unrestricted program can branch on private data. |
| `c_pcwrite` | ind | — | 20 TIME (at k=15) | — | 9.017 | A computed PC write can redirect the two copies differently. |
| `c_skip_ctl` | ind | — | 20 TIME (at k=13) | — | 9.016 | A SKIP can cancel a control operation on just one side. |
| `c_skip_shift` | ind | — | 20 TIME (at k=20) | — | 9.018 | A SKIP can cancel a shift on just one side, changing subsequent timing state. |
| `c_reg_wake` | ind | — | 20 TIME (at k=10) | — | 9.016 | An unrestricted wake condition can depend on a private register. |
| `c_no_env` | ind | — | 20 TIME (at k=13) | — | 9.016 | The two executions can observe different environment decisions. |
| `f_no_late` | ind | — | 12 IND-FAIL | — | 2.956 | The one-chip footprint excludes a late data bit that the engine really writes. Witness: a_e0_out_mask=0x7fff, a_fe0=0x7fff. `ni_pad: ni_pad.v:136.80-136.138`. [VCD](../build/evidence/f_no_late.ind.new.1%25.vcd) |
| `f_no_diff` | ind | — | 12 IND-FAIL | — | 2.954 | The one-chip footprint excludes the differential mirror of a data write. Witness: a_e0_out_mask=0xffc1, a_fe0=0x40. `ni_pad: ni_pad.v:134.12-134.71`. [VCD](../build/evidence/f_no_diff.ind.new.1%25.vcd) |
| `f_no_side` | ind | — | 12 IND-FAIL | — | 2.884 | The one-chip footprint omits a side-set data mask. Witness: rst_n=0. `ni_pad: ni_pad.v:136.147-136.188`. [VCD](../build/evidence/f_no_side.ind.new.1%25.vcd) |
| `f_no_sidedir` | ind | — | 12 IND-FAIL | — | 2.932 | The one-chip footprint omits a side-set direction mask. Witness: rst_n=0. `ni_pad: ni_pad.v:136.147-136.188`. [VCD](../build/evidence/f_no_sidedir.ind.new.1%25.vcd) |
| `n_no_e1` | ind | — | 24 IND-FAIL | — | 0.437 | The early data opportunity loses engine 1's contribution. Witness: pad_chg=0x3f00, oe_chg=0x0, early_q=0x1fff, late_q=0x7f00, oe_q=0xff. `ni_pins: ni_pins.v:98.9-98.53`. [VCD](../build/evidence/n_no_e1.ind.new.1%25.vcd) |
| `n_no_host` | ind | — | 24 IND-FAIL | — | 0.466 | The early data opportunity loses the host's contribution. Witness: pad_chg=0x4000, oe_chg=0x0, early_q=0x34ff, late_q=0x2b00, oe_q=0xff. `ni_pins: ni_pins.v:98.9-98.53`. [VCD](../build/evidence/n_no_host.ind.new.1%25.vcd) |
| `n_no_oe1` | ind | — | 24 IND-FAIL | — | 0.468 | An engine 1 direction change falls outside the reduced OE mask. Witness: pad_chg=0x4000, oe_chg=0x40, early_q=0x7ff7, late_q=0x1, oe_q=0xbf. `ni_pins: ni_pins.v:99.9-99.47`. [VCD](../build/evidence/n_no_oe1.ind.new.1%25.vcd) |
| `n_late_early` | ind | — | 24 IND-FAIL | — | 0.425 | An actual late write lands on the falling edge after its predicted opportunity was moved to the rising edge. Witness: pad_chg=0x1000, oe_chg=0x0, early_q=0x7eff, late_q=0x0, oe_q=0xff. `ni_pins: ni_pins.v:102.9-102.52`. [VCD](../build/evidence/n_late_early.ind.new.1%25.vcd) |
| `n_no_e2` | ind | — | 24 IND-FAIL | — | 0.442 | The early data opportunity loses engine 2's contribution. Witness: pad_chg=0x3f00, oe_chg=0x0, early_q=0x5fff, late_q=0x7f00, oe_q=0xff. `ni_pins: ni_pins.v:98.9-98.53`. [VCD](../build/evidence/n_no_e2.ind.new.1%25.vcd) |
| `n_no_e2_late` | ind | — | 24 IND-FAIL | — | 0.437 | The late data opportunity loses engine 2's contribution. Witness: pad_chg=0xa0, oe_chg=0x0, early_q=0x7fff, late_q=0x2020, oe_q=0xff. `ni_pins: ni_pins.v:102.9-102.52`. [VCD](../build/evidence/n_no_e2_late.ind.new.1%25.vcd) |
| `n_no_oe2` | ind | — | 24 IND-FAIL | — | 0.464 | An engine 2 direction change falls outside the reduced OE mask. Witness: pad_chg=0x4000, oe_chg=0x40, early_q=0x7ff7, late_q=0x1, oe_q=0xbf. `ni_pins: ni_pins.v:99.9-99.47`. [VCD](../build/evidence/n_no_oe2.ind.new.1%25.vcd) |
| `p_no_imem_sel` | ind | — | 20 TIME (at k=20) | — | 9.020 | Unmatched IMEM_SEL writes can freeze different engines on a program write. |
| `p_no_bank` | ind | — | 20 TIME (at k=12) | — | 9.016 | Unmatched bank selection directs later engine-register writes to different engines. |
| `p_no_ctrl2` | ind | — | 20 TIME (at k=20) | — | 9.018 | Independent CTRL2 values can enable or pulse engine 2 differently. |
| `p_no_page` | ind | — | 20 TIME (at k=20) | — | 9.018 | Ignoring PAGE in the decision vector lets a cancelled page change escape the comparison. |
| `p2_no_dec` | ind | — | 20 TIME (at k=14) | — | 9.015 | Independent engine 2 decisions can move its timing state. |
| `h2_no_e2` | ind | — | 24 TIME (at k=11) | — | 9.016 | An engine 2 write escapes the reduced early pad opportunity. |
| `p_no_mac` | ind | — | 20 TIME (at k=10) | — | 9.014 | Omitting MAC readiness allows only one copy to finish a MAC instruction. |
| `c_mac` | ind | — | 20 TIME (at k=12) | — | 9.017 | The program class now admits MAC waits on different ready signals. |
| `p_line_view` | ind | — | 20 TIME (at k=19) | — | 9.019 | The condition predictor reads the global pins instead of an engine's decoder-adjusted view. |
| `p_crc_fcs` | ind | — | 20 TIME (at k=19) | — | 9.017 | Ignoring FCS bit reversal/complement predicts the wrong CRC-sourced jump target. |
| `u_short_start` | ind | — | 24 TIME (at k=23) | — | 9.017 | Copy B's shortened UART start instruction changes the timing of its next pin opportunity. |

## prog/sanity.sh

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `ws2812_t1h` | bmc | 60 CEX @26 | 120 CEX @26 | 3.252 | 3.143 | A one bit goes low a tick before the WS2812 monitor permits it. Witness: cyc=26, ph=6. `ws2812_spec: prog/ws2812_spec.v:97.24-97.45`. [VCD](../build/evidence/ws2812_t1h.bmc.new.1%25.vcd) |
| `spi_master_v4` | bmc | 60 CEX @19 | 120 CEX @19 | 2.805 | 2.801 | The two-instruction program changes MOSI on the SCK falling edge. The mode-0 monitor requires the previous and current SCK levels both low when MOSI changes. Witness: cyc=19. `spi_master_spec: prog/spi_master_spec.v:190.27-190.50`. [VCD](../build/evidence/spi_master_v4.bmc.new.1%25.vcd) |
| `spi_master_slowdev` | bmc | 60 TIME (35 checked) | 120 TIME (35 checked) | 24.035 | 24.023 | A device one clock outside the setup contract can deliver the wrong bit at the sample. Directed replay `spi_master_slowdev_replay` fails at step 46 (3.781 s). |
| `uart_rx_early` | bmc | 365 TIME (87 checked) | 730 TIME (86 checked) | 24.022 | 24.022 | Moving the UART sample four ticks earlier can select the adjacent bit. Directed replay `uart_rx_early_protocol_replay` fails at step 308 (4.434 s). |
| `uart_rx_e13` | bmc | 365 TIME (84 checked) | 730 TIME (79 checked) | 24.029 | 24.037 | Increasing the edge error to 13 clocks permits a wrong UART sample. Directed replay `uart_rx_e13_protocol_replay` fails at step 333 (4.829 s). |
| `i2c_noack` | bmc | 140 CEX @119 | 280 CEX @119 | 23.195 | 23.016 | Eight pulses omit the ninth ACK bit, violating the transfer monitor. Directed replay `i2c_noack_replay` fails at step 119 (15.659 s). Witness: cyc=119. `i2c_master_spec: prog/i2c_master_spec.v:188.9-188.47`. [VCD](../build/evidence/i2c_noack.bmc.new.1%25.vcd) |
| `irda_tx_wide` | bmc | 60 CEX @21 | 120 CEX @21 | 3.282 | 3.392 | A zero pulse remains lit on its fourth tick. Witness: cyc=21, led=1, expect=0, ph=3, slot=0. `irda_tx_spec: prog/irda_tx_spec.v:114.29-114.51`. [VCD](../build/evidence/irda_tx_wide.bmc.new.2%25.vcd) |
| `sent_rx_level` | bmc | 60 CEX @30 | 120 CEX @30 | 6.954 | 6.911 | Waiting on a low level can count the same low pulse more than once. Witness: cyc=30. `sent_rx_spec: prog/sent_rx_spec.v:113.9-113.28`. [VCD](../build/evidence/sent_rx_level.bmc.new.2%25.vcd) |
| `uart_rx_early_replay` | bmc | 365 CEX @308 | 730 TIME (308 checked) | 39.105 | 100.034 | Legal fixture sends 0x55 with all ten edges delayed 12 clocks and GO at 13. At 308 the early-sampling program raises a framing error on a good stop bit. Witness: cyc=308. `uart_rx_spec: prog/uart_rx_spec.v:136.24-136.47`. [VCD](../build/evidence/uart_rx_early_replay.bmc.old.1%25.vcd) |
| `uart_rx_e13_replay` | bmc | 365 CEX @333 | 730 TIME (327 checked) | 47.533 | 100.060 | Fixture sends 0x55 with all ten edges advanced 13 clocks and GO at 15. At 333 the FIFO returns 0xaa. Witness: cyc=333. `uart_rx_spec: prog/uart_rx_spec.v:134.9-134.42`. [VCD](../build/evidence/uart_rx_e13_replay.bmc.old.1%25.vcd) |
| `spi_master_slowdev_replay` | bmc | — | 120 CEX @46 | — | 3.781 | A device delayed by one extra clock corrupts the sampled byte. The fixture supplies 0xa53c and drives garbage opposite the coming bit until settling. Witness: cyc=46. `spi_master_spec: prog/spi_master_spec.v:194.9-194.67`. [VCD](../build/evidence/spi_master_slowdev_replay.bmc.new.1%25.vcd) |
| `i2c_noack_replay` | bmc | — | 280 CEX @119 | — | 15.659 | The eight-pulse program omits the ACK slot on an acknowledged 0xa5 transaction with zero stretch. Witness: cyc=119. `i2c_master_spec: prog/i2c_master_spec.v:188.9-188.47`. [VCD](../build/evidence/i2c_noack_replay.bmc.new.1%25.vcd) |
| `uart_rx_early_window` | bmc | — | 308:730 TIME (at step 308; skipped 308) | — | 100.033 | Legal fixture sends 0x55 with all ten edges delayed 12 clocks and GO at 13. At 308 the early-sampling program raises a framing error on a good stop bit. |
| `uart_rx_e13_window` | bmc | — | 333:730 TIME (at step 333; skipped 333) | — | 100.025 | Fixture sends 0x55 with all ten edges advanced 13 clocks and GO at 15. At 333 the FIFO returns 0xaa. |
| `uart_rx_early_protocol_replay` | bmc | — | 308:730 CEX @308 | — | 4.434 | Legal fixture sends 0x55 with all ten edges delayed 12 clocks and GO at 13. At 308 the early-sampling program raises a framing error on a good stop bit. Witness: cyc=308. `uart_rx_spec: formal/prog/uart_rx_spec.v:138.24-138.47`. [VCD](../build/evidence/uart_rx_early_protocol_replay.bmc.new.1%25.vcd) |
| `uart_rx_e13_protocol_replay` | bmc | — | 333:730 CEX @333 | — | 4.829 | Fixture sends 0x55 with all ten edges advanced 13 clocks and GO at 15. At 333 the FIFO returns 0xaa. Witness: cyc=333. `uart_rx_spec: formal/prog/uart_rx_spec.v:136.9-136.42`. [VCD](../build/evidence/uart_rx_e13_protocol_replay.bmc.new.1%25.vcd) |
| `ws2812_t1h` | ind | — | 24 TIME (at k=11) | — | 9.011 | A one bit goes low a tick before the WS2812 monitor permits it. |
| `spi_master_v4` | ind | — | 24 TIME (at k=13) | — | 9.010 | The two-instruction program changes MOSI on the SCK falling edge. The mode-0 monitor requires the previous and current SCK levels both low when MOSI changes. |
| `spi_master_slowdev` | ind | — | 24 TIME (at k=14) | — | 9.010 | A device one clock outside the setup contract can deliver the wrong bit at the sample. |
| `uart_rx_early` | ind | — | 24 TIME (at k=12) | — | 9.012 | Moving the UART sample four ticks earlier can select the adjacent bit. |
| `uart_rx_e13` | ind | — | 24 TIME (at k=12) | — | 9.012 | Increasing the edge error to 13 clocks permits a wrong UART sample. |
| `i2c_noack` | ind | — | 24 TIME (at k=13) | — | 9.012 | Eight pulses omit the ninth ACK bit, violating the transfer monitor. |
| `irda_tx_wide` | ind | — | 24 TIME (at k=22) | — | 9.010 | A zero pulse remains lit on its fourth tick. |
| `sent_rx_level` | ind | — | 24 TIME (at k=13) | — | 9.012 | Waiting on a low level can count the same low pulse more than once. |

## Exploratory proof variants

| Property | Mode | Old depth / result | New depth / result | Old s | New s | Trace or scope |
|---|---|---|---|---:|---:|---|
| `irda_tail` | bmc | — | 351 PASS | — | 86.919 | Initial model retains arbitrary ROM contents at an induction start. The final model maps the constant ROM. |
| `irda_tail` | ind | — | 16 IND-FAIL | — | 4.255 | Initial model retains arbitrary ROM contents at an induction start. The final model maps the constant ROM. Witness: cyc=255, led=0, expect=1, ph=0, slot=0. `irda_tx_spec: prog/irda_tx_spec.v:148.5-148.61`. [VCD](../build/evidence/irda_tail.ind.new.1%25.vcd) |
| `irda_tail_mapped` | bmc | — | 351 PASS | — | 2.879 | First mapped reset base certifies only one terminal state. The final run extends it to sixteen. |
| `irda_tail_mapped` | ind | — | 16 PASS (k=2) | — | 0.278 | First mapped reset base certifies only one terminal state. The final run extends it to sixteen. |
| `uart_tx_relation` | bmc | — | 32 PASS | — | 4.138 | Initial UART relation leaves the configuration for page-qualified targets arbitrary at an induction start. |
| `uart_tx_relation` | ind | — | 16 IND-FAIL | — | 0.683 | Initial UART relation leaves the configuration for page-qualified targets arbitrary at an induction start. Witness: qn=0, q0=110. `uart_relation: deep/uart_relation.v:84.32-84.62`. [VCD](../build/evidence/uart_tx_relation.ind.new.1%25.vcd) |
| `uart_tx_min_relation` | bmc | — | 32 PASS | — | 2.980 | Initial five-word UART relation leaves the configuration for page-qualified targets arbitrary. |
| `uart_tx_min_relation` | ind | — | 16 IND-FAIL | — | 0.493 | Initial five-word UART relation leaves the configuration for page-qualified targets arbitrary. Witness: qn=2, q0=249. `uart_relation: deep/uart_relation.v:80.9-80.47`. [VCD](../build/evidence/uart_tx_min_relation.ind.new.1%25.vcd) |
| `sent_relation2` | bmc | — | 40 PASS | — | 2.254 | Initial relation permits mismatched FIFO pointers at arbitrary induction starts. |
| `sent_relation2` | ind | — | 20 IND-FAIL | — | 1.807 | Initial relation permits mismatched FIFO pointers at arbitrary induction starts. Witness: cyc=45. `sent_relation: prog/sent_rx_spec.v:116.28-116.50`. [VCD](../build/evidence/sent_relation2.ind.new.1%25.vcd) |
| `eth_link1` | bmc | — | 144 PASS | — | 0.518 | Initial relation permits CRC_FCS to be set at an arbitrary induction start. MOV then reads the complemented bit-reversed CRC. |
| `eth_link1` | ind | — | 16 IND-FAIL | — | 0.562 | Initial relation permits CRC_FCS to be set at an arbitrary induction start. MOV then reads the complemented bit-reversed CRC. Witness: cyc=127. `eth_link: deep/eth_link.v:52.7-52.77`. [VCD](../build/evidence/eth_link1.ind.new.1%25.vcd) |
| `uart_tx_min_legacy_exact` | bmc | — | 220 PREUNSAT | — | 0.089 | Secondary check of the mapped legacy fetch loop. The ledger model directory identifies this encoding. The unchanged original SMT uses the legacy_direct rows. |
| `uart_tx_min_legacy_exact` | cover | — | 220 UNCOVERED | — | 8.371 | Secondary check of the mapped legacy fetch loop. The ledger model directory identifies this encoding. The unchanged original SMT uses the legacy_direct rows. |
| `uart_tx_min_legacy_exact` | ind | — | 16 IND-FAIL | — | 0.240 | Secondary check of the mapped legacy fetch loop. The ledger model directory identifies this encoding. The unchanged original SMT uses the legacy_direct rows. Witness: cyc=58, expect=0. `uart_tx_min_spec: superopt/uart_tx_min_spec.v:111.29-111.52`. [VCD](../build/evidence/uart_tx_min_legacy_exact.ind.new.1%25.vcd) |

