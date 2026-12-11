# Round 7 is superseded by Round 7b

Round 7 was pre-registered at commit `a8853688` (pushed 11 Dec 2026, 01:09:50 UTC; see [PREREG](PREREG)). Before any attempt ran, its link was found to run at 12 ms instead of the declared 1 ms. pyftdi turns its "dynamic latency" back on (timer 12 ms) whenever the port's timeout changes, and `SerialLink.clock_hz()` changes it. The pre-registered `round7.py check-link` measured a read round trip of 12.005 ms on 11 Dec, which is above Round 7's own 2 ms gate. The round would have stopped at the gate.

**No attempt of Round 7 was run.** Round 7 has no board results.

Round 7's commits and files are kept as they were. Its round continues as Round 7b, which is Round 7 plus the link fix: [../ROUND7B-BOARD.md](../ROUND7B-BOARD.md). This note is the only change to Round 7's folder.
