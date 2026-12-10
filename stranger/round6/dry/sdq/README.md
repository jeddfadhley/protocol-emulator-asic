# Round 6 dry run: sdq

stranger/sdq/attempt.py unchanged (05cb9175), seed sdq:05bf8826c1065ce7344b3772afa28c661fa16d41a5832a95afa2f4d0eb309921; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/sdq` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/sdq.sr` | `sdq:sdq=uo4:bitrate=100000` | *=byte | 41 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
