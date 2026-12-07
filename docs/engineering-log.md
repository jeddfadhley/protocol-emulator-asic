# Engineering and verification log

A dated record of what was built, how it was checked, what went wrong and
what was fixed. It is the raw material for the write-up and
[ai-usage.md](ai-usage.md); every entry names the commit or result file
that backs it. Newest first within each day. Commit hashes are on `main`
unless marked `v5`.

---

## 2026-12-05

### Timing promise proved at the pads; docs say exactly what is proved
- **The promise, precisely:** data decides whether a pin changes, never
  when, except through a branch, wait or FIFO check the program makes on
  that data; proven on the RTL, at the pads, to the half clock. `712ba22`,
  `formal/ni_pad*.v`, `formal/ni_uart.v`, `docs/verification.md`
  "At the pads, on the whole chip".
- Two copies of the whole chip (`src/` unchanged; only the memories' read
  data and `pe_spi`'s bus outputs cut into free inputs), both clock edges
  modelled (one solver step per half clock), assertions on the real output
  ports; the RTL's `done`/`jump`/`annul` are asserted equal, never assumed.
  - **Theorem P (any program):** if each control decision reads the same
    values in both chips, every pad's value and output enable can change
    only in the same half clocks in both. k-induction, 8 half clocks, 13 min.
  - **Theorem C (constant-time programs):** no assumption on registers,
    conditions or `skip` outcomes; pad timing depends only on when inputs
    and FIFOs answer. 8 half clocks, 22-29 min.
  - **Shipped UART TX:** each chip pushes its own byte values; nothing
    about decisions assumed. 6 half clocks, 25 s.
  - Lemmas (footprint, pin path) and a bounded check that the half-clock
    model matches Yosys `clk2fflogic` (11 half clocks).
  - **35/35 sanity mutations** (each assumption weakened or harness piece
    broken) give a counterexample; covers show real behaviour is left.
- **Not covered:** wire and gate delays (RTL, ideal clock edges; not an
  RTL-to-GDS equivalence proof), host SPI timing (`pe_spi` cut), inputs
  changing near a clock edge, the latch memories' internals, `uo_out[7]`
  (MISO). *Opp* is an upper bound on when, not a claim about values.
- **Doc fixes:** README, judges.md, writeup.md, ai-usage.md and the site's
  fact rail no longer say "every pin changes on the same clock" or "on the
  taped-out / laid-out RTL"; they state the promise above and that the
  proof is about the RTL. Mutation results replace "results pending"
  everywhere: hand 59/59, tool-chosen 271/300 (90.3%) blind, 279/300
  (93.0%) after 5 tests. `docs/verification.md`: section 5 rewritten (59,
  not 60; automated campaign; old script's defects), new "Outside tests
  written from the spec alone" section, Verilator (140/140 chip tests and
  3/3 co-simulation identical, 2.5x/1.9x faster, 100,254,201 lockstep
  clocks over 1,000 seeds, run 47556171170), sigrok-cli 33/33 summary,
  autodetect real-capture numbers, three December bugs, quick commands for
  `mutate.py --matrix/--shard` and `mutate_auto.py`. Engineering log's
  "Pin-level timing proof: *in progress*", "Verilator (*in progress*)" and
  mutation "Results: *pending*" are now resolved by the entries above.

### "What is this wire?" demo regression fixed (8N1 text read as 6N1)
- CI (Python job) failed `test_wire_demo_uart` and `demo-all` (1 of 7): the
  demo's 'ABCDEF...' at 115,741 baud was named UART but **6N1**, so the
  decoded bytes did not match what was sent and the demo rightly said
  FAILED. Cause: `ee8d919` (real-capture tuning) added 5- and 6-bit
  framings; ranking framings by passing-frame count lets 6N1 cut each 8N1
  ASCII frame in two (bit 6 = 1 sits where 6N1 wants a stop bit; the rest
  plus idle reads as a second frame of 0x3F), so it "wins" with twice the
  frames.
- Fix in `sw/pemu/autodetect.py` (`_unsliced`): when a longer framing of
  the same polarity also passes, its frame starts are a subset of the
  shorter one's and the shorter one's frames lie inside its frames, take
  the longer one. Equal frame counts still go to the shorter (7E1 + idle
  vs 8O1). Demo pass rule unchanged (it was right). New regression test
  `test_uart_ascii_not_sliced_6n1` fails without the fix. Real-capture VAL
  accuracy unchanged at 58.0%, no crashes.

### Automated mutation campaign: survivors classified, 5 tests added
- Pre-declared campaign (Yosys `mutate`, seed 20261205, N = 300, Yosys
  0.70+286; GitHub run 47550608043): **271/300 killed (90.3%)**, 0 build
  errors, 29 survivors. Hand-written matrix in the same run: 59/59 caught.
  `test/MUTATION_AUTO_RESULTS.md`, `test/MUTATION_MATRIX_RESULTS.md`.
- Each survivor classified: **21 equivalent** (17 proven with Yosys
  equivalence checks, 1 more with the submodules black-boxed, 1 whose cell
  feeds only a formal assertion, 2 by argument) and **8 real test gaps**: 4 in
  SPI (SCK periods other than exactly 8 clocks, a register changing during a
  read's first SCK-low phase, burst reads with address bit 4 set) and 4 corner
  values (X = 0x1000 for `jmp !x`, MOV to 16 pins at OUT_BASE 0, a
  differential pair at OUT_BASE 13, PIN_OE bit 15 leaking to pin 1).
- 5 new chip tests (`test/test.py`) kill all 8: **279/300 (93.0%) after
  adding 5 tests**; every non-equivalent mutant is now killed. The 271/300
  stays the published blind score.
- Found on the way: the Mac's Yosys 0.69 samples different mutants with the
  same seed, so re-runs use the dev-container image (sample fingerprint
  checked); `--classify` now compares top-level mutants at the pins only;
  the script's description of `cnot0/cnot1` was wrong and is fixed.

### Independent outside tests (another vendor's AI, spec only)
- **Round 1 (blind)**: OpenAI's agent ("Astra") wrote 60 tests from the
  public spec only (sealed kit: `sealed/kit/`, received files fingerprinted
  in `sealed/received/round1/MANIFEST.sha256`). Run unmodified: **RTL 60/60
  pass, model 58 pass + 2 skip** (raw SPI only on RTL). `ccbe846`,
  `sealed/results/round1.md`.
- **Strength of those tests**: against the 59 hand-written RTL mutants they
  kill **43/59 (73%)**; the 16 survivors need same-clock collisions, feature
  combinations or a condition reached through a different instruction. Our
  own suites kill all 59. `357b524`, `sealed/results/round1-mutants.md`.
- **Spec clarified**: Astra listed 14 ambiguous places in the spec (plus one
  our own self-test found). Each true behaviour was confirmed on the model
  and RTL and pinned by 36 tests; on the input-synchronizer sentence the
  outside reading was right and ours was not. A one-clock race (write-1-to-
  clear vs a new event in the same clock) is now documented; v5 will fix it.
  `44bd738`, `docs/isa.md` "Clarifications after an outside review".
- **Round 1b (guided)**: kit with eight coverage areas (never the mutants)
  and clock-exact host access (`bench.write_at/read_at`, probed on every RTL
  access). 120 tests: **model 120/120, RTL 120/120**. Round-1 tests re-run on
  the new harness: identical. `091b27d`, `7d688b6`,
  `sealed/results/round1b.md`. Mutation score of round 1b: **46/59 (78%)**; rounds 1 and 1b together kill **56/59 (95%)**; the 3 left need same-clock or corner cases (e.g. a PROG write while running, the reset strap). `sealed/results/round1b-mutants.md`.

### Mutation testing made honest
- The old script counted three SPI mutants as killed although no test ran
  (an unquoted `a|b|c` test filter became a shell pipeline; a missing
  results file counted as "caught"), and listed one mutant twice: the real
  number is 59 distinct, and "60/60" was overstated. Build failures, skips
  and crashes no longer count as kills. `1279d70`.
- Kill matrix (which check kills each mutant) and an automated campaign
  (Yosys `mutate`, seed 20261205, N = 300, declared before running) moved to
  GitHub runners (sharded). `9392791`, `.github/workflows/mutation.yaml`.
  Results: *pending*.

### Proofs
- `uart_tx_min` (5 instructions) passes the shipped UART RTL proof
  (110 clocks, cover reached at step 95). `55f0866`.
- Pin-level timing proof (the promise at the pads, not only the engine):
  *in progress*.
- Superoptimiser: WS2812 4-instruction minimality re-confirmed by z3 over
  343 opcode cubes; 3 instructions minimal under a relaxed LED timing;
  UART/IrDA/SENT minimality left open (90-minute caps). `6543b2d`.

### Real-world decoding and recognition
- **Real sigrok-cli on every CI run**; all 8 timing-sensitive decoders now
  checked at real protocol speed (3 always, 5 in the sigrok workflow);
  stand-in and real sigrok-cli identical on 33/33 decoder runs. `716834c`,
  `5c9e78b`.
- **"What is this wire?" on real captures** (public sigrok-dumps,
  directory-split, TEST run once): 23.5% → **46.1%** of windows right; 72%
  right when it answers (64% of the time); negatives rejected fell 78% → 64%;
  simulated study 100% → 99.2% (a 1-Wire/DMX tie). Earlier claims (99–100%)
  were simulation-only. `ee8d919`, `docs/instruments.md` §3.
- **Neural protocol recogniser** (v5 branch, `sw/pemu/nn/`), gates declared
  and dated before each evaluation:
  - Round 1: real TEST 72.9% (gate 90%) — fail. `6f9281f` (v5).
  - Round 2: 89.3% right when answering at 78% coverage, negatives 44%,
    sim 92.1% — fail. `d0bf8d4` (v5).
  - Rule baseline on the same data: 23.5%. `0ea8720` (v5).
  - Round 3 (fresh locked test set, 5-snapshot voting, real data in
    training, 1M generated windows): **98.3% right when answering, 71.4%
    coverage** on 162 fresh real wires; 97.6% / 80.4% on 8,653 fresh IR
    recordings; 1,534-byte weights — **fails only the simulated-accuracy
    gate (89.7% < 95%)**. `9a02167`, `ca0b5b5`, `071232d` (v5).
  - Decision: on chip as retrainable firmware on v5's shared multiplier,
    paired with the rule-based checks; no dedicated block. `a7ccf0d` (v5).

### Bugs found and fixed
- `record.pasm` race: a signal already running could be recorded (and
  replayed) inverted. Edge wait now armed before the level is read; replay,
  X-ray, autodetect and board demos updated; regression at every start
  phase; 26 affected tests re-run on the timed netlist at three corners.
  `fafd4fd`, `4cfc2d3`.
- `spi_master` read MISO one bit early at CLKDIV 0 (12.5 MHz); fixed (4
  instructions, samples on the falling edge, holds SCK while RX full);
  scenarios prove the old bug and the fix on model and RTL. `594c26c`.
- X-ray reported −1.8% clock error for a zero-error receiver over the board
  link (refinement window cut the posterior; startup break echoes). Fixed
  with regression tests; study re-run, coverage 113/120. `ae4cd51`,
  `268a6f0`.
- autodetect: leftover recorder words decoded as live; PRBS bit count over a
  slow link; a crash in `fit_spi` on real captures. `6526cbf`, `2592129`,
  `ee8d919`.
- Mutation script defects (above). `1279d70`.

### Instruments and limits
- "What does not fit, and why": 26-protocol limits table; new `spi_fast`
  (25 MHz), `qspi_read` (100 Mbit/s), `smbus_pec` (CRC-8 on chip). `a2cf820`.
- Board tools: `fpga xray / bert / wire / demo-all / lab`, tested against the
  model over the serial-link code. `47005d1`, `d72104c`.
- FPGA for any board on any computer; ULX3S and Tang Nano 20K ports build in
  CI (untested on hardware). `13e1e81`.

### Reproducibility and CI
- `./reproduce.sh` + devcontainer; full run on GitHub passed every stage.
  `e66a6dd`, run 47523455856.
- Interactive X-ray explorer in the browser: 2,790/2,790 cells match the
  prediction; checked cell for cell against Python. `7c9e7ff`.
- GitHub workflows: quick layout check (~17 min) and layout sweeps
  (`gds-quick`, `gds-sweep`), nightly jobs, sharded timed gate-level
  simulation and long lockstep (`gl-timed`, `lockstep-long`), neural-net
  search (`nn-search`), Verilator (*in progress*). `f842b61`, `84f5c16`,
  `b8229ff`, `4efb589`.
- CI housekeeping (2026-12-05): one run per branch for the heavy on-demand
  workflows (`gds-quick`, `verilator`, `reproduce`, `gl-timed`: a newer run
  cancels the older; `gds-sweep`, `lockstep-long`, `mutation`, `nn-search`:
  wait their turn; a call from another workflow gets its own group, so
  `test.yaml` and `gds-sweep` calls never cancel each other). `mutation`
  uses at most 12 runners. Ubuntu's iverilog `.deb` and pip downloads
  cached; actions moved off Node 20 (`actions/cache@v6`,
  `setup-oss-cad-suite@v4`, `test-summary@v2.6`, `download-artifact@v8`).
  Measured setup per job: iverilog install 8-26 s before (apt), 1-7 s with
  the cache; pip installs 3-6 s either way (already fast). The PDK download
  (~5 s) was cached and then dropped again (restore took 7 s); the LibreLane
  Docker pull (1-2 min) is not cacheable for less. Runs 47559932733 (cold),
  47564161204, 47567465465 (warm, default lockstep parameters: pass).
- `test.yaml`'s mutation job now installs Yosys (dated OSS CAD Suite
  2026-11-01, as `mutation.yaml`): `test/mutkit.py` needs it. Run
  47559937470: mutation job passes.
- Nightly: queue file `.github/nightly-queue.txt`, skips jobs whose branch
  has not changed since their last success, and quick layout checks on up
  to 4 recently changed `v5*` branches (docs/HANDOVER.md, Automation).

### v5 (branch `v5`, fallback `v4-final`)
- Stage 1: IHP SRAM macros (two 512x16 instruction memories, one 1024x16
  packet RAM) replace the latch memories. First quick layout: ~20,600 cells
  (v4 ~29,100), ~35% utilisation incl. macros, typical setup slack +3.5 ns
  (v4 +2.13). Full layout: *running*. Plan, staged ladder and gates:
  `docs/v5-plan.md` (v5).

---

## 2026-12-04
- Timing non-interference proof (two engine copies keep identical timing;
  weakened versions refuted). `839413a`.
- Record and replay; learning IR remote. `e8f4596`.
- Ethernet trigger: pre-staged reply 9.70 µs after a matching frame; fixed
  eth_rx phantom frames found by its drift test. `ce8cb11`.
- sigrok stand-in and 26 independent decoder checks. `c0acfce`, `3f36ef9`.
- UART and Ethernet transmitters proven against their specs on the RTL.
  `694a5ea`, `e46acea`.
- Stranger-test rules committed before the draw. `4eeb2d2`, `b5bfa29`.
- Bit-error-rate tester, protocol autodetect, timing X-ray, superoptimiser,
  each reviewed adversarially and fixed (see ai-usage.md). `2d112f0`,
  `4a65604`, `49c7efe`, `0eb4718`, `563883a`, `b427630`.
- 93/93 then 126/126 chip tests on the timed netlist at three corners.
  `186b48f`, `eaed9d8`.

---

*Pending items are filled in as results arrive. Keep entries factual: what
was claimed, how it was checked, what failed.*
