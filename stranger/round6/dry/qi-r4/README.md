# Round 6 dry run: qi-r4

stranger/qi-r4/attempt.py unchanged (0c807580), seed qi-r4:21daf858988d10d9ccf2406bf2dec7e2380bffc451e048c8e88f541ea659245e; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/qi-r4` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/qi-r4.sr` | `qi:qi=uo0` | *=packet-data | 6 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
