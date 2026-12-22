# Extra sign-off checks on the lock layout

These checks re-read the routed layout of gds run 48342849016 (lock commit
05ab685). They change no cell, wire or netlist. Inputs (netlist, SPEF, SDF,
ODB, sha256 in the run logs) come from that run's `GDS_logs` artifact. Liberty
and cell models are from IHP-Open-PDK commit e73adb40, the one that run used.

## Clock

Run Chronium at **50 MHz**. That is the design clock, and firmware and docs assume it. Speed rests on static timing under our own constraints ([sign-off checks](#2-static-timing-under-our-own-constraints), [48443093657](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) (commit `e5325367`)).

At 50 MHz every setup check passes under our own timing constraints. The worst slack is +1.399 ns over every corner, pad delay and duty cycle. [What misses above 50 MHz](verification.md#4-known-limits)

The competition FAQ says "Tiny Tapeout has confirmed 60 MHz is OK" ([FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/)). The layout passes the template STA at 66 MHz (generic I/O constraints, one RC corner), setup +0.617 ns slow.

- **Gate-level simulation** passes at 50, 60 and 66 MHz on all three corners. Those runs use cell delays from the sign-off SDF, with no wire delays and no setup or hold checks. One further run added wire delays and setup and hold checks, at 50 MHz and the typical corner only, and 181 of 181 tests passed. The SRAM macros are untimed in these runs; one later check timed them with my own model, and one chip test failed there ([test/silicon-checks/](../test/silicon-checks/README.md)). So gate-level simulation shows the logic is right with those delays, not that the layout meets a clock speed.
- **Inputs.** Hold slack is negative (-1.37 ns slow) if an input changes right at the clock edge. Every `ui_in` and `uio_in` pin enters a two-flop synchroniser, so this only moves a change by one clock ([what it means](#what-the-negative-input-hold-means)).
- **Reset.** `rst_n` is not synchronised. A release near a clock edge can free some flip-flops one clock before others. Reading the RTL says that is harmless. A simulation released reset at every 0.1 ns step of the 20 ns clock, and 200 of 200 came up correctly on the RTL and on the timed gates ([`test/test_reset_release.py`](../test/test_reset_release.py), [record](verification.md)). Simulation cannot show metastability.
- **Power.** About 13 mW at 50 MHz, estimated from gate-level activity ([power](power.md)). The flow's own estimate without activity, at 66 MHz, is 17.9 mW typical and 22.3 mW at the fast corner.
- **IR drop.** The worst drop is 10.9 mV (1.01%) at 1.08 V with the Ethernet loopback workload, and 9.6 mV without it. The model has 26 voltage sources per net at the strap tops.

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

- **50 MHz:** every setup case passes. The TT demo board can supply 50 MHz (confirmed by the Tiny Tapeout team, Dec 2026). The worst is +1.399 ns (slow corner,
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

### 60 MHz (local run)

The competition FAQ says Tiny Tapeout has confirmed 60 MHz is OK. The demo
board's clock is set by the user, up to about 66 MHz
([clock spec](https://tinytapeout.com/specs/clock/)); Chronium asks for 50 MHz.
The same constraints were also run at 16.667 ns. This run was local, not in CI: the same LibreLane
3.1.0rc1 container (arm64), the `signoff-inputs` artifact of run 48443093657
and `signoff/sta_periods.tcl`. Its 66 MHz rows equal the CI run's digit for
digit. All rows are in `signoff/sta-60mhz-local.txt`.

| corner | clock | setup, template 45/50/55 % | setup, tt10 45/50/55 % |
|---|---|---|---|
| slow | 60 MHz | 2.133 / 1.516 / 0.683 | 1.566 / 0.733 / **-0.101** |
| typ | 60 MHz | 3.387 / 2.554 / 1.720 | 2.387 / 1.554 / 0.720 |
| fast | 60 MHz | 3.860 / 3.026 / 2.193 | 2.860 / 2.026 / 1.193 |

At 60 MHz every case passes except one: 5 ns pads with the clock high for
55 % of the period, at the slow corner. That case misses by 0.101 ns, again on a
falling-edge-to-pad path. With a 50 % duty cycle the worst case is +0.733 ns.

### What the negative input hold means

Hold does not depend on the clock period. The worst input hold slack is the same
at 50, 60 and 66 MHz. Per port, at the slow corner, every `ui_in` and `uio_in`
pin is between -1.10 and -1.37 ns, and `rst_n` is -0.92 ns
(`signoff/sta-60mhz-local.txt`). The cause is clock insertion delay. The clock
reaches the flip-flops about 1.35 ns after the `clk` pin, but an input reaches
its first flip-flop in about 0.2 ns. If an input changes within about 1.4 ns
after a rising clock edge at the tile, that flip-flop may capture the new value
on this edge instead of the next one.

From the RTL, this is harmless for every data input. Each `ui_in` and `uio_in`
bit goes first into a two-flop synchroniser and nowhere else (`sync1`/`sync2`,
src/pe_core.v:487-488; the host SPI pins `cs_s`, `sck_meta`, `mosi_s`,
src/pe_spi.v:106-109). The only other use is the `ui_in[7]` strap, which is
read only while reset is held (src/pe_core.v:460). An input that is asynchronous to the
clock already has one clock of uncertainty, and the second flop absorbs
metastability. A hold miss on the first flop moves the change one clock
earlier, inside that same uncertainty. On the demo board the RP2350 drives
these pins from software or PIO, not in step with the project clock, so the
firmware already treats them as asynchronous.

`rst_n` is not synchronised: it is a synchronous reset into every flip-flop.
If it is released within about 1 ns of a clock edge, some flip-flops can leave
reset one clock before others. The same holds for any release that is not
aligned to the clock, whatever the hold slack. After reset the engines are
stopped (`ctrl` and `ctrl2` reset to 0, src/pe_core.v:472-473; the engines
run on `ctrl[0]`, `ctrl[1]` and `ctrl2`, src/pe_core.v:288,332,376). The SPI slave stays idle while CS_N is high,
and the outputs hold their reset values. So a one-clock split release should
not change any state. This comes from reading the RTL. A later simulation,
`test/test_reset_release.py`, released reset at every 0.1 ns step of the
20 ns clock: 200 of 200 came up correctly on the RTL and on the timed gates
(run [48646348452](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48646348452)). Simulation cannot show metastability.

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

## Cross-check on my PC

The same STA and IR job was also run on my self-hosted runner
(private repo, run 48458627445). It used the same inputs (same sha256), the
same LibreLane container and ubuntu:24.04 with Icarus 12.0-2build2. Its STA
tables and IR numbers match the GitHub run digit for digit. That run was on
my self-hosted runner in a private repo; logs are available on request.
