# Round 7: rc_encode on the board (try 1)

stranger/rc_encode/attempt.py unchanged (05cb9175), seed rc_encode:56798a78a3368b11a17cbb5dff7be263c3eaad9c5ea068a342e4e836d4a53a87; board: Basys 3 (lock bitstream) over pyftdi (latency timer 1 ms), captured by XIAO RP2040 (sigrok-pico)

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py stranger/round6b/control/rc_encode.try1` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/rc_encode.sr` | `rc_encode:data=uo0:linecoding=xx1527` | *=code-word-addr | 10 items, 0 warnings | FAIL |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
