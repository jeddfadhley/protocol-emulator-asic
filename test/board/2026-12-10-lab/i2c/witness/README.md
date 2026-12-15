# i2c_xiao on the Basys 3

`python3 -m pemu.i2c_xiao board --xiao /dev/cu.usbmodem1101 --out ../test/board/2026-12-10-lab/i2c/witness --bit pemu_basys3.bit` from `sw/`, 2026-12-10T15:06:10.786Z to 2026-12-10T15:06:25.211Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-10-lab/i2c/witness` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |

## Notes

- Published 10 Dec 2026: the --out and --bit paths in the command (here, in run.json and in README.md) were rewritten from private absolute paths to relative ones, the folder name was set to its place in the repository, and SHA256SUMS was regenerated after those edits. No measured value changed. pemu_basys3.bit is the bitstream of CI run 48342849115; its SHA-256 is in ledger.txt.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
