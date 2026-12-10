# Extra sign-off checks on the lock layout

These checks re-read the routed layout of gds run 48342849016 (lock commit
05ab685). They change no cell, wire or netlist. Inputs (netlist, SPEF, SDF,
ODB, sha256 in the run logs) come from that run's `GDS_logs` artifact. Liberty
and cell models are from IHP-Open-PDK commit e73adb40, the one that run used.

## 1. Timed gate-level simulation at 66 MHz (15.15 ns)

Source: workflow `gl-timed.yaml`, run 48442610619, commit 2665e2e1. Inputs:
`gds_run_id=48342849016`, `clk_ns=15.15`, corners typ/slow/fast, 12 shards
per corner. The simulator is Icarus 12. It applies each cell's IOPATH delays
from the layout's SDF for the corner. It does not apply wire delays and runs
no setup/hold checks. Those come from section 2.

| corner | pass | fail | no result |
|---|---:|---:|---:|
| typ | 181 / 181 | 0 | 0 |
| slow | 181 / 181 | 0 | 0 |
| fast | 181 / 181 | 0 | 0 |

Three long BERT tests were left out (`test_bert_long_run`,
`test_bert_jitter`, `test_bert_frequency_offset`). With gate delays each would
take hours. They pass on the RTL.

## 2. Static timing under our own constraints

Source: `signoff-extra.yaml`, run 48443093657 (commit e5325367, which calls
the workflow on this branch). The tool is OpenSTA in the LibreLane 3.1.0rc1
container. The constraints are in `signoff/chronium_signoff.sdc`:

- The pad delay is either 4 ns each way (the template) or 5 ns each way
  ("tt10": Tiny Tapeout's estimate of about 10 ns round trip).
- The clock duty cycle is 45, 50 or 55 %.
- Hold uses a minimum input delay of 0. This means the host may change an
  input exactly at the clock edge.

Worst slack in ns over all paths. Setup is shown for each pad scenario and
duty cycle.

| corner | clock | setup, template 45/50/55 % | setup, tt10 45/50/55 % | hold (all) | hold, inputs | hold, outputs |
|---|---|---|---|---:|---:|---:|
| slow (1.08 V, 125 C) | 66 MHz | 0.616 / 0.616 / 0.000 | 0.616 / **-0.026** / **-0.783** | -1.372 | -1.372 | 1.560 |
| typ (1.20 V, 25 C) | 66 MHz | 2.553 / 1.795 / 1.038 | 1.553 / 0.795 / 0.038 | -0.998 | -0.998 | 0.924 |
| fast (1.32 V, -40 C) | 66 MHz | 3.025 / 2.268 / 1.510 | 2.025 / 1.268 / 0.510 | -0.784 | -0.784 | 0.558 |
| slow | 50 MHz | 4.183 / 3.183 / 2.183 | 3.399 / 2.399 / 1.399 | -1.372 | -1.372 | 1.560 |
| typ | 50 MHz | 5.220 / 4.220 / 3.220 | 4.220 / 3.220 / 2.220 | -0.998 | -0.998 | 0.924 |
| fast | 50 MHz | 5.693 / 4.693 / 3.693 | 4.693 / 3.693 / 2.693 | -0.784 | -0.784 | 0.558 |

What this shows:

- **50 MHz:** every setup case passes. The worst is +1.399 ns (slow corner,
  tt10 pads, 55 % duty).
- **66 MHz, slow corner:** setup fails in two cases, both with 5 ns pads:
  -0.026 ns at 50 % duty and -0.783 ns at 55 % duty. The failing paths go to
  the output pads from falling-edge flip-flops (column `pad_out_fall` in the
  run's table). These paths get only the low phase of the clock. With the
  template's 4 ns pads, the 66 MHz slow corner has 0.000 to 0.616 ns of slack.
- **Hold on inputs is negative at every corner** (-0.78 to -1.37 ns) under the
  "input may change at the clock edge" assumption. Hold on outputs is
  positive. On the board this matters only if the host drives `ui_in` or
  `uio_in` on the same clock edge the chip samples them. Change inputs away
  from the active clock edge.

The tables of clock-to-pad delay per pin are in the run's `signoff-table`
artifact.

## 3. Static IR drop

Source: the same run 48443093657, job `irdrop`. The tool is OpenROAD
`analyze_power_grid` on the final ODB. Supply is 1.08 V with the slow-corner
liberty. Activity comes either from a timed gate-level VCD of
`power_eth_loopback` (100 us window, slow SDF; the test passed) or from the
tool's default (vectorless) activity.

Voltage sources: `signoff/irdrop.tcl` puts one 4 um source at the top end of
each Metal4 strap pin. The run log shows that these are real sources: "VSRC
VPWR: 26 sources at strap tops" and the same for VGND. The source files are
`vsrc_top_*.loc` (26 lines each, VPWR at 1.08 V, VGND at 0 V). PSM read them
("PSM-0015 Reading location of sources") and found every shape connected
("PSM-0040"). The layout flow's own IR step puts an ideal source on every
strap node at 1.20 V. That model is also shown below, for comparison.

| activity | power | sources | worst drop VPWR | worst rise VGND | average (VPWR) |
|---|---:|---|---:|---:|---:|
| VCD (`power_eth_loopback`) | 14.7 mW | strap tops (26 per net) | 10.9 mV (1.01 %) | 10.8 mV (1.00 %) | 5.7 mV |
| vectorless | 14.2 mW | strap tops | 9.6 mV (0.89 %) | 9.6 mV (0.89 %) | 5.2 mV |
| VCD | 14.7 mW | every strap node (flow's model) | 0.45 mV (0.04 %) | 0.42 mV | 0.07 mV |
| flow's own report (1.20 V, default activity) | | every strap node | 0.40 mV | 0.37 mV | 0.06 mV |

Even with the worst-case source placement, the total drop is about 1 % of the
supply. The "strap tops" model is our guess at how the Tiny Tapeout grid feeds
the tile. It is not the real top-level layout.

## Cross-check on the owner's PC

The same STA and IR job was also run on the owner's self-hosted runner
(private repo, run 48458627445). It used the same inputs (same sha256), the
same LibreLane container and ubuntu:24.04 with Icarus 12.0-2build2. Its STA
tables and IR numbers match the GitHub run digit for digit. That run was on the
owner's self-hosted runner in a private repo; logs are available on request.
