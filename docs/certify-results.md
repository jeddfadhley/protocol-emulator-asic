# Certify every pass: results of the counted run (16 Dec 2026)

Rule: [`formal/certify/RULES-2026-12-16.md`](../formal/certify/RULES-2026-12-16.md), committed before this run
(05ad80ac). Counted run: **run 49759697511** of `certify.yaml` in the private repository `pemu-builds` (the
owner's home PC), on commit `05ad80ac` of branch `certify-every-pass`, 16 Dec 2026, Yosys 0.71+234 and
Yices 2.8.0 (OSS CAD Suite 2026-12-11). Every result below is from that run, as it fell. Nothing was
rerun. The JSON for each row is in [`certify-results/`](certify-results/).

## Result

**67 of the 79 (program, configuration) pairs the timing tool accepts were certified. None failed: the
solver found no program the tool accepts in which data moves a pin change.**

- The tool was asked about 447 configurations of the 443 tracked `.pasm` files (one does not assemble):
  160 write no pins, 208 are flagged, 79 are accepted.
- Two of the 79 are refusal controls of this rule, committed with it (`feedback_const`, `mac_clean`).
  The tool accepts both; `pemu.certify` refused both, as it must. Without them: **67 of 77**.
- **All 23 accepted programs under `sw/` are certified**: the 17 shipped programs the tool passes, the four
  in `sw/programs/added/` and `proposed/`, and the two files in `sw/tests/timing_ce/` it accepts (`r6_m4`
  without CRC_FCS, `r10_x9`).
- 44 of the 54 accepted blind-trial and example programs under `stranger/` are certified. The other ten
  are NOT CERTIFIED:

| Program | Verdict | What happened |
|---|---|---|
| `stranger/em4100-r5/em4100.pasm` | UNKNOWN | k-induction did not close in the 60-minute budget; the claim-only search (79 clocks) timed out without a counterexample |
| `stranger/f07a-inv-claude/tx_wire_p.pasm` | UNKNOWN | the same |
| `stranger/f07a-inv-claude/tx_wire_q.pasm` | UNKNOWN | the same |
| `stranger/usb_power_delivery/pd_bmc.pasm` | UNKNOWN | the same |
| `stranger/usb_power_delivery-r5/bmc.pasm` | UNKNOWN | the same |
| `stranger/am230x/am230x_ctrl.pasm` | PASS, cover not reached | the proof closed at k = 6, but the cover "the program moves a pad" was not reached within its 200 clocks |
| `stranger/dcf77/dcf77_tx.pasm` | PASS, cover not reached | the same, k = 6 |
| `stranger/swim/swim_entry.pasm` | PASS, cover not reached | the same, k = 6 |
| `stranger/ps2-r5/ps2_dev_tx.pasm` | PASS, cover not reached | the same, k = 96 |
| `stranger/flexray-r5/flexray_hcrc.pasm` | PASS, cover timed out | k = 6; the cover ran out of its 20 minutes |

By the rule, a PASS whose cover is not reached is not a certificate: the proof could be vacuous. The
four with an unreached cover all start with long waits or delays (`am230x_ctrl` only switches output
enables, never a pad value, so its cover cannot be reached at all). That is a likely reason, not a
checked one, and it does not change the verdict. An UNKNOWN is not a counterexample either.
These ten programs do not qualify as accepted under the rule, whatever the tool says.

## Controls

All eight ended as the rule requires, so the run counts.

| Control | Forced | Verdict | Why |
|---|---|---|---|
| `formal/certify/controls/feedback_const.pasm` | no | REFUSED | pin feedback: a wait reads pin(s) [0], which the chip can drive (the program writes [0, 1, 2, 3, 4]; pins 0-7 are outputs in the harness). The harness assumes w |
| `formal/certify/controls/feedback_data.pasm` | yes | REFUSED | pin feedback: a wait reads pin(s) [0], which the chip can drive (the program writes [0, 1, 2, 3, 4]; pins 0-7 are outputs in the harness). The harness assumes w |
| `formal/certify/controls/in_branch.pasm` | no | NOT ACCEPTED | the timing tool does not accept it (flagged): nothing to certify |
| `formal/certify/controls/in_feedback.pasm` | no | NOT ACCEPTED | the timing tool does not accept it (flagged): nothing to certify |
| `formal/certify/controls/mac_clean.pasm` | no | REFUSED | the program uses the MAC (mput/mget), which the harness cuts |
| `formal/leak/leak_tx.pasm` | yes | FAIL | control (the tool does not accept it): counterexample from reset at depth 48: ['claim_opp_pos'] |
| `formal/certify/controls/in_branch.pasm` | yes | FAIL | control (the tool does not accept it): counterexample from reset at depth 48: ['claim_opp_pos'] |
| `formal/certify/controls/in_feedback.pasm` | yes | REFUSED | pin feedback: a wait reads pin(s) [0], which the chip can drive (the program writes [0, 1, 2, 3, 4, 5, 6, 7]; pins 0-7 are outputs in the harness). The harness  |

"Forced" means the program was proved with `--force` although the tool flags it. `leak_tx` and the forced
`in_branch` (the example of the `in` source bug fixed in 21ffbbb6) both ended FAIL: the prover finds those
leaks. The two `in` programs are flagged by the fixed tool, so certify reports NOT ACCEPTED for them.

## Every accepted pair

| Program | Tool configuration | Result | Verdict | k (half clocks) | Helpers dropped | Cover | Solver s |
|---|---|---|---|---:|---:|---|---:|
| `formal/certify/controls/feedback_const.pasm` | defaults | **NOT CERTIFIED** | REFUSED | - | 0 | - | - |
| `formal/certify/controls/mac_clean.pasm` | defaults | **NOT CERTIFIED** | REFUSED | - | 0 | - | - |
| `stranger/ac97/ac97_out.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 37.4 |
| `stranger/am230x/am230x_ctrl.pasm` | defaults | **NOT CERTIFIED** | PASS | 6 | 0 | FAILED | 662.9 |
| `stranger/aud-r5/audck.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 16.3 |
| `stranger/avr_pdi-r5/pdi_clk.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 35.1 |
| `stranger/caliper/caliper_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 35.5 |
| `stranger/dali/dali_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 107.5 |
| `stranger/dali-r5/dali_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 35.7 |
| `stranger/dcf77/dcf77_tx.pasm` | defaults | **NOT CERTIFIED** | PASS | 6 | 0 | FAILED | 821.5 |
| `stranger/dcf77-r5/dcf77_mark.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 33.3 |
| `stranger/dsi/dsi_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 60.6 |
| `stranger/dsi-r5/dsi_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 30.0 |
| `stranger/em4100-r5/em4100.pasm` | defaults | **NOT CERTIFIED** | UNKNOWN | - | 17 | PASSED | 2370.7 |
| `stranger/em4305/em4305_mod.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 33.8 |
| `stranger/em4305-r5/carrier.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 18.5 |
| `stranger/f04b-inv-gpt/step.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 22.6 |
| `stranger/f07a-inv-claude/tx_wire_p.pasm` | defaults | **NOT CERTIFIED** | UNKNOWN | - | 11 | PASSED | 2385.7 |
| `stranger/f07a-inv-claude/tx_wire_q.pasm` | defaults | **NOT CERTIFIED** | UNKNOWN | - | 2 | PASSED | 2390.7 |
| `stranger/f11b-inv-gpt/wires.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 40.2 |
| `stranger/f16a-inv-gpt/line.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 28.7 |
| `stranger/flexray/flexray_hcrc.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 266.0 |
| `stranger/flexray-r5/flexray_hcrc.pasm` | defaults | **NOT CERTIFIED** | PASS | 6 | 0 | TIMEOUT | 1224.3 |
| `stranger/guess_bitrate-r5/midi_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 51.1 |
| `stranger/i2s/i2s_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 33.9 |
| `stranger/i2s-r5/i2s_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 42.9 |
| `stranger/invented/example/xuart-tx/uart_tx.pasm` | X = 7 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 37.9 |
| `stranger/ir_rc5-r4/rc5_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 33.8 |
| `stranger/ir_rc5-r5/rc5_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 38.2 |
| `stranger/ir_rc5/rc5_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 39.2 |
| `stranger/ir_rc6-r5/rc6_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 44.1 |
| `stranger/ir_rc6/rc6_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 44.6 |
| `stranger/mcs48/mcs48_fetch.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 33.6 |
| `stranger/mcs48-r5/mcs48_fetch.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 33.9 |
| `stranger/mdio/mdio_master.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 45.6 |
| `stranger/numbers_and_state/parallel_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 31.3 |
| `stranger/ps2/ps2_dev_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 35.3 |
| `stranger/ps2-r5/ps2_dev_tx.pasm` | defaults | **NOT CERTIFIED** | PASS | 96 | 9 | FAILED | 1995.8 |
| `stranger/rc_encode-r5/ev1527_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 36.9 |
| `stranger/sda2506/sda2506_ctrl.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 31.9 |
| `stranger/sdcard_sd-r5/sd_cmd_host.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 42.7 |
| `stranger/seven_segment-r5/seg7.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 29.8 |
| `stranger/sle44xx/sle44xx_cmd.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 33.7 |
| `stranger/st7735-r4/st7735_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 35.3 |
| `stranger/swim/swim_entry.pasm` | defaults | **NOT CERTIFIED** | PASS | 6 | 0 | FAILED | 401.2 |
| `stranger/t55xx-r5/carrier.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 22.8 |
| `stranger/tdm_audio-r5/tdm_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 452.5 |
| `stranger/tdm_audio/tdm_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 31.4 |
| `stranger/tlc5620-r5/tlc5620.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 37.8 |
| `stranger/tlc5620/tlc5620.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 37.4 |
| `stranger/uart-r5/uart_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 43.1 |
| `stranger/uart/uart_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 45.0 |
| `stranger/usb_power_delivery/pd_bmc.pasm` | defaults | **NOT CERTIFIED** | UNKNOWN | - | 12 | PASSED | 2387.2 |
| `stranger/usb_power_delivery-r5/bmc.pasm` | defaults | **NOT CERTIFIED** | UNKNOWN | - | 11 | PASSED | 2383.4 |
| `stranger/xy2-100-r5/xy2.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 38.1 |
| `stranger/xy2-100/xy2_tx.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 36.6 |
| `sw/programs/added/spi_master_mode1.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 38.3 |
| `sw/programs/added/spi_master_mode2.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 31.5 |
| `sw/programs/added/spi_master_mode3.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 31.5 |
| `sw/programs/dac.pasm` | autopull at 16 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 31.3 |
| `sw/programs/dshot.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 31.8 |
| `sw/programs/i2s.pasm` | autopull at 16 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 31.1 |
| `sw/programs/irda_tx.pasm` | Y = 0 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 38.5 |
| `sw/programs/irda_tx_min.pasm` | PULL_THRESH 9 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 36.7 |
| `sw/programs/pdm_mic.pasm` | autopush at 16 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 18.5 |
| `sw/programs/prbs_tx.pasm` | CRC_IN | **CERTIFIED** | PASS | 6 | 0 | PASSED | 29.9 |
| `sw/programs/proposed/uart_tx_8n2.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 49.3 |
| `sw/programs/reflex.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 26.8 |
| `sw/programs/sd_cmd.pasm` | CRC_OUT | **CERTIFIED** | PASS | 6 | 0 | PASSED | 40.5 |
| `sw/programs/spi_fast.pasm` | autopull at 16 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 32.3 |
| `sw/programs/spi_master.pasm` | autopull at 8, autopush at 8 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 33.2 |
| `sw/programs/uart_tx.pasm` | X = 7 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 43.6 |
| `sw/programs/uart_tx_min.pasm` | PULL_THRESH 8 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 41.8 |
| `sw/programs/vga_pixels.pasm` | PULL_THRESH 15 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 151.2 |
| `sw/programs/vga_plasma.pasm` | defaults | **CERTIFIED** | PASS | 6 | 0 | PASSED | 260.3 |
| `sw/programs/vga_sync.pasm` | autopull at 16, X = 14, Y = 136, CRC = 478 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 42.1 |
| `sw/programs/ws2812.pasm` | autopull at 8 | **CERTIFIED** | PASS | 6 | 0 | PASSED | 35.8 |
| `sw/tests/timing_ce/not_holes/r10_x9.pasm` | defaults | **CERTIFIED** | PASS | 96 | 2 | PASSED | 883.5 |
| `sw/tests/timing_ce/r6_m4.pasm` | defaults | **CERTIFIED** | PASS | 96 | 8 | PASSED | 1221.1 |

k is in half clocks. "Helpers dropped" counts helper invariants dropped (they are asserted, never assumed).
Solver seconds exclude Yosys. Certified proofs took 16 to 1,221 solver seconds (median 37; 53 of 67 between 25 and 50).

## Pilots (not verdicts)

Run on the Mac before the rule was committed, disclosed in the rule: `uart_tx` (PASS, k = 6), `r6_m4`
(PASS, k = 96) and the `leak_tx` control (FAIL). The counted run agrees on all three.

## What this supports

Every accepted program under `sw/` now has, besides the tool's pass, a solver proof on the chip's RTL
and for all data that data cannot move any of its pin changes to another half clock, derived with no
hand-written job. Across the whole repository, 67 of 77 accepted programs have one and 10 have none (no
counterexample). The tool alone is therefore not the last word: `python3 -m pemu.timing --certify` reports
a pass only with a proof. Limits: [the rule's list](../formal/certify/RULES-2026-12-16.md#limits)
(one pin map and CLKDIV 0 per certificate, RTL pads, one engine at a time).
