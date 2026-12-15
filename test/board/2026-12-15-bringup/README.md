# Bring-up ladder on the Basys 3, 15 December 2026 (off-record)

This is a diagnostic. It was not declared beforehand, so it is not a run of record.

- **What ran:** `python3 -m pemu.fpga bringup` from `sw/`, with no wiring. The stages are: SPI link and ID; register write and readback; packet RAM (1,024 words, 5 patterns); each of engines 0-2 running its own program from its own instruction memory; then UART, record/replay, USB and Ethernet loopback self-tests. Stage 6, the clock sweep, runs only on the Tiny Tapeout demo board, so it is skipped here.
- **Bitstream:** `pemu_basys3.bit` from CI run [49425596594](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49425596594) on main `5656af06`, sha256 `4ff65e5e0b7c27189a518e60ffa6c1e6bd58df6c04bfe517ce1ff04cf08b62c3`. Its `src/` tree (`757277fd`) is identical to the lock commit `05ab6850`. The FPGA wrapper in `fpga/` is newer than the lock's.
- **Software:** checkout at main `17a79a6a`.
- **Result:** the first run passed every stage in 3.6 s ([`bringup.txt`](bringup.txt)). Ten repeats all passed ([`repeat-1.txt`](repeat-1.txt) to `repeat-10.txt`). A 10-minute soak from 18:30:36Z to 18:40:38Z ran the ladder 168 times with 0 failures ([`soak/SUMMARY.txt`](soak/SUMMARY.txt), one log per run).
- **What it does not show:** it ran on an FPGA, not the Tiny Tapeout demo board. The demo-board loader (MicroPython bit-banging SPI on the RP2350) has still not run on real hardware.

There is no `witness.json` here, so `tools/check_witness.py` does not count this folder.
