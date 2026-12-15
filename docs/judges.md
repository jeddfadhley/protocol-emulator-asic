# Judges: start here, ten minutes

Chronium is one chip that speaks many hardware protocols. Each protocol is a short program, so a new protocol costs a new program, not a new chip.

<!-- scorecard:start -->
<!-- scorecard: generated from docs/site/sitenums.py SCORECARD by tools/check_numbers.py --write; do not edit -->
| | Result | Basis |
|---|---|---|
| **65 of 68** | Blind round. Fresh AI agents, working from a one-page task sheet and the manual, wrote transmitters for all 68 sigrok logic decoders. 65 passed every judge. | Model, sigrok and RTL judges, public random seed, no host help. Three passed the RTL judge only on a rerun after a harness fault. Judging ran 3 days late. Every session was Claude Opus. Predicted 50 beforehand. [Evidence](../stranger/ROUND5-RESULTS.md) |
| **67 of 68** | Catalogue coverage. Of sigrok's 68 logic-level decoders, 67 accepted a transmitter written by a fresh AI agent. The chip already had programs for 18. | Five rounds summed, on the Python model, decoder source visible. 60 passed first time, 7 on a second attempt. New decoders: 49 of 50, 46 of 50 on the RTL. The 68th needed a rig fix and is not counted. [Evidence](../docs/verification.md#blind-tests-rounds-and-counts) |
| **72 programs** | Programs shipped. The firmware covers 27 protocols. Each protocol is a program, not a circuit. | Files in sw/programs: 68 full programs and 4 machine-shortened variants. 48 of them drive pins. [Evidence](../docs/new-protocols.md#every-program-with-its-size) |
| **9 of 9** | Real devices. On an FPGA board, not the chip, Chronium exchanged data with real devices in all nine brief protocols. | PS/2's result of record is a FAIL; its pass came on a partly allowed rerun. JTAG passed after a host-tool change. Ethernet's peer ran our firmware over logic wires. The host did CAN CRC, stuffing, USB descriptors and Ethernet framing. [Evidence](../docs/lab-2026-12-14.md) |
| **17 of 48** | Timing guarantee. In 17 of the 48 programs that drive pins, an unproved tool finds data cannot move a pin change. | A solver proves the hardware rule at the pads, and 9 of 17 programs end to end. The other 8 were inconclusive. A declared model run checked each configuration's timing class and did not fully exercise 6 of 73. [Evidence](../README.md#pin-timing-is-fixed-by-the-program) |
<!-- scorecard slots, filled only when merged: board-all -->
<!-- scorecard:end -->

## Check one claim yourself in 3 minutes

The [Codespace](https://codespaces.new/jeddfadhley/protocol-emulator-asic?quickstart=1) has everything installed.

| Claim | Do this | You should see |
|---|---|---|
| A Round 5 program, written blind, passes sigrok's decoder | Run `python3 stranger/judge.py cjtag-r5` on [`cjtag.pasm`](../stranger/cjtag-r5/cjtag.pasm) | `cjtag-r5: PASS  (20630 clocks, decoder cjtag)`, as [sigrok-cli found in CI](../stranger/results-round5/judge2-4/sigrok-source-judging-stranger-s4.txt) |
| The RTL equals the model on every clock of that program | Open [`cjtag-r5.rtl.json`](../stranger/results-round5/judge2-4/cjtag-r5.rtl.json) | `"match": true` under `lockstep` |
| A board run with a real RP2040 still holds | Run `python3 tools/check_witness.py test/board/2026-12-14-lab/swd-rp2040` on its [folder of raw records](../test/board/2026-12-14-lab/swd-rp2040/README.md) | `1 of 1 witnesses hold.` |

More checks, a proof included: [Check it yourself](writeup.md#check-it-yourself).

## Each criterion, and its strongest evidence

| [The brief](https://blog.janestreet.com/protocol-emulator-asic-competition/) asks | Answer | Evidence |
|---|---|---|
| "can the chip be reprogrammed to support protocols it wasn't designed for?" | Fresh agents wrote transmitters with no decoder, judge or examples. 65 of 68 passed every judge. | [Round 5](../stranger/ROUND5-RESULTS.md) |
| The same, from another vendor | OpenAI's GPT agents wrote receivers from the manual. In the larger phase, 29 of 30 passed. | [Cross-vendor round](../stranger/XVENDOR-RESULTS.md) |
| The same, for protocols invented for the test | Claude's programs passed 27 of 30 with no host help. | [Invented round](../stranger/INVENTED-RESULTS.md) |
| "which protocols you demonstrate" | Programs for 64 real-world protocols passed their judge on the RTL. | [Protocol coverage](protocol-coverage.md) |
| "anything unique your architecture makes possible" | The program fixes when a pin can change. A solver proves the rule on the whole chip. | [Timing guarantee](verification.md#2-the-timing-guarantee-step-by-step) |
| Engines that run at once | One engine took new programs 20 times while two kept running. The RTL replay equals the model. | [Live reload](../test/board/2026-12-14-lab/swap3/README.md) |
| "how you designed and verified it" | Each claim has its check: proofs, lockstep simulation, gate level, planted bugs. | [Verification matrix](verification.md#1-verification-matrix) |
| "make the most of the area" | Nine RTL files in [`src/`](../src) and two foundry memories are the whole design. Placed cells fill 61.4% of the core. | [Hardware and area](writeup.md#hardware-and-area) |
| "any new techniques or flows" | Round 5 sealed its tests and a prediction before any agent ran. | [Pre-registration](../stranger/ROUND5-PREREG.md) |
| "weigh your write-up heavily" | One page tells the story. Another names what the AI got wrong. | [Write-up](writeup.md) · [How AI was used](ai-usage.md) |

## What is weak

- **No silicon.** Every board result is from an FPGA running the same RTL.
- **The blind tests are not independent.** The project's own agents wrote every hidden test, and receivers ran only in simulation.
- **The timing tool is unproved.** Most programs that drive pins fall outside the guarantee.

[Limits](writeup.md#what-it-does-not-do) · [Full limits](verification.md#4-known-limits)

## Everything the competition asks for

[Asked for, and where](asked-where.md) quotes each request beside its answer.
