# Chronium reads a real RP2040's SWD debug port (multidrop TARGETSEL)

`python3 -m pemu.swd_rp2040 --no-mem --note OFF-RECORD contact check before row 10 (jumpers in the Pico H debug plug) --out <swd-contact-check>` from `sw/`, 2026-12-14T13:40:34.398Z to 2026-12-14T13:40:36.912Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-14-lab/diag/swd-contact-check` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |
| DPIDR DESIGNER field | 571 to 571 | 571, n = 1 | PASS | Arm ADIv5.2 B2.2.5: JEP106 code of ARM = 0x23B |
| DPIDR VERSION field (core 0) | 2 to 2 | 2, n = 1 | PASS | Arm ADIv5.2: DPv2 is required for multidrop |
| DPIDR (core 0), shown only | none | 197,207,159, n = 1 | INFO | 0x0BC12477 is OpenOCD's reported RP2040 value; not printed in the RP2040 datasheet |
| TARGETID | 16,787,751 to 16,787,751 | 16,787,751, n = 1 | PASS | RP2040 datasheet 2.3.4: TARGETSEL core 0 = 0x01002927 (TINSTANCE 0) |

## Notes

- Peer: Raspberry Pi Pico (RP2040): its own SWD port is the target, running any (the debug port does not depend on the firmware; e.g. pico-examples blink) not relevant to the test (n/a; https://github.com/raspberrypi/pico-examples), flashed unmodified. The flashed image's SHA-256 was not given, so the run is not tied to an image.
- OFF-RECORD contact check before row 10 (jumpers in the Pico H debug plug)
- Published 14 Dec 2026: no private path or serial-port name was found in the files; the folder name was set to its place in the repository; run.txt, ledger.txt and README.md were re-rendered from witness.json; SHA256SUMS was regenerated. Nothing else changed. Off-record diagnostic (not a declared row): a contact check before the SWD run of record.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
