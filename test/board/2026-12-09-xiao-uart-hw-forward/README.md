# Chronium UART TX into the XIAO RP2040's hardware UART, 2026-12-09

Chronium runs uart_tx.pasm on pin 12 (Pmod JB7), fed by DMA from the packet RAM; the XIAO's UART0 receives on GP29 (D3) and DMAs each 32-bit UARTDR word, so framing, parity, break and overrun are checked per byte. Seeded random data, SHA-256 on both sides.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-09-xiao-uart-hw-forward` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| smoke (64 KiB x 3 rates): byte errors | 0 to 0 bytes | 0 bytes, n = 3 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |
| 1 MiB x 3 rates: rates with GO, 0 byte errors, SHA-256 equal | 3 to 3 rates | 3 rates, n = 1 | PASS | byte-exact transfer: every byte equal, SHA-256 equal on both sides, no UART error of any kind |

## Notes

- The 1 MiB runs are the forward lines of full-1MiB.log; that run was stopped by hand after the third forward rate to debug the reverse direction, so it wrote no run.json.
- Local paths in the logs (the bitstream file, the evidence folder) are replaced by <pemu_basys3.bit> and <evidence>; nothing else is changed.
- Wiring: one jumper XIAO D3 (GP29) to Basys 3 JB7, plus ground; strict continuity check before the run: 24/24 random levels.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
