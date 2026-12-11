# Gate level with cell delays at a 66 MHz clock

The layout was built with a 15.151515 ns clock (66 MHz, `src/config.json`
`CLOCK_PERIOD`) and passes the Tiny Tapeout template's static timing there.
Our own, stricter constraints pass at 50 MHz and miss at 66 MHz
([signoff-extra.md](signoff-extra.md)), and 50 MHz is the run clock. This
page reports simulations of the routed netlist with a 15.15 ns clock and
the layout's own cell delays, at the slow corner (1.08 V, 125 C) and the
fast corner (1.32 V, -40 C).

**What these runs do and do not show.** They apply cell delays from the
sign-off SDF. The SRAM macros are untimed, wire (interconnect) delays are
not applied, and there are no setup/hold checks. A path that starts at a
memory therefore runs without the macro's clock-to-output delay, which
static timing does count. So a pass shows that the
logic gives the right pins with cell delays at each corner. It does not
show that the layout meets 66 MHz; that question belongs to static timing.

All numbers come from GitHub Actions run
[48445320927](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445320927)
(random programs) and run
[48419321349](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48419321349)
(chip tests), workflow `.github/workflows/gl-slow66.yaml` on branch
`gl-slow66`.

Run 48419321349 shows red. Its 24 chip-test shards and their merge job
passed (178 of 178 at both corners). The job that failed is `fuzz-merge`,
the random-program comparison: it compared each corner's pins with the
RTL's from the first sampled row, before reset, where the gates' pins are
not yet defined. The comparison now starts after each case's reset, and
the random programs were rerun green as 48445320927. The chip tests were
not rerun in that workflow; their green record at 66 MHz is `gl-timed`
run [48442610619](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619)
(181 of 181 at the slow, typical and fast corners, with a later test list
that has three more tests, `test_engine_corners_2` and
`test_pin_input_isolation` among them).

## What was simulated

- **Netlist and delays:** the final netlist and SDF files of gds run
  48342849016 (`lock-candidate`, commit `05ab6850b`). Icarus applies every
  cell's path delays. The SRAM macros' SDF entries are removed before Icarus
  reads the file (their bus-bit paths stopped annotation; `test/sdf.mk`).
  A job fails on any `SDF ERROR` or `SDF WARNING` line; there were none.
- **Clock:** 15.151515 ns (rounded to 15.152 ns, the simulator's 1 ps
  resolution).
- **Chip tests:** the 178 tests of every timed gate-level run (`test/test.py`
  without the three long BERT runs), through the SPI pins.
- **Random programs:** 200 cases from `test/fuzz_programs.py` (seeds 1-200):
  three random engine programs, random configuration, DMA, MAC, random host
  reads and writes, and random levels on every input pin, 2,080 clocks after
  setup. Everything, setup included, goes through the pins as SPI frames
  (`test/test_gl_fuzz.py`). The Python model (`sw/pemu/model.py`) is clocked
  with the same pin levels and the bus events those frames produce. Just
  before every clock edge the bench samples the pads and output enables, and
  MISO on each clock where a host samples it. Each output enable, each driven
  pin (pins 8-14 always, pins 0-7 while enabled) and each MISO sample must
  equal the model's. The same 200 cases also run on the RTL, and each corner's
  sampled pins are compared with the RTL's after each case's reset.

## Results

| Run | Slow corner | Fast corner |
|---|---|---|
| Chip tests (178) | 178 / 178 pass | 178 / 178 pass |
| Random programs (200 cases, 10,534,496 clocks each corner) | 200 / 200 match the model | 200 / 200 match the model |
| Driven pins equal to the RTL's, clock for clock | 200 / 200 | 200 / 200 |
| X on a pad or enable after reset | 0 samples | 0 samples |

Per corner the random programs checked 16,000 MISO samples and 82,401 pad
changes predicted by the model. The RTL run of the same cases also matched
the model in all 200.

## Limits

- Icarus does not run setup or hold checks: the PDK cells' timing checks are
  removed (`test/sdf.mk`) and wire delays (INTERCONNECT) are not applied. A
  pass shows the logic gives the right pins with the cell delays of each
  corner. Setup and hold margins come from the layout flow's static timing
  analysis.
- The SRAM macros run as their behavioural model, without timing.
- The pads (the Tiny Tapeout I/O ring) are outside this netlist.
- 1,128 clocks over the 200 cases had a pad bit that differs from the model's
  on a pin whose output enable was off, the same on the RTL and both corners.
  That value reaches no pin. `test/fuzz_programs.py` (Verilator) counted it as
  a mismatch (for example, seed 4 reported `pad_rise` on pin 1 while pin 1 was
  not driven: 41 of seeds 1-200 at 2,080 clocks). It now compares only driven
  pads, as this bench does, and seeds 1-200 pass. A pad bit flipped on purpose
  on a driven pin is still reported.

## 60 MHz and wire delays (11 December)

**60 MHz, three corners.** At 60 MHz with cell delays, 181 of 181 chip tests pass at each of the slow, typical and fast corners. The run is gl-timed [48647611197](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48647611197), on the sign-off netlist of gds run 48342849016.
It applies cell delays only, like the runs above, and leaves out the 3 long bit-error-rate tests.
The clock period is 16.667 ns, high for 8,333 ps and low for 8,334 ps, because the test bench needs a whole number of picoseconds for each half.
An earlier 60 MHz run (48622387691) failed at 0 ns in every test for that reason alone. The fix is in the test bench, not the RTL.

**Wire delays, typical corner, 50 MHz.** With wire delays and setup and hold checks added, 181 of 181 chip tests pass at the typical corner and 50 MHz. The simulator reported 507 timing violations. Every one falls while reset is asserted or on the first flip-flop of an input synchroniser. The run is gl-timed [48674232422](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422).
It adds the SDF's wire (interconnect) delays and turns on the flip-flops' setup and hold checks. The SRAM macros stay untimed.

| Class | Count | Where | Why it is accepted |
|---|---:|---|---|
| A | 252 | 7 flip-flops on the first clock edge after power-up, reset asserted | Their inputs are still settling from unknown values. Reset holds for 9 more edges and sets them. |
| B | 74 | First stage of the input synchroniser, first edge of a test, reset asserted | The bench writes an input pin on the clock edge. The input is asynchronous by design. |
| C | 181 | First stage of the input synchroniser at the reset-release edge, one per test | The bench releases `rst_n` on the clock edge with no delay. Either value is correct for that flip-flop. |

That is 290 hold and 217 setup violations. After reset is released, no flip-flop other than the synchroniser's first stage reports one, in 181 tests.
The workflow's merge step maps each violation to its flip-flop and its test. It fails on any violation outside these classes; a setup violation planted on another flip-flop mid-test fails it.
The simulator also printed 87,552 SDF messages. Of these, 87,480 clamp a negative removal limit to zero on flip-flops whose reset pin is tied high, and 72 concern two header values. No delay was dropped.

This run is one corner at one clock. It does not show that the layout meets a clock speed; that rests on static timing.
In silicon, `rst_n` is released at any point of the clock, so flip-flops may leave reset one clock apart ([verification.md](verification.md#4-known-limits)).
Counts: [summary.json](media/overnight-2026-12-11/summary.json).

