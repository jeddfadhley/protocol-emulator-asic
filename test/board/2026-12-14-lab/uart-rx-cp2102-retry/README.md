# UART receive rerun: debugprobe (unmodified) on the XIAO RP2040 -> Chronium uart_rx

`python3 -m pemu.uart_debugprobe --uart <cp2102-serial-port> --rates 115200,230400 --bit <pemu_basys3.bit> --peer-board SB Components USB to TTL (CP2102) --peer-fw none (CP2102 fixed-function) --note sender: CP2102 USB-UART (SB Components; USB 10c4:ea60), TXD -> JC1; JC2-JC4 grounded; tool link-retry 7f240574; HEAD 7f240574; run by Claude --out <uart-rx-cp2102-retry>` from `sw/`, 2026-12-14T13:25:54.684Z to 2026-12-14T13:39:29.167Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-14-lab/uart-rx-cp2102-retry` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |
| byte errors, every rate | 0 to 0 | 0, n = 2 | PASS | the GO rule (docs/board-txrx.md) |
| framing blocks, every rate | 0 to 0 | 0, n = 2 | PASS | the GO rule (docs/board-txrx.md) |
| rx overflow blocks, every rate | 0 to 0 | 0, n = 2 | PASS | the GO rule (docs/board-txrx.md) |
| short blocks, every rate | 0 to 0 | 0, n = 2 | PASS | the GO rule (docs/board-txrx.md) |
| stray bytes, every rate | 0 to 0 | 0, n = 2 | PASS | the GO rule (docs/board-txrx.md) |
| bytes received, every rate | 1,048,576 to 1,048,576 | 1,048,576, n = 2 | PASS | the GO rule (docs/board-txrx.md) |

## Notes

- Peer: SB Components USB to TTL (CP2102), running none (CP2102 fixed-function) debugprobe-v2.3.1 (29 May 2026) (MIT, Raspberry Pi Ltd; https://github.com/raspberrypi/debugprobe/releases/tag/debugprobe-v2.3.1), flashed unmodified. The flashed image's SHA-256 was not given, so the run is not tied to an image.
- sender: CP2102 USB-UART (SB Components; USB 10c4:ea60), TXD -> JC1; JC2-JC4 grounded; tool link-retry 7f240574; HEAD 7f240574; run by Claude
- Earlier run, kept published: test/board/2026-12-09-xiao-uart-hw-reverse (verdict FAIL: stray bytes before one block at 1,562,500 Bd in a warm run).
- Published 14 Dec 2026: private absolute paths on the host Mac were rewritten as relative paths or bare file names, and the host's serial-port device names were replaced by placeholders (<teensy-serial-port>, <pico-serial-port>, <cp2102-serial-port>); the folder name was set to its place in the repository; run.txt, ledger.txt and README.md were re-rendered from witness.json; SHA256SUMS was regenerated after these edits. Nothing else changed: no measured value, verdict or log line other than those paths.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
