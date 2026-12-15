# Amendment 1 to the 14 Dec declarations: two second judges (written before any run, 12 Dec 2026)

This amendment adds two independent second judges to the 14 Dec rows. It adds judges only. Approved by the owner on the night of 12 Dec 2026 and pushed before any 14 Dec run. It sits next to the declarations of commit `27514b1f` and does not edit them.

## What this amendment does not change

- Every row's command, GO rule, peer image, wiring, bitstream, table-cell rule and record rules stay exactly as declared in `27514b1f`.
- The order of play in [2026-12-14-matrix.md](2026-12-14-matrix.md) stays the same. The second judges work inside a row's slot.
- A second judge cannot change a primary verdict. GO stays GO and NO-GO stays NO-GO, whatever a second judge reads.
- A second judge earns no rerun. The primary is never run again to give a second judge another try. If a rerun happens under the existing record rules, the second judges read it too, labelled as that rerun.
- A fault in a second judge's own wiring is not a harness fault. If a NO-GO is later traced to a second judge's tap, it is a FAIL under the existing rules ("a wiring mistake found afterwards").

## Outcomes, the same for both judges

Each second judge gives exactly one outcome per row it covers. Every outcome is published next to the row's primary verdict in the row's results, including the bad ones.

| Outcome | Meaning |
|---|---|
| **Agrees** | At least one complete unit (frame, byte, transaction) was compared, and every compared unit equals the primary judge's. |
| **Disagrees** | Any compared unit differs, is missing, or is extra, or the judge's decoder flags an error on a unit inside its window. The differing units are listed. |
| **Could not decode** | The instrument has no decoder for the protocol, or it did not lock at the declared settings. |
| **Not captured** | The judge was set up but recorded nothing from the run, e.g. the scope did not trigger. |
| **Not comparable** | The primary witness does not hold the data at the level the judge decodes. |
| **Not taken** | The owner skipped the judge, e.g. for time. |

A disagreement does not move a table cell. If the cell moves on a GO, the disagreement is named in the write-up's Limits and in the verification docs. An "agrees" may be cited as "a second, independent decoder agreed".

## Judge 1: the university scope's serial decoder

**Instrument.** The university's oscilloscope with its logic pod and serial-bus decode option. The model is not known yet. At the start of the session, before any row, the owner photographs the model label, the firmware version screen and the decode menu's protocol list. That photo decides which rows the scope can judge. A protocol not on the list is "could not decode" for that row.

**Independence.** The scope is not connected to the Mac and runs its own decoder. A person reads its decode from a photo or an exported table. It shares only the probed wires with the primary judge.

**Capture.** The pod is clipped and a single capture is armed before the row's command starts. The scope is not re-armed during the run. It holds one window, not the whole run.

**Evidence.** A photo of the decode screen with the decode settings visible. The decode table exported to a USB stick, if the scope offers export. Both are SHA-256 hashed when copied off and published with the row's witness. A photo-only reading is labelled "photo only".

**Settings.** The settings below are the only ones that count. If the scope decoded with another setting, the same capture may be re-decoded at the declared setting. A decode at any other setting is published as such but is not a second-judge reading.

**Window rule.** Only units fully inside the captured window are compared. Units cut by either edge are ignored. The first complete decoded unit is aligned to the first equal unit in the primary witness. Every later decoded unit must then equal the next primary unit, with no gap and no extra. The result states how many units were compared.

| Order | Row | Scope judge? | Lines and declared settings | Agreement means |
|---|---|---|---|---|
| 1 | SWD, STM32 | Only if SWD is in the decode list (likely not) | D0 SWCLK (PA14), D1 SWDIO (PA13) | Every decoded request, ACK and data word equals the transaction at the aligned place in `run.json`. |
| 2 | JTAG, STM32 | Only if JTAG is in the decode list (likely not) | D0 TCK, D1 TMS, D2 TDI, D3 TDO | Every decoded IR and DR shift equals the one in `run.json`; the IDCODE shift carries the same value. |
| 3 | CAN transmit | Yes, if CAN is listed | D0 on transceiver A's R/RXD (the JC3 wire), preferred, or JA7. CAN, 500 kbit/s, sample point 75 % or the scope's default | Every decoded frame has the same ID, DLC and data as the aligned frame in `result.frames`. On R/RXD the ACK slot must match `result.sent[].acked`. On JA7 the ACK slot is recessive by design and is not compared. |
| 4 | CAN → UART bridge, run A | Yes, if CAN and UART are listed | D0 on JC3 (CAN RXD): CAN, 500 kbit/s. D1 on JB8: UART 1,562,500 Bd, 8N1, idle high, LSB first | CAN: every decoded frame (standard or extended ID, DLC, data) equals the aligned good record in the witness. UART: the exported bytes, parsed into records by `can_bridge.py` at `d403b1cf` (the parser run B uses), equal the aligned readback records. Without an export, the UART half is "photo only". |
| 5 | CAN receive, chosen frames | No: the row is not run | none | none |
| 6 | PS/2, Blue Pill emulator | Only if PS/2 is listed (likely not) | D0 CLK (PB6/JA4), D1 DATA (PB7/JA3) | Every decoded byte, either direction, equals the aligned frame the tool recorded in `run.json`. |
| 7 | PS/2 via the Basys 3 HID bridge | No | none | none |
| 8 | SPI, Chronium controller | Yes, if SPI is listed | D0 SCK (JA1), D1 MOSI (JA2), D2 MISO (JA3), D3 CS (JA4). Mode 0, 8 bit, MSB first, CS active low | Every decoded MOSI byte equals the aligned seeded byte in the witness. Every MISO byte equals the Pico's `~i` reply at the same place. The pod's sample rate is recorded, since 3.125 MHz needs a fast one. |
| 9 | SPI, Chronium device | Yes, if SPI is listed | D0 SCK (GP18), D1 MOSI (GP19), D2 MISO (GP16), D3 CS (GP17). Same settings as row 8 | MOSI equals 0x00..0xFF at the aligned place. MISO equals the page the Pico printed in the witness. |
| 10 | SWD, RP2040 (conditional) | No | none | none |

The comparison is done after the session against the primary witness, and its working is published with the outcome.

## Judge 2: a Teensy 4.0 as a second CAN receiver (row 3, CAN transmit, only)

**Why a second receiver.** In row 3 the Blue Pill's bxCAN both ACKs and logs, so one controller and one firmware decide what was received. The Teensy's FlexCAN is a different maker's controller, NXP rather than ST, with a different library. It also has its own log path, its own USB serial port, not the debugprobe UART.

**No third transceiver.** The kit has two SN65HVD230 boards, A for Chronium and B for the Blue Pill. A normal third node would need a third transceiver. The Teensy only listens, so it needs only a logic-level copy of the bus. Transceiver B's R output already is that copy, at 3.3 V. The Teensy therefore taps B's R output:

| From | To | Why |
|---|---|---|
| Transceiver B R/RXD, the same net as the Blue Pill's PA11 | Teensy pin 0 (CAN2 RX) | Receive only. A 3.3 V CMOS input with the library's keeper pad setting, so it barely loads B's R output. |
| Teensy GND | Blue Pill GND | Common reference. |
| Teensy pin 1 (CAN2 TX) | nothing | Nothing from the Teensy reaches CANH, CANL or a transceiver's D input. It cannot drive the bus, ACK a frame or send an error flag. |

The Teensy is powered from its USB before the pin 0 wire goes on, and that wire comes off before its USB is unplugged. An unpowered Teensy could otherwise load B's R output through its input protection diode.

Three guards stop the Teensy from changing the bus. Pin 1 is not wired. The controller runs in listen-only mode (FlexCAN `CTRL1.LOM`). The firmware's transmit code is removed.

This option was chosen over borrowing a third transceiver. A third transceiver would add a node on CANH/CANL, and its D input would have to be held recessive by wiring. A tap on B's R adds nothing to the bus. One limit follows: the Teensy reads through transceiver B's receiver, so it is not independent of transceiver B. It is independent of the Blue Pill's controller, firmware and log path. The Teensy is not used in any other row.

**Firmware.** The FlexCAN_T4 library is the copy bundled with Teensyduino, core `teensy:avr` 1.62.0 (MIT licence, `FlexCAN_T4.tpp` SHA-256 `e2653a7dfcecc65719653398c0d26deda98951b82e08e5e7fa485a73d8e5d0ac`). The sketch is its example `CAN2.0_example_FIFO_with_interrupts.ino` (stock file SHA-256 `147d1686bd83fbf5112f374368410f41e48eb9c11c7984e9acb7510304b7e702`). Three changes were made from stock. This is the whole change, with the hunk headers shortened:

```diff
-FlexCAN_T4<CAN1, RX_SIZE_256, TX_SIZE_16> Can0;
+FlexCAN_T4<CAN2, RX_SIZE_256, TX_SIZE_16> Can0;
@@
-  Can0.setBaudRate(1000000);
+  Can0.setBaudRate(500000, LISTEN_ONLY);
@@ void loop() {
   Can0.events();
 
-  static uint32_t timeout = millis();
-  if ( millis() - timeout > 200 ) {
-    CAN_message_t msg;
-    msg.id = random(0x1,0x7FE);
-    for ( uint8_t i = 0; i < 8; i++ ) msg.buf[i] = i + 1;
-    Can0.write(msg);
-    timeout = millis();
-  }
```

1. `CAN2` is used because CAN1's RX pin 23 is the audio shield's MCLK. CAN2 is TX pin 1 and RX pin 0 (`FlexCAN_T4.tpp`, `setTX`/`setRX`, pads `GPIO_AD_B0_02`/`_03`). A smoke test on 12 Dec confirmed these pins.
2. 500 kbit/s is row 3's rate. `LISTEN_ONLY` is the library's own argument: `setBaudRate` sets `FLEXCAN_CTRL_LOM` (`FlexCAN_T4.tpp:551-555`), so the controller never transmits, ACKs or sends error flags.
3. The example's periodic random-ID transmit is removed, so the judge never queues a frame.

Everything else is stock. That includes the receive callback that prints each frame as `MB … OVERRUN: … LEN: … EXT: … TS: … ID: <hex> Buffer: <hex bytes>`, and the stock `pinMode(6, OUTPUT); digitalWrite(6, LOW)`. Acceptance filters stay at the library's FIFO defaults, with all masks 0, which accepts every ID.

Built on 12 Dec 2026 with arduino-cli 1.6.0 and the Teensyduino 1.62.0 toolchain (teensy-compile 15.2.1). The FQBN is `teensy:avr:teensy40:usb=serial,speed=600,opt=o2std,keys=en-us`, the menu defaults written out. The build ran in a clean environment, as for the other peer images. Pinned files:

| File | SHA-256 |
|---|---|
| `can2_listen.ino.hex`, the image flashed | `cef82da03b4aa394547aef800067f080a1dddaef3363d74c06489231f7f18a49` |
| `can2_listen.ino`, the sketch | `4e05e5e57ffd49559f6e48a0562bf480ffa14af7a6603c4accde2a308c39eea4` |
| `can2_listen.ino.elf`, same build | `7fce0fdb25ac76c1bce41bf81e5ab516d246567cb30028e29d262f68c3452f76` |

A second build in another folder gave the same `.hex`. The `.elf` differs only by build paths.

**Evidence.** The Mac logs the Teensy's USB serial port from just before row 3's command until about 1.5 s after it ends. Each line is stamped with the time in UTC. The log is SHA-256 hashed when it closes and published with the row's witness.

**Agreement.** "Agrees" means every frame the primary judge counted, the frames in `result.peer_logged`, appears in the Teensy log with the same ID, DLC (`LEN`) and data, as a standard frame. The log must also have no frame with one of our IDs that the primary did not count, and no `OVERRUN: 1` line. The result also states whether the Teensy saw all 20 sent frames (`result.frames`) and in the same order. Otherwise the outcomes table applies. For example, a Teensy log with nothing in it is "not captured" only if its own wiring or port was at fault and that is shown. Otherwise it is "disagrees".

## Not part of this amendment

Thursday's (17 Dec) rows have not been declared yet. Their second judges will be declared with them.
