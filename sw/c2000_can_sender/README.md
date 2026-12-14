# C2000 CAN sender (LAUNCHXL-F28379D): chosen frames for Chronium's `can_rx`

Firmware for the TI LaunchPad LAUNCHXL-F28379D. It sends a declared list of 24 standard CAN data frames, once per
`G` command, to Chronium running `sw/programs/can_rx.pasm`. The host tool is `sw/pemu/can_chosen.py`, the
declaration `test/board/declarations/DRAFT-can-chosen-c2000.md`. The firmware was written for this test and uses TI
C2000Ware driverlib.

- **Frames:** `frames.h`, generated from seed 20261214 by `python3 -m pemu.can_chosen header` (run from `sw/`; or
  `make frames`). There are 24 frames, with DLC 0 to 8 (each at least twice), distinct 11-bit IDs including 0x000 and
  0x7EF, and random or stuff-heavy data. `tests/test_can_chosen.py` checks that the file equals the generator's
  output.
- **CAN:** CAN-B on GPIO12 (TX) / GPIO17 (RX), through the on-board SN65HVD234 (U3) to connector **J12**, at
  500 kbit/s. The sample point is 80 % (200 MHz / 20 = 10 MHz quanta, 1 + 15 + 4). Automatic retransmission is on.
  A frame not acknowledged within 20 ms is given up and the run stops (`abort=k`). The gap after each acknowledged
  frame is fixed at 250 µs. Nothing is printed until the last frame has gone out.
- **Serial:** 115200 8N1, on SCI-A (GPIO42/43, the XDS100v2's virtual COM port) and also on SCI-B (GPIO18 TX on J1
  pin 4, GPIO19 RX on J1 pin 3), in case the Mac does not show the XDS100's UART. Commands are single characters:
  `L` lists the table, `G` sends it, `S` prints the error counters, `?` prints the banner.
- **Retransmissions show:** while each frame is pending, the firmware polls the transmit error counter (TEC; +8 per
  ACK error). It reports the maximum per frame and for the whole run. GO needs TEC 0 at the start and 0 throughout.

Sources for the board facts: SPRUI77C (LAUNCHXL-F28379D user guide, Rev 2.0 schematic). It shows U3 = SN65HVD234DR,
with D fed from GPIO12 through R43, R driving GPIO17 through R44, EN pulled up and RS pulled down (10 kΩ each), and
R34 = 120 Ω fitted across CANH/CANL. C2000Ware `device.h` (`_LAUNCHXL_F28379D`) gives CAN-B as GPIO12/17 and SCI-A
as GPIO42/43.

## Build (already done; the images are in `image/`)

```
cd sw/c2000_can_sender && make && make sha
```

This needs CCS 21.0.1's `ti-cgt-c2000_25.11.1.LTS` and C2000Ware 5.02.00.00 (both installed on the Mac; paths at the
top of the `Makefile`). The `.out` is stripped. `image/can_sender.hex` (Intel hex made from it) has the same bytes
whichever folder it is built in: SHA-256 `135affd1673ee8d6b1f37ab695881f645be6b8a11a3b00ad915016767fb23105`. The
`.out`'s own hash depends on the build folder, so the declaration pins the `.hex`.

## Flash (UniFlash, XDS100v2 on the LaunchPad's USB)

1. Set S1 to emulation boot: switch 3 (TRST) **up**. Only in this mode will the debug probe connect (SPRUI77C §5.3).
2. In UniFlash, choose device **TMS320F28379D** and connection **Texas Instruments XDS100v2 USB Debug Probe**, then
   Start. Load `image/can_sender.out` and click **Load Image**. (CPU1 only. Erase settings: the defaults, which erase
   the sectors the image uses.)
3. To run on its own: set S1 to **1 up, 2 up, 3 down** (boot from flash: SPRUI77C §4.1), then press reset **S3**.
4. Open the serial port at 115200: one line, `chronium-can-sender 1 seed=20261214 n=24 bitrate=500000 gap_us=250
   timeout_ms=20`. Type `L` to see the 24 frames. Don't type `G` before the real run: a `G` with nothing on the
   bus raises the TEC, and the run needs it at 0. If that happens, press S3.

## Wiring card

```
Basys 3 (Chronium)            SN65HVD230 module          LaunchPad J12 (on-board SN65HVD234)
JA7  (Chronium pin 4, TXD) -> CTX / D
JC3  (Chronium pin 11, RXD) <- CRX / R
JA6  (3.3 V)               -> 3V3
JA5  (GND)                 -> GND  ------------------------ GND
                              CANH ------------------------ CANH   (twist CANH/CANL, keep them short)
                              CANL ------------------------ CANL
```

- Check the J12 pin labels on the silkscreen (Rev 2.0 corrected the silkscreen; SPRUI77C §3). With the power off,
  the two CAN pins read 120 Ω to each other (R34) and the GND pin reads open to both.
- **Termination:** the LaunchPad has 120 Ω (R34), and most SN65HVD230 modules carry another 120 Ω. One at each end
  is correct: with the power off, measure about **60 Ω** between CANH and CANL with everything connected. 120 Ω means
  the module has none. That is fine for a short bench bus; write the measured value in `--note`.
- No other node on the bus: Chronium's ACK is the only one the C2000 can get.
- LaunchPad power: USB, jumpers JP1/JP2/JP3 fitted (configuration 1, not isolated, SPRUI77C §5.2). Its ground is then
  the Mac's USB ground, like the Basys 3's. Connect the J12 GND anyway.
- If the Mac shows no XDS100 serial port, use a 3.3 V USB-UART (e.g. the CP2102) on SCI-B instead: adapter TXD ->
  J1 pin 3 (GPIO19), adapter RXD <- J1 pin 4 (GPIO18), GND -> J3 pin 22 (GND). Pass its port
  with `--peer-port`.
