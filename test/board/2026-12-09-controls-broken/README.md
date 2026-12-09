# Broken on purpose: controls on the board, 2026-12-09

Each run loads a deliberately broken setup into Chronium (one instruction bit flipped, CLKDIV off by one, or the output moved to an unwired pin), while the Python model and the expected payload stay those of the correct program. A check that passes here is blind to that fault. The limits below are written so that each one PASSES when the check catches the fault (a FAIL here means a check missed it).

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py test/board/2026-12-09-controls-broken` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| ws2812 instr: edges within one sample of the model (caught if < 288) | 0 to 287 | 0, n = 1 | PASS | control record (controls/*.json) |
| ws2812 clkdiv: edges within one sample of the model (caught if < 288) | 0 to 287 | 288, n = 1 | FAIL | control record (controls/*.json) |
| ws2812 pin: capture made (caught if 0) | 0 to 0 | 0, n = 1 | PASS | control record (controls/*.json) |
| uart_fast instr: edges within one sample of the model (caught if < 184) | 0 to 183 | 0, n = 1 | PASS | control record (controls/*.json) |
| uart_fast clkdiv: edges within one sample of the model (caught if < 184) | 0 to 183 | 184, n = 1 | FAIL | control record (controls/*.json) |
| uart_fast pin: edges seen (caught if 0) | 0 to 0 | 0, n = 1 | PASS | control record (controls/*.json) |
| can_1m clkdiv: capture accepted (caught if 0: CRC-15 wrong) | 0 to 0 | 0, n = 1 | PASS | control record (controls/*.json) |
| can_1m pin: edges seen (caught if 0) | 0 to 0 | 0, n = 1 | PASS | control record (controls/*.json) |
| ws2812 clkdiv: T0L, 0-bit low, outside 650-950 ns (caught if above 950) | 951 to ... ns | 975 ns, n = 93 | PASS | WS2812 datasheet: 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| uart_fast clkdiv: bit rate below 230,400 Bd - 2.3 % (caught if under 225,100.8) | ... to 225,100.7 bit/s | 223,213.5 bit/s, n = 183 | PASS | 8N1 with 16x oversampling, 2.3 % to the sender |

## Notes

- Mutations: instr = bit 8 of the first instruction word flipped; clkdiv = engine 0 CLKDIV + 1; pin = every pin field moved from 7 to 6 (pin 6 is not wired).
- controls/*.json: the control script's record of each run (edges vs model after the ppm fit, decoder verdicts, errors).
- Finding: the edge-vs-model comparison fits a straight line (ppm) first, so it cannot see a uniform clock-rate error (CLKDIV + 1: 288/288 and 183/184 edges within one sample). The decoders tolerate it too. Only the protocol windows catch it.
- can_1m instr is an equivalent mutant: the flipped bit changes nothing observable (56/56 edges, payload correct); no check can catch it, and it is listed for completeness, not as a miss.
- The first uart_fast:pin and can_1m:pin runs were invalid controls (the pin did not move) and are kept in controls/first-run.json.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
