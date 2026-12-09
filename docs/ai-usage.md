# How AI was used

## At a glance

- **The owner** does not write code: they made the decisions and ran the hardware.
- **AI tools** (Anthropic's Claude and OpenAI's models) wrote the code, tests and documentation and helped plan.
- **The rule:** trust nothing without a test, preferably one the AI did not design. Separate agents reviewed the claims.
- Every AI mistake found, and the check that caught it, is listed below.

![Who did what: the owner decides, Claude writes, tests and proofs check, reviewer agents attack the claims, results are published with run IDs](figures/v5-who-did-what.svg)

The competition allows AI tools if the write-up says how they were used.
This page is that account. In short: an AI wrote nearly everything, a person
directed it, and the project trusts no claim, from either of them, that a
test, a proof or a CI run has not checked.

## Who did what

**The AI** was Claude (Anthropic), working through Claude Code, a command-line
tool that lets it read and edit files, run simulations and drive git and
GitHub. When this page was written, 477 of the 558 commits on the release
branch carried a `Co-Authored-By: Claude` trailer; the rest are merges,
lock-fix commits and CI bot commits. Claude wrote:

- the RTL (`src/`), the instruction set and its spec (`docs/isa.md`);
- the Python reference model, assembler, device models and protocol
  scenarios (`sw/pemu/`) and all firmware (`sw/programs/`);
- the test benches, co-simulation, formal checks and mutation testing
  (`test/`, `formal/`);
- the FPGA port (`fpga/`), the CI configuration and the layout settings;
- the documentation, including this page.

**The project owner** does not write code and did not edit any of these
files. Their part was direction and the things a person has to do:

- choosing to enter and setting the goal (a complete, verified entry);
- the decisions that shape the project: accepting the 8x4-tile allocation,
  asking for a blind test of protocols added after the hardware freeze,
  asking for the larger program memory, freezing the chip, and later
  reopening it (keeping the frozen revision as a fallback);
- running the design on real hardware: flashing the Basys 3 FPGA board and
  running its self-tests, which no AI can do;
- the GitHub account, the competition correspondence and the submission.

**Other AI sessions, in December.** Claude also started separate AI agents
for self-contained jobs:

- a second model (Claude Fable) reviewed the entry against the
  competition's criteria and its rivals, and proposed the ideas behind
  the timing proof, record and replay, the Ethernet trigger, the
  independent decoders and the stranger test; the owner chose to do all of
  them;
- an agent wrote the 26 sigrok cross-checks (`sw/pemu/independent.py`);
- agents fetched and summarised the competition's pages;
- agents built the three instruments and the superoptimiser, and other
  agents reviewed each one adversarially (next section).

**Another vendor's AI, as an outside tester.** To answer the objection
that Claude wrote both the chip and its tests, so they share its blind
spots, the owner gave OpenAI's ChatGPT, in agent mode, a sealed kit: the
public spec, the assembler and a test API, but no RTL, model or tests of
ours ([sealed/README.md](../sealed/README.md)). It wrote 180 tests in two
rounds: 60 blind (round 1), then 120 aimed at coverage areas we named,
never at the planted bugs (round 1b). The owner ran the ChatGPT sessions
and brought the files back; they are fingerprinted as received and run
unmodified. Results:

- on this chip, unchanged, 164 of 180 pass on the RTL. Each of the other
  16 tests behaviour that changed by design after the spec they were
  written for ([triage](../sealed/results/round1-on-v5-triage.md),
  [details](verification-details.md#5-outside-tests-written-from-the-spec-alone-sealed));
- against the 59 hand-planted RTL bugs of the earlier revision they were
  written for, round 1 catches 43, round 1b 46,
  and together 56 (95%); the 3 left need same-clock or corner cases;
- its questions about the spec found 14 unclear places. Each true
  behaviour was confirmed on the model and the RTL and pinned by tests,
  and the spec now says it in the relevant section ([isa.md](isa.md), [tests](../sw/tests/test_spec_clarifications.py)).
  On one (the input synchronizer) the outside reading was right and ours
  was not.

**Disclosure.** AI tools (Anthropic's Claude and OpenAI's models) were
used to write code, tests and documentation and to help plan. The owner
directed the work and made the design decisions. All results are checked
by the tests and proofs in this repository.

Their output was reviewed and rerun before anything was committed. The
[stranger test](../stranger/README.md) uses fresh agents on purpose, as
users who have never seen the chip.

Claude explained each step in plain language, and the owner decided what to
do next. Within that direction, Claude made the engineering choices (for
example how to build the memories, or at which corner to sign off timing)
and recorded the reasons in the commit messages and in
[verification.md](verification.md).

## Reviewing the December instruments

The last four features (the timing X-ray, the bit-error-rate tester,
"What is this wire?" and the superoptimiser:
[instruments.md](instruments.md), [verification.md](verification-details.md#6-shortest-programs-the-superoptimiser-toolssuperopt))
were made with a builder-and-sceptic workflow:

1. **Design.** A Claude Fable agent proposed each feature and what would
   count as evidence for it.
2. **Build.** Claude Opus agents wrote the firmware, host code, device
   models and tests, and ran them on the model and the RTL.
3. **Review.** A separate Claude Fable agent, which had not built the
   feature, was asked to break it: to rerun the evidence, look for tests
   that check too little, and find every claim stronger than its evidence.
4. **Fix and restate.** The builders fixed what the review found, and the
   claims were rewritten to say only what the evidence supports. Seeds and
   trial counts for the final numbers were declared before the runs.

Every review found real problems. Some examples:

| Feature | What the sceptical review found | What changed |
|---|---|---|
| What is this wire? | A PRBS signal was labelled UART in 40 of 40 trials; the classifier had only been tested on the protocols it supports | negative signals (random NRZ, CAN, USB, SIRC, noise, 9-bit UART...) became part of the study; a PRBS fitter was added; seeds declared before the final run |
| Bit-error-rate tester | One error early in the stream produced about 194 phantom errors in the host's decode; on the RTL, where SPI polls are slow, reports were lost without notice | exact decode including the first 7 bits; the host re-arms the DMA safely and reports lost data, dead lines and slips as such; all 14 scenarios pass on the RTL, where polls are slow |
| Timing X-ray | The "unknown" verdict could never fire, so every device would be given a name; only devices from its own model family had been tried | a working fit check and 80 out-of-family receivers as controls (59 called "unknown", 21 misnamed: reported, not hidden); calibrated intervals; figures from one recorded run |
| Superoptimiser | Results called "proved" were bounded checks, or runs that had not finished; the 3-instruction timestamper was not a drop-in replacement; the WS2812 result held only for the exact shipped waveform | every claim restated as bounded or unfinished where it is; the timestamper's glitch caveat documented; a second encoding check aimed at risky programs |

**The coordinator was wrong too.** The Claude session coordinating the
agents told the project owner that the solver had found the shorter UART
and IrDA transmitters. It had not: they were derived by hand while the tool
was being built, and the tool only checked them. The superoptimiser's
review caught this, and the programs' headers and
[`RESULTS.txt`](../tools/superopt/RESULTS.txt) now give their provenance.

Timed gate-level runs of the new chip tests: 33 of the 36 pass at all three corners (typical, slow, fast at 50 MHz), none failing; the 3 longest bit-error-rate runs (50,000 bits, the jitter sweep and the frequency offset) were run on the RTL only, because each would take many hours with gate delays.

## How the AI's work was checked

An AI can write code that looks right and describe results it has not
produced. The verification was designed so that neither matters: every
result in these documents comes from a tool, not from the AI's say-so.

- **Two implementations.** The Python model and the RTL are separate
  programs written from the spec. They are run side by side and compared on
  every clock (150 random programs x 3,000 clocks, 450,000 clocks, plus directed programs, per CI run), so a slip has to be made
  twice, in the same way, to go unnoticed. Both were written by the same
  AI, though, so a misreading of the spec could be shared. The device
  models are also the AI's, but they are written from each protocol's own
  published timing rules rather than from Chronium's spec, so they check the
  chip against a different source. Real external equipment (a PC's Ethernet
  port, a sensor) has not been connected yet; that would be the fully
  independent check.
- **Proofs instead of examples** for the properties that matter most: cycle
  exactness, FIFO safety, trap behaviour (`formal/run.sh`).
- **Tests of the tests.** Mutation testing plants 59 realistic bugs in the
  RTL, one at a time, and the tests must notice each one. This guards
  against tests that pass because they check too little, which is easy to
  write and hard to notice. The old script's "60 of 60" was wrong (next
  section). The corrected re-run catches all 59 and records which check
  catches each. An automated campaign of 300 bugs chosen by Yosys, with its
  seed and size declared before running, caught 271 (90.3%) blind; 5 tests
  written after seeing the survivors raise that to 93.0%, and the rest are
  equivalent ([verification.md](verification-details.md#7-mutation-testing-testmutatepy)).
- **Tests from outside.** 180 tests written by another vendor's AI from
  the spec alone, run unmodified (above).
- **CI is the record.** Layout, precheck and gate-level tests run on GitHub,
  and the numbers in [verification.md](verification.md) are copied from CI
  reports, with the run ID.
- **Real hardware.** The design has had one board run on a Basys 3 FPGA:
  edge timing of the reflex and the DMX-to-WS2812 bridge, measured with a
  XIAO RP2040, and ten protocol captures decoded by `sigrok-cli`
  ([board-probe.md](board-probe.md)). The lockstep check has not been rerun
  on the board for this revision; earlier revisions passed the self-tests and
  an 18,000-tick lockstep there.

## Where the AI was wrong, and what caught it

These are the AI's own mistakes during the project, in the order they
happened. Each was caught by a check, not by luck.

| Mistake | Caught by |
|---|---|
| The first SPI slave popped a FIFO word on SPI's trailing clock edge, losing one byte per read | the UART RX scenario run over the real SPI pins |
| The first Ethernet receiver lost about 1 frame in 30 under ±2 ns of jitter | a jitter sweep in the Ethernet tests |
| The model and RTL disagreed about whether an instruction sees the timestamp before or after its own tick | the lockstep co-simulation |
| Four of the five protocols added after the freeze had bugs: a PS/2 frame end taken as a new frame, a SWD sample point half a clock early, a CAN frame sent onto a busy bus, an IR decoder fooled when started mid-frame | device models that check the protocol's timing rules; two only showed up on the RTL, where the host is as slow as a real one ([new-protocols.md](new-protocols.md)) |
| A first design put the program-memory select bits in the CTRL register, which would have switched engines on and off whenever a program was loaded | review of the design before writing it |
| The first diagnosis of the failing 8x4 layout blamed the placement density; the real cause was wiring on the one horizontal metal layer | reading the router's per-layer report after a second failed run |
| "Remove the memories' reset" was expected to shrink the chip; measured with the real cell library, it saved 1% | synthesis with the IHP library before committing to it |
| A first latch-memory design gated the clock through logic, relying on how the layout tools build clock trees | checking the PDK (its clock-gate cells are excluded from layout) and a latch RAM proven in silicon, which avoids clock gating; the design was replaced before it was committed |
| The co-simulation drove the bus exactly on the falling edge, which the new latch memories also use, so the test bench itself raced | the co-simulation failing on the first run |
| Three mutations had silently stopped applying after an RTL change, so "43/43 caught" covered 43 of 46 | the mutation runner's "SKIP" lines, now part of the review |
| The latch memory added a half-clock path that failed timing at the slow corner | the layout's timing report |
| A script that watched for CI results queried the wrong workflow name, so a failed layout went unreported for two days | noticing that the script never printed a run ID |
| The first `skip` jumped over the next instruction in zero ticks, so a branch's timing depended on its condition, breaking the "every path takes the same time" style the firmware relies on | writing the CAN receiver, whose sample point and ACK edge must stay on the bit grid on every path; `skip` was changed to cancel the instruction instead, before any layout run |
| The tests did not at first exercise `x<y` with X equal to Y, so a comparison off by one would have passed | mutation testing (the `x<=y` mutant survived); a directed boundary test was added |
| The assembler lower-cased condition names, so `skip !flag F` could not use a `.define`d flag number | assembling the CAN receiver |
| The reset-strap test released reset and the strap on the same clock edge, which only works with zero delays: in the real layout reset arrives later than the strap | the timed gate-level simulation, at all three corners; the test now holds the strap two clocks longer, and the docs state the rule |
| The first FPGA lockstep check assumed reset clears the program memories. It does not (on the chip or the FPGA), so leftover instructions showed up as false differences | the check itself, on the board; it now writes every word before each program |
| The browser playground's simulator is a hand translation of the Python model and assembler, the kind of copy that drifts. The first fuzzed assembler tests missed a planted bug in the delay range check, because random lines rarely had a valid instruction with an out-of-range delay | planting bugs in the translation on purpose: five model bugs were caught at once, the delay bug was not, so the fuzzer now builds valid instructions with random side-set values and delays, and catches it |
| The Ethernet receiver's frame-skipping loop re-armed one clock early, so a frame longer than the buffer was followed by 2-3 phantom frames at most sender phases (the earlier tests used one phase) | building the Ethernet trigger with a drifting sender; `eth_rx_long` now sends long frames at six offsets and phases, and fails on the old loop |
| The first sigrok stand-in stored its own state in names (`_bits`) that a sigrok decoder also uses, so the Wiegand decoder crashed | running the decoder on a real trace; the stand-in's names are now prefixed `_srd_` |
| The Ethernet trigger test first compared times from two different clocks (the monitor's and the sender's), so a latency read correctly on the model and wrong over SPI | the same test on the RTL, where setup takes longer; both times now use the bench clock |
| The first music-box check counted the speaker pin's pulled-up level before the program started as a note | the check failing on its first run; it now starts recording after setup |
| The protocol autodetect called a PRBS signal UART in 40 of 40 trials | a sceptical AI reviewer feeding it signals it does not support |
| The bit-error-rate tester's host turned one early error into about 194 phantom errors, and lost reports under slow SPI polls on the RTL | a sceptical AI reviewer; exact decode and slow-poll tests followed |
| The X-ray's "unknown" verdict could never fire | a sceptical AI reviewer testing it on receivers outside its model family |
| The superoptimiser's write-up called bounded or unfinished checks proofs, and the coordinating session told the owner the solver had found the UART and IrDA programs, which were hand-derived | a sceptical AI reviewer rereading the solver logs |
| "What is this wire?" was described as 99-100% right, but those were simulated signals; on real public logic-analyser captures it was right on only 23.5% of windows (46.1% after fixes tuned on a separate split, with the test split run once) | an agent review asking for real captures; the documents now give both numbers |
| The mutation script counted three SPI bugs as caught although no test ran (an unquoted test filter became a shell pipeline, and a missing results file counted as "caught"), and listed one bug twice, so "60 of 60" was really 59 distinct bugs with 3 untested | an agent review of the mutation script; build failures, skips and crashes no longer count as caught |
| The `record` program could record a signal that was already running inverted (a race between reading the level and arming the edge wait), and replay it inverted | an agent review; the edge wait is now armed first, with a regression test at every start phase, and the affected tests re-run on the timed netlist |
| The `spi_master` program read MISO one bit early at its fastest setting (CLKDIV 0, 12.5 MHz) | an agent review; it now samples on the falling edge, and scenarios show the old bug and the fix on the model and the RTL |
| The X-ray reported a -1.8% clock error for a receiver with no error when run over the board link | an agent review; the cause (a refinement window that cut off the estimate, and startup echoes) was fixed with regression tests and the study re-run |

One limit of simulation came up and is stated rather than hidden: earlier
latch-based memories raised a hazard that zero-delay simulation cannot see.
The shipped design uses SRAM macros, and the routed netlist was simulated
with real gate delays (section 6 of [verification.md](verification.md)).

## What this means for the claims

The architecture, the novelty claims and the documents are the AI's work,
reviewed by the owner in plain language. The correctness claims do not rest
on that review: they rest on the model, the proofs, the mutation score, the
gate-level and timed simulations, the CI sign-off and the FPGA board, all of
which anyone can re-run from this repository.
