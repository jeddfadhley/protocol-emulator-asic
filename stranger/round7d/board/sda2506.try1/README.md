# Round 7: sda2506 on the board (try 1)

stranger/sda2506/attempt.py unchanged (05cb9175), seed sda2506:56798a78a3368b11a17cbb5dff7be263c3eaad9c5ea068a342e4e836d4a53a87; board: Basys 3 (lock bitstream) over pyftdi (latency timer 1 ms), captured by XIAO RP2040 (sigrok-pico)

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round7d/board/sda2506.try1` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/sda2506.sr` | `sda2506:clk=uo0:d=uo2:ce=uo1` | *=cmd | 24 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
