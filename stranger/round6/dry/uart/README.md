# Round 6 dry run: uart

stranger/uart/attempt.py unchanged (05cb9175), seed uart:30255df0de34969c30df07bd100168f00dddbe06d84ac50419efb2474f95ab97; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/uart` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/uart.sr` | `uart:tx=uio0:baudrate=115200:data_bits=8:parity=none:stop_bits=1.0:bit_order=lsb-first:format=hex` | *=tx-data | 25 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
