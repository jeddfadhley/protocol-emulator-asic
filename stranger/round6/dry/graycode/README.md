# Round 6 dry run: graycode

stranger/graycode/attempt.py unchanged (05cb9175), seed graycode:30255df0de34969c30df07bd100168f00dddbe06d84ac50419efb2474f95ab97; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/graycode` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/graycode.sr` | `graycode:d0=uo0:d1=uo1:d2=uo2:d3=uo3` | *=count | 64 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
