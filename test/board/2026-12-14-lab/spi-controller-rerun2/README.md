# Chronium SPI controller -> an RP2040 PL022 peripheral (pico-examples spi_slave)

`python3 -m pemu.spi_rp2040 controller --rates 250,1000,3125 --pages 3 --bit <pemu_basys3.bit> --peer-port <pico-serial-port> --peer-fw-image <pico-examples-spi_slave.uf2> --note rerun 2 after FAIL: Pico reset (USB replug) after the lock bitstream was loaded; rerun 1 MISO page 0 was offset by 7 bytes; HEAD 6efed8170017b61dac15e4ca00ef594b2a3e4fc4 --out <spi-controller-rerun2>` from `sw/`, 2026-12-14T10:04:07.169Z to 2026-12-14T10:05:59.481Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-14-lab/spi-controller-rerun2` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |
| MOSI byte errors, every page | 0 to 0 | 0, n = 9 | PASS | the GO rule: every byte equal (docs/board-txrx.md) |
| MISO byte errors, every page | 0 to 0 | 0, n = 9 | PASS | the GO rule: every byte equal (docs/board-txrx.md) |
| SCK (set by the program, not measured on the wire) | ... to 10,416,666.7 Hz | 250,000 to 3,125,000 Hz, n = 9 | PASS | RP2040 datasheet 4.4 (SPI): slave mode SCK at most clk_peri / 12 |

## Notes

- Peer: Raspberry Pi Pico (RP2040), running raspberrypi/pico-examples spi/spi_master_slave/spi_slave sdk-2.3.1 @ 0d62f75, built with pico-sdk 2.3.1, PICO_BOARD=pico (BSD-3-Clause, Raspberry Pi Ltd (Michael Stoops); https://github.com/raspberrypi/pico-examples/tree/sdk-2.3.1/spi/spi_master_slave/spi_slave), flashed unmodified. Image SHA-256 7e4d2c7dcddf6b2ff33a063355741e13f31c41ab0f82aed2b632a069ecb4d643.
- rerun 2 after FAIL: Pico reset (USB replug) after the lock bitstream was loaded; rerun 1 MISO page 0 was offset by 7 bytes; HEAD 6efed8170017b61dac15e4ca00ef594b2a3e4fc4
- Published 14 Dec 2026: private absolute paths on the host Mac were rewritten as relative paths or bare file names, and the host's serial-port device names were replaced by placeholders (<teensy-serial-port>, <pico-serial-port>, <cp2102-serial-port>); the folder name was set to its place in the repository; run.txt, ledger.txt and README.md were re-rendered from witness.json; SHA256SUMS was regenerated after these edits. Nothing else changed: no measured value, verdict or log line other than those paths.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
