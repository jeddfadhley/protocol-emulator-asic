# Board suite on a Basys 3: self-tests, X-ray, lockstep, BERT, 2026-12-09

The no-wiring commands of `python3 -m pemu.fpga` on a Basys 3 running the Chronium bitstream. Nothing was connected to the Pmods except a XIAO RP2040 with every pin an input. Each log is the command's terminal output plus the shell's `time` line; the program prints the code name PEMU.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-09-suite` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| chip version (check) | 5 to 5 | 5, n = 1 | PASS | the v5 chip's ID 0x5045 and VERSION register |
| bridge clock (check) | none | 50 MHz, n = 1 | INFO | the bridge's C reply (informational) |
| PASSED lines (selftest) | 1 to ... | 1, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| PASSED lines (replay-selftest) | 1 to ... | 1, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| PASSED lines (usb-selftest) | 1 to ... | 1, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| PASSED lines (eth-selftest) | 1 to ... | 1, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| bring-up: self-tests passed | 4 to 4 | 4, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| replay intervals exact (edges) | 1 to ... | 24, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| X-ray shots that differ from the prediction (xray_self_quick_fixed) | 0 to 0 | 0, n = 1 | PASS | prediction from uart_rx's instruction timing (sw/pemu/xray.py) |
| X-ray cells of the glitch map (xray_self_quick_fixed) | none | 95, n = 1 | INFO | informational |
| X-ray shots that differ from the prediction (xray_self_full_fixed) | 0 to 0 | 0, n = 1 | PASS | prediction from uart_rx's instruction timing (sw/pemu/xray.py) |
| X-ray cells of the glitch map (xray_self_full_fixed) | none | 1,275, n = 1 | INFO | informational |
| X-ray shots that differ from the prediction (xray_self_clkdiv15) | 0 to 0 | 0, n = 1 | PASS | prediction from uart_rx's instruction timing (sw/pemu/xray.py) |
| X-ray cells of the glitch map (xray_self_clkdiv15) | none | 3,567, n = 1 | INFO | informational |
| X-ray shots that differ from the prediction (xray_self_clkdiv31) | 0 to 0 | 0, n = 1 | PASS | prediction from uart_rx's instruction timing (sw/pemu/xray.py) |
| X-ray cells of the glitch map (xray_self_clkdiv31) | none | 15,311, n = 1 | INFO | informational |
| demo-all checks PASS | 7 to 7 | 7, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| demo-all checks FAIL | 0 to 0 | 0, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| lockstep ticks, every register equal to the model | 240 to ... | 240, n = 1 | PASS | demo-all: 4 programs x 60 ticks |
| wire demo PASSED | 1 to 1 | 1, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| BERT PRBS-7 bits checked | 10,000,000 to ... | 65,300,826, n = 1 | PASS | --bits 10000000 (a lower bound, see notes) |
| BERT PRBS-7 bit errors | 0 to 0 | 0, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| BERT PRBS-7 BER, 95 % upper bound | none | 4.6e-08, n = 1 | INFO | 3 / bits checked, printed by the command (informational) |
| BERT PRBS-15 bits checked | 10,000,000 to ... | 65,857,583, n = 1 | PASS | --bits 10000000 (a lower bound, see notes) |
| BERT PRBS-15 bit errors | 0 to 0 | 0, n = 1 | PASS | the command's own result line (sw/pemu/fpga.py) |
| BERT PRBS-15 BER, 95 % upper bound | none | 4.5e-08, n = 1 | INFO | 3 / bits checked, printed by the command (informational) |

## Notes

- BERT `--bits` is a lower bound: the loop counts the sleep time the host asks for, so 10M requested bits ran 7.8 min and checked 65M.
- lockstep in demo-all compares engines 0 and 1 only (sw/pemu/hwcheck.py SNAPSHOT); its programs are labelled v4 in the output.
- Not run (need wiring): xray calibrate/ws2812/uart, bert --external, wire on a real signal, music, dac, midi, ir-learn, usb-sniff, eth-send, eth-serve, lab.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
