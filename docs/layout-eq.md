# Layout read-back: the submitted GDS equals the RTL (cells by shape, functions from Liberty, SRAMs as black boxes)

This check reads the submitted GDS back into a netlist using only its shapes. It
then shows that this netlist equals the sign-off netlist, and proves that it
equals the RTL with the same formal flow that proves the sign-off netlist
(`formal/gates_eq.sh`). Two layout faults are planted, and each one must be caught.

- Script: [formal/layout_eq.py](../formal/layout_eq.py). Inputs: [formal/layout_eq_fetch.sh](../formal/layout_eq_fetch.sh).
- Workflow: [.github/workflows/layout-eq.yaml](../.github/workflows/layout-eq.yaml).
- Layout under test: the lock commit's `gds` run [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016)
  (commit `05ab685`). It reads `tt_submission/tt_um_jeddfadhley_protocol_emu.gds`
  (SHA256 `620bb361…93e3`), which is byte-identical to LibreLane's `final/gds`.
- Result: layout-eq run [48418705299](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299).

## Why LibreLane's LVS is not enough

The gds run does include an LVS step: Magic extracts a netlist and Netgen compares it
with `pnl.v`. Its report ends "Circuits match uniquely". That extraction does not read
the GDS, though:

- `67-magic-spiceextraction/config.json` sets `"MAGIC_EXT_USE_GDS": false`.
- `magic-spiceextraction.log` line 72 reads the routed **DEF**
  (`def read …/56-odb-cellfrequencytables/…def`), with the standard cells and SRAMs
  as LEF abstracts.
- `69-netgen-lvs/reports/lvs.netgen.rpt` lists 54 standard-cell types as
  "treated as black boxes, and their contents were not compared".

So LibreLane's LVS shows that the DEF's wiring matches the netlist. It does not show
that the GDS which gets manufactured has the same wiring, or that each placed cell
holds the library cell's shapes. Both gaps are closed here.

## What the check does

1. **Each cell is identified by its shapes.** Every cell placed in the top cell is
   fingerprinted with a SHA-256 hash. The hash covers every layer of the cell's whole
   subtree: its merged polygons, plus each text label and its position. The
   fingerprint is then looked up among all cells of the IHP PDK layouts at revision
   `e73adb40`: `sg13cmos5l_stdcell.gds`, and the two `sg13g2_sram` macros. The
   repository's `macro/*.gds` files are byte-identical to the PDK's copies. A cell
   fails if its shapes match no library cell, or if they match a library cell with a
   different name. Result: 94,829 instances of 58 library cell types (56 standard
   cells, 2 SRAM macros), and all 58 are shape-identical to the PDK cell of the same
   name ([cells.txt in the run artifact](#evidence)). The router's 282,663 via
   instances (7 `VIA_*` cells) may draw metal and via layers only. The top cell may
   draw metal, via, pin, label and boundary layers only, so the routing cannot add a
   transistor.
2. **Connectivity comes from the shapes.** KLayout (`klayout` 0.30.14, Python
   `LayoutVsSchematic`) extracts nets from Metal1–Metal5 and TopMetal1, the via cuts
   between them, the pin layers and the text labels. It reads the whole hierarchy,
   including the inside of every library cell. A cell's pins are its labelled metal,
   and the labels are part of the fingerprint in step 1. Routing that lands on
   unlabelled metal inside a cell would create an unnamed pin, and that fails the
   check.
3. **The extracted netlist is compared with the sign-off netlist.** KLayout's
   netlist comparer matches the extracted netlist against LibreLane's powered netlist
   `final/pnl/…pnl.v`, instance by instance and net by net, power nets included. The
   script also checks that `pnl.v` with its power pins removed equals the netlist that
   `gates-eq` proves (`tt_submission/…v` = `final/nl/…nl.v`), connection by connection
   (94,829 instances, 0 differ).
4. **The extracted netlist is proved equal to the RTL.** The extracted netlist is
   written out as Verilog, with power pins dropped. Each net takes its name from the
   sign-off net the comparer paired it with; unmatched nets get `gds_net_<id>`. This
   Verilog goes to `formal/gates_eq.sh` unchanged. That script is the sequential
   equivalence flow of the `gates-eq` run
   [48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294).
   Net names only suggest which state bits correspond. The proof then checks every
   paired bit's next-state function, so a wrong pairing fails rather than passes.

Two cases get special handling, on both sides alike, and both are reported in the log:

- **26 single-pin stub nets.** These are outputs of clock-tree dummy loads
  (`clkload*`). In the layout each output has a short piece of metal; in the netlist
  it is unconnected. A net that touches exactly one cell pin and no port is
  disconnected before the comparison.
- **`ena`.** No cell uses this port. The script checks that its label is present in
  the GDS, and leaves it out of the comparison.

## Results (lock layout, gds run 48342849016)

| Step | Result |
|---|---|
| Cell identity by shapes | 58/58 cell types, 94,829 instances, equal to the PDK |
| `pnl.v` minus power = `nl.v` (the netlist gates-eq proves) | 94,829 instances, 0 differ, ports equal |
| GDS-extracted netlist vs `pnl.v` | MATCH: 40,492/40,492 nets, 94,829/94,829 instances |
| `gates_eq.sh` on the GDS-extracted netlist | PASS: 24 output bits, 370 SRAM input pins, 2,412 next-state checks, 7 MAC checks; the same counts as gates-eq on `nl.v` |
| Planted: one via deleted | caught: comparer MISMATCH, then gates-eq NOT EQUIVALENT |
| Planted: one Metal2 short | caught: comparer MISMATCH, then gates-eq NOT EQUIVALENT |

The planted faults are chosen from the clean extraction and written as new GDS files.
The same check is then rerun on each file.

- **Deleted via.** The single Via2 cut at (710.400, 701.820) µm on net
  `u_spi.sck_s[0]` is removed, which leaves that net open. The comparer reports
  `u_spi.sck_s[0]` as mismatched. The proof then fails, and its witness names
  `u_spi.sck_history[0]`.
- **Drawn short.** A 0.6 × 0.6 µm Metal2 rectangle at (821.520, 698.040) µm bridges
  `u_spi.sck_history[0]` to `net20845` (a tie-high output). The comparer reports both
  nets as mismatched. The proof fails, and its witness again names
  `u_spi.sck_history[0]`.

## Limits

- Transistors are not extracted. Inside a cell, the check shows that the shapes are
  exactly the PDK's cell. Each cell's function is then taken from the PDK's Liberty
  model, as in gates-eq. It is not re-derived from transistors. The SRAM contents are
  black boxes in the proof, as in gates-eq.
- The netlist and proof are logical. Resistance, capacitance and timing are covered
  by sign-off STA and the timed gate-level simulation, not by this check. DRC and
  antenna are covered by the gds run's KLayout DRC and the precheck.
- Only the routing layers carry connectivity here. The power grid is compared as two
  nets (VPWR, VGND). A missing power via that still leaves the grid connected is not
  caught; IR drop is not analysed (see v5-layout-notes.md).

## Evidence

Artifact `layout-eq-clean` holds `run.log`, `cells.txt` (one line per cell type with
its fingerprint), `compare.txt`, `extracted.v`, `extracted.cir`, `reference.cir`,
`layout.lvsdb` (opens in KLayout's netlist browser), `planted.txt`, the two planted
GDS files and the gates-eq logs. Artifacts `layout-eq-planted-via` and
`layout-eq-planted-short` hold each fault's comparison and proof logs.

Reproduce: `gh workflow run layout-eq.yaml --ref layout-eq -f gds_run=48342849016`.
