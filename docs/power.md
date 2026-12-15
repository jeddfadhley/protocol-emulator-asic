# Power

Estimated power of the Chronium tile from gate-level simulation of the routed layout, at the typical corner (1.20 V, 25 C) and a 50 MHz clock. Source: workflow run 48387097837 (commit `b797f7de`, branch `power-report`, where `.github/workflows/power.yaml` runs under the workflow name `gl-timed`; artifacts `power-table` and `power-<workload>`), on the layout of gds run 48342849016 (lock-candidate 05ab6850).

| workload (window) | total mW | internal | switching | leakage | SRAM macros | clock tree |
|---|---:|---:|---:|---:|---:|---:|
| idle after reset, engines stopped (100 µs) | 12.99 | 11.24 | 1.73 | 0.031 | 2.94 | 3.53 |
| UART TX 115200 on engine 0, fed by DMA (300 µs) | 13.13 | 11.32 | 1.78 | 0.031 | 2.94 | 3.53 |
| VGA on engines 0+1, WS2812 on engine 2 (200 µs) | 13.62 | 11.57 | 2.02 | 0.031 | 2.95 | 3.53 |
| Ethernet loopback, engine 0 to engine 1 (100 µs) | 14.18 | 11.76 | 2.39 | 0.031 | 2.96 | 3.53 |

## Where it goes

About 13 mW is spent whatever the chip does:

- Flip-flops: 6.5 mW, almost all internal power of their clock pins. The design has no clock gating.
- Clock tree: 3.5 mW (buffers and wires).
- Instruction SRAMs: 0.98 mW each, three of them. Each one reads on every clock, also when its engine is stopped: `A_MEN` is tied high (src/pe_sram.v:70-84) and in these runs the read enable is high on every clock. A read costs 19.57 pJ in the macro's typ liberty (`A_CLK` internal power for `A_MEN & !A_WEN & A_REN`). 19.57 pJ × 50 MHz = 0.98 mW.
- The packet RAM (1024x16) uses about 5 µW at idle and only draws power when it is accessed.

Running workloads add 0.1 to 1.2 mW on top, mostly combinational switching. Leakage is 0.03 mW.

## Method

1. Inputs from gds run 48342849016: the final netlist (`final/nl`), the parasitics (`final/spef/nom`) and the typ delays (`final/sdf/nom_typ_1p20V_25C`). The IHP sg13cmos5l standard-cell Verilog models and the `sg13cmos5l_stdcell_typ_1p20V_25C.lib` liberty come from IHP-Open-PDK e73adb40, the commit that run used.
2. Timed gate-level simulation in Icarus with the typ SDF (`test/power.mk`, `test/power_test.py`, `test/tb_power.v`). The host sets each workload up over SPI and then stays quiet. A VCD of every net and cell pin is recorded over the window shown in the table.
3. OpenSTA `report_power` in the LibreLane 3.1.0rc1 container (the version the layout used). It reads the stdcell typ liberty, the SRAM macros' typ liberty (`macro/*/*_typ_1p20V_25C.lib`), the netlist, the SPEF and the VCD (`read_vcd`). All 120,702 pins got activity from the VCD; none was left to default activity. The clock is defined at 20 ns and propagated.

## How the SRAMs are counted

The "SRAM macros" column is OpenSTA's Macro group: the four IHP RM_IHPSG13 macros, with the internal power tables from their liberty. These tables depend on the enable state (`when` on `A_MEN`/`A_WEN`/`A_REN`). Their leakage is 99 nW per 512x16 and 198 nW for the 1024x16. These are the vendor library's numbers. They are not checked against silicon, and they do not split the core supply from the array supply (`VDDARRAY`).

## Limits

- This is an estimate from liberty tables and extracted RC. It is not a measurement. The Tiny Tapeout I/O pads and the shared chip infrastructure are not included.
- The windows are short (100-300 µs). The idle-dominated split makes the totals insensitive to window length; the VGA window starts in the frame's first lines, which are mostly blank.
- Power scales with the clock. At 66 MHz, the sign-off clock of the layout flow, the flow's own vectorless estimate is 17.9 mW at the typical corner (stapostpnr `nom_typ_1p20V_25C/power.rpt` in the same gds run), close to 13 mW × 66/50 = 17.2 mW. The same run gives 22.3 mW at the fast corner (`nom_fast_1p32V_m40C`, 1.32 V, −40 °C) and 14.2 mW at the slow corner (`nom_slow_1p08V_125C`).
- IR drop, static, on the final layout (OpenROAD `analyze_power_grid`, 1.08 V, slow-corner liberty, signoff-extra run 48443093657, commit `e5325367`): with 26 voltage sources per net at the top ends of the Metal4 straps, the worst drop is 10.9 mV (1.01%) with the `power_eth_loopback` activity and 9.6 mV (0.89%) with default activity. Where the Tiny Tapeout grid really feeds the tile is a model, not the real top-level layout ([signoff-extra.md](signoff-extra.md#3-static-ir-drop)).
- The SDF's four SRAM macro entries are left out of the simulation. Icarus cannot parse their bus-bit IOPATHs, and the macro models are untimed. All standard cells are annotated.
