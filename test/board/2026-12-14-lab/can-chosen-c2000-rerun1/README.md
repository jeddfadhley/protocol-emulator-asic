# CAN receive by Chronium <- chosen frames from a TI C2000 (LAUNCHXL-F28379D)

`python3 -m pemu.can_chosen --bus logic-level --port <cu.usbserial-210183BFCE3D1> --bit <pemu_basys3.bit> --peer-port <cu.usbserial-TI90CKPT1> --peer-fw-image c2000_can_sender/image/can_sender.hex --note rerun 1: run A FAIL cause found and fixed - the 2.2 kOhm pull-up had no connection to 3.3 V (bus floating; C2000 REC 127, never transmitted); jumper from the resistor to JA6 added; LaunchPad reset and started over XDS100v2 (DSLite load) before the run; serial via XDS100 VCP; diodes 1N5819, pull-up 2.2 kOhm; static check passed (bus wire first on JC1, moved to JC3); JC4-JC6 reset strap fitted; run by the owner from Terminal; HEAD f8c9a93e --out ../test/board/2026-12-14-lab/can-chosen-c2000-rerun1` from `sw/`, 2026-12-14T21:54:56.039Z to 2026-12-14T21:54:56.874Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/can-chosen-c2000-rerun1` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |
| sender frames sent ('done N') | 24 to 24 | 24, n = 1 | PASS | the GO rule |
| sender aborted frame (-1 = none) | -1 to -1 | -1, n = 1 | PASS | the GO rule |
| sender TEC at the start | 0 to 0 | 0, n = 1 | PASS | the GO rule |
| sender TEC maximum during the run (+8 per ACK error) | 0 to 0 | 0, n = 1 | PASS | ISO 11898-1 fault confinement: a transmitter adds 8 per error |
| frames missing | 0 to 0 | 0, n = 1 | PASS | the GO rule |
| frames extra (incl. repeats) | 0 to 0 | 0, n = 1 | PASS | the GO rule |
| frames with an error reported by can_rx | 0 to 0 | 0, n = 1 | PASS | the GO rule |

## Notes

- Peer: TI LAUNCHXL-F28379D (TMS320F28379D CAN-A at logic level: GPIO4 CANTXA open-drain, GPIO5 CANRXA; on-board transceiver not used), running sw/c2000_can_sender (written for this row; TI C2000Ware 5.02.00.00 driverlib, ti-cgt-c2000 25.11.1.LTS). Image SHA-256 bff4926c7e3c3a43bb4a5da168b38c2b30a6f98a033038bbc7a3dfd6eaaf9e44.
- CAN bus: logic-level wired-AND bench bus, no transceivers (two 1N5819 Schottky diodes, 2.2 kOhm pull-up to 3.3 V; the topology of the 14 Dec CAN rows, Siemens AP2921, which used 4.7 kOhm): off-spec; outside ISO 11898-2 for any controller.
- rerun 1: run A FAIL cause found and fixed - the 2.2 kOhm pull-up had no connection to 3.3 V (bus floating; C2000 REC 127, never transmitted); jumper from the resistor to JA6 added; LaunchPad reset and started over XDS100v2 (DSLite load) before the run; serial via XDS100 VCP; diodes 1N5819, pull-up 2.2 kOhm; static check passed (bus wire first on JC1, moved to JC3); JC4-JC6 reset strap fitted; run by the owner from Terminal; HEAD f8c9a93e

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
