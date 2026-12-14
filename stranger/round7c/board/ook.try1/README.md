# Round 7: ook on the board (try 1)

stranger/ook/attempt.py unchanged (05cb9175), seed ook:05bf8826c1065ce7344b3772afa28c661fa16d41a5832a95afa2f4d0eb309921; board: Basys 3 (lock bitstream) over pyftdi (latency timer 1 ms), captured by XIAO RP2040 (sigrok-pico)

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py stranger/round7c/board/ook.try1` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/ook.sr` | `ook:data=uo0:decodeas=Manchester:preamble=1010:preamlen=7:invert=no` | *=1010 | 272 items, 0 warnings | FAIL |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
