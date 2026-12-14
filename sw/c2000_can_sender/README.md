# C2000 CAN sender (LAUNCHXL-F28379D): chosen frames for Chronium's `can_rx`

Firmware for the TI LaunchPad LAUNCHXL-F28379D. It sends a declared list of 24 standard CAN data frames, once per
`G` command, to Chronium running `sw/programs/can_rx.pasm`. The host tool is `sw/pemu/can_chosen.py`, the
declaration `test/board/declarations/DRAFT-can-chosen-c2000.md`. The firmware was written for this test and uses TI
C2000Ware driverlib.

- **Frames:** `frames.h`, generated from seed 20261214 by `python3 -m pemu.can_chosen header` (run from `sw/`; or
  `make frames`). There are 24 frames, with DLC 0 to 8 (each at least twice), distinct 11-bit IDs including 0x000 and
  0x7EF, and random or stuff-heavy data. `tests/test_can_chosen.py` checks that the file equals the generator's
  output.
- **CAN:** CAN-A at logic level, no transceiver. CANTXA is GPIO4 (BoosterPack **J4 pin 36**), set to open-drain, and
  CANRXA is GPIO5 (**J4 pin 35**), with no pull-up. The on-board transceiver (U3, CAN-B, J12) is not used. 500 kbit/s. The sample point is 80 % (200 MHz / 20 = 10 MHz quanta, 1 + 15 + 4). Automatic retransmission is on.
  A frame not acknowledged within 20 ms is given up and the run stops (`abort=k`). The gap after each acknowledged
  frame is fixed at 250 µs. Nothing is printed until the last frame has gone out.
- **Serial:** 115200 8N1, on SCI-A (GPIO42/43, the XDS100v2's virtual COM port) and also on SCI-B (GPIO18 TX on J1
  pin 4, GPIO19 RX on J1 pin 3), in case the Mac does not show the XDS100's UART. Commands are single characters:
  `L` lists the table, `G` sends it, `S` prints the error counters, `?` prints the banner.
- **Retransmissions show:** while each frame is pending, the firmware polls the transmit error counter (TEC; +8 per
  ACK error). It reports the maximum per frame and for the whole run. GO needs TEC 0 at the start and 0 throughout.

Sources for the board facts: SPRUI77C (LAUNCHXL-F28379D user guide), Table 6, gives J4 pin 36 = GPIO4 and pin 35 =
GPIO5, J1 pin 1 = 3.3 V and J2 pin 20 = GND. C2000Ware `pin_map.h` lists `GPIO_4_CANTXA` and `GPIO_5_CANRXA`.
`device.h` (`_LAUNCHXL_F28379D`) gives SCI-A as GPIO42/43. The on-board U3 (SN65HVD234) sits on CAN-B GPIO12/17,
which this firmware leaves as inputs.

## Build (already done; the images are in `image/`)

```
cd sw/c2000_can_sender && make && make sha
```

This needs CCS 21.0.1's `ti-cgt-c2000_25.11.1.LTS` and C2000Ware 5.02.00.00 (both installed on the Mac; paths at the
top of the `Makefile`). The `.out` is stripped. `image/can_sender.hex` (Intel hex made from it) has the same bytes
whichever folder it is built in: SHA-256 `bff4926c7e3c3a43bb4a5da168b38c2b30a6f98a033038bbc7a3dfd6eaaf9e44`. The
`.out`'s own hash depends on the build folder, so the declaration pins the `.hex`.

## Flash (UniFlash, XDS100v2 on the LaunchPad's USB)

1. Set S1 to emulation boot: switch 3 (TRST) **up**. Only in this mode will the debug probe connect (SPRUI77C §5.3).
2. In UniFlash, choose device **TMS320F28379D** and connection **Texas Instruments XDS100v2 USB Debug Probe**, then
   Start. Load `image/can_sender.out` and click **Load Image**. (CPU1 only. Erase settings: the defaults, which erase
   the sectors the image uses.)
3. To run on its own: set S1 to **1 up, 2 up, 3 down** (boot from flash: SPRUI77C §4.1), then press reset **S3**.
4. Open the serial port at 115200: one line, `chronium-can-sender 2 cana-gpio4-od seed=20261214 n=24 bitrate=500000 gap_us=250
   timeout_ms=20`. Type `L` to see the 24 frames. Don't type `G` before the real run: a `G` with nothing on the
   bus raises the TEC, and the run needs it at 0. If that happens, press S3.

## Wiring card: one-wire logic-level bus (the 14 Dec CAN topology, 2.2 kΩ pull-up)

```
                 3.3 V (Basys 3 JA6)
                   |
                 [2.2 kΩ]  pull-up
                   |
 BUS  o------------+--------------+--------------+---------------+
                   |              |              |               |
               anode|          anode|             |               |
             1N5819 ▼        1N5819 ▼             |               |
          (stripe/cathode) (stripe/cathode)       |               |
                   |              |              |               |
     Basys 3 JA7 (Chronium   LaunchPad J4 pin 36  Basys 3 JC3     LaunchPad J4 pin 35
     pin 4, TXD, push-pull)  (GPIO4 CANTXA, OD)   (Chronium RXD)  (GPIO5 CANRXA)

 GND: Basys 3 JA5 ---- LaunchPad J2 pin 20 (GND)
```

- **Diodes:** the cathode (the end with the stripe) goes to the TX pin and the anode to the bus, one diode per TX. A TX
  pulls the bus low through its diode. Released, it lets the pull-up take the bus high. (14 Dec found a reversed
  diode twice: check the stripes.)
- **Pull-up:** 2.2 kΩ from the bus to 3.3 V on the Basys 3 (JA6). Only one pull-up: do not also pull up at the
  LaunchPad. 14 Dec used 4.7 kΩ. The stronger 2.2 kΩ makes the recessive (rising) edge about twice as fast, and draws
  about 1.5 mA through a diode while a TX is low. The bus low level is about 0.2-0.3 V (Schottky drop), well under
  both chips' 0.8 V input-low limit.
- **Bit-timing check:** at 500 kbit/s a bit lasts 2 µs. Chronium samples at 74 % (1.48 µs) and the C2000 at 80 %
  (1.6 µs). Both resynchronize only on falling (dominant) edges, which a TX drives hard through its diode. The slow
  edge is the rising one: about 0.84 x R x C to reach 2.0 V. With 2.2 kΩ and a generous 300 pF (two 1N5819
  junctions, two pins, breadboard wires) that is about 0.55 µs, or 4.7 kΩ: 1.2 µs. The dry run puts this edge in the
  model (`--dry-rise-ns`): GO at 550, 1200 and 1400 ns; NO-GO from 1600 ns (later than Chronium's sample point).
  So 2.2 kΩ leaves about 2.7x margin. 1 kΩ is not needed: it would raise the sink current to 3.3 mA per TX for
  margin we don't use.
- **Static check before the run** (as on 14 Dec): with power on and both sides idle, the bus reads about 3.3 V. With
  Chronium's JA7 driven low, JC3 reads 0.
- No other node on the bus. Leave LaunchPad J12 (the on-board transceiver) unconnected.
- LaunchPad power: USB, jumpers JP1/JP2/JP3 fitted (configuration 1, not isolated, SPRUI77C §5.2). Its ground is then
  the Mac's USB ground, like the Basys 3's. Connect the GND wire anyway.
- If the Mac shows no XDS100 serial port, use a 3.3 V USB-UART (e.g. the CP2102) on SCI-B instead: adapter TXD ->
  J1 pin 3 (GPIO19), adapter RXD <- J1 pin 4 (GPIO18), GND -> J3 pin 22 (GND). Pass its port with `--peer-port`.
- Off-spec, as on 14 Dec: there is no differential physical layer and no transceiver, which is outside ISO 11898-2.
  It is a bench bus for logic, not a CAN network.
