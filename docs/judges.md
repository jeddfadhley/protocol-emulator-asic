# For judges

<!-- scorecard:start -->
<!-- scorecard: generated from docs/site/sitenums.py SCORECARD by tools/check_numbers.py --write; do not edit -->
| | Result | Basis |
|---|---|---|
| **49 of 50** | New protocols. Fresh AI agents wrote transmitters for 50 sigrok decoders the chip had no program for. The decoders accepted 49. | On the Python model, after retries, under rules fixed in advance. 46 also pass on the RTL. [Evidence](../docs/verification.md#blind-tests-rounds-and-counts) |
| **67 of 68** | Catalogue coverage. Of sigrok's 68 logic-level decoders, 67 accepted a transmitter written blind. | On the Python model. 60 passed at the first attempt. The 68th passed only after a rig fix and is not counted. [Evidence](../docs/verification.md#blind-tests-rounds-and-counts) |
| **72 programs** | Programs shipped. The firmware covers 27 protocols. Each protocol is a program, not a circuit. | Files in sw/programs: 68 full programs and 4 machine-shortened variants. 48 of them drive pins. [Evidence](../docs/new-protocols.md#every-program-with-its-size) |
| **9 of 9** | Real devices. On an FPGA board, Chronium exchanged data with real devices over all nine protocols in the brief. | An FPGA, not the chip. Board runs are kept in 73 witness folders, FAILs included, and a script rechecks each folder. [Evidence](../docs/lab-2026-12-14.md) |
| **17 of 48** | Timing guarantee. For 17 of the 48 shipped programs that drive pins, data cannot move a pin change to another clock tick. | A solver proves the hardware rule at the pads. A tested, unproved tool decides which programs qualify. A declared run tested a timing class for every shipped program, and 6 could not be fully exercised. [Evidence](../docs/timing-table.md) |
<!-- scorecard slots, filled only when merged: board-all, can-chosen, stranger-round5, stranger-xvendor, swap3 -->
<!-- scorecard:end -->

The five checks, with one command each, the output to expect and the time each takes, are now in the write-up: [Check it yourself](writeup.md#check-it-yourself).

Each thing the competition asks for, and where this entry answers it: [Asked for, and where](asked-where.md).
