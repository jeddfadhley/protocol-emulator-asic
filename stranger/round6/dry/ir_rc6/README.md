# Round 6 dry run: ir_rc6

stranger/ir_rc6/attempt.py unchanged (05cb9175), seed ir_rc6:8866fddfb76a6858af99c50bcb922f3554673eae2e35fe3753cf7e6de92f206f; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/ir_rc6` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/ir_rc6.sr` | `ir_rc6:ir=uo4:polarity=active-high` | *=command | 8 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
