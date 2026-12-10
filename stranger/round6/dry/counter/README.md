# Round 6 dry run: counter

stranger/counter/attempt.py unchanged (05cb9175), seed counter:05bf8826c1065ce7344b3772afa28c661fa16d41a5832a95afa2f4d0eb309921; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/counter` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/counter.sr` | `counter:data=uo0:reset=uo1:data_edge=any:reset_edge=falling` | *=edge_count | 183 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
