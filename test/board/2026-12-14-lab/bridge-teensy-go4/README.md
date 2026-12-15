# CAN -> UART bridge on Chronium, a real CAN controller sending

`python3 -m pemu.can_uart_bridge --seconds 0.3 --bit pemu_basys3.bit --peer-fw-sha a1691255f3eb0c3a6c95da58d98c3e9951d6c2d55bd83bf1a4bd03b107f48da7 --note run A readback; peer Teensy 4.0 FlexCAN can2_write_go4 (written for this row; 'g' sent at 'bridge running' by bridge_go.py); bus logic-level diode bus, 1N5819, 4.7 kOhm pull-up; HEAD d403b1cf; run by Claude --out test/board/2026-12-14-lab/bridge-teensy-go4` from `sw/`, 2026-12-14T11:31:42.428Z to 2026-12-14T11:31:43.194Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-14-lab/bridge-teensy-go4` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |
| frames forwarded (good records in the packet RAM) | 5 to 1,048,576 | 20, n = 1 | PASS | --min-frames |
| records with an error or a bad CRC, after the first good one | 0 to 0 | 0, n = 1 | PASS | the GO rule (docs/can-uart-bridge.md) |
| words written but not yet read by the UART engine's DMA | 0 to 0 words | 0 words, n = 1 | PASS | every record was sent |
| Write example frames missing (a frame not ACKed is not repeated) | 0 to 0 | 0, n = 1 | PASS | STM32_CAN begin(): no automatic retransmission |
| frames that are not the Write example's | 0 to 0 | 0, n = 1 | PASS | the GO rule |

## Notes

- Peer: STM32F103C8 'Blue Pill' (bxCAN) + SN65HVD230 transceiver, firmware pazi88/STM32_CAN example Write, unmodified (https://github.com/pazi88/STM32_CAN/tree/3fe2247/examples/Write, 3fe2247 on STM32duino Arduino_Core_STM32 3.1.0); image SHA-256 a1691255f3eb0c3a6c95da58d98c3e9951d6c2d55bd83bf1a4bd03b107f48da7.
- CAN bus through two SN65HVD230 3.3 V transceivers, 120 Ohm at each end.
- run A readback; peer Teensy 4.0 FlexCAN can2_write_go4 (written for this row; 'g' sent at 'bridge running' by bridge_go.py); bus logic-level diode bus, 1N5819, 4.7 kOhm pull-up; HEAD d403b1cf; run by Claude
- Published 14 Dec 2026: private absolute paths on the host Mac were rewritten as relative paths or bare file names, and the host's serial-port device names were replaced by placeholders (<teensy-serial-port>, <pico-serial-port>, <cp2102-serial-port>); the folder name was set to its place in the repository; run.txt, ledger.txt and README.md were re-rendered from witness.json; SHA256SUMS was regenerated after these edits. Nothing else changed: no measured value, verdict or log line other than those paths. bridge_go.py.txt (the wrapper that wrote 'g' to the Teensy when the tool printed 'bridge running') was put in this folder by hand after the tool wrote it, so it was not in the original SHA256SUMS; it is listed now.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
