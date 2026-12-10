# Round 6 dry run: morse

stranger/morse/attempt.py unchanged (05cb9175), seed morse:56798a78a3368b11a17cbb5dff7be263c3eaad9c5ea068a342e4e836d4a53a87; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/morse` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/morse.sr` | `morse:data=uo0:timeunit=2.56e-06` | *=word | 18 items, 0 warnings | FAIL |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
