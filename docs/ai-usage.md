# How AI was used

## At a glance

- **AI wrote all of it.** Anthropic's Claude wrote nearly all of the RTL, model, assembler, firmware, tests, proofs and documents. OpenAI's GPT models wrote five RTL fixes, the timing restructure of the core and the engine, one layout settings change and part of the proof and evidence work, listed with their commits below. GPT (gpt-6.3-astra, through Codex) wrote much of the write-up's text from 12 December, with Claude checking its numbers; the owner edited the title, opening, problem and key takeaways. GPT agents also wrote hand-ins in two blind rounds (below).
- **The owner** does not write code: they set the goal, made the decisions, ran the hardware and handled the submission.
- **The rule:** trust nothing without a check, preferably one the AI did not design (sigrok's decoders, the sign-off tools, the board). Separate agents reviewed the claims.
- Examples of AI mistakes and the checks that caught them appear in the table [Where the AI was wrong](#where-the-ai-was-wrong-and-what-caught-it).

![Who did what: the owner decides and runs the hardware, Claude writes the RTL, firmware, tests and docs, GPT wrote RTL and timing fixes, proof work, write-up text and blind-round hand-ins, tests and proofs check both, reviewer agents attack the claims, results are published with run IDs](figures/v5-who-did-what.svg)

The competition allows AI tools if the write-up says how they were used.
This page is that account. In short: AI wrote everything, a person
directed it, and the project trusts no claim, from either of them, that a
test, a proof or a CI run has not checked.

## Who did what

**Claude (Anthropic)** worked through Claude Code, a command-line tool
that lets it read and edit files, run simulations and drive git and
GitHub. At commit `39b45782` (10 December), 537 of the 568 non-merge
commits carried a `Co-Authored-By: Claude` trailer (two of them Claude
Sonnet 5.5; the rest Claude Opus). The trailer is not a reliable record of
authorship: GPT's 66 MHz restructure `51b1bf56` carries a Claude Opus
trailer, and GPT's layout commit `11231f79` carries none (table below).
Two models had the main roles:

- **Claude Fable** did design and review: it proposed features and what
  would count as evidence for them, reviewed the entry against the
  competition's criteria, and acted as the sceptic that tried to break
  each feature (next sections). The five-judge review of 10 December, which
  led to the current wording of the claim, was also Fable agents.
- **Claude Opus** did the building: the RTL (`src/`), the instruction set
  and its spec (`docs/isa.md`); the Python reference model, assembler,
  device models and scenarios (`sw/pemu/`) and all firmware
  (`sw/programs/`); the test benches, co-simulation, formal checks and
  mutation testing (`test/`, `formal/`); the FPGA port, the CI
  configuration, most of the layout settings (GPT's `11231f79` is listed below) and the documentation, including
  this page. A coordinating Opus session started the other agents.

**OpenAI's GPT models wrote part of the chip and its evidence.** From 7 to
9 December the owner also ran GPT agents on separate branches. Their work
was merged only after Claude reviewed it and CI passed. What they wrote,
and how each piece was checked:

| Work | Commits | Touches | How it was checked |
|---|---|---|---|
| Fix round 2, engine and line decoder (Manchester violation reporting, resync) | branch `gpt-fix-engine` (`e5c38c69`), merged in `01124b59` and `93ae4445` | `src/pe_engine.v`, `src/pe_line.v`, model | Claude review; lockstep against the model, chip tests, the line decoder proven equal to a reference monitor (BMC + induction) |
| Fix round 2, host interface | `gpt-fix-host` (`84d6233c`), merged in `83f2eb07` | `src/pe_core.v`, `src/pe_engine.v`, `src/pe_spi.v`, `src/project.v`, model | Claude review; chip tests through the SPI pins; the SPI timing rules added to the manual |
| Fix round 2, pins | `gpt-fix-pins` (`0ef61ac0`), merged in `3bab1012` | `src/pe_core.v` | Claude review; chip tests; pad proofs |
| Fix round 2, model | `gpt-fix-model` (`d938933d`), merged in `13b5564b` | `src/pe_core.v`, model | Claude review; lockstep |
| The 66 MHz restructure: a cycle-identical pin-path and fetch restructure | `gpt-speed66` (`51b1bf56`), merged in `73ebc684` | `src/pe_core.v`, `src/pe_engine.v` | lockstep (every clock unchanged), chip tests, pad proofs, gates-equal-RTL and the layout sign-off at 66 MHz |
| Layout settings: H3 placement and global-route hold margins | `11231f79` (no Claude trailer) | `src/config.json` | the layout sign-off (gds, precheck, DRC, LVS) at 66 MHz on the lock commit |
| Pads keep their data through every output-enable release | `4daffae8` (marked GPT in its message, reviewed by Claude after) | `src/pe_core.v`, pad proofs | Claude review; a new proof of the pad-retention contract (`5b47499d`, `formal/ni_release`), gate-level tests |
| Gates equal RTL (the `gates_eq` proof) | `gpt-eqy` (`1fe63b82`), merged in `94e13d8f` | `formal/` | its planted netlist fault must be caught; rerun on the lock netlist (run 48392034294) |
| Deep formal campaign, coverage, evidence gaps, evidence workflow | `gpt-formaldeep` (`21aed170`; also `703b602a` and `3c6c261e`, no Claude trailer), `gpt-cov2` (`3d8119d4`), `gpt-gaps` (`36ed11ad`), `gpt-evidence-b` (`ec199700`), merged in `eeeb6219`, `3935406f`, `1e6577d8`, `086c9616`; `gpt-fuzz` merged in `d1914091` | `formal/`, `test/`, CI | Claude review; mutation controls in each campaign; one formaldeep check encoded the old pad behaviour and was corrected (`5b47499d`) |

Because OpenAI's models also wrote some RTL and proofs, the outside test
below (also by an OpenAI model) is independent of Claude, but not of every
model that touched the chip. GPT stopped writing chip code on 9 December; later GPT work was the write-up text and the blind-round hand-ins below.

**Fresh agents for the blind tests.** Each blind attempt
([stranger/README.md](../stranger/README.md)) was written by a fresh agent
in its own sandbox, with no project history: Claude sessions (Round 4:
Claude Opus 5.5, `claude-opus-5-5`) in every round, and also GPT sessions
(gpt-6.3-astra, through Codex) in the cross-vendor round (all 38 hand-ins,
[results](../stranger/XVENDOR-RESULTS.md)) and the invented-protocols round
(30 of the 60 hand-ins, [results](../stranger/INVENTED-RESULTS.md)). The task
sheets, hidden tests, reviewer rulings, judging, breach audits and mutant
triage were done by Claude agents in every round, so the judging side is
one model family even where the programmer was not.
sigrok's decoders and the public drand beacon are the outside parts.

**The project owner** does not write code. Of the files, they edited only
the write-up: its title, opening, problem paragraph and a key takeaways
section that has since been cut (`d6058e23`). Their part was direction and the things a person has to do:

- choosing to enter and setting the goal (a complete, verified entry);
- the decisions that shape the project: accepting the 8x4-tile allocation,
  asking for a blind test of protocols added after the hardware freeze,
  asking for the larger program memory, freezing the chip, approving the
  headline numbers and the wording of the claim;
- running the design on real hardware: flashing the Basys 3 FPGA board,
  wiring the XIAO RP2040 probe and running the board captures, which no
  AI can do;
- the GitHub account, the competition correspondence and the submission.

**Another vendor's AI, as an outside tester.** To answer the objection
that Claude wrote both the chip and its tests, so they share its blind
spots, the owner gave OpenAI's ChatGPT, in agent mode, a sealed kit: the
public spec, the assembler and a test API, but no RTL, model or tests of
ours ([sealed/README.md](../sealed/README.md)). That was before GPT agents
wrote any of the code above. It wrote 180 tests in two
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

Their output was reviewed and rerun before anything was committed. The
[stranger test](../stranger/README.md) uses fresh agents on purpose, as
users who have never seen the chip.

Claude explained each step in plain language, and the owner decided what to
do next. Within that direction, Claude made the engineering choices (for
example how to build the memories, or at which corner to sign off timing)
and recorded the reasons in the commit messages and in
[verification.md](verification.md).

## Costs

Added 15 December 2026. The first and third figures are the owner's, not records kept in this repository.

- **AI: about $2,000, the owner's estimate.** All of it went through flat Claude and ChatGPT subscriptions. There were no pay-per-use API bills. A subscription keeps no per-project bill, so this is an estimate.
- **Blind-round sessions: about $300 at list API prices.** The recorded sessions come to $298.25 over 185 sessions (table below). This sits inside the estimate above. It is not the project total, and it was not paid: it is what Claude Code reports as `total_cost_usd`, the list-price equivalent of a subscription session.
- **GitHub Actions: about $1,800 at list price, of which the owner paid $0.** The owner's billing page on 15 December showed $1,787.70 gross for this repository and $0.08 for the private build repository. GitHub does not charge for Actions on a public repository, and the private runs used the owner's own PCs as runners.

| Blind round | Sessions with a recorded cost | Cost (USD, list) | Record |
|---|---:|---:|---|
| Round 3 | 19 | 24.40 | the last `total_cost_usd` of each transcript in [transcripts-round3/](../stranger/transcripts-round3/) |
| Round 4 | 8 | 11.39 | the same, in [transcripts-round4/](../stranger/transcripts-round4/) |
| Receive round | 18 | 30.75 | [RECEIVE-RESULTS.md](../stranger/RECEIVE-RESULTS.md#sessions) |
| Round 5 dry run | 2 | 1.52 | [ROUND5-PREREG.md](../stranger/ROUND5-PREREG.md#cost-and-schedule) |
| Round 5 | 138 | 230.19 | [ROUND5-SESSIONS.md](../stranger/ROUND5-SESSIONS.md) |
| **Total** | **185** | **298.25** | |

No cost was recorded for tests 1 and 2 and the sweep (48 sessions, whose transcripts carry no cost field), for the cross-vendor and invented-protocols rounds, for the sealed ChatGPT tests, or for any development session.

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

The instruments' chip tests are part of the timed gate-level run on the lock layout (178 of 178 at three corners, run 48388480514; cell delays only); the 3 longest bit-error-rate runs are left out of it because each would take many hours with gate delays.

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
  chip against a different source. Real external devices were first connected
  on 10 December: an audio codec, an RP2040's I²C block and an lwIP network
  stack each answered the FPGA board
  ([every result, each with its weak point](verification.md#lab-session-10-december-every-result)).
  That evening a Mac took the board as a USB keyboard. No SPI device and no PC Ethernet port were connected then; a Pico's SPI port answered on 14 December ([lab record](lab-2026-12-14.md#spi)).
- **Proofs instead of examples** for the properties that matter most: cycle
  exactness, FIFO safety, trap behaviour (`formal/run.sh`).
- **Tests of the tests.** Mutation testing plants 81 hand-written bugs in
  the RTL, one at a time, and the tests must notice each one (81 of 81).
  This guards against tests that pass because they check too little. The
  hand-written bugs come from the same AI as the tests. An automated
  campaign of 300 bugs chosen by Yosys, with its seed and size declared
  before running, caught 271 of 300 blind on an earlier commit; rerun with
  the same seed on the lock commit, after tests written against the first
  survivors, it catches 282, and its 18 survivors are triaged in
  [verification.md](verification.md#4a-the-tool-chosen-mutants-that-survived).
- **Tests from outside.** 180 tests written by another vendor's AI from
  the spec alone, run unmodified (above).
- **CI is the record.** Layout, precheck and gate-level tests run on GitHub,
  and the numbers in [verification.md](verification.md) are copied from CI
  reports, with the run ID.
- **Real hardware.** The design runs on a Basys 3 FPGA board, with 84 witness folders from 9 to 15 Dec 2026, PASS and FAIL both kept ([test/board](../test/board/README.md); 14 Dec: [lab record](lab-2026-12-14.md)). The 13 of 9 and 10 Dec (4 record a FAIL) cover self-tests, edge timing of the reflex and the DMX-to-WS2812 bridge ([board-probe.md](board-probe.md)), ten protocol captures decoded by `sigrok-cli`, and a lockstep check of 240 ticks against the model (engines 0 and 1 only, [suite](../test/board/2026-12-09-suite/README.md)). Edge timing was measured with a XIAO RP2040.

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
| The headline sentence said data decides whether a pin changes but never at what time, which was false as written: a `skip` lets data cancel one listed write and leave a later one, so an edge can land at a different listed tick | a review agent's 7-instruction counterexample (10 Dec); the claim now says the program fixes the instants and the data chooses whether a pin changes at each |
| The timing tool printed "no decision on data changes when a pin is written" and exited 0 when its state search stopped early | the same review; it now prints `INCOMPLETE: no guarantee` and exits non-zero |
| Two blind-test harness faults in our own workflow: the swim decoder was started before its metadata, and libirmp was linked with glib before the source, so ir_irmp could not be judged in Round 4 | the sigrok runs themselves; both fixed, and the follow-ups reported separately and not counted |
| Five blind sweep agents broke the access rules (shared files) | the sandbox audit; those five count only in the raw total, and passed again in Round 4 under full isolation |
| 120 of 300 tool-chosen mutants did not build in run 48221255573 ([mutation-survivors.md](mutation-survivors.md)), so its 171 of 180 is a score on 180 | its build log; the page states the score out of the 180 that built |
| A timed gate-level run reported a pass with 1,551 cells carrying no delays | reading the SDF annotation log; the SDF step was fixed (`test/sdf.mk`) before run 48388480514 |
| The WS2812 firmware's low times were outside the datasheet on the board (955-960 ns and 355-360 ns) | the board witness folder's datasheet windows; firmware retimed and recaptured inside the WS2812 windows; the spec audit then found the 1-bit low time under the WS2812B V5 minimum, and the lengthened program's waveform was then timed on the board inside the V5 windows, with no LED attached ([live-reload run](../test/board/2026-12-14-lab/swap3/README.md)) |
| The DMX-to-LED bridge's predicted 120 ns window was one clock off | the board capture; the width was right, the position was corrected after the run, and the write-up says so |
| Headline wording claimed more than the runs showed (simulated cell delays called real delays, a rerun mutation score called pre-declared, a 68-of-68 headline where the pre-registered count was 67) | a five-judge review (10 Dec); each is reworded to what the run shows |

One limit of simulation came up and is stated rather than hidden: earlier
latch-based memories raised a hazard that zero-delay simulation cannot see.
The shipped design uses SRAM macros, and the routed netlist was simulated
with cell delays from the sign-off SDF; wire delays, setup/hold checks and
SRAM timing are not included, and rest on static timing analysis
([verification.md](verification.md)).

## What this means for the claims

The architecture, the novelty claims and the documents are the AI's work,
reviewed by the owner in plain language. The correctness claims do not rest
on that review: they rest on the model, the proofs, the mutation score, the
gate-level and timed simulations, the CI sign-off and the FPGA board, all of
which anyone can re-run from this repository.
