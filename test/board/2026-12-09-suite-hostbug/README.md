# Board suite, first X-ray runs: failed on a host-tool bug (kept on purpose), 2026-12-09

The first `demo-all` and `xray self --quick` on the board failed: every X-ray shot lost bytes. Cause: the host's register writes are posted, and `SerialLink.sleep()` began timing at once, so the stop write could land just after the start write and cut each shot short. Fixed in sw/pemu/fpga.py at 3da348f2 (`sleep()` drains posted writes first; regression test `test_sleep_waits_for_posted_writes`). The runs after the fix are in 2026-12-09-suite. No chip fault was found.

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py test/board/2026-12-09-suite-hostbug` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| X-ray shots that differ from the prediction (xray self --quick) | 0 to 0 | 8, n = 1 | FAIL | prediction from uart_rx's instruction timing (sw/pemu/xray.py) |
| demo-all checks FAIL | 0 to 0 | 1, n = 1 | FAIL | the command's own result line (sw/pemu/fpga.py) |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
