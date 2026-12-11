# UART receive rerun: debugprobe (unmodified) on the XIAO RP2040 -> Chronium uart_rx

`python3 -m pemu.uart_debugprobe --uart /dev/cu.usbmodem1102 --bit /Users/jedd/IdeaProjects/tiny tapeout/private/round6-tools/pemu_basys3.bit --rates 57870 --seed 201 --out ../test/board/2026-12-11-uart-debugprobe-paced-57870 --peer-board Seeed XIAO RP2040 --peer-fw raspberrypi/debugprobe --peer-fw-version debugprobe-v2.3.1 --peer-fw-url https://github.com/raspberrypi/debugprobe/releases/tag/debugprobe-v2.3.1 --peer-fw-image /private/tmp/claude-504/s/997933971489/scratchpad/debugprobe/debugprobe_on_pico.uf2 --peer-fw-sha 6649ebba11df46cfa6cfa1faec9706bd21303893cf3f1e40067284bd4e3792d4 --note declared in test/board/declarations/2026-12-11-uart-debugprobe-paced.md (a1d6bfa1)` from `sw/`, 2026-12-11T19:48:08.962Z to 2026-12-11T19:52:05.434Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-11-uart-debugprobe-paced-57870` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |
| byte errors, every rate | 0 to 0 | 0, n = 1 | PASS | the GO rule (docs/board-txrx.md) |
| framing blocks, every rate | 0 to 0 | 0, n = 1 | PASS | the GO rule (docs/board-txrx.md) |
| rx overflow blocks, every rate | 0 to 0 | 0, n = 1 | PASS | the GO rule (docs/board-txrx.md) |
| short blocks, every rate | 0 to 0 | 0, n = 1 | PASS | the GO rule (docs/board-txrx.md) |
| stray bytes, every rate | 0 to 0 | 0, n = 1 | PASS | the GO rule (docs/board-txrx.md) |
| bytes received, every rate | 1,048,576 to 1,048,576 | 1,048,576, n = 1 | PASS | the GO rule (docs/board-txrx.md) |

## Notes

- Peer: Seeed XIAO RP2040, running raspberrypi/debugprobe debugprobe-v2.3.1 (MIT, Raspberry Pi Ltd; https://github.com/raspberrypi/debugprobe/releases/tag/debugprobe-v2.3.1), flashed unmodified. Image SHA-256 6649ebba11df46cfa6cfa1faec9706bd21303893cf3f1e40067284bd4e3792d4.
- declared in test/board/declarations/2026-12-11-uart-debugprobe-paced.md (a1d6bfa1)
- Earlier run, kept published: test/board/2026-12-09-xiao-uart-hw-reverse (verdict FAIL: stray bytes before one block at 1,562,500 Bd in a warm run).

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
