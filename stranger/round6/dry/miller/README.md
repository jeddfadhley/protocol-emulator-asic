# Round 6 dry run: miller

stranger/miller/attempt.py unchanged (05cb9175), seed miller:05bf8826c1065ce7344b3772afa28c661fa16d41a5832a95afa2f4d0eb309921; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/miller` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/miller.sr` | `miller:data=uo4:baudrate=107759:edge=falling` | *=bitstring | 12 items, 0 warnings | FAIL |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
