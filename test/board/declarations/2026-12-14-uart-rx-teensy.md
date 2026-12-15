# Declaration: UART receive, Teensy 4.0 USBtoSerial sender (written before the run, 14 Dec 2026)

Why this row exists: UART receive is a published **FAIL** (`2026-12-11-uart-debugprobe` and `-paced`; write-up: "Receive failed at this rate"). That sender was debugprobe on an RP2040, and debugprobe's own USB path was a suspect. This row puts a different, stock sender on the same receiver. It does not replace the 11 Dec results: they stay published.

- **Sender:** Teensy 4.0 running **Teensyduino's own example `USBtoSerial`, unmodified** (Teensyduino 1.62.0, `libraries/_Teensy/examples/USB_Serial/USBtoSerial/USBtoSerial.ino`, SHA-256 `c0e13cb4455a81c9281aefad57b029226be5be6f34d7fca1e32bacf64b21c37d`). It was compiled with `arduino-cli compile --fqbn teensy:avr:teensy40:usb=serial`; image `USBtoSerial.ino.hex`, SHA-256 `8f709366fb5f931e356520f78aafffe9ba212cc2acae3a6f0c732badc565488f`. It is a USB-to-UART bridge: it sets `Serial1` to the baud rate the Mac opens the USB port at, and forwards bytes to `Serial1` TX = **Teensy pin 1**.
- **Receiver:** Chronium `uart_rx` on the lock bitstream. Tool `python3 -m pemu.uart_debugprobe` on main, **unchanged**: its `DebugprobeSender` only opens a USB serial port at the rate and writes blocks, so it drives any USB-to-UART bridge. The witness's peer line says debugprobe/XIAO (tool text, `uart_debugprobe.py:64-67`); the real peer is given with `--peer-*` and `--note`.
- **Wiring:** Teensy pin 1 → **JC1** (Chronium pin 9); Teensy GND → **JC5**. JC2 to JC4 stay grounded.
- **Rates:** the tool's defaults, **115,200, 230,400 and 1,562,500 Bd**, 1 MiB each, one command, seed 101. Chronium's actual rates from 50 MHz are 115,741, 231,481 and 1,562,500 Bd (`xiao_uart.RATES`, as on 11 Dec).
- **Prediction, stated before the run:** 115,200 and 230,400 GO (0.47 % rate difference). **1,562,500 at risk:** the Teensy 4's UART clock is 24 MHz, and 24 MHz / 1,562,500 = 15.36 is not a whole oversampling ratio. If the core picks OSR 15, SBR 1, the Teensy sends at **1,600,000 Bd (+2.4 %)**. That is calculated, not measured, and not checked against the core source. That error is within a 16× receiver's usual tolerance, but it is not certain for `uart_rx`. A FAIL at 1,562,500 is published as the sender's rate error, not hidden, and it is not rerun at another rate in this row.
- **Other risk:** a baud change (`Serial1.begin`) when the Mac reopens the port between rates may glitch TX. A stray byte before a block is NO-GO by the tool's rule.

## Command
```
cd sw
python3 -m pemu.uart_debugprobe --uart <teensy port> --bit <lock .bit> \
    --peer-fw-sha 8f709366fb5f931e356520f78aafffe9ba212cc2acae3a6f0c732badc565488f \
    --note "sender: Teensy 4.0, Teensyduino 1.62.0 example USBtoSerial unmodified, TX1 pin 1 -> JC1; HEAD <sha>"
```

## GO rule
The tool's, unchanged (`uart_debugprobe.py:86-95`). Every rate: every byte equal, no framing flag, no RX overflow, no short block, no stray byte, 1 MiB received.

## Table cell
GO at 1,562,500 → UART row: "receive" moves to Real device at that rate ("from a Teensy 4.0's LPUART, stock USBtoSerial"), and the write-up names the 11 Dec FAIL with debugprobe. GO at the lower rates only → the cell says those rates, and the 1,562,500 Bd FAIL is stated.

## Record rules
The same as every 14 Dec row (see the [Teensy bridge row](2026-12-14-can-uart-bridge-teensy.md#record-rules-the-same-for-every-14-dec-row)).
