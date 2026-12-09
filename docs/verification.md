# Verification

This page says what each check proves, what it does not, and where the
evidence is. Full method descriptions, proof assumptions, per-scenario
tables and older results are in
[verification-details.md](verification-details.md).

Unless a row says otherwise, "CI run" means GitHub Actions run
[48342849103](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849103)
(`test.yaml` on the lock commit `05ab685`). This tree has the same `src/`,
`formal/` and `sw/pemu/model.py` as that commit.

![Formal methods, constrained random testing and AI-assisted checks, all resting on the layout checks](figures/v5-verification-layers.svg)

## 1. Verification matrix

| Method | What it proves | What it does not cover | Evidence |
|---|---|---|---|
| **Model-vs-RTL lockstep** | The RTL core equals the Python reference model ([sw/pemu/model.py](../sw/pemu/model.py)) on every clock. The check compares pins, output enables, flags, every engine register, FIFO levels, the MAC, the line decoders and the packet RAM. The test drives random programs over the whole encoding, random configuration, random input pins and random host traffic. 34 named coverage items and all 7 opcodes must each be hit, or the test fails ([test/test_cosim.py:656-664](../test/test_cosim.py#L656-L664)). | The SPI host interface: the core bench drives the register bus directly. The test is only as good as the model, and the model was written from the same spec. A bug in both would pass. | [test/test_cosim.py:614](../test/test_cosim.py#L614). CI: 150 seeds x 3,000 clocks, 37/37 core tests ([test.yaml:28-33](../.github/workflows/test.yaml#L28-L33)). `lockstep-long` run [48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) on the lock commit `05ab685`: 20 shards x 50 seeds x 20,000 clocks = 20,000,000 random clocks, all shards pass ([lockstep-long.yaml:5-7](../.github/workflows/lockstep-long.yaml#L5-L7)). |
| **cocotb directed and scenario tests (chip level)** | Real firmware runs on the whole chip, driven through the real SPI pins, against device models written separately from the chip. The tests decode content, check CRCs and time bits to the clock. 148 protocol scenarios ([sw/pemu/scenarios.py:721-727](../sw/pemu/scenarios.py#L721-L727)) plus 36 directed tests ([test/test.py](../test/test.py)): 184 tests, 183 run by default (the whole-frame VGA test needs `VGA_FRAME`). The scenarios also run on the model, inside the Python suite. | Device models are ours. Coverage is what each scenario exercises. Two tests are RTL-only and skipped at gate level ([test/test.py:659](../test/test.py#L659), [:689](../test/test.py#L689)). | CI: chip `TESTS=184 PASS=183 FAIL=0 SKIP=1` (`test_vga_frame`). Model: 1,016 passed, 15 skipped. The `meminit` job reruns the same suites with the SRAMs random or all-X at power-up ([test.yaml:66](../.github/workflows/test.yaml#L66)). |
| **Second simulator** | Icarus and Verilator give the same result and the same clock count for every RTL test. | Both are event simulators of the same RTL. Neither checks the netlist. | [verilator.yaml](../.github/workflows/verilator.yaml), `equivalence` job, CI run. |
| **Formal: block properties** | By BMC plus k-induction, so the properties hold in every reachable state. Every instruction takes exactly 1 + delay ticks plus stalls. Ticks are exactly CLKDIV + 1 clocks apart. Delay ticks are inert. FIFOs keep order and never over- or underflow. The DMA does at most one transfer per clock. The MAC grant rules hold. The line-decoder event rules hold. The registered host decode equals the plain decode. | RTL only, not the netlist. Some properties are proven only inside the block that states them (see details, section 3). | [formal/run.sh:30-41](../formal/run.sh#L30-L41); assertions e.g. [src/pe_engine.v:992-1008](../src/pe_engine.v#L992-L1008), [:1101-1112](../src/pe_engine.v#L1101-L1112). CI `formal` job (`DEPTH=16`). |
| **Timing table (assembler)** | A timing tool (`python3 -m pemu.asm --timing`) lists every pin write's tick for all 71 shipped program configurations (70 programs); on the model with random data, 210,234 edges all fell on a listed tick (0 mismatches). 18 have fully fixed edge times; for the 28 that write pins, the tool names the data decision (a length, duration or received bit) that sets when the next edge comes. | A test with random data, not a proof; a program whose output path the random inputs never reach is covered by the static table only. | [docs/timing-table.md](timing-table.md), [sw/pemu/timing.py](../sw/pemu/timing.py), [sw/tests/test_asm_timing.py](../sw/tests/test_asm_timing.py). |
| **Formal: engine non-interference** | Two copies of the engine run the same program with free data. Theorem 1: if they make the same control decisions, they have the same PC, delay, tick and TIME on every clock, and can write pins only on the same clocks. Theorem 2: constant-time programs have identical timing for all data. | Engine write strobes, not pads. The engine is checked alone. | [formal/ni_timing.v](../formal/ni_timing.v), [formal/ni_run.sh](../formal/ni_run.sh). 17 negative checks: 13 weakened assumptions plus 4 RTL mutations, each of which must produce a counterexample ([formal/ni_sanity.sh:24-74](../formal/ni_sanity.sh#L24-L74)). CI `formal` job. |
| **Formal: pad proofs** | Two whole three-engine chips are compared at their real output ports, with both clock edges modelled. Theorem P covers any program; Theorem C covers constant-time programs. A UART proof uses the shipped `uart_tx`. A footprint lemma and a pin-path lemma complete the set. All are unbounded (k-induction). See section 2. | Wire and gate delays, glitches on the routed chip, SPI timing, inputs near a clock edge, SPI MISO, and the memories (cut). | [formal/ni_pad.sh](../formal/ni_pad.sh), [ni_pad.v](../formal/ni_pad.v), [ni_pad_chip.vh:180-185](../formal/ni_pad_chip.vh#L180-L185). 48 negative checks ([formal/ni_pad_sanity.sh:65-154](../formal/ni_pad_sanity.sh#L65-L154)). `formal-pads` run [48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) on the lock commit `05ab685`: P, C, UART, both lemmas and the half-clock model check proved; 48/48 counterexamples found. |
| **Formal: shipped firmware against protocol specs** | Eight shipped programs (`uart_tx`, `uart_rx`, `eth_tx`, `ws2812`, `spi_master`, `i2c_master`, `irda_tx`, `sent_rx`) run on the engine RTL after the real host setup. For any data and any input timing within stated limits, the line is exactly what the protocol requires. Eight planted program bugs are each caught ([formal/prog/sanity.sh:45-80](../formal/prog/sanity.sh#L45-L80)). | Bounded (1-2 frames), not inductive. `can_tx` and `dshot` are too long for the method. | [formal/prog/run.sh](../formal/prog/run.sh): 12 bounded checks and 12 reachability covers. CI `formal-programs` job, one shard per program plus the mutation checks ([test.yaml:183-199](../.github/workflows/test.yaml#L183-L199)); all eight also run in `./reproduce.sh --full` ([tools/reproduce.py:386](../tools/reproduce.py#L386)). |
| **Formal: reflex latency** | For the shipped `reflex.pasm` on engine 0, OUT rises exactly 3 clocks after the edge that samples IN low (CLKDIV 0), for any host traffic outside engine 0's configuration and any program on engines 1-2 that does not write OUT; exactly +1 clock per write to engine 0's program memory; within [k + 3 + d, k + 3 + 2d] at CLKDIV d. Unbounded (k-induction), with covers and 4 checks that must fail. | One program and one pin pair; the input is sampled ideally (pad and routing delays are for the timed gate-level run and the bench). | [formal/lat_reflex.v](../formal/lat_reflex.v), [formal/lat_reflex.sh](../formal/lat_reflex.sh); CI `formal` job and `formal-pads` job `reflex` (run 48342880770, lock commit); [verification-details.md, section 3](verification-details.md#latency-what-host-traffic-and-other-engines-cannot-move-formallat_reflexsh); [isa.md 2.1](isa.md#21-ticks-and-timing). |
| **Formal: MAC constant time** | The MAC's busy time and its RAM request trace do not depend on operands, RAM words or the accumulator. | The MAC alone, not the engines that use it. | [formal/mac_run.sh](../formal/mac_run.sh): 6 negative checks ([:55-65](../formal/mac_run.sh#L55-L65)). CI `formal` job ([test.yaml:180-181](../.github/workflows/test.yaml#L180-L181)). |
| **Mutation testing (hand-written)** | The checks notice realistic bugs. 81 bugs are planted one at a time in the RTL ([test/mutate.py:41](../test/mutate.py#L41)) and every one must be caught. | The bugs were written by the people who wrote the tests. Zero-delay simulation cannot see a race between clock edges. | CI run: 10 shards (9 + 9 x 8 = **81/81 killed**). |
| **Gate-level simulation** | The chip tests run on the routed netlist. This is how the pad glitch in section 3 was found. | The three long bit-error-rate tests (left out of the timed run, skipped in the zero-delay run). The SRAM macros' internal timing, which comes only from the macros' own simulation models. | Zero delay: `gds.yaml` `gl_test` on the signed-off layout, run [48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918): TESTS=175 PASS=172 FAIL=0 SKIP=3. On the lock commit `05ab685`, gds run [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) passed GDS and precheck. Timed: [gl-timed.yaml](../.github/workflows/gl-timed.yaml) run [48363499661](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48363499661) on the lock commit `05ab685`, SDF delays at a 15.15 ns clock: 178 of 178 tests pass at each of the typical, slow and fast corners (12 shards x 3 corners). The A16 failure in section 3 was on an earlier candidate layout (run 48072982610). |
| **Formal: gates equal RTL** | Sequential equivalence of the lock commit's routed netlist (gds run 48342849016) against its RTL: 2,813 comparison points (24 output bits, 370 SRAM input pins, 2,412 next-state checks, 7 MAC checks), 0 non-equivalent, with the four SRAMs as black boxes. A planted netlist fault is caught. | Functional equivalence only: no delays. Manual dispatch, not on every push. | [formal/gates_eq.sh](../formal/gates_eq.sh); gates-eq run [48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) on the lock netlist; [verification-details.md, section 3](verification-details.md#gates-equal-rtl-sequential-equivalence-formalgates_eqsh). |
| **Code coverage** | Verilator line, branch and toggle coverage of `src/` over the core and chip suites: lines 986/990 (99.6%), branches 397/398 (99.75%), toggles 11,178/11,482 (97.35%). Eight directed tests closed 231 missing counters; every remaining point is classified. | Measured on `65634bd`, before the last pad fix; not rerun on the lock commit. Coverage shows a line ran, not that its result was checked. | [test/coverage/README.md](../test/coverage/README.md), [holes.tsv](../test/coverage/holes.tsv). |
| **Random-program fuzzing** | Three random engine programs with DMA and SPI host traffic, RTL (Verilator) against the model on every clock, with an automatic reducer. The assembler fuzz (1,010,000 inputs) found 0 crashes and 0 round-trip failures, and found one bug: out-of-range `.trap`/`.wrap` targets, now rejected. | Local and manual-dispatch runs only. | [test/fuzz_programs.py](../test/fuzz_programs.py), [test/fuzz_evidence/README.md](../test/fuzz_evidence/README.md), [fuzz-programs.yaml](../.github/workflows/fuzz-programs.yaml). |
| **sigrok cross-check** | Our traces are decoded by sigrok's protocol decoders, which other people wrote from the specs. 27 scenarios are decoded ([sw/pemu/independent.py:752](../sw/pemu/independent.py#L752)), plus 6 at real protocol speed ([:787](../sw/pemu/independent.py#L787)). The unmodified `sigrok-cli` must produce the same annotations as our in-process stand-in. | Traces come from the model, not the RTL. sigrok does not check everything; missing checks (CAN CRC, 1-Wire CRC) are added from the spec. | [sigrok.yaml](../.github/workflows/sigrok.yaml), called from `test.yaml`: `sigrok / apt` and `sigrok / source` pass in the CI run. |
| **Stranger blind test** | Fresh AI agents had the manual, the example programs, the assembler, the reference model, the judge and the sigrok decoder's source, and no project history; it is not a hidden test. They wrote firmware for protocols drawn at random from a public beacon, or listed in advance. sigrok judged the results. Blind coverage of sigrok's 68 logic decoders is **60 strict, 65 raw** on the model (67 is the most possible). Draw 2 passed 10 of 10 on the model; the catalogue sweep 22 of 28 under the access rules, 27 before the breach rule ([SWEEP-RESULTS.md](../stranger/SWEEP-RESULTS.md)). Rule 8 reran every attempt on the chip: the RTL equals the model on every clock (30/30 attempts, 100.6 million clocks), and the gate-level netlist equals the RTL (30/30; 7 of them on their first million clocks only). On the RTL through real SPI, 18 of 20 official attempts decode. lfast and FlexRay fail because their host programs refill the FIFO faster than SPI can. Round 3 (pre-registered, seed drand 34676212) gave the other 19 of sigrok's 68 logic decoders (the 18 Chronium ships, and z80) to fresh agents in isolated sandboxes: **19 of 19 pass** every public judge, 0 breaches. | Transmitters only, in simulation only. Not run on a board. Round 3's private container replays of the sigrok-cli judges have not run yet; its counts stand on the stand-in and the public sigrok-cli run. | [stranger/README.md:412-436](../stranger/README.md); [stranger/ROUND3-RESULTS.md](../stranger/ROUND3-RESULTS.md), Round 3 beacon fetch: sigrok run [48287347261](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48287347261); [test/stranger_rtl.py](../test/stranger_rtl.py); `stranger-rtl` run [48221258774](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48221258774) (`65634bd`, before the last pad fix); every attempt replayed in sigrok-cli: sigrok run [48380874842](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842). |
| **Outside tests from the spec alone** | An outside agent wrote 180 tests from the public spec without seeing our code. They were run unmodified. RTL: 164 pass, 16 fail. Model: 162 pass, 16 fail, 2 skipped. All 16 failures test the older register behaviour that v5 changed on purpose (11 are the host RAM pointer no longer wrapping at word 127). | The tests were written for an earlier version of the spec. Run locally, not in CI. | [sealed/results/round1-on-v5.md:9](../sealed/results/round1-on-v5.md), [round1b-on-v5.md:9](../sealed/results/round1b-on-v5.md), triage files beside them. |
| **FPGA board** | The bitstream builds in CI. The FPGA bridge, the host tool and the self-tests pass in simulation. On a Basys 3 (chip clock 50 MHz), timed by a XIAO RP2040 at 5 ns samples: the reflex band is 20.0 ± 0.3 ns wide and does not move under host traffic (5,000 to 20,000 edges per mode); the DMX-to-WS2812 bridge latency is 39.655-39.775 µs on all 5,000 frames, inside the window in [bridge.md](bridge.md). Ten protocol captures from the board's pins (UART at three rates, CAN at two, DALI, DMX512, NEC, 1-Wire, WS2812), recorded by the XIAO as a logic analyser, decode the same in our stand-in and in Ubuntu's `sigrok-cli` (10 of 10); the five with a known payload decode to it. | An FPGA, not the chip. One board, one run. A sampled edge timer, not a scope: levels after the RP2040's synchroniser, absolute times ±1 sample, WS2812 bytes not decoded. No v5 result of the lockstep check (`pemu.fpga lockstep`) is recorded. | [board-probe.md](board-probe.md), raw output in [board-probe-2026-12-09/](board-probe-2026-12-09/); captures in [board-capture-2026-12-09/](https://github.com/jeddfadhley/protocol-emulator-asic/tree/4777d9f1/docs/board-capture-2026-12-09), `board-capture` run [48370602267](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48370602267); [basys3.yaml](../.github/workflows/basys3.yaml) run 48057762085 (`93ae444`); [fpga-ports.yaml](../.github/workflows/fpga-ports.yaml). |

One command runs the main checks: `./reproduce.sh`. Its quick mode uses 40
random seeds and CI uses 150 ([tools/reproduce.py:186](../tools/reproduce.py#L186)).

## 2. The timing guarantee, step by step

The claim: **for the 15 protocol outputs, data can decide whether an edge
happens, never when.** "When" means which half clock. The argument has
seven steps. Each step names its evidence and what it rests on.

1. **Clock to tick.** An engine ticks every CLKDIV + 1 clocks. A host
   instruction-memory write (a freeze) can stretch one gap by one clock.
   Proven for every reachable state ([src/pe_engine.v:1101-1112](../src/pe_engine.v#L1101-L1112),
   `formal/run.sh`).
2. **Tick to instruction.** A completing instruction loads exactly its
   delay field, so it takes 1 + delay ticks. Delay ticks write no pin,
   flag or FIFO. A stalled instruction holds its PC and starts no delay
   ([src/pe_engine.v:992-1008](../src/pe_engine.v#L992-L1008)). So an
   instruction's length depends only on its encoding and on whether it
   stalls.
3. **Instruction to pin opportunity.** The ISA fixes which pins each
   instruction may write and on which edge: after the rising edge, or
   after the falling edge for `late`. This includes side-set, the
   differential mirror, host pin writes and reset. Call that set *Opp*.
   The footprint lemma proves that what the RTL actually writes is always
   inside *Opp* ([formal/ni_pad.v:123-135](../formal/ni_pad.v#L123-L135)).
4. **Data cannot move an opportunity.** Take two whole chips with the
   same program, the same configuration writes and host accesses on the
   same clocks, and free data everywhere else. If every control decision
   reads the same values in both (Theorem P), or the program makes no
   data-dependent decision (Theorem C), then each pad's value and output
   enable change only in the same set of half clocks in both chips.
   k-induction proves this for runs of any length, on the chips' real
   output ports, with both edges modelled
   ([formal/ni_pad_chip.vh:180-185](../formal/ni_pad_chip.vh#L180-L185)).
   The RTL's own `done`, `jump` and `annul` signals are asserted equal,
   never assumed.
5. **The assumptions are each needed.** 48 negative checks weaken one
   assumption or break one piece of the harness, and each must produce a
   counterexample. All 48 do (`formal-pads` run 48342880770 on the lock commit). So the proof
   is not vacuous, and no listed assumption is redundant.
6. **The model shows the same timing.** Lockstep makes the RTL equal the
   model on every clock (20 million random clocks in the last long run).
   So cycle counts from the model or the assembler's reports are the RTL's
   cycle counts.
7. **The netlist keeps it.** The gate-level re-run checks that the routed
   netlist behaves as the RTL clock for clock. Static timing sign-off
   checks that every timed path, register to pad included, meets the clock. On
   the routed chip, an edge therefore appears at its RTL half clock plus
   that pin's fixed clock-to-pad delay.

**Where the argument stops.**

- Step 7 is simulation plus static timing, not a proof. The proof is on
  the RTL. Clock-to-pad delay differs from pin to pin.
- Glitch freedom on the routed chip is not proven. Section 3 has a case
  where the routed netlist glitches during reset.
- Inputs pass a 2-flop synchronizer. A level that changes near a clock
  edge can land a clock early or late. That changes a decision value, so
  step 4's assumption is not met. The proof does not claim this case.
- Host SPI timing is outside the proof. The theorem assumes that host
  accesses land on the same clocks in both runs.
- SPI MISO (`uo_out[7]`) carries host read data by design and is not
  covered.

Full statements of Theorems P and C, the harness assumptions and proof
times are in [verification-details.md, section 3](verification-details.md#3-formal-proofs-formalrunsh).

## 3. Two bugs found by verification

### Reset could pull a driven-high GPIO low (gate level)

**Test.** `test_a16_reset_drive_to_release`
([test/test.py:95-124](../test/test.py#L95-L124)) drives GPIO 0 high
with a pull-up on the pin, asserts reset between clock edges, and fails if
the resolved pin ever falls.

**What happened.** The test passed on the RTL and on a locally synthesised
netlist. On a routed 66 MHz candidate layout, in CI gate-level simulation,
it failed: "GPIO 0 fell at 912150.003 ns" (run 48072982610). Up to the
cancellation at test 149 of 173, every other test passed.

**Cause.** At reset, the pad's output enable (`pin_oe`,
[src/pe_core.v:469](../src/pe_core.v#L469)) and its data controls
(`pad_if_low`/`pad_if_high`, [:471-472](../src/pe_core.v#L471-L472)) clear
in separate flip-flops. The pad data is combinational after them
([:86](../src/pe_core.v#L86); [src/project.v:87-88](../src/project.v#L87-L88)).
If the data reaches 0 before the enable falls, the chip drives the pin low
for an instant before releasing it to the pull-up. In the RTL, both change
at the same simulation instant, so RTL simulation cannot see this. The
routed netlist's buffering decides the order. Reviews found the same
hazard on all eight GPIOs, and also on data and enable changes in normal
operation.

**Limits of what is known.** The gate-level run uses functional cells
without delays. It shows that the edge exists, but not how long the pulse
is on silicon.

**Fix.** Commit `4daffae` (`src/pe_core.v`): on the rising edge where a
GPIO's output enable falls, including the edge that samples reset, both pad
data controls keep their previous value, so data cannot change while the
driver turns off. The pin contract is in [isa.md, section 1](isa.md#1-pins).

**Checks of the fix.** `test_a16_reset_drive_to_release` passes on the RTL.
The pin-path lemma ([`ni_pins.v`](../formal/ni_pins.v)) proves that a
released pad does not change on its release edge, and the per-pin
`ni_release` check (`NI_PAD_ONLY=release formal/ni_pad.sh`) proves it with
covers for a release with and without a same-clock data write. The
`gl-synth` workflow's structural lint ([tools/gl_pad_lint.py](../tools/gl_pad_lint.py))
checks a synthesised netlist for OE falling while pad data changes, and
that pad outputs are reset-determined. The gate-level result for the
routed layout is in the `gds` run on the submitted commit.

### The Ethernet test monitor stamped every event one clock early

**Claim under test.** The Ethernet trigger
([sw/pemu/more/ethtrigger.py](../sw/pemu/more/ethtrigger.py)) sends a
staged reply a fixed number of clocks after a matching frame.

**What happened.** The model measured 485 clocks from the sender's
scheduled end of TP_IDL to the reply's first bit. The RTL bench measured
484. The old assertion accepted any three latencies within one clock of
each other, with the smallest between 480 and 620, so both passed.
Tightening the assertion to an exact count exposed the disagreement.

**Cause.** The bench, not the chip. The half-clock pin monitor
([test/rtl_bench.py:199-217](../test/rtl_bench.py#L199-L217)) waited for a
rising edge before its first sample, so it skipped the first clock after
start. Every event it stamped was one clock early. A clock-by-clock trace
over 511 rising edges showed that fixing the monitor moved its timestamps
by exactly one clock and changed no RTL signal. The RTL, the model and the
firmware all drive the reply at clock 485.

**Fix** (commit `65634bd`, tests only; chip unchanged). The monitor now
samples from the first clock. A startup regression checks that the
monitor and the stimulus count the same clocks
([test/test.py:28-37](../test/test.py#L28-L37)). The trigger test now
asserts exactly 485 clocks for aligned frames, and the phase-offset values
to within one clock ([sw/pemu/more/ethtrigger.py:106](../sw/pemu/more/ethtrigger.py#L106),
[:117-119](../sw/pemu/more/ethtrigger.py#L117-L119)).

**What it means for the claim.** 485 clocks (9.70 µs at 50 MHz) holds when
measured from the sender's scheduled end of TP_IDL, in aligned simulation.
Measured from the last transition on the receive pad, the figure is 483.5
clocks. The wording in [ethernet.md](ethernet.md) ("after the trigger's
last edge") should name the first reference point.

More bugs found by the checks are listed in
[verification-details.md, section 10](verification-details.md#10-bugs-found-by-this-process).

## 4. Known limits

- **GPIO release ordering** (section 3). The RTL fix holds pad data on
  every release. Enabling a GPIO can still switch data and OE on the same
  edge; [isa.md](isa.md#1-pins) gives the glitch-free order.
- **No silicon, one board session.** Every result is from simulation,
  formal proof or layout analysis, except one evening on a Basys 3 FPGA:
  two timings measured with a XIAO RP2040 ([board-probe.md](board-probe.md))
  and ten one-pin protocol captures with no device answering
  ([board-capture-2026-12-09/](https://github.com/jeddfadhley/protocol-emulator-asic/tree/4777d9f1/docs/board-capture-2026-12-09)).
  The FPGA is not the chip: its pads and clock are not the chip's.
- **Timed gate level leaves out three tests.** The timed run
  ([48363499661](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48363499661)) passes 178 tests at three corners but leaves out
  the three long bit-error-rate tests, and memory timing comes from the
  SRAM macros' own models.
- **Proofs are on the RTL.** The gate-equivalence check ties the
  submitted netlist to the RTL functionally (no delays). Timing is checked
  by static timing analysis and the netlist by gate-level simulation.
- **Bounded firmware proofs.** The eight program proofs cover 1-2 frames.
- **Tests outside CI.** The outside tests, the gate-equivalence check and
  the fuzzer run on demand only.
- **Tool-chosen mutants survive.** The 81 hand-written mutants run in CI
  (81 of 81 caught). A Yosys `mutate` campaign of 300 sampled mutants on the
  lock commit kills 282 (18 of them by hanging the test) and leaves 18
  alive, not yet classified as equivalent or missed
  ([mutation 48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)).
- **Recogniser on the RTL.** By default the RTL runs 4 of the 80 reference
  vectors. All 80 pass on the model.
- **Device models are ours**, except where sigrok judges a trace. sigrok
  judges model traces, and the stranger rerun ties those traces to the RTL
  and the gate-level netlist.
- **Host rate.** One SPI register write takes about 220 clocks
  ([stranger/README.md:424-429](../stranger/README.md)). Firmware that
  needs host refills faster than that fails on the chip even when it
  passes on the model (lfast, FlexRay).
- **Input timing.** Inputs are synchronised by two flip-flops, so external
  events are seen 2 clocks later, with one clock of uncertainty near an
  edge.
- **Reference clock.** Firmware and these docs use 50 MHz, the
  recommended clock. The layout is signed off at 66 MHz (15.15 ns,
  setup slack +0.617 ns slow, +1.80 ns typical, +2.27 ns fast; hold +0.110 ns fast; [gds run 48222617918](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48222617918)), which is the margin. Layout numbers are in
  [v5-layout-notes.md](v5-layout-notes.md).

## 5. Running the checks

```
./reproduce.sh                                  # quick suite, 40 seeds
(cd sw && python -m pytest -q tests)            # model, assembler, firmware
(cd test && make TB=core COSIM_SEEDS=150 COSIM_CYCLES=3000)   # lockstep
(cd test && make)                               # chip tests over SPI
formal/run.sh && formal/ni_run.sh && formal/ni_sanity.sh      # block + engine NI
formal/ni_pad.sh && formal/ni_pad_sanity.sh     # pad proofs (28 and 19 min in CI)
formal/lat_reflex.sh                            # reflex latency theorem (about 3 min)
formal/prog/run.sh                              # firmware proofs (hours)
python3 test/mutate.py                          # 81 hand-written mutants
(cd sw && python3 -m pemu.independent)          # sigrok cross-check
python3 test/stranger_rtl.py test1 test2        # stranger attempts on RTL
```

cocotb's Makefile cannot handle a space in the project path. Run from a
path without spaces, for example through a symlink. More commands are in
[verification-details.md, section 11](verification-details.md#11-running-everything-locally).
