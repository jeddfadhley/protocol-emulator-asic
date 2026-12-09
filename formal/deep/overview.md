# v5-final verification results

**Measured on the pre-fix RTL (`65634bd`, before the pad-retention fix `4daffae`); rerun on the lock commit pending.** Only the per-pin release check (`ni_release`) has been rerun on the shipping RTL ([README](README.md#what-the-counterexamples-establish)).

**36 of 36 property groups have a complete unbounded proof. 80 of 80 original negative controls have a solver-confirmed counterexample.** The OE release, Ethernet link pulse, historical Manchester mismatch and legacy UART harness failure are explained in the [verification notes](README.md).

Final evidence window from **2026-12-09T01:59:18.099+00:00** to **2026-12-09T07:57:17.434+00:00**, spanning **21479.335 s**. The ledger contains **787** timed SMT attempts across **732** configurations, totaling **18953.374 s**. Synthesis, Icarus replays and auxiliary diagnostics account for additional wall time. Heavy jobs ran serially with TMPDIR `/private/tmp/pemu-formal.QG8PMIqd` (mode 0700).

[Property, original and deeper depths, results, times and traces](results.md) · [Reset and induction certificates](theorems.md) · [Every timed SMT attempt](attempts.tsv) · [Independent Yosys SAT unrolls](sat.tsv) · [Counterexample samples](witnesses.tsv)

## Original and deeper settings

Each column counts one outcome per original solver configuration at its own horizon. The deeper firmware reruns use memory mapping where a mapped model is available, retaining the embedded engine and FIFO assertions. The original speed runner has two intended solver phases blocked at elaboration. The deeper legacy UART comparison uses the exact original model. Added inductions for originally BMC-only firmware, scoped equivalence proofs and directed witness replays appear in the detailed results.

| Runner | Original configurations | Original outcomes | Deeper outcomes |
|---|---:|---|---|
| `run.sh` | 14 | 12 PASS, 1 STOPPED, 1 TIME | 11 PASS, 3 TIME |
| `ni_run.sh` | 4 | 4 PASS | 3 PASS, 1 TIME |
| `ni_pad.sh` | 15 | 1 CEX, 11 PASS, 3 TIME | 1 CEX, 11 PASS, 3 TIME |
| `mac_run.sh` | 8 | 6 CEX, 2 PASS | 6 CEX, 2 PASS |
| `manchester_spec.sh` | 4 | 4 PASS | 3 PASS, 1 TIME |
| `prog/run.sh` | 24 | 7 PASS, 17 TIME | 17 PASS, 7 TIME |
| `superopt/run.sh` | 2 | 1 CEX, 1 TIME | 1 CEX, 1 TIME |
| `ni_sanity.sh` | 17 | 17 CEX | 17 CEX |
| `prog/sanity.sh` | 8 | 5 CEX, 3 TIME | 5 CEX, 3 TIME |
| `ni_pad_sanity.sh` | 48 | 38 CEX, 10 TIME | 39 CEX, 9 TIME |
| `speed_equiv.sh` | 2 | 2 BUILD ERROR | 2 BUILD ERROR |

**Original totals across 146 configurations.** 2 BUILD ERROR, 68 CEX, 40 PASS, 1 STOPPED, 35 TIME.

**Deeper totals across 146 configurations.** 2 BUILD ERROR, 69 CEX, 47 PASS, 28 TIME.

## Mutation controls

Each confirmed control has a reset-reachable failing assertion. A directed replay fixes some legal inputs and may expose a failure that the unrestricted search timed out on.

| Original runner | Controls | Unrestricted CEX at stock horizon | Unrestricted CEX at deeper horizon | Controls with any confirmed CEX |
|---|---:|---:|---:|---:|
| `ni_pad.sh` | 1 | 1 | 1 | 1 |
| `mac_run.sh` | 6 | 6 | 6 | 6 |
| `ni_sanity.sh` | 17 | 17 | 17 | 17 |
| `prog/sanity.sh` | 8 | 5 | 5 | 8 |
| `ni_pad_sanity.sh` | 48 | 38 | 39 | 48 |

## Firmware properties

Stock BMC uses the original combined engine and protocol model. Where listed, the second stock result uses memory mapping and optimization at that same horizon, with all engine assertions enabled. The deeper BMC and induction columns use the strengthened protocol model of the same shipping engine. The engine and FIFO assertions have separate unbounded proofs. [All original-model reruns](results.md)

| Property | Stock BMC depth, result, runtime | Deeper protocol BMC depth, result, runtime | Unbounded base + actual k, runtime | Scope or counterexample |
|---|---|---|---|---|
| Six-word UART TX | 110 TIME (33 checked) (32.023 s) | 220 TIME (153 checked) (230.010 s) | PASS, 32 + k=1, 3.669 + 0.178 s | Two arbitrary bytes, arbitrary push clocks. |
| Five-word UART TX | 110 CEX @14 (0.853 s) | 220 TIME (172 checked) (230.010 s) | PASS, 32 + k=1, 2.702 + 0.177 s | The original harness fails with an empty queue at 14. The new harness uses the shipping fetch interface. |
| Ethernet TX | 135 PASS (25.286 s)<br>Memory-mapped 135 PASS (4.514 s) | 270 PASS (1.286 s) | PASS, 144 + k=1, 0.547 + 0.131 s | Checks the frame and all subsequent normal link pulses. Permanent idle first fails at 786575. |
| WS2812 | 280 TIME (58 checked) (32.020 s) | 560 PASS (30.797 s) | PASS, 296 + k=1, 9.160 + 0.088 s | One arbitrary 24-bit colour and subsequent idle. |
| SPI master, divider 0 | 90 TIME (31 checked) (32.042 s) | 180 TIME (125 checked) (285.010 s) | PASS, 36 + k=3, 5.221 + 0.228 s | Arbitrary push times, device bytes and settling delays. |
| SPI master, divider 1 | 150 PASS (19.527 s)<br>Memory-mapped 150 PASS (2.919 s) | 300 PASS (1.950 s) | PASS, 176 + k=1, 0.568 + 0.092 s | Two fixed back-to-back pushes and an arbitrary peer. |
| SPI master, divider 2 | 215 PASS (30.900 s)<br>Memory-mapped 215 PASS (4.898 s) | 430 PASS (3.245 s) | PASS, 246 + k=1, 0.916 + 0.097 s | Two fixed back-to-back pushes and an arbitrary peer. |
| SPI master, divider 3 | 285 PASS (77.689 s)<br>Memory-mapped 285 PASS (7.638 s) | 570 PASS (4.868 s) | PASS, 316 + k=1, 1.316 + 0.095 s | Two fixed back-to-back pushes and an arbitrary peer. |
| UART RX | 365 TIME (90 checked) (32.022 s) | 730 PASS (139.661 s) | PASS, 416 + k=1, 63.035 + 0.099 s | Frame with arbitrary legal jitter and either stop-bit value. |
| I²C, variable stretch | 185 PASS (43.561 s)<br>Memory-mapped 185 PASS (10.536 s) | 370 PASS (10.836 s) | PASS, 211 + k=1, 4.139 + 0.133 s | Independent stretches of 0–3 clocks. |
| I²C, common stretch | 235 TIME (65 checked) (32.013 s) | 470 PASS (118.264 s) | PASS, 261 + k=1, 74.389 + 0.138 s | Common per-fall stretch of 0–8 clocks. |
| IrDA TX | 345 PASS (71.652 s)<br>Memory-mapped 345 PASS (13.371 s) | 690 PASS (3.181 s) | PASS, 366 + k=2, 2.370 + 0.209 s | Two arbitrary back-to-back SIR bytes and subsequent idle. |
| SENT RX | 80 TIME (58 checked) (95.013 s) | 160 PASS (61.302 s) | PASS, 40 + k=8, 1.639 + 11.054 s | Indefinite legal edge stream, 16-bit interval modulo 65536. |

## Directed and structural evidence

| Check | Result | Wall seconds | Evidence |
|---|---|---:|---|
| hierarchy-asic | PASS | 2.762 | Shipping top, Yosys `check -assert`. |
| hierarchy-lutram | PASS | 5.116 | Shipping top, Yosys `check -assert`. |
| oe-replay-compile | PASS | 0.062 | Icarus compilation of the real core and release fixture. |
| oe-replay | PASS | 0.038 | Sampled at 126 ns, OE fell from 1 to 0 and data rose from 0 to 1. |
| oe-failing-assertion | Expected assertion failure | 0.034 | The candidate unconditional stability assertion fails at the same edge, exit 1. |
| Ethernet normal link pulse | Expected assertion failure | 238.296 | Compilation and both replays. The first post-idle positive level is at clock 786,575 and lasts five clocks. |
| Historical Manchester decoder | Expected miter failure | 6.141 | Compilation and both register-interface witnesses. RX and LINESTAT differ at step 4. With writes spaced 1,024 clocks apart, LINESTAT differs at step 1,027. |
| mac-entry | PASS | 8.935 | MAC positive proofs and all six mutations. |
| pad-entry | PASS | 4.833 | Per-pin OE release, 17 covers and the half-clock rewrite. |
| ni-negative-entry | PASS | 45.014 | All 17 engine timing mutations. |
| pad-negative-entry | PASS | 6.683 | Pin path mutations through the stock runner. |
| deep-native-entry | PASS | 12.306 | DMA windows, SPI word counts, decoded payload and burst coverage through deep/run.sh. |
| pad-P-certificate-entry | PASS | 69.229 | Full matched-decision reset and two-predecessor proof through ni_pad.sh. |
| pad-C-certificate-entry | PASS | 57.805 | Full restricted-program reset and two-predecessor proof through ni_pad.sh. |
| spi-readback-entry | PASS | 85.946 | Fixed- and variable-rate host SPI readback, including both launch edges, data and RAM strobes through the public entrypoint. |
