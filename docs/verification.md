# Verification

This page says what each check proves, what it does not, and where the
evidence is. Full method descriptions, proof assumptions, per-scenario
tables and older results are in
[verification-details.md](verification-details.md).

Unless a row says otherwise, "CI run" means GitHub Actions run
[48342849103](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849103)
(`test.yaml` on the lock commit `05ab685`). This tree has the same `src/`
and `sw/pemu/model.py` as that commit. `formal/` differs in 11 files: it
adds the ISA conformance proof (`isa.sh`, `isa_spec.v`, `isa_check.v`) and
the layout read-back (`layout_eq.py`, `layout_eq_fetch.sh`), retimes the
WS2812 spec to the fixed firmware (`prog/ws2812_spec.v`, `prog/sanity.sh`),
and edits `ni_run.sh`, `ni_timing.v`, `deep/README.md` and
`deep/terminal.sh` (`git diff --stat 05ab6850 -- formal/`).

![Formal methods, constrained random testing and AI-assisted checks, all resting on the layout checks](figures/v5-verification-layers.svg)

## Headline results

The README's seven results, each with its basis.

<!-- scorecard:start -->
<!-- scorecard: generated from docs/site/sitenums.py SCORECARD by tools/check_numbers.py --write; do not edit -->
| | Result | Basis |
|---|---|---|
| **65 of 68** | Blind test (Round 5). Claude agents wrote transmitters for 68 sigrok decoders from the manual. Claude also wrote the tasks and tests. | Task sheet per decoder, public random seed, no host help. Three passed the RTL judge only on a rerun after a harness fault. Judging ran 3 days late. Six wrong control copies still passed. Predicted 50 beforehand. [Evidence](../stranger/ROUND5-RESULTS.md) |
| **27 of 30** | Invented protocols. In simulation, Claude passed 27 of 30 tasks on protocols invented after the design froze. GPT passed 23. | On the model and the RTL. One-way tasks, 15 sending and 15 receiving. Every transmitter passed. The other ten attempts, all receivers, passed with host help. Predicted 21 and 19. Claude agents invented the protocols and reviewed the hand-ins. [Evidence](../stranger/INVENTED-RESULTS.md) |
| **9 protocols** | Real devices. On an FPGA, nine protocols the brief asks for exchanged data with real devices. PS/2’s counted run failed. | PS/2's counted run failed; its pass came on a partly allowed rerun. JTAG passed after a host-tool change. Ethernet's peer ran our firmware over logic wires. The host did CAN CRC, stuffing, USB descriptors and Ethernet framing. [Evidence](../docs/lab-2026-12-14.md) |
| **17 of 48** | Timing guarantee. Proved for 17 programs, UART transmit and SPI controller included. The tool lists pin writes for all 48. | Of the brief's nine, UART transmit and the SPI controller qualify. Whole-chip proof of the rule: 53 of 53 broken versions fail. Each of the 17 is proved, 8 in a declared follow-up. 67 of 77 accepted configurations are certified. [Evidence](../docs/verification.md#pin-timing-is-fixed-by-the-program) |
| **247 of 247** | Board against model. Test runs of shipped programs and hand-ins from earlier rounds matched the model on every FPGA clock. | Basys 3 at 50 MHz, not the chip. One more unit was left out and two long runs cut short, as declared. Output pins, enables and MISO compared on every clock: 0 differences. [Evidence](../test/board/2026-12-15-board-all/README.md) |
| **72 programs** | Programs shipped. They cover 27 protocols. Each protocol is code, not a circuit. | Files in sw/programs: 68 full programs and 4 shortened variants. 48 of them drive pins. [Evidence](../docs/new-protocols.md#every-program-with-its-size) |
| **67 of 68** | Earlier rounds, open book. Decoders that accepted a transmitter, across five earlier rounds. Those agents could read the decoder source. | On the Python model. 18 already had a program. 60 passed first time, 7 on a second attempt. New decoders: 49 of 50 on the model, 46 of 50 on both. The 68th needed a rig fix and is uncounted. [Evidence](../docs/verification.md#blind-tests-rounds-and-counts) |
<!-- scorecard slots, filled only when merged:  -->
<!-- scorecard:end -->

- **It runs protocols we never wrote.** The chip had no program for 50 of sigrok's 68 logic-level decoders. Fresh AI agents wrote a transmitter for each. On the Python model the decoders accepted 49, counting second attempts, and 46 of those also decode on the RTL. The agents could read the decoder source. The chip already had a program for the other 18. Fresh agents rewrote those too, and all 18 passed, which makes 67 of 68. A later round, [Round 5](../stranger/ROUND5-RESULTS.md), gave all 68 to fresh agents: 65 of 68 passed every judge.
- **The timing rule is proved, then measured.** A proof on the whole chip's RTL shows that data cannot add a pin-change instant when a program's branches and waits ignore the data. A tool finds that 17 of the 48 shipped programs that drive pins meet that condition, and a solver proves each of the 17. On an FPGA board, the `reflex` program's response stayed in a band one clock wide.
- **Other devices answered.** On the same board, an SGTL5000 audio codec answered over I²C. An RP2040 running our own script answered as an I²C target. Another, running our firmware with the lwIP network stack, answered pings over two logic wires. A Mac took the board as a [USB keyboard](../test/board/2026-12-10-usb-keyboard-mac-session/README.md).

The timing guarantee has a condition. The program's branches and waits must not depend on the data. Some protocols need the data to change the timing, so a tool in the assembler checks each program. It passes 17 of the 48 shipped programs that drive pins. The blind receive round was judged in simulation only, on the model and the RTL. There is no silicon yet. [Limits](#4-known-limits)

## Claims, evidence, rerun

| Claim | Evidence | Rerun |
|---|---|---|
| Layout passes the Tiny Tapeout flow | GDS, precheck, DRC, LVS, antenna clean; passes the template STA at 66 MHz (generic I/O constraints, one RC corner), setup +0.617 ns slow; zero-delay gate level 181 of 184 (3 skipped). [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) · [Sign-off table](v5-layout-notes.md#lock-layout-sign-off) | `gds` workflow |
| The routed netlist runs the chip tests with cell delays | Cell delays from the sign-off SDF, 50 MHz: 178 of 178 tests pass at the slow, typical and fast corners; at 60 MHz and at 66 MHz, 181 of 181 at all three (a later test list, with three more tests). Those three-corner runs have no wire (interconnect) delays and no setup/hold checks. One further run, at 50 MHz and the typical corner only, added the SDF's wire delays and setup/hold checks: 181 of 181 pass ([48674232422](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422)). The SRAM macros are untimed in every run. A pass shows the logic is right with those delays, not that the layout meets a clock speed. [48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) · [48647611197](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48647611197) (60 MHz) · [48442610619](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619) (66 MHz) | `gl-timed` workflow |
| The routed netlist equals the RTL | Sequential equivalence, 2,813 comparison points (registers matched, SRAMs as black boxes); a planted fault caught. [48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) | `gates-eq` workflow |
| Data cannot add a pin-change instant | Inductive proof on the whole-chip RTL at the pads, assuming every decision input is equal in both copies; 48 of 48 broken versions of this pad proof fail. Each proof has its own set: the one-engine check `--only ni` has 17, and the 18 December whole-chip rule proof has 53 ([section 1](#1-verification-matrix)). [48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) | `./reproduce.sh --only pads -j4` |
| One engine does what the manual says | ISA conformance, from any reachable state; 15 of 15 planted mutations caught (9 in the spec, 6 in a copy of the RTL). [48385506852](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) (the `formal-pads` workflow name, run on branch `formal-isa-ci` at commit `83a9f16d`, same `src/`) · [Scope](#1-verification-matrix) | `ISA_ONLY=prove formal/isa.sh` (about 3 min); `formal/isa.sh` adds the 15 mutations (about 80 min) |
| RTL and reference model agree | Lockstep co-simulation every clock: 150 random programs x 3,000 clocks in every CI run, 20 million random clocks in the long run. [48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) | `cd test && make TB=core` (38 tests, about 10 min) |
| Firmware works on the whole chip through the real SPI pins | 183 of 184 chip tests pass (1 optional, skipped) against our own device models, each written from its protocol's spec. [48342849103](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849103) | `./reproduce.sh --only chip -j4` |
| The tests catch bugs nobody planted | Yosys `mutate`, 300 mutants: 271 killed in the pre-declared run on an earlier commit ([47550608043](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043)), 282 on the lock commit ([48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)). Of the 18 survivors, 12 proved and 3 argued equivalent, 3 test gaps now covered. [Table](#4a-the-tool-chosen-mutants-that-survived) | `test/mutate_auto.py` |
| Protocols not chosen by us were written by fresh agents | **67 of 68**: sigrok logic-level decoders accept a transmitter written blind by a fresh AI agent: 60 of 68 at the first attempt, 67 with retries; the 68th passed in a labelled follow-up (ir_irmp, after a rig fix). Transmitters only, judged in simulation; the agents could read the decoder source. The chip had no program for 50 of the 68; 49 of those pass. The 68 are 61 protocols and 7 measurement decoders. On the RTL through SPI, 65 of 68 decode and the RTL equals the model on every clock ([48439202059](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059)). sigrok-cli: [48380874842](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) (the 60), [48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499) (Round 4). [Every round](#blind-tests-rounds-and-counts) · [Rules](../stranger/README.md) | `python3 test/stranger_rtl.py test2` (Verilator; add `--sim icarus` for Icarus 12) reruns test 2's 10 attempts and exits 1, because FlexRay fails as published. All 68: the [`rtl-spi-all`](../.github/workflows/rtl-spi-all.yaml) workflow |

## 1. Verification matrix

| Method | What it proves | What it does not cover | Evidence |
|---|---|---|---|
| **Model-vs-RTL lockstep** | The RTL core equals the Python reference model ([sw/pemu/model.py](../sw/pemu/model.py)) on every clock of every random run (20 million random clocks in the long run). The check compares pins, output enables, flags, every engine register, FIFO levels, the MAC, the line decoders and the packet RAM. The test drives random programs over the whole encoding, random configuration, random input pins and random host traffic. 34 named coverage items and 7 of the 8 opcodes (all but the second `JMP` encoding) must each be hit, or the test fails ([test/test_cosim.py](../test/test_cosim.py)). | The SPI host interface: the core bench drives the register bus directly. The test is only as good as the model, and the model was written from the same spec. A bug in both would pass. | [test/test_cosim.py](../test/test_cosim.py). CI: 150 seeds x 3,000 clocks, 37/37 core tests ([test.yaml](../.github/workflows/test.yaml)). `lockstep-long` run [48377560550](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48377560550) on the lock commit `05ab685`: 20 shards x 50 seeds x 20,000 clocks = 20,000,000 random clocks, all shards pass ([lockstep-long.yaml](../.github/workflows/lockstep-long.yaml)). |
| **cocotb directed and scenario tests (chip level)** | Real firmware runs on the whole chip, driven through the real SPI pins, against device models written separately from the chip. The tests decode content, check CRCs and time bits to the clock. 148 protocol scenarios ([sw/pemu/scenarios.py](../sw/pemu/scenarios.py)) plus 36 directed tests ([test/test.py](../test/test.py)): 184 tests, 183 run by default (the whole-frame VGA test needs `VGA_FRAME`). The scenarios also run on the model, inside the Python suite. | Device models are ours. Coverage is what each scenario exercises. Two tests are RTL-only and skipped at gate level ([test/test.py](../test/test.py)). | CI: chip `TESTS=184 PASS=183 FAIL=0 SKIP=1` (`test_vga_frame`). Model: 1,016 passed, 15 skipped. The `meminit` job reruns the same suites with the SRAMs random or all-X at power-up ([test.yaml](../.github/workflows/test.yaml)). |
| **Second simulator** | Icarus and Verilator give the same result and the same clock count for every RTL test. | Both are event simulators of the same RTL. Neither checks the netlist. | [verilator.yaml](../.github/workflows/verilator.yaml), `equivalence` job, CI run. |
| **Formal: block properties** | By BMC plus k-induction, so the properties hold in every reachable state. Every instruction takes exactly 1 + delay ticks plus stalls. Ticks are exactly CLKDIV + 1 clocks apart. Delay ticks are inert. FIFOs keep order and never over- or underflow. The DMA does at most one transfer per clock. The MAC grant rules hold. The line-decoder event rules hold. The registered host decode equals the plain decode. | RTL only, not the netlist. Some properties are proven only inside the block that states them (see details, section 3). | [formal/run.sh](../formal/run.sh); assertions e.g. [src/pe_engine.v](../src/pe_engine.v). CI `formal` job (`DEPTH=16`). |
| **Timing table (assembler)** | A timing tool (`python3 -m pemu.asm --timing`) lists every pin write's tick for all 73 shipped program configurations (72 programs; the units are defined under [Counting programs](#counting-programs)); on the model with random data, 210,925 edges all fell on a listed tick (0 mismatches). Of the 73, 25 write no output pin; of the 48 that write pins, 17 are not flagged and 31 are flagged: a data decision (a length, duration or received bit, or a wait on a pin the program drives with data) can move a write, and the tool names it. | A test with random data, not a proof. The tool is tested, not proved ([what its verdict rests on](timing-soundness.md)); the 17 also pass a separate syntactic check that shares no code with it: no branch, skip, wake, computed jump or pin wait reads data ([oblivious.py](../sw/pemu/oblivious.py); an `in` source bug in both checks, fixed 16 Dec, changed no verdict: [note](timing-soundness-2026-12-16-oblivious-fix.md)); the separate [per-program proofs](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079) (commit `6ad9b957`) established the result end to end for 9 of 17 and left 8 inconclusive; a [declared follow-up](ni-all2-results.md) proved those 8 with helper invariants that are themselves proved, so all 17 are proved end to end. For the random test, a program whose output path the random inputs never reach is covered by the static table only: 4 of the 48 made no pin write in the random run (`lin`, `usb_ls_dev`, `usb_ls_hid`, `vga_car`) and 6 more made 3 to 6 edges (`can_rx`, `can_rx_line`, `can_tx`, `drums`, `replay`, `vga_scene`); all ten are flagged programs ([per-program table](timing-table.md)). A `skip` lets data choose whether a listed write happens. If the search stops at its state limit the tool prints `INCOMPLETE: no guarantee` and exits non-zero, and the program does not qualify. | A bounded exhaustive check ran 3,738,048 program variants built from six instruction sets. The timing tool passed 2,384,378 of them, and the data changed the timing of none. The tool could not finish 52,992 variants, and those count as not qualified. Of the 2,384,378, 567,350 read no data and were not run; the other 1,817,028 were each run with 16 data values for 64 ticks. Runs [48676541472](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676541472), [48676546147](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676546147), [48676551217](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676551217), [48676555437](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676555437), [48676560287](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676560287), [48676564344](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48676564344); per-set counts in [timing-soundness.md](timing-soundness.md#the-github-runs-of-11-december). [docs/timing-table.md](timing-table.md), [sw/pemu/timing.py](../sw/pemu/timing.py), [sw/tests/test_asm_timing.py](../sw/tests/test_asm_timing.py). |
| **Formal: ISA conformance** | One engine's RTL matches a spec written from docs/isa.md, tick by tick from any reachable state, for any instruction word. BMC from reset and k-induction (unbounded) pass; 4 of 4 covers are reached; 15 of 15 deliberate mutations (9 to the spec, 6 to a copy of the RTL) are caught. It found one gap in the manual, now fixed ([isa.md 2.4](isa.md#24-fifos-and-shift-registers): changing `SHIFT.OUT_RIGHT` mid-word). | Clocks where the host or DMA touches that engine; when ticks happen; `pe_core` arbitration, packet RAM, DMA and MAC. | [formal/isa.sh](../formal/isa.sh), [spec](../formal/isa_spec.v), [check](../formal/isa_check.v); run [48385506852](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48385506852) (commit `83a9f16d`, branch `formal-isa-ci`, same `src/`). |
| **Formal: engine non-interference** | Two copies of the engine run the same program with free data. Theorem 1: if they make the same control decisions, they have the same PC, delay, tick and TIME on every clock, and can write pins only on the same clocks. Theorem 2: constant-time programs have identical timing for all data. | Engine write strobes, not pads. The engine is checked alone. | [formal/ni_timing.v](../formal/ni_timing.v), [formal/ni_run.sh](../formal/ni_run.sh). 17 negative checks: 13 weakened assumptions plus 4 RTL mutations, each of which must produce a counterexample ([formal/ni_sanity.sh](../formal/ni_sanity.sh)). CI `formal` job. |
| **Formal: pad proofs** | Two whole three-engine chips are compared at their real output ports, with both clock edges modelled. Theorem P covers any program; Theorem C covers constant-time programs. A UART proof uses the shipped `uart_tx`. A footprint lemma and a pin-path lemma complete the set. P, C, UART and both lemmas are unbounded (k-induction); the half-clock model the pad proofs use (made by a `sed` rewrite) is checked against Yosys's `clk2fflogic` by BMC to 11 half clocks only, and the inductive versions of that check (`xh_induct`, `P_induct`, `C_induct` in `formal/ni_pad.sh`) are not in CI. Theorem P assumes every value a branch or wait reads is equal in both chips. See section 2. | Wire and gate delays, glitches on the routed chip, SPI timing, inputs near a clock edge, SPI MISO, and the memories (cut). | [formal/ni_pad.sh](../formal/ni_pad.sh), [ni_pad.v](../formal/ni_pad.v), [ni_pad_chip.vh](../formal/ni_pad_chip.vh). 48 negative checks ([formal/ni_pad_sanity.sh](../formal/ni_pad_sanity.sh)). `formal-pads` run [48342880770](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342880770) on the lock commit `05ab685`: P, C, UART, both lemmas and the half-clock model check proved; 48/48 counterexamples found. |
| **Formal: the taint rule, for every program (engine level)** | Theorem T proves the rule behind `oblivious.py` once, for all programs. Two copies of the engine share one instruction input that is free at every clock, so the program is anything; the taint set, the environment pins and the loop-back pins are free too. If every word the engine evaluates passes the rule (no register outside the taint set is written from data; no branch, skip, wake or computed jump reads data; waits read only environment pins; no data goes to a pin that loops back), two runs that differ in any data write the same pins and flags on the same clocks. Unbounded (k-induction at k = 6, BMC to depth 6, 5 of 5 covers reached) on the taped-out engine RTL. | The engine, not the chip: the next row covers three engines sharing flags, the input synchroniser, the DMA schedule, host pin writes and the registered pads. The engine proof leaves out the line decoders; the next row has them. Programs outside the rule, including some the timing tool passes by path search. `mput`/`mget`. Code: the per-word check in `oblivious.py` was linked to the rule by a hand-written table ([CORRESPONDENCE.md](../formal/oblivious-all/CORRESPONDENCE.md)) until 18 December; the next row has the check that replaced it. | 40 of 40 negative controls fail as required (each breaks one rule line, one assumption or one piece of semantics). Counted home-PC runs 49754911073 and 49757925047 (private runner; results JSON in the repo). [Results](../formal/oblivious-all/RESULTS-2026-12-16.md), [pre-registration](../formal/oblivious-all/PRENOTE-2026-12-16.md). |
| **Formal: the taint rule, for every program (whole chip)** | The chip-level step proves what Theorem T assumed: equal flags, an equal DMA schedule and equal engine inputs on environment pins. Two copies of the whole chip (`src/` unchanged: three engines, the three line decoders, the shared flags, the input synchroniser, the DMA engine and the packet RAM's arbitration, the host register file, the pin registers and the registered pads with the falling-edge path) share one program, free at every clock, and one host command stream. Since 18 December the proof also has the pad loop: LOOPBACK, driven `uio` pads that read their own level, and straight board wires from an output pad to its own input pad (pins 8 to 14). Assume every word each engine evaluates passes the rule (`rule.vh`, unchanged) for that engine's taint set, with every pin the chip can read back marked as looped back. Assume the outside level of the environment pads is the same, and the host writes the same values except to RAM_ADDR, RAM_DATA, the FIFO ports, the program window, registers in the taint set, and the pin registers (those must match only on pins that are both environment and looped back). Then in every half clock a pad or output enable of either chip changes only on a pin some engine or the host wrote at that moment, and that set of pins is the same in both chips. The flags, the DMA and every engine's timing state are equal on every clock. Data can change the value on a pad, never the clock or half clock it changes on. Unbounded on the RTL: the clock check passes BMC to depth 4 and k-induction at k = 4; the half-clock check passes BMC to depth 8 and k-induction at k = 8 half clocks; 10 of 10 and 12 of 12 covers are reached. All 17 shipped programs the timing tool qualifies are inside its scope. A separate counted run binds the tool to the rule: for all 65,536 instruction words, at every value of the inputs the rule reads, the per-word verdict of `oblivious.py` matches it. | Programs that pass the rule only if pins 0 to 7 are treated as never read back. Other board wiring (crossed wires, wires to a `uio` pad), and outside circuits that echo an output. `mput`/`mget` (the MAC is cut). A host that changes its commands after reading different data. The SPI slave's serial timing and MISO, the memories (cut), and anything below RTL. Programs outside the rule. The timing tool's code for whole programs (`timing.py`, `asm.py`), which is tested, not proved. The half check uses the pad proofs' half-clock rewrite, checked against `clk2fflogic` by BMC to 11 half clocks only. No certificate: the checked certificate in the next row is for the engine-level proof. | 53 of 53 negative controls give a counterexample (21 on assumptions, 5 chip-level paths, 1 false claim, 26 rule lines). Counted home-PC run 50196657024, 18 December (private runner; results JSON in the repo). The same proof and controls [passed again in a public run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/50549831784) on 19 December. One deviation: an extra information-only check ran, which counts for nothing. [Results](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md), [pre-registration](../formal/oblivious-chip-loop/PRENOTE-2026-12-18.md). Tool against rule: run 50196011686, 55 of 55 controls caught ([results](../formal/rule-binding/RESULTS-2026-12-18.md)). History: the first whole-chip run, on 16 December, assumed LOOPBACK off and cut the line decoders; 43 of 43 controls gave a counterexample (run 49842609310, [results](../formal/oblivious-chip/RESULTS-2026-12-16.md), [pre-registration](../formal/oblivious-chip/PRENOTE-2026-12-16.md)). |
| **Formal: Theorem T (engine level) has a checked certificate** | The engine-level Theorem T proof does not rest on trusting the solver. Yosys exports the harness to AIGER; rIC3 (an untrusted model checker) writes a k-induction certificate; Certifaiger checks it with 9 SAT queries, and every query's LRAT proof is verified by cake_lpr, a formally verified proof checker. lrat_isa and lrat-trim agree. 40 of 40 controls get a counterexample, and the Theorem T certificate is rejected for every one. | Yosys's Verilog front end is trusted, as in every proof here. The AIGER and SMT-LIB2 exports are not proved equal (same inductive depth, covers and controls in both). Engine-level Theorem T here; pad theorem P has its own certificate (next row); the per-program proofs have theirs (row after next); the whole-chip taint proof has none. | Counted run `counted-9ca2a1d1` (owner's Mac, about 13 minutes). [Results](../formal/certificates/RESULTS-2026-12-16.md), [pre-registration](../formal/certificates/PRENOTE-2026-12-16.md). A judge can recheck the committed certificate in about a minute with `formal/certificates/check_cert.sh`. |
| **Formal: pad theorem P has a checked certificate** | The pad proof for any program (theorem P: two whole three-engine chips, both clock edges, compared at the pads) does not rest on trusting the solver. Yosys exports it to AIGER; rIC3 (untrusted) writes a k-induction certificate; Certifaiger checks it with 9 SAT queries, and every query's LRAT proof is verified by cake_lpr, a formally verified proof checker. lrat_isa and lrat-trim agree. 7 of 7 covers are reached, and 29 of 29 broken versions of the pad model get a counterexample and reject the certificate. | Yosys's front end and the half-clock rewrite `tt_xh` are trusted (the rewrite has its own separate check). Theorem P only: C, UART and the two lemmas have no certificate yet. | Counted run `countedP-a00f7955` (owner's Mac, 30 minutes). [Results](../formal/certificates/RESULTS-P-2026-12-16.md), [pre-registration](../formal/certificates/PRENOTE-P-2026-12-16.md). |
| **Formal: all 17 per-program proofs have checked certificates** | Each per-program pad proof (9 in `niall`, 8 in `niall2`: two whole chips running the program's real words and configuration, both clock edges, compared at the pads) does not rest on trusting the solver. Yosys exports each to AIGER; rIC3 (untrusted) writes a k-induction certificate; Certifaiger checks it with 9 SAT queries, and all 153 LRAT proofs are verified by cake_lpr, a formally verified proof checker (lrat_isa and lrat-trim agree). 32 of 32 covers are reached. 23 of 23 controls (a stuck program memory on every program, plus the five false helpers and the data-dependent branch of record) get a replayed counterexample and reject the certificate. | Yosys's front end and the half-clock rewrite `tt_xh` are trusted (the rewrite has its own check). The covers run on the half-clock model. One certificate per program and configuration. Which programs qualify still comes from the tested, unproved timing tool. | Counted run 49938190600 (home PC, 48 minutes), 17 of 17 PASS. [Results](../formal/certificates/RESULTS-N17-2026-12-17.md), [pre-registration](../formal/certificates/PRENOTE-N17-2026-12-17.md). |
| **Formal: accepted programs, each proved** | For each program the timing tool accepts, the toolchain builds a solver proof with no hand-written setup: two copies of the RTL run the program on different data, and no pin change can move to another clock edge for any data. Every accepted program under `sw/` is proved (23 of 23). Across the repository, including blind-test programs, 67 of 77 are proved, 10 are unresolved and none is refuted. `pemu.timing --certify` reports a pass only with a proof. | One pin map and clock divider 0 per certificate; engines one at a time; RTL pads at half-clock granularity. The 10 unresolved (all in `stranger/`) are not certified: 5 did not close in 60 minutes, and 5 closed but their reachability check was not reached or timed out, so those proofs could be vacuous. No counterexample was found for any. | Home-PC run 49759697511, all 8 controls as required. [Results](certify-results.md), [rules](../formal/certify/RULES-2026-12-16.md). |
| **Formal: shipped firmware against protocol specs** | Eight shipped programs (`uart_tx`, `uart_rx`, `eth_tx`, `ws2812`, `spi_master`, `i2c_master`, `irda_tx`, `sent_rx`) run on the engine RTL after the real host setup. For any data and any input timing within stated limits, over one or two frames at the stated clock setting, the line matches a checker written from the protocol's framing and tick timing (`eth_tx`: one frame of 18 bits). Eight planted program bugs are each caught ([formal/prog/sanity.sh](../formal/prog/sanity.sh)). | Bounded (1-2 frames), not inductive. `can_tx` and `dshot` are too long for the method. | [formal/prog/run.sh](../formal/prog/run.sh): 12 bounded checks and 12 reachability covers. CI `formal-programs` job, one shard per program plus the mutation checks ([test.yaml](../.github/workflows/test.yaml)); all eight also run in `./reproduce.sh --full` ([tools/reproduce.py](../tools/reproduce.py)). |
| **Formal: reflex latency** | For the shipped `reflex.pasm` on engine 0, OUT rises exactly 3 clocks after the edge that samples IN low (CLKDIV 0), for any host traffic outside engine 0's configuration, its enable, restart and loopback bits, and writes to the OUT pin, and any program on engines 1-2 that does not write OUT; exactly +1 clock per write to engine 0's program memory inside the response window, with IN held low (such a write can swallow a one-clock pulse); within [k + 3 + d, k + 3 + 2d] at CLKDIV d. Unbounded (k-induction), with covers and 4 checks that must fail. | One program and one pin pair; the input is sampled ideally (pad and routing delays are for the timed gate-level run and the bench). | [formal/lat_reflex.v](../formal/lat_reflex.v), [formal/lat_reflex.sh](../formal/lat_reflex.sh); CI `formal` job and `formal-pads` job `reflex` (run 48342880770, lock commit); [verification-details.md, section 3](verification-details.md#latency-what-host-traffic-and-other-engines-cannot-move-formallat_reflexsh); [isa.md 2.1](isa.md#21-ticks-and-timing). |
| **Formal: SPI host port** | For any SCK, chip-select and MOSI timing, every command, address, burst and write word reaches the register bus as sent. In a mode-0 read burst, every MISO bit is the register's bit, for any SCK level of at least four clocks. Unbounded (k-induction), with covers. | RTL only. The read-back proofs assume mode 0 and the four-clock SCK minimum. | [Results](spi-proofs-results.md): 15 of 15 prover calls passed on the lock commit's RTL, run [49753545555](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49753545555) ([pre-registration](../formal/deep/SPI-PREREG-2026-12-16.md), [formal-spi.yaml](../.github/workflows/formal-spi.yaml)). |
| **Formal: MAC constant time** | The MAC's busy time and its RAM request trace do not depend on operands, RAM words or the accumulator. | The MAC alone, not the engines that use it. | [formal/mac_run.sh](../formal/mac_run.sh): 6 negative checks. CI `formal` job ([test.yaml](../.github/workflows/test.yaml)). |
| **Mutation testing (hand-written)** | The checks notice realistic bugs. 81 bugs are planted one at a time in the RTL ([test/mutate.py](../test/mutate.py)) and every one must be caught. A separate tool-chosen set (300 mutants from Yosys) killed 271 of 300 in the pre-declared run ([47550608043](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/47550608043)) and 282 of 300 on the lock commit, after 5 tests were written against the first survivors (18 of the 282 are hangs, which the tool counts as kills); see section 4a. | The bugs were written by the people who wrote the tests. Zero-delay simulation cannot see a race between clock edges. | CI run: 10 shards (9 + 9 x 8 = **81/81 killed**). |
| **Gate-level simulation** | The chip tests run on the routed netlist. This is how the pad glitch in section 3 was found. | The three long bit-error-rate tests (left out of the timed run, skipped in the zero-delay run). The SRAM macros' internal timing, which comes only from the macros' own simulation models. | Zero delay: on the lock commit `05ab685`, gds run [48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016) passed GDS and precheck, and its zero-delay `gl_test` ran TESTS=184 PASS=181 FAIL=0 SKIP=3. Timed: [gl-timed.yaml](../.github/workflows/gl-timed.yaml) run [48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514) on the lock RTL, cell delays from the sign-off SDF at a 20 ns clock (50 MHz; the run logs `CLK_NS: 20` in every shard; wire delays, setup/hold checks and SRAM timing not included; those rest on static timing analysis): 178 of 178 tests pass at each of the typical, slow and fast corners (12 shards x 3 corners). The counts differ because the suite grew after sign-off: the lock commit has 184 chip tests; the timed run leaves out the 3 long bit-error-rate tests, the 2 tests that probe an RTL-only signal (skipped at gate level) and `test_vga_frame` (opt-in), so 184 - 6 = 178. At 60 MHz with cell delays, 181 of 181 chip tests pass at each of the slow, typical and fast corners. That is gl-timed run [48647611197](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48647611197), with a 16.667 ns clock. With wire delays and setup and hold checks added, 181 of 181 chip tests pass at the typical corner and 50 MHz. The simulator reported 507 timing violations. Every one falls while reset is asserted or on the first flip-flop of an input synchroniser. That is run [48674232422](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422); the classes are in [gl-slow66.md](gl-slow66.md#60-mhz-and-wire-delays-11-december). The A16 failure in section 3 was on an earlier candidate layout (run 48072982610, commit `57fb65ae`). |
| **Formal: gates equal RTL** | Register-matched sequential equivalence of the lock commit's routed netlist (gds run 48342849016) against its RTL: 2,813 comparison points (24 output bits, 370 SRAM input pins, 2,412 next-state checks, 7 MAC checks), 0 non-equivalent, with the four SRAMs as black boxes. A planted netlist fault is caught. | Functional equivalence only: no delays. Manual dispatch, not on every push. | [formal/gates_eq.sh](../formal/gates_eq.sh); gates-eq run [48392034294](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48392034294) on the lock netlist; [verification-details.md, section 3](verification-details.md#gates-equal-rtl-sequential-equivalence-formalgates_eqsh). |
| **Layout read back from the GDS** | KLayout extracts the submitted GDS (SHA256 `620bb361…`) from its shapes; every placed cell is shape-identical to its PDK cell; the extracted netlist matches the sign-off `pnl.v` (40,492 of 40,492 nets, 94,829 of 94,829 instances) and is proved equal to the RTL with `formal/gates_eq.sh` (2,412 checks). Two planted faults (a deleted via, a Metal2 short) are each caught. | LibreLane's own LVS extracts from the routed DEF, not the GDS, and treats the standard cells as black boxes; this check exists to close that gap. Pad and analogue behaviour are not covered. | [layout-eq 48418705299](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418705299) · [docs/layout-eq.md](layout-eq.md) |
| **Code coverage** | Verilator line, branch and toggle coverage of `src/` over the core and chip suites, on the lock commit: lines 985/989 (99.6%), branches 399/400 (99.75%), toggles 11,272/11,610 (97.09%) ([coverage run 48424182566](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48424182566)). Earlier, eight directed tests closed 231 missing counters. | The 338 uncovered toggle directions on the lock commit are not classified one by one. Coverage shows a line ran, not that its result was checked. | [test/coverage/README.md](../test/coverage/README.md), [holes.tsv](../test/coverage/holes.tsv). |
| **Random-program fuzzing** | Three random engine programs with DMA and SPI host traffic, RTL (Verilator) against the model on every clock, with an automatic reducer. The assembler fuzz (1,010,000 inputs) found 0 crashes and 0 round-trip failures, and found one bug: out-of-range `.trap`/`.wrap` targets, now rejected. | Local and manual-dispatch runs only. | [test/fuzz_programs.py](../test/fuzz_programs.py), [test/fuzz_evidence/README.md](../test/fuzz_evidence/README.md), [fuzz-programs.yaml](../.github/workflows/fuzz-programs.yaml). |
| **sigrok cross-check** | Our traces are decoded by sigrok's protocol decoders, which other people wrote from the specs. 28 scenarios are decoded ([sw/pemu/independent.py](../sw/pemu/independent.py)), plus 6 real-speed variants (`--timing real`); every decoder with built-in timing is judged at real speed. The unmodified `sigrok-cli` must produce the same annotations as our in-process stand-in. | Traces come from the model, not the RTL. sigrok does not check everything; missing checks (CAN CRC, 1-Wire CRC) are added from the spec. | [sigrok.yaml](../.github/workflows/sigrok.yaml), called from `test.yaml`: `sigrok / apt` and `sigrok / source` pass in the CI run. |
| **Stranger blind test** | Fresh AI agents (with the decoder source visible: [access rules](../stranger/README.md#the-rules); not a hidden test) wrote firmware for protocols drawn at random from a public beacon, or listed in advance. sigrok judged the results. **67 of 68**: sigrok logic-level decoders accept a transmitter written blind by a fresh AI agent: 60 of 68 at the first attempt, 67 with retries; the 68th passed in a labelled follow-up (ir_irmp, after a rig fix). Counted under the rules fixed before Round 3: 60 by the end of Round 3 (tests 1 and 2, the sweep and Round 3, each at its first attempt; Test 1's nine were written for an earlier manual and pass unchanged on this chip's model) and 7 in Round 4 (second attempts by fresh agents: five after an access breach, two after a harness fault or a failed first attempt). Two counted passes use host help (morse, usb_power_delivery). Judged by sigrok on the reference model, transmitters only. The 60 counted through Round 3 were rerun on the RTL with every host access over SPI: 57 decode, and the RTL equals the model on every clock in all 60. The FlexRay attempt and test 1's LFAST attempt fail because SPI cannot feed them fast enough as written; dcf77, at its declared 10 kHz clock, misses its first minute marker. All 68 attempts were later rerun on the RTL the same way: 65 of 68 decode ([run 48439202059](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059)). Rounds, counts and reruns: [below](#blind-tests-rounds-and-counts). | Transmitters only. Receivers had a [separate blind round](../stranger/RECEIVE-RESULTS.md). On the FPGA, only the stand-in judged [Round 6](../stranger/ROUND6-BOARD-RESULTS.md). It decoded 19 of 37 attempts. Both the stand-in and sigrok-cli [judged Rounds 7c and 7d](lab-2026-12-14.md#blind-transmitters). The private container replays of the sigrok-cli judges, pre-registered for Rounds 3 and 4, ran on 10 Dec and give the same verdict for every attempt: 28 agree, 0 differ ([results](../stranger/REPLAYS-RESULTS.md); the run is private). | [stranger/README.md](../stranger/README.md); [ROUND3-RESULTS.md](../stranger/ROUND3-RESULTS.md), [ROUND4-RESULTS.md](../stranger/ROUND4-RESULTS.md); `stranger-rtl` set=blind60 run [48399534695](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48399534695) ([blind-controls.md](blind-controls.md)); every counted attempt replayed in sigrok-cli: sigrok run [48380874842](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) (the 60), [48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499) (Round 4's seven). |
| **Outside tests from the spec alone** | An outside agent (OpenAI's ChatGPT agent) wrote 180 tests from the public spec without seeing our code: 60 unprompted and 120 aimed at eight coverage areas we named. No test was edited; the harness was adapted for v5. RTL: 164 pass, 16 fail. Model: 162 pass, 16 fail, 2 skipped. All 16 failures test the older register behaviour that v5 changed on purpose (11 are the host RAM pointer no longer wrapping at word 127). | The tests were written for an earlier version of the spec. Run locally, not in CI. | [sealed/results/round1-on-v5.md:9](../sealed/results/round1-on-v5.md), [round1b-on-v5.md:9](../sealed/results/round1b-on-v5.md), triage files beside them. |
| **FPGA board** | The bitstream builds in CI. The FPGA bridge, the host tool and the self-tests pass in simulation. On a Basys 3 (chip clock 50 MHz), timed by a XIAO RP2040 at 5 ns samples: the reflex band is 20.0 ± 0.3 ns wide and does not move under host traffic (5,000 to 20,000 edges per mode), except that 8 of 20,000 edges land one clock later while the host writes program memory, the one case the proof allows; the DMX-to-WS2812 bridge latency is 39.655-39.775 µs on all 5,000 frames (fitted window 39.652-39.772 µs): 120 ns wide as predicted, at a position the first prediction missed by one clock and that was corrected after the run ([bridge.md](bridge.md), [board-probe.md](board-probe.md)). Ten protocol captures from the board's pins (UART at three rates, CAN at two, DALI, DMX512, NEC, 1-Wire, WS2812), recorded by the XIAO as a logic analyser, decode the same in our stand-in and in Ubuntu's `sigrok-cli` (10 of 10); the five with a known payload decode to it. The WS2812 capture decodes, but its low times (955-960 ns for a 0, 355-360 ns for a 1) were outside the datasheet windows, so that witness records FAIL; the firmware was fixed in `d41a6622` and the board recapture measures 835-840 ns and 470-480 ns, inside the WS2812 and earlier WS2812B windows but under the WS2812B V5 1-bit low minimum of 580 ns; the shipped program was then lengthened to a 600 ns low time, and on 14 December, during the live-reload run, a XIAO RP2040 timed its waveform on the board at 10 ns steps: highs of 355-365 ns (0) and 715-725 ns (1) and lows of 590-960 ns on all 41,791,064 bits, inside the WS2812B V5 windows; no LED was attached ([witness](../test/board/2026-12-09-capture/README.md), [recapture](../test/board/2026-12-09-capture-ws2812/README.md), [live-reload run](../test/board/2026-12-14-lab/swap3/README.md)). On the lock commit's bitstream the same ten one-pin protocols pass sigrok-cli and every limit they were measured against (WS2812 against the WS2812 table only; its T1L fails WS2812B V5) ([capture-lock](../test/board/2026-12-09-capture-lock/README.md)). An outside UART, an XIAO RP2040's hardware UART, received 1 MiB from Chronium byte-exact at 115,741, 231,481 and 1,562,500 Bd ([forward](../test/board/2026-12-09-xiao-uart-hw-forward/README.md)); the other way 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (glitches on the pin are the likely cause, not proven) make that witness FAIL ([reverse](../test/board/2026-12-09-xiao-uart-hw-reverse/README.md)). Controls broken on purpose ([controls-broken](../test/board/2026-12-09-controls-broken/README.md), FAIL by design): a flipped instruction bit and a moved pin are caught, but the edge-against-model comparison misses CLKDIV + 1 (its straight-line fit absorbs a uniform rate error); only the datasheet windows catch it. An 8-hour overnight soak (9-10 Dec) compared all three engines with the model in 196 lockstep runs (294,000 ticks, 0 mismatches) and ran 1,204,253,046 BERT bits through the on-chip loopback with 0 errors; 11 programs were rerun after a lost USB reply, and each rerun passed ([board-soak.md](board-soak.md)). A second overnight soak on the board ran 357,000 lockstep ticks with 0 mismatches. It sent 1,004,191,077 loopback bits with 0 errors. It lost 0 USB replies, and the first soak lost 11. Its limits are in [board-soak-2026-12-11.md](board-soak-2026-12-11.md). On 10 Dec, in a university lab (Rohde & Schwarz RTB2004 scope, 1:1 wire leads): the UART transmitter's edges sat on its 8.64 µs bit grid (one capture: 12 edges within 0.8 ns of the grid); the reflex band was 20.8 ns wide in all three traffic cases, read from screenshots (about ±2 ns, no event count); an SGTL5000 codec returned CHIP_ID 0xA011 over I²C; a XIAO RP2040 I²C target passed with clock holding up to 1,000 µs; lwIP on the XIAO answered ARP and 10 of 10 pings, 0 bad frame checks ([test/board/2026-12-10-lab](../test/board/2026-12-10-lab/README.md); [write-up](writeup.md#a-scope-and-real-devices-10-december)). That evening, at home, a Mac enumerated the board as a low-speed USB keyboard (17 control requests, address 1) and took every key report of the text it typed, 38 reports in one run and 1,060 in the next; the engine did the wire protocol and every timed answer, Python on the same Mac chose the descriptors and key codes ([records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)). | An FPGA, not the chip. One board, one run. A sampled edge timer, not a scope: levels after the RP2040's synchroniser, absolute times ±1 sample, WS2812 bytes not decoded. The day suite's lockstep covered engines 0 and 1 only (240 ticks, programs labelled v4 in the tool's output; [suite](../test/board/2026-12-09-suite/README.md)); the soak's three-engine lockstep used a host tool not on main and a bitstream it did not record ([board-soak.md](board-soak.md)). | [board-probe.md](board-probe.md), raw data in [media/board/](media/board/); captures in [board-capture-2026-12-09/](https://github.com/jeddfadhley/protocol-emulator-asic/tree/4777d9f1/docs/board-capture-2026-12-09), `board-capture` run [48370602267](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48370602267); [basys3.yaml](../.github/workflows/basys3.yaml) run 48057762085 (`93ae444`, an earlier commit; not yet rebuilt on the lock); [fpga-ports.yaml](../.github/workflows/fpga-ports.yaml). |
| **FPGA board: every program against the model** | On 15 December the Basys 3 replayed the test inputs of every shipped program and of the blind hand-ins before Round 5. A player in block RAM drove all 16 chip inputs at 50 MHz, and a recorder stored every output change with its clock number. 247 of 247 included units matched the model's trace on every clock, with 0 differences, on every output pin, output enable and SPI MISO. The run was declared before it ran. A first attempt stopped on a bitstream fault and is published as it fell ([attempt 1](../test/board/2026-12-15-board-all-attempt1/README.md)). `check_witness.py --control` breaks 3 copies on purpose, and all 3 fail. | An FPGA, not the chip. One board, one run. The bitstream adds a player and a recorder, so it is not the lock bitstream. The units are those on main at `800398b5`: Round 5 and the other-vendor hand-ins are not in it. One sweep hand-in was left out before the run because it does not load. Two long calls (DAC, plasma) were cut short, as declared. | [witness](../test/board/2026-12-15-board-all/README.md), [declaration with Amendment 1](../test/board/declarations/2026-12-15-board-all.md); bitstream SHA-256 `88718f5f…` from `12bbbeb9`; `python3 tools/check_witness.py test/board/2026-12-15-board-all` |

One command runs the main checks: `./reproduce.sh`. Its quick mode uses 40
random seeds and CI uses 150 ([tools/reproduce.py](../tools/reproduce.py)).

## Gate level: corners, power-on and every program

- **What the gate-level runs with delays simulate:** cell delays from the sign-off SDF. The SRAM macros are untimed, except in one later check with my own timing model ([test/silicon-checks/](../test/silicon-checks/README.md)). Except in the one wire-delay run below, wire (interconnect) delays are not applied and there are no setup/hold checks. A pass shows the logic is right with cell delays; whether the layout meets a clock speed rests on static timing analysis. The evidence is strongest at the 50 MHz run clock, where every setup check passes under our own constraints.
- **60 MHz, three corners** ([gl-slow66.md](gl-slow66.md#60-mhz-and-wire-delays-11-december)): At 60 MHz with cell delays, 181 of 181 chip tests pass at each of the slow, typical and fast corners. Cell delays only, as above (run [48647611197](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48647611197)).
- **Wire delays and setup/hold checks, typical corner, 50 MHz** ([gl-slow66.md](gl-slow66.md#60-mhz-and-wire-delays-11-december)): With wire delays and setup and hold checks added, 181 of 181 chip tests pass at the typical corner and 50 MHz. The simulator reported 507 timing violations. Every one falls while reset is asserted or on the first flip-flop of an input synchroniser. The run fails on a violation of any other kind (run [48674232422](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48674232422)). The SRAM macros are still untimed.
- **66 MHz, slow and fast corners** ([gl-slow66.md](gl-slow66.md)): 178 of 178 chip tests pass at both corners at 15.15 ns, and 200 of 200 random programs equal the Python model at every pin, enable and MISO sample (runs [48419321349](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48419321349), [48445320927](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445320927)). Run 48419321349 shows red: its chip-test shards and their merge passed, and the job that failed, `fuzz-merge`, compared pins sampled before reset; that comparison was corrected and the random programs rerun green as 48445320927. The green record of the chip tests at 66 MHz is `gl-timed` run [48442610619](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48442610619): 181 of 181 at all three corners, with a later test list that has three more tests.
- **Power-on with every flip-flop and memory word unknown** ([gl-xprop.md](gl-xprop.md)): across 212 fresh simulations, no unknown value reaches a pin, an output enable or engine timing state after reset; pins are defined within 2 clocks (run [48445324960](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48445324960)).
- **Shipped programs on the timed netlist** ([gl-programs.md](gl-programs.md)): 156 jobs, 12,915,518 clocks, every output pin equal to the model on every clock except MISO (`uo_out[7]`), which is not compared, 0 mismatches (run [48646348452](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48646348452): 68 of the 68 shipped programs as they stand; the four shortened variants are not run; the per-program table on the linked page is from an earlier run of 66 programs, and this run's totals are in that page's first paragraph).
- **Data and edge times, wire delays, three corners** ([gl-claim.md](gl-claim.md)): 8 data patterns per program on the routed netlist with cell and wire delays. All 17 qualifying programs pass at the typical, slow and fast corners: no pin edge moves to another clock, and each pin's delay has a 0 ps spread across data. The branching UART control moved 263 edges at each corner. The run used a private self-hosted runner, so its run page is not public; its record, with every raw edge and a re-check script, is in [test/gl-claim-results/](../test/gl-claim-results/README.md).
- **Timed memories, hold margin and reflex, 21-22 Dec** ([test/silicon-checks/](../test/silicon-checks/README.md)): with the four memories timed, the 17 qualifying programs pass at all three corners; at the slow corner, 18 warnings were sorted after the run, as the record explains. Internal hold slack stays positive across five wire-delay scales, smallest +0.075 ns. Reflex latency, gate-level with timing, slow and fast: the only failure came from the simulator marking an input synchroniser's first flip-flop unknown when a pin changed at a clock edge. With timing checks removed from those 16 first-stage flip-flops only, it passes: 60.5-81.1 ns, band under 20.1 ns, as pre-registered. Every other selected chip test passed at both corners. Power-up hold warnings before reset remain open. The runs used my private runner; every result is in the folder.
- **Reset released at every point of the clock** (`test/test_reset_release.py`): reset is let go at each 0.1 ns step of the 20 ns clock. At every step the chip comes up, answers with its ID and sends a UART message: 200 of 200 on the RTL and 200 of 200 on the timed gates, typical corner (run [48646348452](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48646348452)). What this does not show is under Limits.

### Counting programs

One set of units is used in every document:

- A **program** is one `.pasm` file in `sw/programs`. There are 72: 68, plus four shorter variants of existing programs: two found by the superoptimiser (`edge_stamp_min`, `edge_stamp_any_min`) and two shortened by hand and checked by it (`uart_tx_min`, `irda_tx_min`).
- A **configuration** is a program with the engine settings its scenario uses, as [timing-table.md](timing-table.md) lists it. There are 73, because `pulse_bits` is listed with two settings. Every timing count is in configurations: 25 write no output pin, and of the 48 that write pins, 17 are not flagged and 31 are flagged.
- The **programs-on-gates run** counts programs and leaves out the four variants, so its full set is 68. Its green run has all 68 (the per-program table in [gl-programs.md](gl-programs.md) is from an earlier run of 66).
- **27 protocols** is the catalogue in [new-protocols.md](new-protocols.md#every-program-with-its-size).
- The **68 sigrok decoders** of the blind tests are a different 68: decoders, not shipped programs.

## Blind tests: rounds and counts

The headline is **67 of 68** sigrok logic-level decoders (60 of 68 at the first
attempt, 67 with retries), counted under the
rules fixed before Round 3 ([ROUND3.md](../stranger/ROUND3.md),
[ROUND4.md](../stranger/ROUND4.md)). That is 60 by the end of Round 3 (tests 1 and 2, the sweep and Round 3, each at its first attempt; Test 1's nine were written for an earlier manual and pass unchanged on this chip's model) and 7 in Round 4 (second attempts by fresh agents: five after an access breach, two after a harness fault or a failed first attempt). Two counted passes use host help (morse, usb_power_delivery). Judged by sigrok on the reference model, transmitters only. Where each count comes from:

| Round | Counted | What to know |
|---|---|---|
| Test 1 (draw 1) | 9 of 10 | Written for the earlier v4 chip and manual; the nine pass unchanged on this chip's model. usb_power_delivery and morse use host help (the host computes the CRC-32; the host looks up the dot-dash table). |
| Test 2 (draw 2) | 10 of 10 | |
| Catalogue sweep | 22 of 28 | 27 on the raw verdicts; five agents that touched shared files and ir_rc5 (a sandbox-only file) are withheld. The breach rule is retrospective, and the attempts were committed after the seed was published, unlike Rounds 3 and 4 ([SWEEP-RESULTS.md](../stranger/SWEEP-RESULTS.md)). dcf77 declares a 10 kHz chip clock. |
| Round 3 | 19 of 19 | Attempts pushed before the drand seed; 0 breaches. ir_nec declares a 1 MHz chip clock ([ROUND3-RESULTS.md](../stranger/ROUND3-RESULTS.md)). |
| Round 4 | 7 of 8 | Second attempts by fresh agents: five after an access breach, swim and ir_rc5 after a harness fault or a failed first attempt ([ROUND4-RESULTS.md](../stranger/ROUND4-RESULTS.md), run [48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499)). |
| Follow-up | 1, not counted | ir_irmp, after a fault in our own workflow step; passes with host help (run [48418378555](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48418378555)). |

**On the RTL.** All 68 attempts were rerun on the lock RTL with every host
access over SPI, under a [pre-registered](../stranger/RTL-SPI-ALL.md) plan:
65 of 68 decode (these are the earlier rounds' transmitters, not Round 5's,
which by chance also scored 65 of 68), and the RTL equals the model on every clock of all 68
(155,376,762 clocks; run
[48439202059](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059),
[results](../stranger/RTL-SPI-ALL-RESULTS.md)). An earlier rerun of the 60
counted through Round 3 gave 57 of 60 ([blind-controls.md](blind-controls.md)). The FlexRay attempt and test 1's LFAST
attempt fail because SPI cannot refill their FIFO fast enough as written (a
later LFAST attempt with no host reads passes); dcf77 misses its first minute
marker at its 10 kHz clock. The 68 are the 60 counted through Round 3 and
Round 4's eight attempts. One of those eight, ir_irmp, is not among the
counted 67, so of the 50 decoders the chip had no program for, 47 decode
on the RTL and 46 of the counted 49 do.

**On the FPGA board.** Round 6 ran 37 of the attempts on a Basys 3: 19 of 37
decode, by one judge of the planned two, against a prediction of 31
([results](../stranger/ROUND6-BOARD-RESULTS.md)). On 14 Dec both judges ran.
Round 7c, the first complete run and the result of record, passed 21 of 37
([judge run 49268770868](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49268770868) (commit `f13a57fc`)). Round 7d, a partial
rerun after the input grounds were added, ran 35 and passed 27 of 37; `i2c`
and `wiegand` were not rerun ([judge run 49287676525](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49287676525) (commit `e477020f`)).
Of the 26 new targets among the 37, 7c passed 12 and 7d passed 18; the 26
include `ir_irmp`, which the model score leaves out. Both rounds ended with
harness faults on `counter` and `stepper_motor`, and 7c also on `spdif`
([lab record](lab-2026-12-14.md#blind-transmitters)).

**Judges.** Every counted trace decodes the same in sigrok-cli built from
source (run [48380874842](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48380874842) for the 60; Round 4's seven
in run [48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499)). The private container replays pre-registered for Rounds
3 and 4 ran on 10 Dec: 28 agree, 0 differ ([results](../stranger/REPLAYS-RESULTS.md); the run is private). The agents could read the decoder source, so it is
not a hidden test.

### Later rounds

Run after the count above and not part of it. Each result is as its page states it.

| Round | Result | Record |
|---|---|---|
| Round 5 (all 68 decoders, fresh agents) | 65 of 68 pass every judge with no host help and no breach | [ROUND5-RESULTS.md](../stranger/ROUND5-RESULTS.md) |
| Round 8 board replay, 15 Dec | 36 of 37 blind transmitters decode from the Basys 3's pins by both judges with `send()` carried by packet RAM and DMA (predicted 34, range 30 to 36). Rounds 6, 7c and 7d (19, 21, 27) stand | [ROUND6B-RESULTS.md](../stranger/ROUND6B-RESULTS.md) |
| Follow-up timing proofs, 15 Dec | All 8 programs the counted run left UNKNOWN proved, with helper invariants that are themselves proved; both negative controls failed as required. Declared first, one setup deviation | [ni-all2-results.md](ni-all2-results.md) |
| Round 5 effort per blind program | Median 8.3 minutes (1.7 to 48.6), $1.51 at list price, 23 turns, 4 or more commands that ran the model, 40-word program. Exact simulator runs are not logged | [ROUND5-EFFORT.md](../stranger/ROUND5-EFFORT.md) |
| Round 5 controls | 514 of 607 controls rejected, over 68 hand-ins | [ROUND5-CONTROLS-RESULTS.md](../stranger/ROUND5-CONTROLS-RESULTS.md) |
| Invented protocols | Claude 27 of 30, GPT 23 of 30 pass on the model and the RTL; the other 10 pass with host help; no fail. The protocols, their novelty review and both decoders are Claude's, so the two scores are not a neutral comparison of vendors | [INVENTED-RESULTS.md](../stranger/INVENTED-RESULTS.md) |
| Invented protocols on the layout's gates, 20 Dec | All 60 hand-ins pass in 180 of 180 gate-level runs at three corners, as predicted. Cell delays only, no wire delays. The ten with host help keep that grade. The rules were sealed privately before the run and published with the result | [INVENTED-GATELEVEL-RESULTS.md](../stranger/INVENTED-GATELEVEL-RESULTS.md) |
| Timing with a fixed header, 20 Dec | For four more programs (JTAG, SWD and the two Ethernet transmitters), timing depends on a length or read/write word but not on the rest of the data: with that word fixed, changing the rest moves no pin change. Proved for 4 of 4 on the second run. The first run proved 3 of 4, and its proof setup was then repaired. Not added to the 17. The rules were sealed privately before each run and published with the result | [RESULTS.md](../formal/header-class/RESULTS.md) |
| Cross-vendor receive (GPT agents) | Phase A 8 of 8, phase B 29 of 30 pass the hidden test on the model and on the RTL (the third judge, sigrok-cli, checks the test signals, not the hand-ins; phase A's task sheets and hidden tests were public beforehand); phase B is 24 of 30 under the literal host-help reading | [XVENDOR-RESULTS.md](../stranger/XVENDOR-RESULTS.md) |
| Coverage sweep (10,000 variants of one parametrised program) | 5,233 of 5,233 feasible variants pass on the model (4,767 infeasible); 40 of 40 sampled pass on the RTL | [REPORT.md](../sw/tests/sweep-protocols/record/REPORT.md), [RTL-SAMPLE.md](../sw/tests/sweep-protocols/record/RTL-SAMPLE.md) |
| Spec judges (shipped programs, not blind) | 34 of 48 pin-driving programs meet every checked limit; 2 violate at least one; 12 have no public timing spec. Judged on the Python model, with ideal edges | [spec-judges.md](spec-judges.md) |

**Two of the runs cited above show red on GitHub.** Neither failure touches a verdict.

- Round 5, sigrok run [49464691117](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49464691117): the `source` job recorded every Round 5 verdict, then failed on its `ir_irmp` step. That step judges traces from earlier rounds, which `set=round5` does not export ([ROUND5-DEVIATIONS.md, deviation 9](../stranger/ROUND5-DEVIATIONS.md#9-judge-2-rerun-the-result-of-record-one-failing-step-outside-round-5-15-dec-2026)). On 23 December this job [ran green on `main`](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/51195977585/job/161140199622): sigrok read all 68 hand-ins. The grade of 65 also counts the RTL judge and host help.
- Cross-vendor, run [49504565904](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49504565904): only the `kit` job failed; every export and RTL job passed. A kit test written before phase A still asserted that no hand-in existed (`sw/tests/test_xvendor.py`). The test was fixed after phase B ([XVENDOR-RESULTS.md, Deviations 1](../stranger/XVENDOR-RESULTS.md#deviations)).

Protocols with a program that passed its judge on the RTL, all rounds and shipped programs together: [protocol-coverage.md](protocol-coverage.md) (64 real-world protocols). Judge strictness and cost per hand-in, draft: [METRICS.md](../stranger/METRICS.md).

## Pin timing is fixed by the program

Every instruction takes exactly 1 + delay ticks, plus any ticks spent waiting. A proof checks one engine's RTL against a spec written from the manual, tick by tick ([ISA conformance](../formal/isa.sh)).

A second proof covers the whole chip at the pads. It shows that data cannot add a pin-change instant, for runs of any length. Its condition is that every value a branch or wait reads is equal in both copies of the chip. So for programs that meet the condition, the listing tells you when a pin can change before the program runs. The data only chooses which of those changes happen. [Proof and its limits](verification-details.md#at-the-pads-on-the-whole-chip-formalni_padsh)

A third proof covers every program at once, with the line decoders and the pins that read the chip's own outputs back (18 December). If every instruction passes the taint rule, data cannot move a pin change to another clock or half clock. It compares two runs with the same host commands and outside signals. [What it leaves out](#1-verification-matrix) · [Results](../formal/oblivious-chip-loop/RESULTS-2026-12-18.md)

Three details of the second proof, at the pads:

- A host write into an engine's program memory can add one clock.
- The proof cuts the SPI slave, the memories, the MAC and the line decoders to free inputs. It resolves time to the half clock, 10 ns at 50 MHz.
- 48 deliberately broken versions of the proof must each fail. They run in a reduced harness, with one step per clock, engines 1 and 2 off and no host reads. The one-engine proof that `./reproduce.sh --only ni` runs has 17 negative checks of its own: 13 weakened proofs and 4 RTL mutants.

Of the 48 shipped programs that drive pins, 17 qualify for the all-data guarantee and 31 are flagged by the timing tool ([table](timing-table.md)). That split comes from the tool, not from the proof. A separate [end-to-end proof run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48915501079) (commit `6ad9b957`) proved 9 of the 17 qualifying programs and left 8 inconclusive. A [declared follow-up](ni-all2-results.md) ([run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49629359931)) proved those 8 with added helper invariants that are themselves proved, so all 17 are proved end to end. A declared run on the model gave each of the 73 configurations a checked timing class, tested and not proved. It found no data-dependent movement in the 17 on the code it reached, and it did not drive 6 of the 73 far enough to judge, one of the 17 among them ([record](../sw/tests/TIMING-ALL72-RESULTS.md)).

UART transmit, the SPI controller and `ws2812` qualify. `ws2812` sends every bit in 11 ticks and meets the WS2812B V5 limits ([spec audit](spec-audit.md)). `ws2812_bridge` is flagged, because its 1 bit is one tick longer than its 0. The tool flags these required protocols:

| Protocol | Why the tool flags it |
|---|---|
| I²C (`i2c_master`, `i2c_stream`) | START and STOP flags in each host word decide which bus condition is written next. `i2c_stream` plays fixed-rate symbols but drives SCL from the data and then waits for SCL, so the bus's rise time can move later edges |
| USB (`usb_ls_tx`) | packet length is data: bit stuffing makes it depend on the bytes, and the end-of-packet marker ends the loop |
| Ethernet (`eth_tx_fcs`) | the frame length comes in the host's word, so where the frame ends is data |
| CAN (`can_tx`) | the transmitter reads the bus back for arbitration and ACK and stops driving when it loses, as CAN requires |
| JTAG (`jtag`) | the firmware takes the cycle count (1 to 64) from the host's command word, so where a scan ends is data |
| SWD (`swd`) | the firmware's command word sets each phase's bit count and direction (read or write) |

For JTAG and SWD, the gaps between commands are whole bits.

## 2. The timing guarantee, step by step

The claim: **for the 15 protocol outputs, the program fixes the half
clocks in which a pin can change; the data only chooses whether it does.**
This holds when every branch and wait decides the same way for all data
(Theorem P), or the program makes no data-dependent decision (Theorem C).
The data can still choose which of the fixed instants carry an edge: a
`skip` can cancel one listed write and leave a later one. The argument has
seven steps. Each step names its evidence and what it rests on.

1. **Clock to tick.** An engine ticks every CLKDIV + 1 clocks. A host
   instruction-memory write (a freeze) can stretch one gap by one clock.
   Proven for every reachable state ([src/pe_engine.v](../src/pe_engine.v),
   `formal/run.sh`).
2. **Tick to instruction.** A completing instruction loads exactly its
   delay field, so it takes 1 + delay ticks. Delay ticks write no pin,
   flag or FIFO. A stalled instruction holds its PC and starts no delay
   ([src/pe_engine.v](../src/pe_engine.v)). So an
   instruction's length depends only on its encoding and on whether it
   stalls.
3. **Instruction to pin opportunity.** The ISA fixes which pins each
   instruction may write and on which edge: after the rising edge, or
   after the falling edge for `late`. This includes side-set, the
   differential mirror, host pin writes and reset. Call that set *Opp*.
   The footprint lemma proves that what the RTL actually writes is always
   inside *Opp* ([formal/ni_pad.v](../formal/ni_pad.v)).
4. **Data cannot add an opportunity.** Take two whole chips with the
   same program, the same configuration writes and host accesses on the
   same clocks, and free data everywhere else. If every control decision
   reads the same values in both (Theorem P), or the program makes no
   data-dependent decision (Theorem C), then each pad's value and output
   enable change only in the same set of half clocks in both chips.
   k-induction proves this for runs of any length, on the chips' real
   output ports, with both edges modelled
   ([formal/ni_pad_chip.vh](../formal/ni_pad_chip.vh)).
   The RTL's own `done`, `jump` and `annul` signals are asserted equal,
   never assumed.
5. **The assumptions are each needed.** 48 negative checks weaken one
   assumption or break one piece of the harness, and each must produce a
   counterexample. All 48 do (`formal-pads` run 48342880770 on the lock commit). So the proof
   is not vacuous, and no listed assumption is redundant, as shown in the
   reduced harness the negative checks use (one step per clock, engines
   1-2 off, no host reads; [formal/ni_pad_sanity.sh](../formal/ni_pad_sanity.sh)).
6. **The model shows the same timing.** Lockstep found the RTL equal to
   the model on every clock it compared (20 million random clocks in the
   last long run). That is a test, not a proof. On it we take cycle counts
   from the model or the assembler's reports as the RTL's cycle counts.
7. **The netlist keeps it.** The gate-level re-run checks that the routed
   netlist behaves as the RTL clock for clock. Static timing sign-off
   checks that every timed path, register to pad included, meets the clock
   under the template's assumed 4 ns pad delays (pad outputs are half-cycle
   paths; section 4). On
   the routed chip, an edge therefore appears at its RTL half clock plus
   that pin's fixed clock-to-pad delay.
   A timed gate-level test with wire delays checks this directly. For the
   17 qualifying programs, at three corners, the data moved no pin edge,
   and a branching UART control did ([gl-claim.md](gl-claim.md)).

**Where the argument stops.**

- Step 7 is simulation plus static timing, not a proof. The proof is on
  the RTL. Clock-to-pad delay differs from pin to pin.
- Glitch freedom on the routed chip is not proven. Section 3 has a case
  where an earlier routed netlist glitched during reset. The fix is proved
  on the RTL, and the lock layout passed the same test at gate level
  ([gds run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016)).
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
([test/test.py](../test/test.py)) drives GPIO 0 high
with a pull-up on the pin, asserts reset between clock edges, and fails if
the resolved pin ever falls.

**What happened.** The test passed on the RTL and on a locally synthesised
netlist. On a routed 66 MHz candidate layout, in CI gate-level simulation,
it failed: "GPIO 0 fell at 912150.003 ns" (run 48072982610). Up to the
cancellation at test 149 of 173, every other test passed.

**Cause.** At reset, the pad's output enable (`pin_oe`,
[src/pe_core.v](../src/pe_core.v)) and its data controls
(`pad_if_low`/`pad_if_high`) clear
in separate flip-flops. The pad data is combinational after them
([src/project.v](../src/project.v)).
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
that pad outputs are reset-determined. On the routed layout of the lock
commit `05ab685`, which carries the fix, `test_a16_reset_drive_to_release`
passed in the zero-delay gate-level run (`gds` run
[48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016), job `gl_test`).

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
([test/rtl_bench.py](../test/rtl_bench.py)) waited for a
rising edge before its first sample, so it skipped the first clock after
start. Every event it stamped was one clock early. A clock-by-clock trace
over 511 rising edges showed that fixing the monitor moved its timestamps
by exactly one clock and changed no RTL signal. The RTL, the model and the
firmware all drive the reply at clock 485.

**Fix** (commit `65634bd`, tests only; chip unchanged). The monitor now
samples from the first clock. A startup regression checks that the
monitor and the stimulus count the same clocks
([test/test.py](../test/test.py)). The trigger test now
asserts exactly 485 clocks for aligned frames, and the phase-offset values
to within one clock ([sw/pemu/more/ethtrigger.py](../sw/pemu/more/ethtrigger.py)).

**What it means for the claim.** 485 clocks (9.70 µs at 50 MHz) holds when
measured from the sender's scheduled end of TP_IDL, in aligned simulation.
Measured from the last transition on the receive pad, the figure is 483.5
clocks. [ethernet.md](ethernet.md) gives both.

More bugs found by the checks are listed in
[verification-details.md, section 10](verification-details.md#10-bugs-found-by-this-process).

## 4. Known limits

The six short limits, as the site's Verification page lists them:

- No silicon. The same RTL runs on a Basys 3 FPGA board. A XIAO RP2040's hardware UART received 1 MiB from it byte-exact at 115,741, 231,481 and 1,562,500 Bd; the other way, 1 MiB arrived byte-exact at all three rates, but 4 stray bytes and 1 RX overflow event at 1,562,500 Bd (glitches on the pin are the likely cause, not proven) leave that witness a FAIL. An SGTL5000 audio codec and an RP2040's I²C block have answered over I²C. A Raspberry Pi Pico's hardware SPI port exchanged data with it on 14 Dec: Chronium as device passed on its first run, and as controller it failed once and passed on the second rerun. A Mac enumerated the board as a low-speed USB keyboard and took the text it typed: two runs on one Mac, with the descriptors and key codes chosen by Python on that Mac. An lwIP network stack answered pings over two 3.3 V logic wires, with frames built by the host, not through an Ethernet transformer.
- The timing proof covers digital edges at the pads, not pad delay, glitches, the SPI MISO pin or the memories, and only programs whose branches and waits do not depend on the data. Which shipped programs qualify comes from the tested, unproved timing tool (17 of the 48 programs that drive pins), and all 17 are proved end to end: 9 in the first counted run and 8 in a declared follow-up that added helper invariants, themselves proved.
- The blind transmitters were judged in simulation, apart from 37 rerun on an FPGA board. There one judge decoded 19 of 37 in Round 6, and both judges passed 21 of 37 in Round 7c, the result of record, and 27 of 37 in the partial rerun 7d, which ran 35. Of the 26 new targets among the 37, 12 passed in 7c and 18 in 7d. Fed from packet RAM by DMA in Round 8, 36 of 37 decoded. Those 37 came from earlier rounds, whose agents could read the decoder source. Round 5's agents could not.
- The proof for every program leaves out the multiply unit's instructions, the SPI port's serial timing and output, the memories, and anything below the RTL. It covers pins that read back the chip's own outputs, inside the chip or over a straight wire from an output to its own input, but not outside circuits that echo an output. For every instruction word, the toolchain's check matches the proved rule. Its code for whole programs is tested, not proved. Each per-program certificate uses one pin map, clock divider 0 and one engine. Of the 77 programs the timing tool accepted on 16 Dec, 10 are unresolved: 5 ran out of solver time and 5 proofs closed without completing their check that the program moves a pin, so they could be empty. None is refuted.
- Through SPI a register write takes 204 clocks, too slow to feed the blind FlexRay attempt and test 1's LFAST attempt as written. A later LFAST attempt that makes no host reads passes on the RTL.
- The design clock is 50 MHz, where every setup check passes. Under our own timing constraints, 60 MHz passes with 5 ns pads at a 50% duty cycle (+0.733 ns) and misses by 0.101 ns at the slow corner when the clock is high for 55% of the period (a local run, signoff/sta-60mhz-local.txt). 66 MHz passes with 4 ns pad delays and misses by up to 0.8 ns with 5 ns pads, on falling-edge-to-pad paths. Those are setup checks. Worst input hold slack is -1.37 ns, if an input changes exactly at the clock edge. Every data input enters a two-flop synchroniser, so that change lands at most one clock early.

The full list:

- **GPIO release ordering** (section 3). The RTL fix holds pad data on
  every release. Enabling a GPIO can still switch data and OE on the same
  edge; [isa.md](isa.md#1-pins) gives the glitch-free order.
- **Board sessions on 9–15 Dec.** The Basys 3 FPGA has different pads and a different clock from the chip.
  Outside these sessions the results come from simulation, formal proof or layout analysis.
  On 9 Dec a XIAO RP2040 [measured two timings](board-probe.md) and
  [captured ten protocols](https://github.com/jeddfadhley/protocol-emulator-asic/tree/4777d9f1/docs/board-capture-2026-12-09) on individual pins.
  Chronium [passed transmit and failed receive](../test/board/README.md) against the XIAO hardware UART.
  The [first overnight soak](board-soak.md) ended on 10 Dec.
  That day the SGTL5000 codec and a XIAO I²C target [answered](../test/board/2026-12-10-lab/).
  That evening a Mac enumerated the board as a low-speed USB keyboard.
  It [accepted the text](../test/board/2026-12-10-usb-keyboard-mac-session/README.md) in both recorded runs.
  The board also [ran 37 blind attempts in Round 6](../stranger/ROUND6-BOARD-RESULTS.md) that evening.
  On 11 Dec the [second overnight soak](board-soak-2026-12-11.md) ended.
  I also [tested paced UART receive](../test/board/).
  By 14 Dec, all nine named protocols had exchanged data with real devices ([record](lab-2026-12-14.md)).
  PS/2's result of record is a FAIL; it passed on a rerun that met the rerun rule only in part.
  From 9 to 14 Dec the board made 34 runs of record against real devices, 18 PASS and 16 FAIL.
  26 of them were on 14 Dec (13 PASS, 13 FAIL), and 41 more runs that day were off-record diagnostics, not results.
  A run of record wrote a witness folder and is not a diagnostic; FAILs and reruns count ([index](../test/board/README.md)).
  On 15 Dec the board [replayed every shipped program](../test/board/2026-12-15-board-all/README.md) against the model's trace.
  That replay ran on an FPGA board, not the chip, on one board in one run.
- **The second soak does not show a better link.** The two board soaks used different USB drivers on a laptop that ran other jobs, so the drop from 11 lost replies to 0 cannot be put down to the driver alone. The second soak's link answered in about 12 ms, against about 16 ms in the first. In it, 4 of 238 bit-error runs stopped on an assertion in the host tool and gave no count. ([board-soak-2026-12-11.md](board-soak-2026-12-11.md)).
- **The chip tests were simulated with wire delays at one corner.** That run is the typical corner at 50 MHz. Its 507 reported violations are accepted by class, not fixed: 252 on the first clock edge while reset is asserted, and 255 on the first flip-flop of the input synchroniser, whose input is asynchronous by design. For the chip tests, the slow and fast corners and 60 and 66 MHz have cell delays only. Only the 17-program data test ([gl-claim.md](gl-claim.md): 8 data patterns per program, 50 MHz) ran with wire delays at all three corners.
- **Timed gate level leaves out three tests.** The timed run
  ([48388480514](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48388480514)) passes 178 tests at three corners but leaves out
  the three long bit-error-rate tests. The four SRAM macros run untimed:
  Icarus cannot parse their SDF entries, so those are dropped; every
  standard cell is annotated and the run fails on any SDF error. An
  earlier run had left 1,551 long-wire buffers without
  their layout delays; the rerun fixed that and gave the same 178 of 178.
- **Proofs are on the RTL.** The gate-equivalence check ties the
  submitted netlist to the RTL functionally (no delays). Timing is checked
  by static timing analysis and the netlist by gate-level simulation.
- **Bounded firmware proofs.** The eight program proofs cover 1-2 frames.
- **Tests outside CI.** The outside tests, the gate-equivalence check and
  the fuzzer run on demand only.
- **Tool-chosen mutants: the score was taken before the survivors were
  examined.** The 81 hand-written mutants run in CI (81 of 81 caught). A
  Yosys `mutate` campaign of 300 sampled mutants on the lock commit killed
  282 of 300 (18 of the 282 are hangs: the simulation did not finish, which
  the tool counts as a kill; [mutation 48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)); of the 18 survivors,
  15 are equivalent (12 proved by an equivalence check, 3 by an argument)
  and 3 were real test gaps, now killed by tests written after seeing them;
  0 are open. Section 4a has the table.
- **Recogniser on the RTL.** By default the RTL runs 4 of the 80 reference
  vectors. All 80 pass on the model.
- **Device models are ours**, except where sigrok judges a trace. sigrok
  judges model traces, and the stranger rerun ties those traces to the RTL
  and the gate-level netlist.
- **Limits moved here from the write-up** (10 Dec). The write-up's limits
  list keeps the five that bear on its headline claims. The others:
  - *5 second attempts replaced withheld runs.* An agent touched shared
    files, so we discarded its run and used a fresh agent
    ([round by round](#blind-tests-rounds-and-counts)).
  - *18 of the 68 blind targets were protocols the chip already ships.* Round 3
    withheld the programs for each agent's own protocol
    ([ROUND3.md](../stranger/ROUND3.md)), but the manual has a worked UART
    transmitter and names the other shipped programs. Of the 50 new targets,
    49 are counted: the one not counted is ir_irmp. Two
    counted passes use host help (usb_power_delivery, morse). dcf77 and
    ir_nec declare 10 kHz and 1 MHz chip clocks. Draw 1's nine were written
    for the earlier manual and pass unchanged on this chip's model. The
    sweep's breach rule was written after the sweep
    ([round by round](#blind-tests-rounds-and-counts)).
  - *Claude wrote the attempts and their audits, and nearly all of the chip.*
    The independent judge is sigrok ([AI use](ai-usage.md)).
  - *Ethernet ran over two logic wires.* No transformer. The host built the
    frames, and the XIAO ran our firmware around lwIP
    ([lab row 13](#lab-session-10-december-every-result)).
  - *Lab captures are thin.* The UART's command was not logged, and the lab
    tool marks that step FAIL after its first attempt timed out. Nobody
    counted sweeps. The 0.7 ns includes trigger jitter. Audio was judged
    from a phone recording
    ([lab rows 3 to 11](#lab-session-10-december-every-result)).
  - *The reflex band's 20.0 ns width is a fit.* The probe samples every
    5 ns, and the raw band spans five samples (25 ns). The fit assumes edges
    spread evenly across one clock ([method](board-probe.md)).
  - *The WS2812 recapture fails the WS2812B V5 datasheet.* Its 1-bit low
    time is 470 to 480 ns, under the 580 ns minimum
    ([recapture](../test/board/2026-12-09-capture-ws2812/README.md)). The
    longer shipped program's waveform was timed on the board on 14 December,
    inside the V5 windows, but with no LED attached
    ([live-reload run](../test/board/2026-12-14-lab/swap3/README.md)).
  - *Inputs and reset are asynchronous.* Input hold is negative at every
    corner, and synchronisers limit the effect to one clock. The reset pin
    has none, and the Tiny Tapeout multiplexer does not synchronise it. A
    simulation released reset at every 0.1 ns of the clock: the chip came up
    correctly each time, on the RTL and on the timed gates (typical corner).
    That shows flip-flops may leave reset on different clocks without harm.
    It does not show metastability: the simulator, Icarus, has no setup or
    hold models
    ([what it means](signoff-extra.md#what-the-negative-input-hold-means)).
  - *The declared mutation run used earlier RTL.* On the frozen design the
    tests catch 282 of 300, after five added tests
    ([run](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)).
  - *The clean-machine run shows red.* Its macOS job counts a skipped check
    as a failure. All five checks pass on Ubuntu 24.04
    ([that run](repro-check.md)).
- **Host rate.** One SPI register write takes about 200 clocks (204 on the RTL bench: 24 bits at 8 clocks each plus chip-select set-up and release)
  ([stranger/README.md](../stranger/README.md#rule-8-reruns-on-the-rtl)). Firmware that
  needs host refills faster than that fails on the chip even when it
  passes on the model (lfast, FlexRay).
- **Input timing.** Inputs are synchronised by two flip-flops, so external
  events are seen 2 clocks later, with one clock of uncertainty near an
  edge. For the host SPI clock (SCK) the second stage is clocked on the
  falling edge, so it has half a clock (10 ns at 50 MHz) of resolution
  time, and its output drives logic into the packet RAM.
- **Reference clock.** Firmware and these docs use 50 MHz. The
  competition FAQ ("What clock frequency should I target?") says
  "Tiny Tapeout has confirmed 60 MHz is OK"
  ([FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/)).
  The layout passes the template STA at 66 MHz (generic I/O constraints,
  one RC corner; 15.15 ns). The constraints are
  the template's: 4 ns input and output delay (the template's value at
  50 MHz, kept at 66 MHz by `IO_DELAY_CONSTRAINT` in
  [src/config.json:35](../src/config.json)) and a 6 fF output load; there
  is no project SDC. Three PVT corners, nominal RC extraction only; the
  SRAM timing comes from the vendor Liberty files. Results: setup slack +0.617 ns slow, +1.80 ns typical, +2.27 ns fast; hold
  +0.110 ns fast, register to register ([gds run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016)
  on the lock commit; the earlier sign-off run 48222617918 (commit `f9978367`) produced the
  same GDS apart from timestamps). Static timing analysis checks every
  timed path, register to pad included, under the template's assumed
  4 ns pad delays. **Half-cycle paths.** Some paths launch on the
  falling clock edge and so get half a period (7.58 ns at 66 MHz). Pad
  outputs are among them (worst `_45913_`, `pin_neg[11]` to `uo_out[3]`,
  +0.975 ns slow after the assumed 4 ns), and so are internal paths: 151
  of the 1,000 worst slow-corner paths launch on the falling edge, the
  worst at +0.759 ns from the SCK synchroniser (`u_spi.sck_s[0]`,
  [src/pe_spi.v:52](../src/pe_spi.v)) to the packet RAM's write enable
  `A_WEN`. Both assume a 50% duty cycle; at 66 MHz the clock's low phase
  must be at least about 6.8 ns.
  **Gate level with cell delays.** With cell delays from the sign-off SDF
  and a 20 ns clock (50 MHz), 178 of 178 chip tests pass at the typical,
  slow and fast corners (run 48388480514). With a 15.15 ns clock (66 MHz),
  181 of 181 (run 48442610619; a later test list with three more tests;
  the 3 long BERT tests left out of both). The SRAM macros are untimed,
  wire (interconnect) delays are not applied and there are no setup/hold
  checks, so these runs do not show that the layout meets a clock speed.
  **Our own constraints** (`signoff/chronium_signoff.sdc`: 4 or 5 ns pad
  delays, 45/50/55% duty cycle, input hold with 0 ns minimum delay; run
  48443093657). At 50 MHz every setup case passes; the worst is +1.399 ns.
  At 66 MHz, slow corner, setup passes with 4 ns pads (+0.616 ns, 0.000 at
  55% high) and fails with 5 ns pads: -0.026 ns at 50% duty and -0.783 ns at
  55%, on pad outputs launched on the falling edge. At 60 MHz (local run of
  the same script and inputs, `signoff/sta-60mhz-local.txt`) it passes with
  5 ns pads at 45% and 50% duty (+0.733 ns at 50%) and misses by 0.101 ns at
  55% high. Output hold is positive. Input hold is negative at every corner
  (-1.372 / -0.998 / -0.784 ns, slow/typ/fast): the clock reaches the first
  flip-flop about 1.35 ns after the pin, so an input that changes within that
  time after an edge may be captured one clock early. Every `ui_in` and
  `uio_in` bit enters a two-flop synchroniser
  ([src/pe_core.v:487](../src/pe_core.v), [src/pe_spi.v:106](../src/pe_spi.v));
  the only other use is the `ui_in[7]` strap, read while reset is held,
  so this moves a change by at most one clock. `rst_n` is not synchronised;
  see [signoff-extra.md](signoff-extra.md#what-the-negative-input-hold-means).
- **Power and IR drop.** Power is an estimate: 13 mW typical at 50 MHz
  from gate-level activity ([power.md](power.md)); the flow's vectorless
  figure at 66 MHz is 17.9 mW typical and 22.3 mW at the fast corner (gds
  run 48342849016). Static IR drop at 1.08 V with 26 voltage sources per
  net at the Metal4 strap tops (run 48443093657): worst 10.9 mV (1.01%)
  with the `power_eth_loopback` activity, 9.6 mV with default activity.
  The source placement is a model of the Tiny Tapeout grid.
- **Repair buffers.** About 30% of the standard-cell area is
  timing-repair buffers (13,079 cells, 159,898 µm²), 3,818 of them hold
  buffers: with 0.5 to 0.7 ns of clock skew, 2,316 of the 2,430
  flip-flop endpoints needed hold repair. The placement density setting
  is 55% (`PL_TARGET_DENSITY_PCT`; settings of 60% and 65% did not route
  with this configuration); timing-driven placement raised its own target
  to 60.5% (`GPL-0110 Timing-driven: new target density: 0.6046`). Source:
  the gds run 48342849016 logs. The lock-layout sign-off table is in
  [v5-layout-notes.md](v5-layout-notes.md#lock-layout-sign-off).

## 4a. The tool-chosen mutants that survived

The lock commit's Yosys campaign (`test/mutate_auto.py`, seed 20261205,
N = 300, Yosys 0.70+286 as pinned in CI) killed **282 of 300**; the run's
merge job reports 18 of the 282 as hangs, counted as killed
([mutation 48342886656](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342886656)). The pre-declared blind score was
271 of 300: the same seed's first campaign, on an earlier commit, before 5
tests written against its survivors were added
([test/MUTATION_AUTO_RESULTS.md](../test/MUTATION_AUTO_RESULTS.md)). 282 is
the same seed rerun on the lock commit after those tests. The campaign
samples six modules; `pe_mac`, `pe_line` and `pe_sram` get no tool-chosen
mutants.
Each of the 18 survivors was then classified with the same Yosys:

- **proof**: `python3 test/mutate_auto.py --classify` proves the mutated
  module equal to the original at its outputs (`equiv_simple -seq 8`,
  `equiv_induct -seq 8`), or, for the top level, the chip's pins equal with
  `pe_core` and `pe_spi` as black boxes. Equal outputs mean no test can kill it.
- **argument**: the checker cannot prove it (it compares internal signals,
  or needs an invariant), and the reason no pin or bus read can differ is given.
- **gap**: a real difference that no test exercised. A new chip test kills it.

| # | Mutation (Yosys mode, cell) | Class | Why | Check |
|---|---|---|---|---|
| 1 | cnot1 `pe_engine` `y != 0` (JMP y), Y bit 15 flipped when bit 6 is 1 | equivalent | the flip happens only when bit 6 is 1, so the word is nonzero either way | proof |
| 18 | cnot0 `pe_engine` `~pair_oe` bit 1, flipped when `pair_oe[6]` is 1 | **gap** | a differential pair at OUT_BASE 5 (pins 5/6) cleared pin 1's direction when the same MOV wrapped round to pin 1 | killed by `test_engine_corners_2` |
| 62 | inv top `pin_oe[13]` | equivalent | `pin_oe[15:8]` is unused at the top (pins 8-15 have fixed directions) | proof (pins) |
| 64 | const1 `pe_core` read-mux compare for `A_DMA0`, bit 0 | equivalent | the compare's constant bit is already 1 | proof |
| 71 | cnot0 `pe_engine` `side_val` bit 3 | equivalent | SIDE_COUNT is at most 3, so `side_mask` covers at most bits 0-2 of `side_val` (invariant `side_mask == rotl16(nmask(side_count), side_base)`, proved by k-induction in `formal/run.sh`); bit 3 never reaches a pin | argument |
| 118 | inv `pe_engine` mux input at the CRC `in` completion (line 574) | equivalent | proved | proof |
| 134 | const0 `pe_core` `dma_chs[56]` | equivalent | `dma_chs` (every DMA channel's state) is an output for testbenches only; no logic in `pe_core` reads it | argument |
| 142 | const1 top `pin_pad[15]` | equivalent | pin 15 is input-only; `pin_pad[15]` goes only to `_unused` | proof (pins) |
| 147 | inv `pe_core` `~mask` bit 5 in one `merge()` | equivalent | proved | proof |
| 163 | cnot1 `pe_core` read-mux compare for `A_DMA0_COUNT`, bit 2 | equivalent | proved | proof |
| 170 | const0 `pe_engine` instruction-decode mux input (line 522) | equivalent | proved | proof |
| 172 | cnot1 `pe_engine` `~side_oe` bit 3, flipped when `side_oe[11]` is 1 | **gap** | side-set to pin 11's direction cleared pin 3's direction when the same instruction was a MOV to pin directions 0-7 | killed by `test_engine_corners_2` |
| 178 | const0 `pe_engine` `nmask` subtractor input, bit 15 | equivalent | proved | proof |
| 190 | const0 `pe_core` reset mux input, bit 2 (line 119) | equivalent | proved | proof |
| 233 | cnot0 top `pin_pad[15]` | equivalent | as #142 | proof (pins) |
| 250 | cnot1 top `pins_ext[0]`, flipped when `pins_ext[8]` (`ui_in[0]`) is 1 | **gap** | pin 0's input read inverted while `ui_in[0]` was high; no test drove `ui_in[0]` high while reading pin 0 | killed by `test_pin_input_isolation` |
| 253 | const0 top `bus_dec[2]` | equivalent | `bus_dec[2]` is the write strobe for 0x62, PIN_IN, which is read-only: `pe_core` reads `wc` only through `WC()` of its 21 writable addresses | argument |
| 260 | cnot1 `pe_engine` `{16{dp_dst == 0}}` bit 12, flipped when bit 15 is 1 | equivalent | proved | proof |

**Result: 282 of 300 killed; of the 18 survivors, 15 are equivalent (12
proved, 3 by argument), 3 were test gaps and are now killed by new tests,
and 0 are open.** The 282 stays the published score: the two new tests of
this campaign (`test_engine_corners_2`, `test_pin_input_isolation`) were
written after seeing the survivors, so "285 of 300 killed, 15 never
killable" is not a blind score. (The 5 tests named with the 271 belong to
the earlier campaign.) The three gaps share a pattern with the
previous campaign's: a corner value that random co-simulation rarely
draws (a pair that wraps, two pin-direction writers in one instruction)
and an input pad the bench never drove high.

New tests (`test/test.py`; also in the mutation stages' chip-test list,
`test/mutkit.py`):

| Test | What it checks | Kills |
|---|---|---|
| `test_engine_corners_2` | RTL against the model: a differential pair at OUT_BASE 5 with a MOV of 13 and 16 pins (wrapping to pins 0-1); side-set to a pin direction at bases 11, 3 and 7 together with MOV to pin directions 0-7 | 18, 172 |
| `test_pin_input_isolation` | every input pad reaches exactly its own PIN_IN bit: one-hot and one-cold patterns on `uio_in` and on `ui_in[0:3]`, `ui_in[7]`, alone and together | 250 |

Both pass on the unmutated RTL. Each gap mutant was applied with the
campaign's own `make_mutant` and run against the new tests with the pinned
Yosys: all three fail them; the 15 equivalent mutants (12 proved, 3 argued) pass them. In CI, the
mutation workflow rerun on the three gap mutants alone, with the new tests in
the suite, kills all three ([mutation 48396643735](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48396643735)).

## Records behind the write-up

The [write-up](writeup.md) keeps to the story. These are the records it
leaves out and that no section above already holds.

**Blind tests.** The tallies as published: 60 strict and 65 raw after Round 3
([results](../stranger/ROUND3-RESULTS.md)); Round 4, 7 of 8 ([run 48389448499](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48389448499)).
The 68 are 61 protocols and 7 measurement decoders. ([protocol-coverage.md](protocol-coverage.md), written later, is stricter: it sets aside as signal formats, not protocols, six decoders counted among these 61: Gray code, Miller code, on-off keying, the generic parallel bus, the seven-segment display and stepper phases.) 43 protocols and the 7 measurement decoders were new
to the chip; 18 it already ships, rewritten blind. Fresh AI agents had the manual, the example programs, the assembler, the reference model, the judge and the sigrok decoder's source, and no project history; it is not a hidden test.
([rules](../stranger/README.md#the-rules)).

**Timing tool.** For the shipped UART transmitter it prints:

```
$ python3 -m pemu.asm --timing programs/uart_tx.pasm
; after `pull` (line 8) completes:
;   line  9 set pins, 0   [7]    SET pins (value): tick 1
;   line 11 out pins, 1          OUT pins (value): tick 9 + 8k (k = 0..7)
;   line 13 set pins, 1   [5]    SET pins (value): tick 73
; not flagged (X = 7): data cannot move a pin write to another tick; it chooses only the values written and, through a `skip`, whether a listed write happens. Tested, not proved: docs/timing-soundness.md
```

For the main I²C program its verdict names the lines that decide on data. The first of three:

```
$ python3 -m pemu.asm --timing programs/i2c_master.pasm
; DATA CAN MOVE A PIN WRITE OR AN EVENT:
;   line 21 `jmp x--, start_cond  side 0` decides on X: one copy writes side-set pins (direction), the other side-set pins (direction), SET pins (direction) on the same tick
```

A bounded exhaustive check ran 116,260 programs of two to four instructions, in 1,984,944 variants, over fixed instruction sets: in none that the tool passes did the data change when a pin is written ([timing-soundness.md](timing-soundness.md)). On 11 December the same check ran on GitHub over six instruction sets: 3,738,048 program variants. The timing tool passed 2,384,378 of them, and the data changed the timing of none. The tool could not finish 52,992 variants, and those count as not qualified.

**Proofs.** In the whole-chip proof the memories, the SPI front end and
the MAC are free inputs, and the 15 outputs are every driven pad except
SPI MISO. A `skip` can cancel one listed write and leave a later one, so
the data chooses which listed instants carry an edge. In the manual
proof, all 15 planted errors are caught (9 in the spec, 6 in a copy of the RTL).

**Model.** A second model, written separately from the manual by the same AI (Claude) that wrote the first, agrees in 650 of 650 runs
with the reference model ([sw/indep/diff.py](../sw/indep/diff.py), a step
of every CI test run).

**Tool-chosen mutants.** The 18 surviving mutants were examined
one by one: 15 cannot change any pin or bus read, and 3 were real test gaps,
now covered by new tests, leaving 0 open; the score stays 282 (section 4a).

**Two faults in the flow.** A pin driven high fell briefly when reset
released it (section 3). The first timed gate-level runs failed at every
corner: test faults, and one undocumented requirement, that the reset
strap must be held 2 clocks after reset, now in the pin contract.

**USB device.** The USB device is also a boot keyboard: a simulated host
enumerates it, polls it and reads the key reports for "Chronium". On 10 December a Mac
enumerated it from the FPGA board and took every key report it typed (38, then 1,060 for 530 characters), in two runs on one Mac, with Python on
that Mac choosing the descriptors and key codes ([records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)). In simulation every reply starts 117 clocks after the
host's packet ([usb-device.md](usb-device.md#hid-keyboard)).

**Board.** Ten one-pin protocol captures decode in `sigrok-cli` and VGA
runs on a monitor. A DMX-to-LED bridge put 5,000 of 5,000 frames inside a 120 ns
window (width as predicted; its position was corrected by one clock
after the run). In the 9 Dec day suite, 131 million bits through the on-chip loopback (no wire)
had 0 errors; the two overnight soaks sent 1,204,253,046 and 1,004,191,077 more, also with 0. After the WS2812 retiming, the recapture measured low times of 835 to 840 ns and 470 to 480 ns, inside
the WS2812 and earlier WS2812B windows. The current WS2812B V5 datasheet asks for a 1-bit low time of at least
580 ns, so the [spec audit](spec-audit.md) lengthened it to 600 ns. On 14 December that program's waveform was timed on the board (no LED attached): every high and low of 41,791,064 bits was inside the V5 windows ([live-reload run](../test/board/2026-12-14-lab/swap3/README.md)).

**Board run records.** Each board run is kept as a witness folder: raw
captures, logs, commands, and every datasheet limit next to the value
measured. Of the 13 witness folders, 4 record a FAIL
([test/board](../test/board/README.md)). These are the folders of 9 and 10 December; with the 14 December lab and the 15 December board-all run, test/board holds 84. One FAIL found a real fault. The
WS2812 LED capture decodes correctly, but both low times were outside the
datasheet's ±150 ns: 955 to 960 ns and 355 to 360 ns
([the run](../test/board/2026-12-09-capture/README.md)). The firmware was
retimed ([d41a6622](https://github.com/jeddfadhley/protocol-emulator-asic/commit/d41a6622));
that run's verdict stays FAIL, and [the recapture](../test/board/2026-12-09-capture-ws2812/README.md)
of that fix is inside the ±150 ns window. The shipped program was retimed
again afterwards; it was timed on the board in the
[14 Dec live-reload run](../test/board/2026-12-14-lab/swap3/README.md), with
every high and low inside the WS2812B V5 windows (no LED attached).

![Four rows, one per WS2812 pulse width: the first firmware on the board on 9 December, whose two low times sit outside the ±150 ns windows, and the shipped program timed on the board in the 14 December live-reload run (no LED attached), every high and low inside the WS2812B V5 windows](figures/wu-ws2812.svg)

**What Chronium adds to a PIO-style instruction set.** Waits with timeouts
and traps, a CRC unit, a line decoder for USB, CAN and Ethernet receivers,
a packet RAM that feeds the engines by DMA, pin writes half a clock late,
and 512 words of program memory per engine, which is what lets a
346-instruction USB device fit ([manual](isa.md#overview)).

**Sign-off summary.** Memories: three 512 × 16 SRAM blocks (programs) and
one 1,024 × 16 (packet RAM). The layout passes the template STA at 66 MHz
(generic I/O constraints, one RC corner) with +0.617 ns of setup slack at
the slow corner. Under our own constraints, stricter than the template's, setup
passes at 50 MHz in every case. At 66 MHz they miss by up to 0.8 ns with 5 ns pad
delays, and at 60 MHz by 0.101 ns if the clock is high for 55% of the
period (section 4). DRC, LVS and antenna report 0, 0 and 0 errors, and the precheck
passes ([sign-off run 48342849016](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48342849016),
[our constraints and IR drop, run 48443093657](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48443093657) (commit `e5325367`)).

**Check it yourself: tool notes.** The first five checks of the
[write-up](writeup.md#check-it-yourself) need Python 3.12. Check 2 also
needs yosys and yices, and check 3 run locally needs Icarus Verilog 12.
All are in the Codespace. On Ubuntu 24.04, OSS CAD Suite goes at the end
of `PATH` so that Ubuntu's Icarus 12 stays first. Homebrew no longer ships
Icarus 12, so on macOS check 3 runs in the Codespace. On clean machines
all five checks pass on Ubuntu 24.04, and on macOS four pass. The
clean-machine run shows red for that reason: its two Ubuntu jobs are
green, and its macOS job counts the skipped check as a failure
([repro-check.md](repro-check.md), [run 48473470266](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48473470266) (commit `c12884d5`)).
Check 5 runs sigrok's decoders in-process through the project's Python
harness; `sigrok-cli` itself runs in CI.

**Area.** The full table, from the flow's final cell report (gds run
48342849016); the core is 1,208,173 µm² and percentages are of the core:

| Kind | Cells | Area (µm²) | Share of core |
|---|---|---|---|
| SRAM macros (three 512 × 16, one 1,024 × 16) | 4 | 215,602 | 17.8% |
| Logic (combinational cells and inverters, tie cells included) | 24,309 | 232,009 | 19.2% |
| Flip-flops and latches | 2,430 | 119,097 | 9.9% |
| Timing-repair buffers (all repair steps) | 13,079 | 159,898 | 13.2% |
| Other buffers and clock tree | 616 | 14,537 | 1.2% |
| Antenna diodes | 111 | 604 | 0.1% |
| **Placed total** | **40,549** | **741,747** | **61.4%** |
| Fill | 54,280 | 422,525 | 35.0% |

Utilisation is 61.4% with the macros and 53.0% of the area the macros leave.
The placement density setting is 55% because settings of
60% and 65% failed to route (`src/config.json`); timing-driven placement
then raised its own target to 60.5% (`GPL-0110` in the run log). Two trials of a fourth
engine did not route. DRC ran in KLayout. LVS ran on the routed DEF with cells
and SRAMs as black boxes; the [GDS read-back](layout-eq.md) checks the
GDS wiring and cell shapes, and SRAM internals stay unchecked.

## Lab session, 10 December: every result

The [write-up](writeup.md#a-scope-and-real-devices-10-december) tells the lab session of 10 December 2026 in three results and one scope figure. This is the full list: every result of the session, each with its weak point. The board was the Basys 3 running the lock commit's bitstream; this is an FPGA, not silicon. [Data and logs](../test/board/2026-12-10-lab/README.md)

| # | Result | Measured | Weak point | Data |
|---|---|---|---|---|
| 1 | The board ran the lock commit's bitstream | Chip ID 0x5045, version 5, clock 50 MHz | The ID and version do not identify a commit, and this check did not record the bitstream. It is not a CI build of the lock commit (CI last built `93ae444`); its SHA-256 (`350824c4…`) is in the session's one witness ledger ([I²C](../test/board/2026-12-10-lab/i2c/witness/ledger.txt)) | [check](../test/board/2026-12-10-lab/check/results.txt) |
| 2 | Scope settings | RTB2004, 2.5 GSa/s (1.25 GSa/s on two channels), Sample mode, read from the screenshots | Bandwidth option and lead details not recorded; 1:1 wire leads, not probes | [screenshots](../test/board/2026-12-10-lab/README.md#scope-files) |
| 3 | UART transmit on the scope, infinite persistence | 27 lines 8.64 µs (432 clocks) apart across 225 µs, nothing between them | The command that drove it was not logged. The lab tool's own verdict for this step is FAIL: its first attempt timed out on the board link before the bitstream was loaded ([log](../test/board/2026-12-10-lab/grid/log.txt)). The UART was then driven by a hold script that is not in the repository, and I typed PASS from the scope ([readings](../test/board/2026-12-10-lab/grid/readings.txt)). Settings as typed: 20 µs/div, Auto trigger, infinite persistence, not the planned 10 µs/div and Normal. Number of sweeps unknown: nothing recorded it | [SCR12](../test/board/2026-12-10-lab/scope/SCR12.PNG) |
| 4 | The same, one capture | 12 edges, each within 0.8 ns of the grid | One capture; 2 ns samples, interpolated | [40_01](../test/board/2026-12-10-lab/scope/40_01.CSV.gz) |
| 5 | Zoom on the tenth bit boundary, 86.4 µs after the trigger | Rising and falling edges cross within about 0.7 ns | Traced from a screenshot at 5 ns/div; no count of sweeps; includes the scope's trigger jitter | [SCR13](../test/board/2026-12-10-lab/scope/SCR13.PNG) |
| 6 | Contrast: a tone program the timing tool flags | No grid: edges at irregular positions that follow the notes | Qualitative | [SCR14](../test/board/2026-12-10-lab/scope/SCR14.PNG) · [log](../test/board/2026-12-10-lab/grid/log.txt) |
| 7 | Reflex delay with no traffic, the host hammering, program memory rewritten | A band 20.8 ns wide in each case, in the same place | Read from screenshots, about ±2 ns, no event count; which screenshot is which case is inferred from save times; the hammer case ran about 80 s | [SCR16 to 18](../test/board/2026-12-10-lab/README.md#scope-files) · [readings](../test/board/2026-12-10-lab/reflex/readings.txt) |
| 8 | Two tones over I²S from packet RAM to a MAX98357A amplifier, no host | 763.0 and 1525.8 Hz; predicted 762.9 and 1525.9 Hz | Measured from a phone recording of the speaker; no scope shot of the I²S lines | [readings](../test/board/2026-12-10-lab/amp/readings.txt) |
| 9 | A MIDI keyboard played the chip as a synthesizer | The Mac reads the keyboard over USB and writes Chronium's registers; Chronium makes every audio sample. Key event to last register write: median 1.7 ms over 480 notes, 2.2 ms over 560, worst 57 ms | Host time, not key-to-sound delay | [logs](../test/board/2026-12-10-lab/synth/readings.txt) |
| 10 | SGTL5000 codec over I²C | CHIP_ID 0xA011; CLK_CTRL, I2S_CTRL, SSS_CTRL, ANA_POWER and DIG_POWER read back as written | No I²C decode on the scope | [log](../test/board/2026-12-10-lab/shield/log.txt) |
| 11 | The codec played a melody through its headphone output | Notes near 698, 622, 587, 466, 880, 1112 and 832 Hz in the recording | Song commands not in the log; the typed readings name two different songs; headphone jack, not line out; pitches not compared with prediction; a hum near 168 Hz, cause not found | [readings](../test/board/2026-12-10-lab/shield/readings.txt) |
| 12 | XIAO RP2040 as an I²C target, 100 kHz | Only 0x50 answered; 16 random bytes each way matched at 0, 200 and 1,000 µs clock holding (longest measured 227 and 1,025 µs); trap below the hold time, then recovery | The I²C block is the RP2040's, its register file and clock holding are our script; hold times counted by the XIAO; no scope shot | [witness](../test/board/2026-12-10-lab/i2c/witness/README.md) · [log](../test/board/2026-12-10-lab/i2c/log.txt) |
| 13 | 10 Mb/s Ethernet to the XIAO (our `eth_pico` firmware, third-party lwIP) | ARP answered; 10 of 10 pings; 22 frames, all with a good frame check; XIAO counted 0 bad | Two 3.3 V logic wires, no transformer or link pulses, so not 10BASE-T electrically; the Mac built the frames and their checks, Chronium did the line coding and timing; no scope shot | [capture](../test/board/2026-12-10-lab/eth/eth-pico-bench/tshark.txt) · [log](../test/board/2026-12-10-lab/eth/log.txt) |
| 14 | Before the codec test, the shield's Teensy was reset to its factory program so it would not drive the shared lines | Scope at 1 MΩ: the I²C lines at 3.3 V (the shield's pull-ups), the five audio lines low | Scope only; the pull-up check was skipped | [readings](../test/board/2026-12-10-lab/teensy-wipe/readings.txt) |

The synthesizer's worst case of 57 ms is from the second take (560 notes); the first take's worst was 42.5 ms. No scope statistics over counted edges were taken in this session.

**Details the write-up leaves out.** Chronium supplied the SGTL5000's
12.5 MHz clock; the codec sits on a Teensy audio shield. The zoom figure
(row 5) is traced from the scope's screenshot because the saved data file
holds a sweep with no edge. In the reflex shots (row 7) the answer crosses
1 V between 81.6 and 102.4 ns in all three cases; the generator edge is
from the scope's data, and the answer bands are traced from the
screenshots because that channel was not exported. The scope agrees with
one clock but does not tighten it: the counted measurement is still the
probe's ([board-probe.md](board-probe.md), 5,000 to 20,000 edges per case).

![Three scope panels, no host traffic, host hammering, program memory rewritten: in each, Chronium's answer rises inside the same band one clock wide](figures/scope-reflex.svg)

**What the session does not show.**

- The audio results come from a phone microphone. The I²S clocks, the codec's clock and its outputs were not put on the scope, and audio into the chip was not tried.
- During program-memory writes the proof allows rare edges one clock late. None was seen on the scope, but the run was too short to expect one.
- The reflex input rang to about -1.2 V on its lead.
- The SGTL5000 codec stopped answering once when its clock stopped mid-run, until it was power-cycled.
- No SPI device answered in this session. A Pico's SPI port did on 14 Dec ([lab record](lab-2026-12-14.md#spi)). No USB device was tried in the lab; the USB keyboard run that evening was at home ([records](../test/board/2026-12-10-usb-keyboard-mac-session/README.md)).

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
