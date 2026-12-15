# Board runs as witness folders

Each folder is one run of Chronium on a board: the raw captures and logs, sigrok-cli's decodes, the exact commands (`run.txt`), the commit, bitstream SHA-256, board and probe (`ledger.txt`), each datasheet or protocol limit next to the value measured from the raw files (`witness.json`, `README.md`), and `SHA256SUMS`. Format: `sw/pemu/witness.py`.

```
python3 tools/check_witness.py                         # every witness folder under test/board/, at any depth (73 on 14 Dec)
python3 tools/check_witness.py --control               # and copies broken on purpose, which must fail
python3 tools/check_witness.py --expect-at-least 73    # as CI runs it: fail if fewer are found
```

The check re-hashes every file, re-measures every limit, re-decodes every capture with sigrok-cli (with the decoders at the pinned commit: `SIGROKDECODE_DIR`, see `.github/workflows/witness.yaml`) and recomputes every verdict. Without sigrok-cli it says so and judges the recorded decodes.

| Folder | Run | Verdict |
|---|---|---|
| [2026-12-09-suite](2026-12-09-suite/) | self-tests, X-ray, demo-all with lockstep, BERT (2 x 65M bits) | PASS |
| [2026-12-09-suite-hostbug](2026-12-09-suite-hostbug/) | the first X-ray runs, failed on a host-tool bug since fixed (kept) | FAIL |
| [2026-12-09-capture](2026-12-09-capture/) | ten protocols decoded by sigrok-cli; payloads all PASS; WS2812 low times outside the datasheet's +-150 ns (firmware fixed in d41a6622; recaptured in 2026-12-09-capture-ws2812) | FAIL |
| [2026-12-09-capture-ws2812](2026-12-09-capture-ws2812/) | WS2812 recaptured after the d41a6622 fix, two runs: colours match; T0H/T1H/T0L/T1L (360/720/835-840/475-480 ns) inside the WS2812 table and the earlier WS2812B table. Correction (spec audit): T1L is under the WS2812B V5 minimum of 580 ns, so against V5 this program fails; the shipped program was then lengthened to a 600 ns T1L and has no board capture yet. Recorded decodes from the stand-in, re-decoded identically by sigrok-cli 0.8.0-git built from source (decoders at the pinned commit) | PASS against the tables it used; fails WS2812B V5 T1L |
| [2026-12-09-audio](2026-12-09-audio/) | tone engine pitch, sound-card stream | PASS |
| [2026-12-09-probe](2026-12-09-probe/) | reflex band and bridge window, 5 ns samples | PASS |
| [2026-12-09-capture-lock](2026-12-09-capture-lock/) | the ten one-pin protocols again on the lock-commit bitstream (05ab6850), WS2812 with the d41a6622 firmware: payloads all PASS, every limit it was measured against PASS (WS2812 table only), decoded by sigrok-cli 0.8.0-git built from source. Correction (spec audit): WS2812 T1L (470-480 ns) fails the WS2812B V5 minimum of 580 ns; the shipped 600 ns program has no board capture yet | PASS against the tables it used; WS2812 fails WS2812B V5 T1L |
| [2026-12-09-controls-broken](2026-12-09-controls-broken/) | broken on purpose (one instruction bit, CLKDIV + 1, an unwired pin) on ws2812, uart_fast and can_1m: every fault that changes the waveform is caught by some check, but the edge-vs-model comparison misses CLKDIV + 1 (its ppm fit absorbs a uniform rate error); only the protocol windows catch it | FAIL |
| [2026-12-09-xiao-uart-hw-forward](2026-12-09-xiao-uart-hw-forward/) | Chronium uart_tx (pin 12) into the XIAO's hardware UART: 1 MiB at 115,741 / 231,481 / 1,562,500 Bd, byte-exact, SHA-256 equal, 0 UART errors | PASS |
| [2026-12-10-lab/i2c/witness](2026-12-10-lab/i2c/witness/) | lab session of 10 Dec: Chronium i2c_master against a XIAO RP2040 as an I²C target with clock holding; the one witness folder of that session (its other results are logs and scope files: [lab README](2026-12-10-lab/README.md)). Check it with `python3 tools/check_witness.py test/board/2026-12-10-lab/i2c/witness` | PASS |
| [2026-12-10-usb-keyboard-mac-211723](2026-12-10-usb-keyboard-mac-211723/) | Chronium as a USB low-speed keyboard on a Mac: enumerated (17 requests, address 1), typed `hello from chronium`, 38 key reports all taken. Session, wiring, who did what and limits: [session README](2026-12-10-usb-keyboard-mac-session/README.md) | PASS |
| [2026-12-10-usb-keyboard-mac-212332](2026-12-10-usb-keyboard-mac-212332/) | the same, typing 530 characters of ASCII art: 1,060 key reports all taken. A run between the two was stopped and left no witness (session README) | PASS |
| [2026-12-11-uart-debugprobe](2026-12-11-uart-debugprobe/) | Raspberry Pi debugprobe v2.3.1 on the XIAO RP2040 into Chronium uart_rx: 1 MiB clean at 115,741 Bd, stopped part-way at 231,481 Bd, nothing at 1,562,500 Bd ([analysis](2026-12-11-uart-debugprobe.ANALYSIS.md)) | FAIL |
| [2026-12-11-uart-debugprobe-paced-57870](2026-12-11-uart-debugprobe-paced-57870/) | the same sender, paced, first rate of [its declaration](declarations/2026-12-11-uart-debugprobe-paced.md): 1 MiB clean at 57,870 Bd | PASS |
| [2026-12-11-uart-debugprobe-paced-115741](2026-12-11-uart-debugprobe-paced-115741/) | second rate: 262,144 clean bytes at 115,741 Bd, then the host link to the FPGA timed out | FAIL |
| none (note added 14 Dec 2026) | third rate of that declaration, 231,481 Bd, seed 203: **not run**. Board work stopped that evening after the second rate's link fault (the Basys 3 was on a USB hub), and the run was never made. Receive at 231,481 Bd was later tested with a CP2102 sender under its own declaration ([14 Dec, row 19](2026-12-14-lab/uart-rx-cp2102-retry/)) | not run |
| [2026-12-14-lab](2026-12-14-lab/) | lab session of 14 Dec: 23 runs of record against real SPI, CAN, PS/2, JTAG, UART and SWD peers, each declared beforehand in [declarations/](declarations/2026-12-14-matrix.md), FAILs and reruns included, plus 34 off-record diagnostic runs and two raw captures: [index](2026-12-14-lab/README.md). `python3 tools/check_witness.py` checks them with the rest | 11 PASS, 12 FAIL (2 of them harness faults); off-record diagnostics: 1 PASS, 33 FAIL |
| [2026-12-15-board-all-attempt1](2026-12-15-board-all-attempt1/) | first run of record of the [board-all declaration](declarations/2026-12-15-board-all.md): stopped by hand after 20 of 247 units. The bitstream lost every ninth bit of the player and recorder memories, so the chip did not get the declared inputs and no output was validly compared. Kept as it fell; not a witness folder (no `witness.json`), not counted by `check_witness.py`. The fix and the fresh run are in the declaration's Amendment 1 | 20 units recorded FAIL, each with a harness-fault flag; 227 not run |
| [2026-12-09-xiao-uart-hw-reverse](2026-12-09-xiao-uart-hw-reverse/) | XIAO hardware UART into Chronium uart_rx (pin 9): first runs failed on a harness bug (fixed in 5de97808); fixed runs byte-exact at all 3 rates, but 4 stray bytes between blocks once at 1,562,500 Bd; cold-start 9/9 GO | FAIL |

The device commands (`pemu.bme280`, `pemu.w25q`, `pemu.xiao_uart`, `pemu.fpga usb-keyboard`) write new folders here in the same format.
