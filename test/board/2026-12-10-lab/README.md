# Lab session, 10 December 2026

The Basys 3 board with the lock commit's Chronium bitstream (chip ID 0x5045, version 5, 50 MHz), a Rohde & Schwarz
RTB2004 oscilloscope in a university lab, and four real devices. Results and their weak points:
[write-up, "A scope and real devices"](../../../docs/writeup.md#a-scope-and-real-devices-10-december) and
[every result, each with its weak point](../../../docs/verification.md#lab-session-10-december-every-result).

This is an FPGA, not silicon. Data and logs only; no videos or photos are published.

| Folder | What | Key files |
|---|---|---|
| `check/` | Preflight: board, chip ID, clock, scope model | `results.txt`, `readings.txt`, `log-tail.txt` |
| `scope/` | Scope screenshots and data files, as saved on the scope's USB stick | `SCR12` to `SCR18.PNG`, `40_01.CSV.gz`, `40_02.CSV`, `40_04` to `40_06.CSV` |
| `grid/` | UART bit grid, zoom, and the flagged tone program for contrast | `log.txt`, `readings.txt` |
| `reflex/` | Reflex delay band under three host-traffic cases | `log.txt`, `readings.txt`, `traffic.json` |
| `amp/` | Two tones over I²S to a MAX98357A amplifier | `log.txt`, `readings.txt` |
| `synth/` | MIDI keyboard read by the Mac, which writes Chronium's registers | `synth.log`, `synth3.log`, `synth_lab.py` |
| `teensy-wipe/` | The audio shield's Teensy reset to its factory program before the codec test | `readings.txt` |
| `shield/` | SGTL5000 codec: chip ID, register read-back, melody | `log.txt`, `results.txt`, `readings.txt` |
| `i2c/` | XIAO RP2040 as an I²C target with clock holding; `witness/` is a witness folder | `log.txt`, `witness/` |
| `eth/` | ARP and 10 pings to lwIP on the XIAO over 10 Mb/s Manchester-coded frames | `eth-pico-bench/eth_pico.pcap`, `tshark.txt`, `summary.json` |

`readings.txt` files hold values typed in during the session, each with the time it was typed (Mac clock).

## Scope files

The scope's clock ran about 1 h 55 min ahead of the Mac's. Which file belongs to which test is inferred from the
scope's save times; nothing in the files records it directly.

| File | Test | Notes |
|---|---|---|
| `SCR12.PNG`, `40_01.CSV.gz` | UART transmit, 20 µs/div, infinite persistence; CSV is one sweep | The command that drove the UART during this shot was not logged. `grid/result.json` records FAIL for this step: that is the tool's first attempt, which timed out on the board link before the bitstream loaded (`grid/log.txt`). The UART was then driven by a hold script that is not in the repository, and the PASS in `grid/readings.txt` was typed from the scope. Settings as typed: 20 µs/div, Auto trigger, infinite persistence. The number of sweeps the persistence collected is not recorded. CSV gzipped (3 MB raw) |
| `SCR13.PNG`, `40_02.CSV` | Zoom on the edge at 86.4 µs, 5 ns/div | The CSV holds one sweep with no edge in it |
| `SCR14.PNG` | Tone program the timing tool flags, 1 ms/div | Its CSV (`40_03`, 3.5 MB, one note) is not published |
| `SCR15.PNG` | An extra save of the no-traffic reflex case | |
| `SCR16.PNG`, `40_04.CSV` | Reflex, no host traffic | CSVs hold channel 1 (the generator edge) only |
| `SCR17.PNG`, `40_05.CSV` | Reflex, host hammering the chip (about 80 s) | |
| `SCR18.PNG`, `40_06.CSV` | Reflex, host rewriting program memory | |

The figures on the site are drawn from these files by `docs/site/scope_figs.py`; the extracted numbers are in
[`docs/media/board/scope-lab-2026-12-10.json`](../../../docs/media/board/scope-lab-2026-12-10.json).

## What was changed for publication

- Scope screenshots: the top header line, which shows the instrument's serial number, is blanked. Nothing else in
  the images is changed.
- Logs, readings and results: private absolute paths on the host Mac were replaced by relative ones. No values changed.
- `check/log-tail.txt` is the last 80 lines of the preflight log (the full log, 1.2 MB, repeats its instructions on
  every retry).
- `i2c/witness/`: the `--out` and `--bit` paths in the recorded command were rewritten as relative paths, the
  folder name in `witness.json` was set to its place here, `README.md`, `run.txt` and `ledger.txt` were re-rendered
  from `witness.json`, and `SHA256SUMS` was regenerated after these edits. The witness records this in its notes.
  `python3 tools/check_witness.py test/board/2026-12-10-lab/i2c/witness` holds.
- Not published: phone videos and photos, the two 3 MB-plus scope CSVs other than `40_01`.

## Host tools

The host tools used are on branches not yet merged: `lab-kit` d95bbdb6, `xiao-i2c` 556f800e, `audio-shield`
c0b6baaf, and `eth-pico`. The commit of each command is in its log.
