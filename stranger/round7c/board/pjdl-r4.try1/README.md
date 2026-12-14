# Round 7: pjdl-r4 on the board (try 1)

stranger/pjdl-r4/attempt.py unchanged (0c807580), seed pjdl-r4:21daf858988d10d9ccf2406bf2dec7e2380bffc451e048c8e88f541ea659245e; board: Basys 3 (lock bitstream) over pyftdi (latency timer 1 ms), captured by XIAO RP2040 (sigrok-pico)

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py stranger/round7c/board/pjdl-r4.try1` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/pjdl-r4.sr` | `pjdl:data=uo4:mode=1` | *=frame_bytes | 5 items, 0 warnings | FAIL |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
