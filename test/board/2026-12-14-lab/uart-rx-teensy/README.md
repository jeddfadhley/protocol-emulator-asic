# UART receive rerun: debugprobe (unmodified) on the XIAO RP2040 -> Chronium uart_rx

`python3 -m pemu.uart_debugprobe --uart <teensy-serial-port> --bit <pemu_basys3.bit> --peer-board Teensy 4.0 --peer-fw Teensyduino 1.62.0 example USBtoSerial, unmodified --peer-fw-sha 8f709366fb5f931e356520f78aafffe9ba212cc2acae3a6f0c732badc565488f --note sender: Teensy 4.0, Teensyduino 1.62.0 example USBtoSerial unmodified, TX1 pin 1 -> JC1; JC2-JC4 grounded; HEAD 6efed817; run by Claude --out <uart-rx-teensy>` from `sw/`, 2026-12-14T13:02:40.017Z to 2026-12-14T13:09:39.683Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **FAIL**. Re-check: `python3 tools/check_witness.py test/board/2026-12-14-lab/uart-rx-teensy` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 0, n = 1 | FAIL | the command's GO rule (docs/real-devices.md) |

## Notes

- Peer: Teensy 4.0, running Teensyduino 1.62.0 example USBtoSerial, unmodified debugprobe-v2.3.1 (29 May 2026) (MIT, Raspberry Pi Ltd; https://github.com/raspberrypi/debugprobe/releases/tag/debugprobe-v2.3.1), flashed unmodified. Image SHA-256 8f709366fb5f931e356520f78aafffe9ba212cc2acae3a6f0c732badc565488f.
- sender: Teensy 4.0, Teensyduino 1.62.0 example USBtoSerial unmodified, TX1 pin 1 -> JC1; JC2-JC4 grounded; HEAD 6efed817; run by Claude
- Earlier run, kept published: test/board/2026-12-09-xiao-uart-hw-reverse (verdict FAIL: stray bytes before one block at 1,562,500 Bd in a warm run).
- Published 14 Dec 2026: private absolute paths on the host Mac were rewritten as relative paths or bare file names, and the host's serial-port device names were replaced by placeholders (<teensy-serial-port>, <pico-serial-port>, <cp2102-serial-port>); the folder name was set to its place in the repository; run.txt, ledger.txt and README.md were re-rendered from witness.json; SHA256SUMS was regenerated after these edits. Nothing else changed: no measured value, verdict or log line other than those paths.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
