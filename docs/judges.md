# For judges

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

The five checks, with one command each, the output to expect and the time each takes, are now in the write-up: [Check it yourself](writeup.md#check-it-yourself).

Each thing the competition asks for, and where this entry answers it: [Asked for, and where](asked-where.md).

Newer evidence: [protocol coverage on the RTL](protocol-coverage.md) · [later blind rounds](verification.md#later-rounds) · [spec judges](spec-judges.md).
