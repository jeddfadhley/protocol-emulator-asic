# Lab session, 14 December 2026

Real-hardware rows on the Basys 3 board (Chronium bitstream, chip ID 0x5045, version 5, 50 MHz), each declared in
[`../declarations/`](../declarations/2026-12-14-matrix.md) and pushed before it ran. Every run of record is here,
FAILs, harness faults and reruns included. The session log, row by row, is [`LOG.md`](LOG.md). This is an FPGA, not
silicon.

Re-check every folder: `python3 tools/check_witness.py $(dirname test/board/2026-12-14-lab/*/witness.json test/board/2026-12-14-lab/diag/*/witness.json)`

| Time (UTC) | Protocol | Declaration | Run | Verdict | Witness folder |
|---|---|---|---|---|---|
| 10:00:40 | SPI, Chronium as controller | [spi-controller](../declarations/2026-12-14-spi-controller.md) | run 1 | HARNESS FAULT | none written (see LOG.md) |
| 10:02:47 | SPI, Chronium as controller | [spi-controller](../declarations/2026-12-14-spi-controller.md) | rerun 1 | FAIL | [`spi-controller/`](spi-controller/) |
| 10:06:02 | SPI, Chronium as controller | [spi-controller](../declarations/2026-12-14-spi-controller.md) | rerun 2 | PASS | [`spi-controller-rerun2/`](spi-controller-rerun2/) |
| 10:10:20 | SPI, Chronium as device | [spi-device](../declarations/2026-12-14-spi-device.md) | run 1 | PASS | [`spi-device/`](spi-device/) |
| 10:53:19 | CAN TX, Teensy 4.0 peer, 500 kbit/s | [can-tx-teensy](../declarations/2026-12-14-can-tx-teensy.md) | run 1 | FAIL | [`can-tx-teensy/`](can-tx-teensy/) |
| 11:06:05 | CAN TX, Teensy 4.0 peer, 500 kbit/s | [can-tx-teensy](../declarations/2026-12-14-can-tx-teensy.md) | rerun 1 | FAIL | [`can-tx-teensy-rerun1/`](can-tx-teensy-rerun1/) |
| 11:07:02 | CAN TX, Teensy 4.0 peer, 500 kbit/s | [can-tx-teensy](../declarations/2026-12-14-can-tx-teensy.md) | rerun 2 | FAIL | [`can-tx-teensy-rerun2/`](can-tx-teensy-rerun2/) |
| 11:11:15 | CAN TX, Teensy 4.0 peer, 500 kbit/s | [can-tx-teensy](../declarations/2026-12-14-can-tx-teensy.md) | rerun 3 | PASS | [`can-tx-teensy-rerun3/`](can-tx-teensy-rerun3/) |
| 11:13:26 | CAN → UART bridge, Teensy sender | [can-uart-bridge-teensy](../declarations/2026-12-14-can-uart-bridge-teensy.md) | run A | FAIL | [`bridge-teensy/`](bridge-teensy/) |
| 11:15:40 | CAN → UART bridge, Teensy "go" sender | [can-uart-bridge-teensy-go](../declarations/2026-12-14-can-uart-bridge-teensy-go.md) | run A | FAIL | [`bridge-teensy-go/`](bridge-teensy-go/) |
| 11:31:45 | CAN → UART bridge, Teensy "go4" sender | [can-uart-bridge-teensy-go4](../declarations/2026-12-14-can-uart-bridge-teensy-go4.md) | run A | PASS | [`bridge-teensy-go4/`](bridge-teensy-go4/) |
| 11:38:25 | PS/2 host, USB keyboard via Basys 3 HID bridge | [ps2-basys-hid](../declarations/2026-12-14-ps2-basys-hid.md) | run 1 | HARNESS FAULT | none written (see LOG.md) |
| 11:39:37 | PS/2 host, USB keyboard via Basys 3 HID bridge | [ps2-basys-hid](../declarations/2026-12-14-ps2-basys-hid.md) | rerun 1 | FAIL | [`ps2-hid-rerun1/`](ps2-hid-rerun1/) |
| 11:40:50 | PS/2 host, USB keyboard via Basys 3 HID bridge | [ps2-basys-hid](../declarations/2026-12-14-ps2-basys-hid.md) | rerun 2 | PASS | [`ps2-hid-rerun2/`](ps2-hid-rerun2/) |
| 11:57:55 | CAN TX, Teensy 4.0 peer, 250 kbit/s | [can-tx-teensy-rates](../declarations/2026-12-14-can-tx-teensy-rates.md) | run 1 | PASS | [`can-tx-teensy-250000/`](can-tx-teensy-250000/) |
| 11:57:55 | CAN TX, Teensy 4.0 peer, 1 Mbit/s | [can-tx-teensy-rates](../declarations/2026-12-14-can-tx-teensy-rates.md) | run 1 | PASS | [`can-tx-teensy-1000000/`](can-tx-teensy-1000000/) |
| 12:41:09 | JTAG, ESP32-WROOM-32 | [jtag-esp32](../declarations/2026-12-14-jtag-esp32.md) | run 1 | PASS | [`jtag-esp32/`](jtag-esp32/) |
| 12:41:45 | JTAG, ESP32-WROOM-32, exact ID | [jtag-esp32](../declarations/2026-12-14-jtag-esp32.md) | exact-ID run 1 | FAIL | [`jtag-esp32-expect/`](jtag-esp32-expect/) |
| 12:42:58 | JTAG, ESP32-WROOM-32, exact ID | [jtag-esp32](../declarations/2026-12-14-jtag-esp32.md) | exact-ID rerun 1 | FAIL | [`jtag-esp32-expect-rerun1/`](jtag-esp32-expect-rerun1/) |
| 13:09:56 | UART receive, Teensy 4.0 sender | [uart-rx-teensy](../declarations/2026-12-14-uart-rx-teensy.md) | run 1 | HARNESS FAULT (witness records FAIL) | [`uart-rx-teensy/`](uart-rx-teensy/) |
| 13:14:11 | UART receive, CP2102 sender | [uart-rx-cp2102](../declarations/2026-12-14-uart-rx-cp2102.md) | run 1 | HARNESS FAULT | none written (see LOG.md) |
| 13:18:04 | UART receive, CP2102 sender | [uart-rx-cp2102](../declarations/2026-12-14-uart-rx-cp2102.md) | rerun 1 | HARNESS FAULT (witness records FAIL) | [`uart-rx-cp2102/`](uart-rx-cp2102/) |
| 13:39:51 | UART receive, CP2102 sender, link-retry tool | [uart-rx-cp2102-retry](../declarations/2026-12-14-uart-rx-cp2102-retry.md) | run 1 | PASS | [`uart-rx-cp2102-retry/`](uart-rx-cp2102-retry/) |
| 13:40:50 | SWD, RP2040 contact check (off-record diagnostic) | none (off-record) | diag | PASS | [`diag/swd-contact-check/`](diag/swd-contact-check/) |
| 13:40:50 | SWD, RP2040 multidrop | [swd-rp2040](../declarations/2026-12-14-swd-rp2040.md) | run 1 | PASS | [`swd-rp2040/`](swd-rp2040/) |
| 13:41:35 | JTAG, ESP32, 8-cycle scan commands | [jtag-esp32-chunked](../declarations/2026-12-14-jtag-esp32-chunked.md) | run 1 | FAIL | [`jtag-esp32-chunked/`](jtag-esp32-chunked/) |
| 13:43:35 | JTAG, ESP32, 8-cycle scan commands | [jtag-esp32-chunked](../declarations/2026-12-14-jtag-esp32-chunked.md) | rerun 1 | PASS | [`jtag-esp32-chunked-rerun1/`](jtag-esp32-chunked-rerun1/) |

PASS here is the witness verdict; the log calls it GO. Times are from `LOG.md`.

## Read with care

- The CAN, bridge and JTAG tools add a fixed note naming their originally declared peer (an STM32 "Blue Pill").
  No Blue Pill was used on 14 Dec. The peer actually used is in the next note of each witness ("peer Teensy 4.0 …",
  "peer ESP32 …") and in the declaration. The UART tool likewise prints fixed "XIAO"/"debugprobe" labels; the
  sender used is recorded in its own note.
- Off-record diagnostics named in `LOG.md` (the CAN ACK capture, the bridge scope and XIAO captures, the static
  wiring check) have no published files. Only the SWD contact check was written as a witness; it is in `diag/`.

## What was changed for publication

- In every witness: private absolute paths on the host Mac were rewritten as relative paths or bare file names, and
  the host's serial-port device names were replaced by `<teensy-serial-port>`, `<pico-serial-port>` and
  `<cp2102-serial-port>`. The folder name in `witness.json` was set to its place here, `README.md`, `run.txt` and
  `ledger.txt` were re-rendered from `witness.json`, and `SHA256SUMS` was regenerated with `sw/pemu/witness.py`.
  Each witness records this in its last note. Nothing else changed: no measured value, verdict or other log line.
- `bridge-teensy-go/`, `bridge-teensy-go4/` (`bridge_go.py.txt`) and `ps2-hid-rerun1/`, `ps2-hid-rerun2/`
  (`console.log.txt`) each hold one file added by hand after the tool wrote the folder; it was not in the original
  `SHA256SUMS` and is listed now. Each witness says so in its notes.
- `LOG.md` is the session log with the same path and serial-port edits; every row is kept. In it, `witness/<name>`
  means `<name>/` in this folder.
- Not published: the PS/2 run 1 harness fault left only a console log and no witness, so it cannot be re-checked;
  its row is in `LOG.md`. Two byte-identical backup copies kept during the session (of `can-tx-teensy/` and
  `spi-controller/`) are not published twice. Photos and video are not published.
