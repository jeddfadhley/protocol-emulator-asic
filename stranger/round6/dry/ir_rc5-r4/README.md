# Round 6 dry run: ir_rc5-r4

stranger/ir_rc5-r4/attempt.py unchanged (0c807580), seed ir_rc5-r4:21daf858988d10d9ccf2406bf2dec7e2380bffc451e048c8e88f541ea659245e; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/ir_rc5-r4` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/ir_rc5-r4.sr` | `ir_rc5:ir=uo4:polarity=active-low:protocol=extended` | *=command | 16 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
