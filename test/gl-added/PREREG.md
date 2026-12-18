# Pre-registration: the five added programs on the signed-off gate-level netlist

Written 2026-12-18 before any counted run. Results go in `RESULTS.md` next to
this file; nothing here is edited after the runs start (a deviation is
reported in RESULTS.md, not fixed here). Simulation only. No RTL change, no
harness change, no firmware change.

## Question

`docs/new-protocols.md` says of the five programs added on 15 Dec (commit
66f057a3) that "none of the five ran in the gate-level runs". Do they behave
on the signed-off routed netlist, with cell delays, exactly as on the RTL and
the Python model, clock for clock?

## Programs (sw/programs/added/, unchanged)

1. `spi_master_mode1.pasm` - SPI controller, mode 1
2. `spi_master_mode2.pasm` - SPI controller, mode 2
3. `spi_master_mode3.pasm` - SPI controller, mode 3
4. `spi_device_modes.pasm` - SPI device, any mode
5. `i2c_target.pasm` - I2C target, 7-bit address

## Jobs (stimulus)

The jobs already exist in `test/gl_programs.py` (`jobs()`), because
`sw/pemu/scenarios.py` appends `scenarios_brief.BRIEF_SCENARIOS` to
`SCENARIOS`. Each job is the scenario as written in
`sw/pemu/scenarios_brief.py`, with its own device or controller model and its
own assertions, including the sigrok decodes inside the scenario:

| job | programs it loads | stimulus (from the scenario) |
|---|---|---|
| `spi_master_mode1` | mode1 | 8 bytes each way at CLKDIV 0, 1, 3, and CLKDIV 3 with a device 12 clocks late |
| `spi_master_mode2` | mode2 | as above, mode 2 |
| `spi_master_mode3` | mode3 | as above, mode 3 |
| `spi_master_mode_limit` | mode1, mode3 | CLKDIV 1, device 2 clocks late (read right) and 7 clocks late (read one bit late, as the header says) |
| `spi_device_modes` | spi_device_modes | all 4 modes at SCK = clk/32 and clk/16, two 2-byte frames, replies from the TX FIFO then 0xFF |
| `i2c_target_100k` | i2c_target | 4 transactions at 100 kHz: write, pointer + repeated START + 3-byte read, a NAKed address, a read that runs the TX FIFO dry |
| `i2c_target_400k` | i2c_target | as above at 400 kHz |
| `i2c_target_host` | i2c_target | 400 kHz; a full RX FIFO NACKs the next byte |
| `uart_tx` | uart_tx (shipped) | control only: carries the harness self-test (below); not one of the five |

Memory init and seeds are the harness defaults (as in gl-programs run
48646348452). The scenarios are deterministic.

## Netlist and how it runs

- Workflow `.github/workflows/gl-programs.yaml`, unchanged, dispatched on
  branch `gl-added-programs` with `-f only="<the 9 jobs>" -f shards=9
  -f reset_sweep=false`, GitHub-hosted ubuntu-24.04.
- Netlist and SDF: gds run **48342849016** (the signed-off lock run, commit
  05ab685, branch `lock-candidate`), its `GDS_logs` artifact
  (`final/nl/*.nl.v`, `final/sdf/*/*nom_<corner>_*.sdf`); cell models from
  the IHP PDK at that run's PDK commit. The workflow logs both sha256 sums.
- Cell delays from the SDF (`test/sdf.mk`, SRAM macro entries dropped), no
  wire delays, no setup/hold checks; 20 ns clock (50 MHz).
- Corners: **typ** (run 1, the same setting as the shipped programs' run
  48646348452), then **slow** and **fast** (runs 2 and 3, one after the other,
  because the workflow cancels a running run on the same ref).

## Pass criteria

Per job, read from the shard artifacts (`<job>.rtl.json`, `<job>.gl.json`) by
`test/gl-added/check.py`:

- C1 RTL lockstep: `match` true (every clock, output pins and enables equal
  the model; every host read equals the model), `crashed` null.
- C2 gate level: `match` true (every clock, the netlist's output pins and
  enables equal the model fed the recorded bus operations), `crashed` null
  (so every assertion of the scenario held on the gates, including its sigrok
  decodes).
- C3 gates vs RTL: `vs_rtl.match` true (the pin traces are identical, clock
  for clock, and of the same length).
- C4 clocks: gate-level `clocks_compared` equals RTL `clocks_compared`.
- C5 the shard's "SDF not fully read" check did not fire, and both cocotb
  result files pass.
- C6 harness self-test (shard holding `uart_tx`): one model pin flipped at
  clock 3000 is caught at clock 3000.

A program passes at a corner if every job that loads it passes C1-C5 and C6
holds. The five pass if all five pass at all three corners. Reported per
program: jobs, clocks compared, pin edges compared, host reads compared (RTL),
run ID.

As in the harness, MISO (`uo_out[7]`) is the host's read line and is not in
the compared pins; host reads are checked by the RTL lockstep and by each
scenario's assertions on the gates.

## Not counted

Before this file was written, one RTL-only run of job `spi_master_mode1` was
made locally (Icarus, macOS) to check that the harness runs an added program:
37,689 clocks compared, 96 reads, match. It is not counted.

## Limits

Cell delays only at one clock (50 MHz); wire delays and setup/hold rest on
static timing analysis, as for the shipped programs. The device and
controller models are the scenarios' own; this shows the gates do what the
RTL does with them, not that a real part would.
