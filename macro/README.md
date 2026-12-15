# IHP SRAM macros (v5)

Vendored, unmodified, from the IHP Open PDK, so the GDS flow hardens against a
fixed copy:

- Repository: <https://github.com/IHP-GmbH/IHP-Open-PDK>, commit
  `2bbec755dc67ca3db0261c3d6163e15735d66710` (the PDK the Tiny Tapeout cmos5l
  flow pins; `ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram` links to these files).
  The same files are byte-identical (same git blob hashes) at PDK commit
  `e73adb40`, which the signed-off GDS run 48222617918 used.
- Path: `ihp-sg13g2/libs.ref/sg13g2_sram/{gds,lef,lib,cdl,verilog}/`
- Licence: Apache License 2.0, `LICENSE-IHP-Open-PDK` (copied from the
  repository root at that commit)

| Directory | Macro | Size (µm) | Used for |
|---|---|---|---|
| `RM_IHPSG13_1P_512x16_c2_bm_bist/` | 512 x 16 | 236.8 x 191.34 | each engine's instruction memory |
| `RM_IHPSG13_1P_1024x16_c2_bm_bist/` | 1024 x 16 | 236.8 x 336.46 | the packet RAM |

Each directory has the layout (`.gds`), abstract (`.lef`), transistor netlist
for LVS (`.cdl`), timing at the three corners (`.lib`) and the simulation
model (`.v`). The 512x16 directory also has
`RM_IHPSG13_1P_core_behavioral_bm_bist.v`, the behavioural core both models
instantiate (simulate with `-DFUNCTIONAL`). The files were checked byte for
byte against the PDK at that commit; the 512x16 set is also the one
tt_um_loom vendored.

Synthesis never reads these models: `src/RM_IHPSG13_1P_*.v` are port-only
blackboxes, `src/config.json` (`MACROS`) brings in the layout, and
`src/pe_sram.v` instantiates the macros with their pins tied off.
