# Chronium reads a real JTAG chain's IDCODEs and checks BYPASS

`python3 -m pemu.jtag_target --khz 1000 --seed 12345 --bit <pemu_basys3.bit> --note DIAGNOSTIC (off-record): repeat at 1000 kHz after GND fitted --out <101-1000>` from `sw/`, 2026-12-14T12:47:18.173Z to 2026-12-14T12:47:19.446Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py test/board/2026-12-14-lab/diag/jtag-rep2/101-1000` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 0, n = 1 | FAIL | the command's GO rule (docs/real-devices.md) |
| IDCODEs read, shown | none | 2,181,051,621 to 3,296,726,329, n = 2 | INFO | recorded: clones differ from the STM32 datasheet |
| BYPASS delay minus number of TAPs | 0 to 0 bits | 99 bits, n = 1 | FAIL | IEEE 1149.1: BYPASS is one flip-flop |
| IR capture, lowest two bits | 1 to 1 | 1, n = 1 | PASS | IEEE 1149.1: the IR captures ...01 |

## Notes

- Peer: STM32F103C8 "Blue Pill" (record the chip marking: clones are common), running any stock firmware (the TAP does not depend on it) not relevant to the test (n/a; n/a), flashed unmodified. The flashed image's SHA-256 was not given, so the run is not tied to an image.
- DIAGNOSTIC (off-record): repeat at 1000 kHz after GND fitted
- Published 14 Dec 2026: no private path or serial-port name was found in the files; the folder name was set to its place in the repository; run.txt, ledger.txt and README.md were re-rendered from witness.json; SHA256SUMS was regenerated. Nothing else changed. Off-record diagnostic (not a declared row and not a result of record): see LOG.md and the lab README.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
