# Chronium PS/2 host with a USB keyboard through the Basys 3's PS/2 bridge (Digilent PIC24 firmware)

`python3 -m pemu.ps2_bridge --bit pemu_basys3_ps2.bit --keyboard lab USB keyboard (make/model to be added from the owner) --note rerun 2 after FAIL: rerun 1 typing had an owner typo (extra o); the LED-command glitch in rerun 1 (no reply, then FE) has NO cause found; rerun at the owner request; HEAD c5373613; run by Claude --out test/board/2026-12-14-lab/ps2-hid-rerun2` from `sw/`, 2026-12-14T11:40:07.949Z to 2026-12-14T11:40:41.480Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-14-lab/ps2-hid-rerun2` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |
| frames with a parity or framing error | 0 to 0 | 0, n = 1 | PASS | PS/2: odd parity, start 0, stop 1 |
| commands without the expected replies | 0 to 0 | 0, n = 1 | PASS | Basys 3 Reference Manual 6.2 Keyboard, Table 3; IBM PS/2 keyboard protocol |
| break codes without a make | 0 to 0 | 0, n = 1 | PASS | scan code set 2 |

## Notes

- Bitstream: basys-ps2-bridge variant (NOT the lock bitstream). Chronium pins 2 and 3 are wired by the FPGA wrapper to the Basys 3's PS2Data (B17) and PS2Clk (C17); the chip RTL is the frozen one.
- Peer: Digilent Basys 3 PIC24 USB-HID bridge, factory firmware. Keyboard: lab USB keyboard (make/model to be added from the owner) (a USB keyboard; the PIC24 converts it to PS/2, so this is not a PS/2 keyboard).
- rerun 2 after FAIL: rerun 1 typing had an owner typo (extra o); the LED-command glitch in rerun 1 (no reply, then FE) has NO cause found; rerun at the owner request; HEAD c5373613; run by Claude
- Published 14 Dec 2026: private absolute paths on the host Mac were rewritten as relative paths or bare file names, and the host's serial-port device names were replaced by placeholders (<teensy-serial-port>, <pico-serial-port>, <cp2102-serial-port>); the folder name was set to its place in the repository; run.txt, ledger.txt and README.md were re-rendered from witness.json; SHA256SUMS was regenerated after these edits. Nothing else changed: no measured value, verdict or log line other than those paths. console.log.txt (the tool's console output) was put in this folder by hand after the tool wrote it, so it was not in the original SHA256SUMS; it is listed now.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
