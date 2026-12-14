# Round 7: dali on the board (try 1)

stranger/dali/attempt.py unchanged (05cb9175), seed dali:30255df0de34969c30df07bd100168f00dddbe06d84ac50419efb2474f95ab97; board: Basys 3 (lock bitstream) over pyftdi (latency timer 1 ms), captured by XIAO RP2040 (sigrok-pico)

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py stranger/round7d/board/dali.try1` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/dali.sr` | `dali:dali=uo4:polarity=active-low` | *=raw | 18 items, 0 warnings | PASS |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
