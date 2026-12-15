# Lab session 14 Dec 2026: real-hardware rows

| Time (UTC) | Row | Verdict | Exit | Command |
|---|---|---|---|---|
| 10:00:40 | SPI controller | **HARNESS FAULT** | 1 | `python3 -m pemu.spi_rp2040 controller --rates 250,1000,3125 --pages 3 --bit 'pemu_basys3.bit' --peer-port <pico-serial-port> --peer-fw-image 'pico-examples-spi_slave.uf2' --note "HEAD 6efed817" --out 'test/board/2026-12-14-lab/spi-controller'` |
| 10:02:47 | SPI controller rerun 1 | **NO-GO (FAIL)** | 1 | `python3 -m pemu.spi_rp2040 controller --rates 250,1000,3125 --pages 3 --bit 'pemu_basys3.bit' --peer-port <pico-serial-port> --peer-fw-image 'pico-examples-spi_slave.uf2' --note "HEAD 6efed817" --out 'test/board/2026-12-14-lab/spi-controller'` |
| 10:04:05 | Second judge (scope) SPI controller | not taken |  | - |
| 10:06:02 | SPI controller rerun 2 (after FAIL; cause: Pico reset after the bitstream load) | **GO** | 0 | run by Claude, same command, --out witness/spi-controller-rerun2 |
| 10:10:20 | SPI device | **GO** | 0 | run by Claude (lab.py's command), --out witness/spi-device |
| 10:53:19 | CAN TX Teensy (diode bus, 1N5819) | **NO-GO (FAIL)** | 1 | run by Claude, declared command, --out witness/can-tx-teensy |
| 11:06:05 | CAN TX Teensy rerun 1 (after FAIL: diode B reversed) | **NO-GO (FAIL)** | 1 | Teensy logged 20/20, Chronium saw no ACK; --out witness/can-tx-teensy-rerun1 |
| 11:06:05 | CAN TX Teensy DIAGNOSTIC (3 frames + XIAO capture) | NO-GO | 1 | Teensy ACK seen on the bus by sigrok; Chronium RXD read 0xFFFF: JC3 not on the bus; diag/ |
| 11:07:02 | CAN TX Teensy rerun 2 (after FAIL: JC3 not on the bus) | **NO-GO (FAIL)** | 1 | Teensy logged 0/20, no ACK; --out witness/can-tx-teensy-rerun2 |
| 11:11:15 | CAN TX Teensy static wiring check (off-record) after rerun 2 | — | — | bus floating, JA7 not reaching JC3 → breadboard rows shifted; rewired; recheck JA7 0 → JC3 0 OK |
| 11:11:15 | CAN TX Teensy rerun 3 (after FAIL: breadboard rows shifted) | **GO** | 1 | 20/20 ACKed, Teensy logged 20/20 in order; --out witness/can-tx-teensy-rerun3 |
| 11:13:26 | CAN→UART bridge, Teensy sender, run A | **NO-GO (FAIL)** | 1 | 51 good records (CRC ok, all forwarded, tx_behind 0), 1 bad; order check failed: out-of-order frames at the start = FlexCAN TX queue backlog built up while nobody ACKed (Teensy started ~20 s before the bridge); last 7 loops in order; --out witness/bridge-teensy |
| 11:15:40 | CAN→UART bridge, Teensy 'go' sender (row 13), run A | **NO-GO (FAIL)** | 1 | 39 good, 0 bad, UART caught up; ring shows loop 7 first (frames that arrived after the host read the pointer: tool reads rx_ptr before stopping the engines), loop 0 frames 1A5/1AC late, loops 1-6 perfect; also re-explains row 12's c4 frames; --out witness/bridge-teensy-go |
| 11:30:15 | Bridge DIAGNOSTICS 1-3 (scope attempts, then XIAO capture diag/bridge-order.sr) | — | — | first 26.6 ms after 'g': Chronium not ACKing yet (1A5 x7, A63 x81 NACK); then all ACKed, loops 1-7 exactly 1 ms apart, in order. Row 13 FAIL causes: (1) 'g' sent at the tool's 'bridge running' line, ~27 ms before the engines really listened; (2) the tool reads rx_ptr before stopping the engines, so loop 7 lands at the front of the ring |
| 11:31:45 | CAN→UART bridge, Teensy go4 sender (row 14, declared 3a8c19ef), run A | **GO** | 1 | 20/20 good, counters 0-3 in order, 0 missing, 0 bad, UART caught up; --out witness/bridge-teensy-go4 |
| 11:38:25 | PS/2 via USB keyboard (ps2-hid), run 1 | **HARNESS FAULT** | 1 | traceback before the verdict (EOFError: Claude closed the tool's input before the Caps Lock question). Before that: 27 frames, 0 errors, makes 21 33 2D 44 31 43 3C 3A 5A = chronium+Enter; the tool's typing check said NOT as expected (the extra Enter key, from Claude's instruction to press Enter on the keyboard); Caps Lock LED reported on by the owner; kept in witness/ps2-hid.run1-HARNESS-FAULT-kept |
| 11:39:37 | PS/2 via USB keyboard, rerun 1 (after harness fault) | **NO-GO (FAIL)** | 1 | 27 frames, 0 errors; makes = c h r o n o i u m (owner typo: extra o); first LED command no reply, Caps Lock byte got FE (resend); then LED off, echo EE, reset FA AA all ok; owner saw Caps Lock LED on (may have been on from run 1); --out witness/ps2-hid-rerun1 |
| 11:40:50 | PS/2 via USB keyboard, rerun 2 (after FAIL: typo; LED glitch cause not found) | **GO** | 1 | makes = chronium exactly, 24 frames 0 errors; LED commands FA first try; owner: Caps Lock LED was off, then on; LED off, echo, reset ok; --out witness/ps2-hid-rerun2 |
| 11:57:55 | CAN TX Teensy 250 kbit/s (row 15, declared 17e39c0b) | **GO** | 1 | 20/20 ACKed, peer 20/20 in order; static check passed after fixing diode A (reversed) and a Teensy stuck in its loader; --out witness/can-tx-teensy-250000 |
| 11:57:55 | CAN TX Teensy 1 Mbit/s (row 15) | **GO** | 1 | 20/20 ACKed, peer 20/20 in order (prediction was 'at risk'); --out witness/can-tx-teensy-1000000 |
| 12:41:09 | JTAG, ESP32-WROOM-32 (row 17, declared 43f9da4b) | **GO** | 1 | 2 TAPs, both 0x120034E5 (Espressif ESP32), IR capture 01, BYPASS delay 2; --out witness/jtag-esp32 |
| 12:41:45 | JTAG ESP32: NOTE on the GO run above | — | — | owner: the declared 4.7 kOhm TDO pull-up (JC1 to JC6) was NOT fitted during the GO run; IDCODEs read exactly (0x120034E5 x2) and BYPASS delay 2 |
| 12:41:45 | JTAG ESP32, second exact-ID run (--expect 0x120034E5) | **NO-GO (FAIL)** | 1 | 0 TAPs (TDO read all ones); pull-up not fitted; --out witness/jtag-esp32-expect |
| 12:42:58 | JTAG ESP32 exact-ID rerun 1 (pull-up fitted) | **NO-GO (FAIL)** | 1 | both IDCODEs 0x120034E5 read and --expect met, IR capture 01, but BYPASS pattern not delayed by a whole number of bits; cause not found; --out witness/jtag-esp32-expect-rerun1 |
| 13:09:56 | UART receive, Teensy USBtoSerial (row 16, declared 4674b428) | **HARNESS FAULT** | 1 | stopped at the first rate (115,741 Bd) after 983,000 bytes on 'timeout: expected 129 bytes from the FPGA, got 0' (LinkError message = harness fault by the rules); BEFORE that, 6,095 wrong bytes in bursts of ~1,016 (whole 1 KiB blocks shifted), so a GO was already impossible at that rate; --out witness/uart-rx-teensy |
| 13:14:11 | UART receive, CP2102 (row 18, declared 59c594ae) | **HARNESS FAULT** | 1 | did not start: the Basys 3 was not on USB (openFPGALoader 'unable to open ftdi device', then LinkError at identify); no witness written |
| 13:18:04 | UART receive, CP2102, rerun 1 (after harness fault) | **HARNESS FAULT** | 1 | 115,741 Bd: 0 wrong bytes through 458,752 bytes, then 'timeout: expected 129 bytes from the FPGA, got 0' (LinkError = harness fault), the same link timeout as the Teensy run; --out witness/uart-rx-cp2102 |
| 13:39:51 | UART receive, CP2102, link-retry tool (row 19, declared 7d57035a) | **GO** | 1 | 115,741 Bd and 231,481 Bd: 1,048,576/1,048,576 bytes each, 0 byte errors, 0 framing/overflow/short/stray, SHA-256 equal; link_retries 6 after the first rate, 7 at the end (counter is cumulative: 6 + 1); log text still says 'XIAO'/'debugprobe' (tool's fixed labels; peer recorded correctly as CP2102); --out witness/uart-rx-cp2102-retry |
| 13:40:50 | diag (off-record): SWD contact check, --no-mem | GO | - | both RP2040 DPs answered; witness/diag/swd-contact-check |
| 13:40:50 | SWD → RP2040 (row 10, declared 656ae5fc) | **GO** | 1 | Pico H (USB 2e8a:000a), declared spi_master.uf2 (55f95ba4…) flashed 13:40:16Z; core 0 and core 1 DPIDR 0x0BC12477 (= OpenOCD's RP2040 value), TARGETID 0x01002927, control DP silent as expected, MEM-AP read bootrom word 0x10 = 0x0201754d ('M' 'u' 0x01, v2); tool files unchanged since declaration; jumpers in the debug plug; --out witness/swd-rp2040 |
| 13:41:35 | JTAG ESP32, 8-cycle commands (row 20, declared 8452c7fa) | **FAIL** | 1 | TDO read all 0 (288 'BYPASS' TAPs, IR capture 0x0): the ESP32 was not yet wired (owner asked for the wiring right after the run started). Result of record stands; a labelled rerun follows once wired (cause found and fixed); --out witness/jtag-esp32-chunked |
| 13:43:35 | JTAG ESP32, 8-cycle commands, RERUN 1 (row 20; run 1 FAIL = not wired) | **GO** | 2 | 2 TAPs, IDCODE 0x120034E5 ×2 (Espressif ESP32, exact --expect), IR capture 0x21 (ends 01), seeded BYPASS pattern 0xe3113df1 delayed by exactly 2 = number of TAPs; confirms the 8-cycle split fixed row 17's BYPASS FAILs; --out witness/jtag-esp32-chunked-rerun1 |
| 13:45:18 | footage | - | - | owner photo + video IMG_8871 saved to footage/ (private; not yet reviewed for the video; nothing published) |

## Erratum (added 14 Dec 2026): the Exit column on GO rows

The rows above are unchanged. The first three rows (10:00:40 to 10:04:05) were written by `lab.py`, which logs the
tool's exit status. Claude typed every later row by hand, Exit column included. The two GO rows logged with 0
(10:06:02 and 10:10:20) match the `exit=0` Claude's terminal showed for them. The Exit value on those rows was not
read from the process. Every tool used here returns 0 on GO and 1 on NO-GO (`sw/pemu/can_peer.py:346`,
`sw/pemu/jtag_target.py:181`, `sw/pemu/swd_target.py:288`, `sw/pemu/spi_rp2040.py:191`, `uart_debugprobe.py:94` and
`can_uart_bridge.py:237` on their lab branches). Each GO below printed `GO` and wrote a witness whose verdict is PASS;
`tools/check_witness.py` re-checks each one. Claude's terminal output from the session (not published) shows:

| Time (UTC) | Row | Exit logged | What the terminal shows |
|---|---|---|---|
| 11:11:15 | CAN TX Teensy rerun 3 | 1 | `exit=0`, read with `pipestatus`. The logged 1 is a typing error. |
| 11:31:45 | CAN→UART bridge, go4 sender | 1 | Not captured: the output went through `grep` and `tail` with no exit check. |
| 11:40:50 | PS/2 rerun 2 | 1 | Not captured: the tool ran in the background with its output sent to a file. |
| 11:57:55 | CAN TX Teensy 250 kbit/s | 1 | Not captured: the output went through `tail` with no exit check. |
| 11:57:55 | CAN TX Teensy 1 Mbit/s | 1 | Not captured, as above. |
| 12:41:09 | JTAG, ESP32-WROOM-32 | 1 | `exit=0`, read with `pipestatus`. The logged 1 is a typing error. |
| 13:39:51 | UART receive, CP2102, link-retry tool | 1 | Not captured: the background job's status (0) was that of a later command in the same job. |
| 13:40:50 | SWD → RP2040 | 1 | Not captured: the output went through `tail` with no exit check. |
| 13:43:35 | JTAG ESP32, 8-cycle commands, rerun 1 | 2 | Not captured: the output went through `tail` with no exit check. |

The logged 1 and 2 on these rows are therefore not the tools' exit statuses. The verdict of record is the tool's
printed GO line and its witness, not the Exit column.
