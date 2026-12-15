# XIAO RP2040 hardware UART TX into Chronium's uart_rx, 2026-12-09

The XIAO's UART1 sends from GP4 (D9) by DMA into Chronium pin 9 (Pmod JC1, ui_in[1], no pull-up); Chronium runs uart_rx.pasm with an RX DMA into the packet RAM, and the Mac reads each 1,024-byte block back. The verdict is FAIL: the data path was byte-exact in the fixed runs, but stray bytes arrived between blocks once at 1,562,500 Bd, and the first runs (harness before the fix) failed.

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py test/board/2026-12-09-xiao-uart-hw-reverse` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| smoke-reverse (a55d876c): byte errors per rate | 0 to 0 bytes | 65,262 to 65,286 bytes, n = 3 | FAIL | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| smoke-reverse-2 (a55d876c): byte errors per rate | 0 to 0 bytes | 0 bytes, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| full-1MiB reverse (a55d876c): rates with GO, of the 2 run | 2 to 2 rates | 0 rates, n = 1 | FAIL | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| reverse-1MiB-fixed: byte_errors per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| reverse-1MiB-fixed: stray_bytes per rate | 0 to 0 | 0 to 4, n = 3 | FAIL | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| reverse-1MiB-fixed: rx_overflow_blocks per rate | 0 to 0 | 0 to 1, n = 3 | FAIL | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| reverse-1MiB-fixed: framing_blocks per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-1: byte_errors per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-1: stray_bytes per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-1: rx_overflow_blocks per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-1: framing_blocks per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-2: byte_errors per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-2: stray_bytes per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-2: rx_overflow_blocks per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-2: framing_blocks per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-3: byte_errors per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-3: stray_bytes per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-3: rx_overflow_blocks per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| cold-reverse-3: framing_blocks per rate | 0 to 0 | 0, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |

## Notes

- Run order and harness: smoke-reverse, smoke-reverse-2 and full-1MiB used a55d876c; reverse-1MiB-fixed and cold-reverse-1..3 used 5de97808.
- First runs (a55d876c), kept as recorded: smoke-reverse NO-GO at all 3 rates (about 99.6 % of bytes wrong, the XIAO's own SHA-256 equal to the sent data); smoke-reverse-2, the same command minutes later, GO at all 3 rates; full-1MiB reverse 115,741 Bd clean for 262,144 bytes, then 735,298 byte errors, and 231,481 Bd 1,044,520 byte errors from its first block.
- Cause found in the harness: a byte left in the engine's RX FIFO shifts every later block by one byte, and RESTART does not flush the FIFO, so the next rate inherited it; the sticky RX_OVERFLOW was never cleared, so one event was counted in every later block. Fix 5de97808: FLUSH at setup, count and drop bytes found in the RX FIFO before each block (a stray byte makes the run NO-GO), clear RX_OVERFLOW after counting it. Where the stray bytes come from is not known: glitches on the pull-less input, or the XIAO's TX pin between blocks, are the candidates.
- Fixed runs: 1 MiB at 115,741 and 231,481 Bd GO (0 stray bytes); 1 MiB at 1,562,500 Bd: 0 byte errors and SHA-256 equal, but 4 stray bytes before one block and 1 RX overflow, so NO-GO. Cold-start (XIAO reset before each): 9 of 9 rate runs GO, 0 stray bytes.
- Local paths in the logs are replaced by <pemu_basys3.bit> and <evidence>; nothing else is changed.
- Wiring: one jumper XIAO D9 (GP4) to Basys 3 JC1 = Chronium input pin 9, plus ground; strict continuity: PIN_IN bit 9 followed GP4 40/40.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
