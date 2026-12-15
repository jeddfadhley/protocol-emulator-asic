# v5-final RTL coverage

## Lock commit

Measured on the lock commit `05ab6850b6dcfddf8e9023e090f508e95d65de35` by `coverage` run [48424182566](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48424182566) ([coverage.yaml](../../.github/workflows/coverage.yaml): `test/coverage/run.sh`, Verilator 5.052 built from its release tag). All 225 cases pass: 37 core, 184 chip, and 4 fresh-process SRAM start-up runs.

| Source file | Physical lines | Line points | Branch arms | Toggle directions |
|---|---:|---:|---:|---:|
| pe_core.v | 123 / 123 | 44 / 44 | 80 / 80 | 4,508 / 4,602 |
| pe_dma.v | 26 / 26 | 9 / 9 | 12 / 12 | 818 / 904 |
| pe_engine.v | 437 / 441 | 108 / 110 | 150 / 150 | 3,310 / 3,330 |
| pe_fifo.v | 16 / 16 | 4 / 4 | 8 / 8 | 216 / 216 |
| pe_line.v | 120 / 120 | 16 / 16 | 54 / 54 | 562 / 616 |
| pe_mac.v | 194 / 194 | 53 / 53 | 54 / 54 | 908 / 926 |
| pe_spi.v | 48 / 48 | 6 / 6 | 22 / 22 | 222 / 222 |
| pe_sram.v | 21 / 21 | 16 / 16 | 19 / 20 | 305 / 370 |
| project.v | — | — | — | 423 / 424 |
| **Total** | **985 / 989 (99.6%)** | **256 / 258** | **399 / 400 (99.75%)** | **11,272 / 11,610 (97.09%)** |

The uncovered lines and branch arm are the same as in the table below: pe_engine.v 119–121 (dead CRC helper), 723 (unreachable opcode arm), and the pe_sram.v 137 hold arm. The 338 uncovered toggle directions are listed in the run's `zeros.txt` artifact. They have not been classified one by one against [holes.tsv](holes.tsv), which describes the earlier measurement below.

## Earlier measurement (`65634bd`)

The sections below describe the measurement that closed the missing tests. It ran on `65634bd`, before the pad-retention fix `4daffae`.

Baseline revision `65634bd2c4ec5850bc263640696df5f0a6b53f34` on `gpt-cov2` matched `origin/v5-final`. Both runs used Verilator 5.052, cocotb 2.0.1 and the two RTL tops selected by `test/Makefile`. The core suite used seeds 1–150 × 3,000 random clocks, plus its bring-up and directed tests. The chip suite drove the physical SPI and GPIO ports, including the optional complete VGA frame. The three pre-existing out-of-spec SPI tests use cocotb's expected-failure verdict. The separate long-lockstep sharding, stranger protocol-attempt campaign, FPGA port and gate-level builds are outside this measurement.

### Results

All 205 baseline Verilator cases passed (31 core, 174 chip). The full rerun passed 33 core and 176 chip cases, followed by four passing fresh-process SRAM runs, for **213/213**. The Icarus 12.0 four-state SRAM check also passed. No new chip bug was observed.

Each cell gives baseline hits → final hits / instrumented total. A dash means the file has zero counters of that type.

| Source file | Physical lines | Line points | Branch arms | Toggle directions |
|---|---:|---:|---:|---:|
| RM_IHPSG13_1P_1024x16_c2_bm_bist.v | — | — | — | — |
| RM_IHPSG13_1P_512x16_c2_bm_bist.v | — | — | — | — |
| pe_core.v | 124 → 124 / 124 | 43 → 43 / 43 | 78 → 78 / 78 | 4,316 → 4,414 / 4,474 |
| pe_dma.v | 26 → 26 / 26 | 9 → 9 / 9 | 12 → 12 / 12 | 818 → 818 / 904 |
| pe_engine.v | 437 → 437 / 441 | 108 → 108 / 110 | 150 → 150 / 150 | 3,294 → 3,310 / 3,330 |
| pe_fifo.v | 16 → 16 / 16 | 4 → 4 / 4 | 8 → 8 / 8 | 216 → 216 / 216 |
| pe_line.v | 120 → 120 / 120 | 16 → 16 / 16 | 54 → 54 / 54 | 562 → 562 / 616 |
| pe_mac.v | 194 → 194 / 194 | 53 → 53 / 53 | 53 → 54 / 54 | 908 → 908 / 926 |
| pe_spi.v | 48 → 48 / 48 | 6 → 6 / 6 | 22 → 22 / 22 | 222 → 222 / 222 |
| pe_sram.v | 7 → 21 / 21 | 8 → 16 / 16 | 5 → 19 / 20 | 241 → 305 / 370 |
| project.v | — | — | — | 393 → 423 / 424 |
| **Total** | **972 → 986 / 990** | **247 → 255 / 257** | **382 → 397 / 398** | **10,970 → 11,178 / 11,482** |

The 209-case core and chip rerun alone reached **972/990**, **247/257**, **383/398** and **11,114/11,482** in table order. It covered MAC saturation and added 144 toggle directions across the host decode and engine divider. The four startup invocations added the 14 physical lines, 8 line points, 14 branch arms and 64 toggle directions in the simulation RAM initializer. Every baseline hit was retained.

## Uncovered lines and signals

The baseline had 538 zero native counters (10 line points, 16 branch arms and 512 toggle directions). The new tests hit all 231 classified as missing tests. The 307 remaining zeros comprise 2 line points, 1 branch arm and 304 toggle directions.

| Uncovered physical lines before | Judgement | After |
|---|---|---|
| pe_engine.v 119–121 | Dead code in the simulated datapath. Only a formal assertion calls the legacy CRC helper. | Uncovered |
| pe_engine.v 723 | Unreachable. The preceding arms cover all eight three-bit opcode values. | Uncovered |
| pe_sram.v 116, 118–128, 131–132 | Missing test. The baseline always selected the default startup mode. | All covered |

The sole remaining branch arm is the implicit hold at pe_sram.v 137 for an instruction RAM. It requires both we and re low, while all three instruction RAMs wire re high. The packet RAM hits that arm. Of the remaining toggle directions, 303 are unreachable in the measured configuration, including constant padding and falling transitions of h, which is written only in a single time-zero initializer. The other direction belongs to the unused top-level ena input, held high during powered operation.

[The gap inventory](holes.tsv) lists every baseline zero by source file, specialization, line, column, arm or signal, inclusive bit positions, missed directions, final status, judgement and evidence. A blank bit field denotes a scalar. For a given bit, any direction absent from all its rows was already hit at baseline. The rows expand to exactly the 538 verified native zero counters.

[The counter database](counts.tsv.gz) contains all 12,137 native source points and both hit counts. Both snapshots matched Verilator’s own `verilator_coverage --write` merge at every point. [The run manifest](runs.tsv) records the xUnit outcomes and SHA-256 hashes for each database and xUnit file. Startup filters select one test for each simulator invocation.

## Measurement

Verilator compiled the CI sources with `--coverage-line --coverage-toggle` and the Makefile's usual timing, VPI, optimization and zero-initialization settings. Each simulation ran sequentially in a private TMPDIR. The cocotb seed and Verilator seed were both 1. Standard runs used the bench's default zero SRAM fill.

A hit is a native counter greater than zero. The merge sums identical source counters across core and chip. Identity includes source file, module specialization, line, column, coverage type, name and source span. Verilator combines equivalent instances, so a hit in one engine covers that source point. The 512- and 1,024-word memories have separate native pages, as do the registered and combinational host decoders.

* **Physical lines** count distinct source lines in line/branch counter spans. A nonzero counter covering a line hits the line. A counter with an empty span uses its anchor line.
* **Line points** count native `v_line` counters, including case items and procedural blocks.
* **Branch arms** count native `v_branch` counters, including the two sides of instrumented conditional expressions. An executed physical line can still have a missed arm.
* **Toggle directions** count independent `0→1` and `1→0` counters for each instrumented bit. A transition from a simulator's initial zero to a constant one can hit the rising counter.

Denominators cover the elaborated RTL. Both `RM_IHPSG13_1P_*_c2_bm_bist.v` files declare synthesis black boxes. The RTL tops use the behavioral array in `pe_sram.v`. The formal properties, FPGA RAM body, synthesis macro instances, and uninstrumented declarations have no counters. The wrapper `project.v` has toggle points only. For SRAM, the instrumented signals are clk, we, re, addr, wdata, rdata, q and h. The startup tests check the unpacked memory contents directly.

## Directed tests

| Test | Stimulus and checks |
|---|---|
| `test_mac_inc_saturates_at_ram_end` | Issue two INC commands to packet RAM word 1023 starting at 0xfffe, then RD and MGET. Compare the core and MAC with the model every clock, check 0xffff in RAM and the result register, and check the sentinel words at 1022 and 0. |
| `test_max_divider_and_wait_timeout` | Run engine 0 at CLKDIV=0xffff while engine 1 waits on an unset flag with TIMEOUT=0xffff. Compare counter, PC, sticky flag and register state against the model at 32,768 clocks and immediately around clock 65,536. Check execution of the trapped-to instruction on the following clock. |
| `test_spi_write_burst_wraps_into_imem` | Keep CS asserted across 0x7b–0x7f into instruction RAM. Read back the read-only and unused addresses, then execute both wrapped writes and check X and Y against the model. |
| `test_spi_ignored_banked_writes` | Write global read-only registers and extension holes on all three engines through SPI. Check underlying register values, FIFO levels and banked readbacks against the model. |
| `test_seeded_sram_powerup` | In fresh processes, check all 2,560 SRAM words and four output registers against a software FNV-1a/xorshift32 oracle before any bench fill or clock. Seeds −1782681270 and 2112928764 select the zero-hash guard for u_imem0 and u_pram respectively. Seed 1153372850 ends the packet RAM generator at 0xffffffff. |
| `test_unknown_sram_powerup` | Start with `+pemu_meminit_x`, write across packet RAM address 1023 to 0, and compare host pre-read/load readbacks against the model. The separate four-state Icarus check inspects every initial memory word and q for X before those writes. |

## Reproduction

With the simulator, C++ compiler and `test/requirements.txt` available, run the following from the repository root.

```sh
test/coverage/run.sh
```

The script prints its private output directory and retains each coverage database, xUnit file and log. For the baseline, copy `test/coverage/run.sh` and `test/coverage/points.py` into `test/coverage/` in a checkout of the baseline revision and run the same command. For an independent native merge and inspection of the zero counters, use the output directory printed by the script.

```sh
verilator_coverage --write merged.dat "$run_dir"/*.dat
python3 test/coverage/points.py merged.dat
python3 test/coverage/points.py --zeros merged.dat
```

To repeat the supplementary X check with Icarus, use a fresh build and its own scratch directory.

```sh
cd test
export TMPDIR="$(mktemp -d)"
COMPILE_ARGS=-DNO_DUMP make SIM=icarus TB=core SIM_BUILD="$TMPDIR/iv" \
    COCOTB_RESULTS_FILE="$TMPDIR/x.xml" COCOTB_PLUSARGS=+pemu_meminit_x \
    COCOTB_TEST_MODULES=test_sram_powerup COCOTB_TEST_FILTER=test_unknown_sram_powerup
```
