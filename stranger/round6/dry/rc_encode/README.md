# Round 6 dry run: rc_encode

stranger/rc_encode/attempt.py unchanged (05cb9175), seed rc_encode:56798a78a3368b11a17cbb5dff7be263c3eaad9c5ea068a342e4e836d4a53a87; dry run: reference model behind ModelSerial, sampled as the XIAO samples

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py stranger/round6/dry/rc_encode` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/rc_encode.sr` | `rc_encode:data=uo0:linecoding=xx1527` | *=code-word-addr | 10 items, 0 warnings | FAIL |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
