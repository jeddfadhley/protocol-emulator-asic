# Round 6 dry run: i2c

stranger/i2c/attempt.py unchanged (05cb9175), seed i2c:30255df0de34969c30df07bd100168f00dddbe06d84ac50419efb2474f95ab97; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/i2c` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/i2c.sr` | `i2c:scl=uio1:sda=uio0` | *=data-write | 49 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
