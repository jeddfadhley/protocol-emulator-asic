# Reflex latency band and DMX-to-WS2812 bridge window on the board, 5 ns samples, 2026-12-09

A XIAO RP2040 at 200 MHz drives Chronium's inputs and times its outputs in whole 5 ns samples. Reflex: IN falls (JC3, pin 11) to OUT rises (JB2, pin 9), 5,000 to 20,000 edges under three kinds of host traffic. Bridge: DMX start bit in (JC2, pin 10) to the WS2812 output's first edge (JB8, pin 13), 5,000 frames. Method and wiring: docs/board-probe.md.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-09-probe` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| reflex delay, traffic none | none | 75 to 95 ns, n = 5,000 | INFO | informational: chip 60-80 ns plus the board's fixed pad delay |
| reflex band width in whole samples, traffic none | 0 to 20 ns | 20 ns, n = 5,000 | PASS | one 50 MHz clock (20 ns) wide: the input is sampled once a clock (docs/reflex-bench.md) |
| reflex delay, traffic hammer | none | 75 to 95 ns, n = 5,000 | INFO | informational: chip 60-80 ns plus the board's fixed pad delay |
| reflex band width in whole samples, traffic hammer | 0 to 20 ns | 20 ns, n = 5,000 | PASS | one 50 MHz clock (20 ns) wide: the input is sampled once a clock (docs/reflex-bench.md) |
| reflex delay, traffic imem | none | 75 to 115 ns, n = 20,000 | INFO | informational: chip 60-80 ns plus the board's fixed pad delay |
| reflex band width in whole samples, traffic imem | 0 to 40 ns | 40 ns, n = 20,000 | PASS | one 50 MHz clock (20 ns) wide: the input is sampled once a clock (docs/reflex-bench.md); imem conflicts can add one clock (docs/reflex-bench.md) |
| bridge latency, DMX start bit to WS2812 edge | 39,635 to 39,780 ns | 39,655 to 39,775 ns, n = 5,000 | PASS | docs/board-probe.md: 1,982-1,988 clocks (39.64-39.76 us) plus up to 15 ns pad delay, +-1 sample |
| bridge window width in whole samples | 0 to 125 ns | 120 ns, n = 5,000 | PASS | 6 clocks (120 ns) plus one sample (docs/bridge.md) |

## Notes

- Absolute times are +-1 sample; the XIAO's own pad delays are not measured. The band sits 12.4 ns after the chip's 60-80 ns: the Basys 3's pad and routing delay and the wires.
- imem traffic: 8 of 20,000 edges are one clock late (100-115 ns), all within the band moved by one clock.
- The bridge run checks timing only; the WS2812 bytes were not decoded.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
