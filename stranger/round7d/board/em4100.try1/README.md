# Round 7: em4100 on the board (try 1)

stranger/em4100/attempt.py unchanged (05cb9175), seed em4100:05bf8826c1065ce7344b3772afa28c661fa16d41a5832a95afa2f4d0eb309921; board: Basys 3 (lock bitstream) over pyftdi (latency timer 1 ms), captured by XIAO RP2040 (sigrok-pico)

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round7d/board/em4100.try1` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/em4100.sr` | `em4100:data=uo0:polarity=active-high:datarate=64:coilfreq=125000` | *=tag | 3 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
