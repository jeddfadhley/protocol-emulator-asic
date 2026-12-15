# Chronium CAN transmit -> a real CAN controller (peer named in the notes)

`python3 -m pemu.can_peer tx --frames 20 --rate 1000000 --bus logic-level --bit <pemu_basys3.bit> --peer-serial <teensy-serial-port> --peer-fw-sha 297373ce78b1a9769eedc7dd62a8bae507f3244a05882c362f37d14a136d509d --note 1000000 bit/s; peer Teensy 4.0 FlexCAN can2_peer_1000000 (written for this row); diode part: 1N5819, 4.7 kOhm pull-up; static check passed before the first run; HEAD 6efed817; run by Claude --out <can-tx-teensy-1000000>` from `sw/`, 2026-12-14T11:57:42.623Z to 2026-12-14T11:57:45.185Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-14-lab/can-tx-teensy-1000000` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |
| frames not ACKed (Chronium's view of the ACK slot) | 0 to 0 | 0, n = 1 | PASS | the GO rule (docs/board-txrx.md) |
| frames missing from the peer's log | 0 to 0 | 0, n = 1 | PASS | the GO rule |
| extra frames with our IDs in the peer's log | 0 to 0 | 0, n = 1 | PASS | the GO rule |

## Notes

- Peer: STM32F103C8 "Blue Pill" (bxCAN) + SN65HVD230-type 3.3 V transceiver, running pazi88/STM32_CAN example Read (STM32duino core), unmodified: CAN1 on PA11/PA12, 500 kbit/s, frames printed on Serial (USART1 PA9, 115200) STM32_CAN @ 3fe2247 (12 Jun 2025), STM32duino Arduino_Core_STM32 3.1.0 (GPL-3.0, pazi88 (library); Arduino_Core_STM32: STMicroelectronics and contributors; https://github.com/pazi88/STM32_CAN/tree/3fe2247/examples/Read), flashed unmodified. Image SHA-256 297373ce78b1a9769eedc7dd62a8bae507f3244a05882c362f37d14a136d509d.
- 1000000 bit/s; peer Teensy 4.0 FlexCAN can2_peer_1000000 (written for this row); diode part: 1N5819, 4.7 kOhm pull-up; static check passed before the first run; HEAD 6efed817; run by Claude
- CAN bus: logic-level wired-AND bench bus, no transceivers (Schottky diodes + 4.7 kOhm pull-up, Siemens AP2921): off-spec; not supported by can2040 upstream, and outside ISO 11898-2 for any controller.
- Published 14 Dec 2026: private absolute paths on the host Mac were rewritten as relative paths or bare file names, and the host's serial-port device names were replaced by placeholders (<teensy-serial-port>, <pico-serial-port>, <cp2102-serial-port>); the folder name was set to its place in the repository; run.txt, ledger.txt and README.md were re-rendered from witness.json; SHA256SUMS was regenerated after these edits. Nothing else changed: no measured value, verdict or log line other than those paths.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
