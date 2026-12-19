# The nine protocols in the brief: data for wu-nine-real.svg and bench.html

Moved here from docs/writeup.md on 14 Dec 2026 (owner: the figure replaces the table). docs/figures/make_writeup_figures.py
(nine_real) and docs/site/bench.py read this table. Local links are relative to this file.

| Protocol | Roles | Peer | Rate | Result | Timing tool |
|---|---|---|---|---|---|
| UART | Transmit, receive | XIAO RP2040, CP2102 | 115,741, 231,481, 1,562,500 Bd | XIAO [received 1 MiB](../../../test/board/2026-12-09-xiao-uart-hw-forward/README.md) intact per rate. Chronium received 1 MiB intact from CP2102 at each lower rate, after [3 host-link faults](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/lab-2026-12-14.md#uart). [Receive FAIL at 1,562,500 Bd](../../../test/board/2026-12-09-xiao-uart-hw-reverse/README.md) | Transmit |
| SPI | Controller, device | Pico | Controller settings 250 kHz, 1.042 and 3.125 MHz. Device 1 MHz | Device passed first time. Controller FAILed first, then [passed on rerun 2](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/lab-2026-12-14.md#spi) after a Pico reset fix | Controller |
| I²C | Controller | SGTL5000, RP2040 | 100 kHz | [Both answered](../../../test/board/2026-12-10-lab/README.md) | No |
| USB | Keyboard | A Mac | Low speed | [Typed in two runs](../../../test/board/2026-12-10-usb-keyboard-mac-session/README.md). Host chose descriptors | No |
| Ethernet | Transmit, receive | XIAO | 10 Mbit/s | lwIP [answered 10/10 pings](../../../test/board/2026-12-10-lab/README.md) | No |
| JTAG | Host | ESP32 | 1.042 MHz | Long scans [failed BYPASS](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/lab-2026-12-14.md#jtag). Split scans passed on rerun 1, after an unwired FAIL | No |
| SWD | Host | RP2040 | 1.042 MHz | [Read port IDs and one boot ROM word](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/lab-2026-12-14.md#swd) | No |
| PS/2 | Host, both ways | PIC24 bridge | Bridge clock | FAIL first, after a harness fault: a typo, and two LED commands the bridge did not accept. Scan codes and commands [passed on rerun 2](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/lab-2026-12-14.md#ps2) after the typo was fixed. The board’s keyboard bridge most likely lost a command | No |
| CAN | Transmit, receive | Teensy FlexCAN, TI C2000 | Transmit 250 and 500 kbit/s, 1 Mbit/s. Receive 500 kbit/s | Transmit FAILed first, then [passed on rerun 3](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/lab-2026-12-14.md#can) after wiring fixes. Receive passed with a third sender, after two frame-order FAILs. A TI C2000 sent 24 chosen frames that Chronium [received exactly on rerun 1](https://github.com/jeddfadhley/protocol-emulator-asic/blob/main/docs/lab-2026-12-14.md#can-receive-with-chosen-frames-from-a-ti-c2000), after a floating-bus FAIL | No |

