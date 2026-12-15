# Chronium as a USB low-speed keyboard typing to a PC

`python3 -m pemu.fpga usb-keyboard '  ____ _                     _
 / ___| |__  _ __ ___  _ __ (_)_   _ _ __ ___
| |   | '"'"'_ \| '"'"'__/ _ \| '"'"'_ \| | | | | '"'"'_ ` _ \
| |___| | | | | | (_) | | | | | |_| | | | | | |
 \____|_| |_|_|  \___/|_| |_|_|\__,_|_| |_| |_|

        |  |  |  |  |  |
     +==================+
   ==|                  |==
   ==|   CHRONIUM v5    |==
   ==|   IHP 130 nm     |==
   ==|   0x5045         |==
     +==================+
        |  |  |  |  |  |

Typed by Chronium, acting as a USB keyboard.
Low speed USB, bit by bit, at 50 MHz. Hello, Mac!' --delay 25` from `sw/`, 2026-12-10T21:23:32.567Z to 2026-12-10T21:24:33.893Z. run.json holds every raw bus word and value; the limits below are measured from it.

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-10-usb-keyboard-mac-212332` (add `--control` to also break copies on purpose).

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| GO (the command's own verdict) | 1 to 1 | 1, n = 1 | PASS | the command's GO rule (docs/real-devices.md) |
| key reports the PC did not take | 0 to 0 | 0, n = 1 | PASS | every report must be read by the PC's interrupt IN polls |
| USB address set by the PC | 1 to 127 | 1, n = 1 | PASS | USB 2.0 specification 9.4.6: SET_ADDRESS 1 to 127 |
| key reports taken by the PC | none | 1,060, n = 1 | INFO | informational |

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
