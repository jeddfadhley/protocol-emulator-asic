# An RP2040 PL022 controller (pico-examples spi_master) -> Chronium SPI device

`python3 -m pemu.spi_rp2040 device --pages 3 --bit <pemu_basys3.bit> --peer-port <pico-serial-port> --peer-fw-image <pico-examples-spi_master.uf2> --note HEAD 6efed817; Pico flashed after the lock bitstream was loaded; run by Claude --out <spi-device>` from `sw/`, 2026-12-14T10:09:40.408Z to 2026-12-14T10:10:16.499Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-14-lab/spi-device` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |
| MOSI byte errors, every page | 0 to 0 | 0, n = 3 | PASS | the GO rule: every byte equal (docs/board-txrx.md) |
| MISO byte errors, every page | 0 to 0 | 0, n = 3 | PASS | the GO rule: every byte equal (docs/board-txrx.md) |

## Notes

- Peer: Raspberry Pi Pico (RP2040), running raspberrypi/pico-examples spi/spi_master_slave/spi_master sdk-2.3.1 @ 0d62f75, built with pico-sdk 2.3.1, PICO_BOARD=pico (BSD-3-Clause, Raspberry Pi Ltd (Michael Stoops); https://github.com/raspberrypi/pico-examples/tree/sdk-2.3.1/spi/spi_master_slave/spi_master), flashed unmodified. Image SHA-256 55f95ba47a35504c024c42d656aee3706b0108a58df5acacceaafe208d67458b.
- HEAD 6efed817; Pico flashed after the lock bitstream was loaded; run by Claude
- Published 14 Dec 2026: private absolute paths on the host Mac were rewritten as relative paths or bare file names, and the host's serial-port device names were replaced by placeholders (<teensy-serial-port>, <pico-serial-port>, <cp2102-serial-port>); the folder name was set to its place in the repository; run.txt, ledger.txt and README.md were re-rendered from witness.json; SHA256SUMS was regenerated after these edits. Nothing else changed: no measured value, verdict or log line other than those paths.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
