# Chronium reads a real JTAG chain's IDCODEs and checks BYPASS

`python3 -m pemu.jtag_target --expect 0x120034E5 --bit <pemu_basys3.bit> --note rerun 1 of the exact-ID run, after FAIL: the declared 4.7 kOhm TDO pull-up (JC1 to JC6) was missing, now fitted; peer ESP32 dev board from the tech hub, ESP32-WROOM-32 (original ESP32); HEAD 6efed817; run by Claude --out <jtag-esp32-expect-rerun1>` from `sw/`, 2026-12-14T12:42:51.714Z to 2026-12-14T12:42:52.983Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py test/board/2026-12-14-lab/jtag-esp32-expect-rerun1` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 0, n = 1 | FAIL | the command's GO rule (docs/real-devices.md) |
| IDCODEs read, shown | none | 302,003,429, n = 2 | INFO | recorded: clones differ from the STM32 datasheet |
| IDCODE 0x120034e5 read (1 = yes) | 1 to 1 | 1, n = 1 | PASS | --expect (STM32F1: RM0008 debug chapter and ST's BSDL files) |
| BYPASS delay minus number of TAPs | 0 to 0 bits | 99 bits, n = 1 | FAIL | IEEE 1149.1: BYPASS is one flip-flop |
| IR capture, lowest two bits | 1 to 1 | 1, n = 1 | PASS | IEEE 1149.1: the IR captures ...01 |

## Notes

- Peer: STM32F103C8 "Blue Pill" (record the chip marking: clones are common), running any stock firmware (the TAP does not depend on it) not relevant to the test (n/a; n/a), flashed unmodified. The flashed image's SHA-256 was not given, so the run is not tied to an image.
- rerun 1 of the exact-ID run, after FAIL: the declared 4.7 kOhm TDO pull-up (JC1 to JC6) was missing, now fitted; peer ESP32 dev board from the tech hub, ESP32-WROOM-32 (original ESP32); HEAD 6efed817; run by Claude
- Published 14 Dec 2026: no private path or serial-port name was found in the files; the folder name was set to its place in the repository; run.txt, ledger.txt and README.md were re-rendered from witness.json; SHA256SUMS was regenerated. Nothing else changed.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
