# Round 7: xy2-100 on the board (try 1)

stranger/xy2-100/attempt.py unchanged (05cb9175), seed xy2-100:8866fddfb76a6858af99c50bcb922f3554673eae2e35fe3753cf7e6de92f206f; board: Basys 3 (lock bitstream) over pyftdi (latency timer 1 ms), captured by XIAO RP2040 (sigrok-pico)

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round7d/board/xy2-100.try1` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/xy2-100.sr` | `xy2-100:clk=uo1:sync=uo2:data=uo0` | *=position | 24 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
