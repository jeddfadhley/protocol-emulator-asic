# swap3: three protocols at once, engine 2 swapped live

Engine 0 UART and engine 1 SPI from DMA rings; engine 2 WS2812 swapped to I2C and back 20 times with CTRL2/BANK/DMA2/FLUSH2/IMEM_SEL=4/RESTART2 only; negative control imem7. Verdict by the GO rule (test/board/declarations/DRAFT-swap3.md).

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py test/board/swap3-control-imem7` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| UART sequence gaps | 0 to 0 | 0, n = 1 | PASS | GO rule |
| UART framing errors | 0 to 0 | 0, n = 1 | PASS | GO rule |
| UART interval max deviation from mean | 0 to 2 5 ns cycles | 224 5 ns cycles, n = 1 | FAIL | GO rule: 1 PIO sample |
| SCK period max deviation from mean | 0 to 2 5 ns cycles | 59,875 5 ns cycles, n = 1 | FAIL | GO rule: 1 PIO sample |
| SPI word errors | 0 to 0 | 18, n = 1 | FAIL | GO rule |
| WS2812 T0H | 220 to 380 ns | 355 to 365 ns, n = 2 | PASS | WS2812B V5 datasheet |
| WS2812 T1H | 580 to 1,000 ns | 715 to 725 ns, n = 2 | PASS | WS2812B V5 datasheet |
| WS2812 TL inside a phase | 580 to 1,000 ns | 590 to 960 ns, n = 2 | PASS | WS2812B V5 datasheet |
| WS2812 byte errors | 0 to 0 | 0, n = 1 | PASS | GO rule |
| I2C target: wrong written bytes | 0 to 0 | 0, n = 1 | PASS | GO rule |
| GO (all checks) | 1 to 1 | 0, n = 1 | FAIL | GO rule |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
