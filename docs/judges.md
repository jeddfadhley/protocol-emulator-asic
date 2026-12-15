# For judges

<!-- scorecard:start -->
<!-- scorecard: generated from docs/site/sitenums.py SCORECARD by tools/check_numbers.py --write; do not edit -->
| | Result | Basis |
|---|---|---|
| **65 of 68** | Blind round. Fresh AI agents, working from a one-page task sheet and the manual, wrote transmitters for all 68 sigrok logic decoders. 65 passed every judge. | Judged by the model, sigrok and the RTL on a public random seed, with no host help. Predicted 50 beforehand. An earlier round: 49 of 50 new decoders. [Evidence](../stranger/ROUND5-RESULTS.md) |
| **67 of 68** | Catalogue coverage. Of sigrok's 68 logic-level decoders, 67 accepted a transmitter written blind. | On the Python model. 60 passed at the first attempt. The 68th passed only after a rig fix and is not counted. [Evidence](../docs/verification.md#blind-tests-rounds-and-counts) |
| **72 programs** | Programs shipped. The firmware covers 27 protocols. Each protocol is a program, not a circuit. | Files in sw/programs: 68 full programs and 4 machine-shortened variants. 48 of them drive pins. [Evidence](../docs/new-protocols.md#every-program-with-its-size) |
| **9 of 9** | Real devices. On an FPGA board, not the chip, Chronium exchanged data with real devices in all nine brief protocols. | The host did CAN transmit CRC and stuffing, USB descriptors and Ethernet framing. A script rechecks every run, FAILs included. [Evidence](../docs/lab-2026-12-14.md) |
| **17 of 48** | Timing guarantee. In 17 of the 48 programs that drive pins, an unproved tool finds data cannot move a pin change. | A solver proves the hardware rule at the pads, and 9 of 17 programs end to end. The rest hit solver limits. A declared run tested every program's timing class, and 6 were not fully exercised. [Evidence](../docs/timing-table.md) |
<!-- scorecard slots, filled only when merged: board-all -->
<!-- scorecard:end -->

The five checks, with one command each, the output to expect and the time each takes, are now in the write-up: [Check it yourself](writeup.md#check-it-yourself).

Each thing the competition asks for, and where this entry answers it: [Asked for, and where](asked-where.md).

Newer evidence: [protocol coverage on the RTL](protocol-coverage.md) · [later blind rounds](verification.md#later-rounds) · [spec judges](spec-judges.md).
