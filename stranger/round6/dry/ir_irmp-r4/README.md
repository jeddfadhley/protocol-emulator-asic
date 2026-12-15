# Round 6 dry run: ir_irmp-r4

stranger/ir_irmp-r4/attempt.py unchanged (0c807580), seed ir_irmp-r4:21daf858988d10d9ccf2406bf2dec7e2380bffc451e048c8e88f541ea659245e; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/ir_irmp-r4` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/ir_irmp-r4.sr` | `ir_irmp:ir=uio0:polarity=active-low` | *=packet | 8 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
