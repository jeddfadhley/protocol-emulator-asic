# Round 6 data hunt: real captures beyond sigrok-dumps and the official IRDB (2026-12-05)

Owner-approved hunt for more REAL training / selection data (exception to round 5's stop rule; the final locked run by 13 Dec stays; FRESH-TEST, FRESH-IR and FRESH4 are untouched: no file here is in a FRESH directory, and none was read by the locked code).
Code: `captures.py` (readers), `r6data.py` (sources, labels, counts), `r6_files.json` (every used file: repository, commit, path, SHA-256), tests in `sw/tests/test_nn.py` (`test_capture_readers`, `test_capture_chip_recordings`).

## How the data was handled
- Every file was downloaded at a pinned commit (raw file URLs, curl) into its own new directory `build/nn/r6_data/OWNER__REPO/` and read only by our own parsers (`python3 -I` / `-s -E`, zip / text / binary parsing). Nothing from a download was executed, imported or built.
- `python3 -s -E -m pemu.nn.r6data fetch` re-downloads exactly the used files and checks each SHA-256; `... counts` recomputes the table below.

## Readers (captures.py)
| format | reference | check |
|---|---|---|
| sigrok `.sr` | as sigrok_dumps.py (unitsize 3/5/6/7 widened) | existing tests |
| DSView `.dsl` (DSLogic; libsigrok fork) | zip: ini `header` + `L-<probe>/<block>` bit-packed samples | bit order LSB first: the other order breaks runs at byte boundaries on the real files; synthetic test |
| VCD | IEEE 1364 §18 (scalar wires, `$timescale`) | synthetic test |
| CSV timing exports | Saleae Logic 1 / Logic 2 (incl. ISO timestamps), DSView, sigrok CSV (per-sample, samplerate comment) | synthetic test; Logic 2 CSV = .sal (below) |
| Saleae binary export v0 / v1 | Saleae support articles "Binary Export Format - Logic 2" (+ 2025 update) | synthetic test; equals cap1.sal exactly |
| Saleae Logic 2 `.sal` (member versions 1-4) | nemanjan00/sigrok2sal `SAL_FORMAT.md` (MIT, reverse-engineered: zip, `<SALEAE>` type 100, chunks of varint run lengths); the version-1 chunk framing and seek index read from Saleae's own test capture (saleae/logic2-automation `cap1.sal`, Apache-2.0) against its CSV / binary exports | exact edge-for-edge agreement with the author's own CSV export on cap1 (v1, 1,851 edges), 11 nandgate/EventOS captures (v3) and ucandevices/open-sent-c (v3, 39,040 edges); every v1 seek entry must agree with the decoded stream; all 59 Async Serial lines in v4 files idle high, and of 53 in v1 files the 7 that idle low are exactly those whose analyzer has "Signal inversion" set; synthetic v1 / v3 test |
| Saleae Logic 1 `.logicdata` | none found (no documented or openly licensed description) | not read |

## Labels (conservative; r6data.py, per source)
From the capture's own protocol analyzers (Logic 2 `.sal` meta.json: Async Serial -> NRZ; I2C / SPI / PS/2 -> BUS pair, the clock wire alone PERIODIC as for sigrok-dumps; SPI Enable -> negative) or from channel names stated in the capture / README (probe tables, pin maps). Negatives (UNKNOWN; PERIODIC also right when the windows are mostly degenerate): parallel data / address lines, strobes / handshakes, chip selects, IRQ / reset, GPIO / LED / button lines, keyboard-matrix lines, power-state lines. Left out: custom or unknown analyzers, USB, unnamed channels whose role is not stated, protocols outside the families (Morse, DCC, AM2302, OOK, I3C, custom one-wire buses), wires whose median interval is under 6 clocks at 50 MHz, duplicate files (by content; also against sigrok-dumps 0ad1347).

## Catalogue
Wires = labelled wires with >= 16 runs (as round 5); win = chip windows at N_MIN 48 (CLKDIV auto, gap-cut), at most 20 per wire (K_TRAIN). A BUS pair counts once (its data wire; its clock adds one PERIODIC wire in training, as round 5). Every source is a new directory under `build/nn/r6_data/`, so a split by source is possible.

| source | repository @ commit | licence | directory (build/nn/r6_data/) | files | NRZ w / win | BUS w / win | PULSE w / win | PERIODIC w / win | PWMBIT w / win | UNKNOWN w / win | labels from |
|---|---|---|---|---|---|---|---|---|---|---|---|
| brlumen | brlumen/sigrok-dumps @ 172f4f6 | public domain (sigrok-dumps, unmerged) | brlumen__sigrok-dumps | 2 | 4 / 1 |  |  |  |  |  | README: LMX9838 UART command interface, 921600 8n1, probes TX / RX |
| adrian-stanea | Adrian-Stanea/sigrok-dumps @ 7fc86b2 (spi), c99413b (i2c) | public domain (sigrok-dumps, unmerged) | Adrian-Stanea__sigrok-dumps | 6 |  | 6 / 15 |  |  |  | 4 / 0 | READMEs: sigrok-cli -C 0=cs,1=mosi,2=miso,3=clk (SPI) / 5=sda,6=scl (I2C) |
| enkiusz | enkiusz/sigrok-dumps @ 6c1c2cc | public domain (sigrok-dumps, unmerged) | enkiusz__sigrok-dumps | 3 |  |  | 3 / 29 |  |  |  | pull request #48 'ir_samsung32: Add CIR signal dumps for a Samsung remote' (pulse-distance code); the one probe with traffic |
| kamocat | kamocat/sigrok-dumps @ 3c488ca (biss), 12d1a18 (ps2) | public domain (sigrok-dumps, unmerged) | kamocat__sigrok-dumps | 5 |  | 5 / 42 |  |  |  |  | biss/README (MA clock, SLO data; the 5 and 10 MHz captures are too fast and left out); ps2 mouse probe names |
| jgressmann | jgressmann/sigrok-dumps @ 372c9c7 | public domain (sigrok-dumps, unmerged) | jgressmann__sigrok-dumps | 11 |  |  | 11 / 201 |  |  |  | sent/README: SENT channel captures (SENT is PULSE, as sigrok-dumps sent/) |
| ghecko | ghecko/sigrok-dumps @ 4913bd0 | public domain (sigrok-dumps, unmerged) | ghecko__sigrok-dumps | 1 |  |  |  |  |  | 1 / 17 | pull request #38 'TPM transactions over SPI'; probe names |
| gigahawk | Gigahawk/sigrok-dumps @ 63542fd | public domain (sigrok-dumps, unmerged) | Gigahawk__sigrok-dumps | 1 |  | 1 / 20 |  |  |  |  | probe names (SDEP over SPI) |
| lrademacher | lrademacher/sigrok-dumps @ 26d9454 | public domain (sigrok-dumps, unmerged) | lrademacher__sigrok-dumps | 1 |  |  |  | 6 / 0 |  |  | pwm/motor_pwm/README: three-phase inverter PWM, captured with a Logic16 clone |
| loeriver | loeriver/sigrok-dumps @ 476caaa | public domain (sigrok-dumps, unmerged) | loeriver__sigrok-dumps | 6 |  | 6 / 67 |  |  |  |  | READMEs: probe 0 = SCL, 1 = SDA |
| scottapotamas | Scottapotamas/embedded-wireless-latency-eval @ a4c16a1 | MIT | Scottapotamas__embedded-wireless-latency-eval | 31 | 35 / 680 |  |  |  |  | 31 / 393 | README: Logic 8 captures of trigger / complete GPIO (Channel 0 / 1) and the radios' UART / SPI; analyzers in each .sal |
| usb4vc | dekuNukem/USB4VC @ 2e21505 | MIT | dekuNukem__USB4VC | 40 | 8 / 33 | 32 / 380 |  |  |  | 13 / 151 | analyzers in each .sal (PS/2, Async Serial, SPI); keyboard-matrix lines named ROW*/COL*/KB_EN |
| levoit | tuct/levoit @ 1bccef8 | MIT | tuct__levoit | 9 | 16 / 120 |  |  |  |  |  | README (ESP32 <-> MCU UART); Async Serial analyzers in the .sal |
| eventos | nandgate/EventOS @ 18f2293 | 0BSD | nandgate__EventOS | 6 |  |  |  |  |  | 13 / 52 | readme.md: RTOS examples toggling LEDs / reading buttons, captured on GPIO (Morse left out) |
| gustavomurta | Gustavomurta/Arduino_Mega_Programmer @ 3001f19 | MIT | Gustavomurta__Arduino_Mega_Programmer | 7 | 3 / 60 |  |  |  |  | 30 / 575 | channel names (ROM address / -OE / -CE lines of a ROM reader); Async Serial analyzers |
| ti-usbpd | TexasInstruments/usb-pd @ f0e3dd8 | BSD-3-Clause | TexasInstruments__usb-pd | 3 |  | 3 / 59 |  |  |  | 1 / 5 | README: I2C host interface + I2C interrupt line; I2C analyzers |
| therealdreg | therealdreg/hardware_hacking_es @ 2cb52df | MIT | therealdreg__hardware_hacking_es | 4 | 1 / 18 | 3 / 58 |  |  |  | 3 / 26 | SPI / Async Serial analyzers (SPI flash, router UART) |
| hutscape | hutscape/hutscape.github.io @ 41a63a5 | MIT | hutscape__hutscape.github.io | 4 |  | 1 / 5 |  |  | 3 / 60 | 1 / 20 | tutorials 'neopixel-ws2812' / 'pico-neopixel': WS2812 data line (named in the capture); LoRa SPI analyzer |
| bm13xx | GPTechinno/bm13xx-hla @ 50c4ea7 | MIT | GPTechinno__bm13xx-hla | 1 | 1 / 0 |  |  |  |  |  | Async Serial analyzer |
| mdfu | MicrochipTech/mdfu-saleae-analyzers @ c32db12 | Apache-2.0 | MicrochipTech__mdfu-saleae-analyzers | 3 | 4 / 22 | 1 / 20 |  |  |  |  | I2C / Async Serial analyzers |
| iolink | HBM/saleae-hla-io-link @ 5a4f802 | MIT | HBM__saleae-hla-io-link | 1 | 1 / 19 |  |  |  |  |  | README: IO-Link C/Q line decoded with an Async Serial analyzer |
| soypat | soypat/saleae @ 72cbd6e | MIT | soypat__saleae | 1 |  |  |  |  |  | 1 / 20 | SPI analyzer; SX1278 RST / DIO0 named |
| fw-reference | dfvalen0223/fw-reference @ de194d4 | MIT | dfvalen0223__fw-reference | 3 | 2 / 4 | 4 / 80 |  |  |  | 4 / 80 | docs/captures/README: real two-node bench; SPI / Async Serial analyzers |
| flipper-spi | jamisonderek/flipper-zero-tutorials @ 2aeac91 | MIT | jamisonderek__flipper-zero-tutorials | 1 |  | 1 / 19 |  |  |  | 1 / 17 | gpio/spi_demo/README: W25Q32 read; SPI analyzer |
| rc-light | laneboysrc/rc-light-controller @ cfa31d3 | MIT | laneboysrc__rc-light-controller | 1 | 1 / 20 |  |  | 4 / 60 |  |  | i-BUS Async Serial analyzer; RC receiver servo outputs Steering / Throttle / Aux (1-2 ms / 20 ms pulses) |
| caesium | markwatson/caesium @ ee982bd | MIT | markwatson__caesium | 1 |  |  |  | 1 / 3 |  |  | data/README: channel 0 = 1 Hz 50 us validation pulse, 1 = GPS PPS |
| wheelwriter | tofergregg/IBM-Wheelwriter-Hack @ bdc69e7 | MIT | tofergregg__IBM-Wheelwriter-Hack | 94 | 94 / 84 |  |  |  |  |  | README: the bus idles high, no clock, a 0 start pulse then 9 bits LSB first at 5.34 us (asynchronous serial); Logic exports of channel 7 |
| edf | peacefighter1996/Real-Time-Systems-Logic-Analyzer-Data-Analysis @ cae4c67 | MIT | peacefighter1996__Real-Time-Systems-Logic-Analyzer-Data-Analysis | 24 |  |  |  |  |  | 61 / 613 | repository: logic-analyser traces of EDF task activity on GPIO |
| ble-sync | MariusGassmann/ble-time-sync-thesis @ 738f93b | MIT | MariusGassmann__ble-time-sync-thesis | 4 |  |  |  |  |  | 8 / 54 | README: GPIO toggling / simultaneous GPIO button events captured with a logic analyser |
| 74hc595 | Leandruvisk/esp32_idf_74hc595 (+ read_ / write_74HC595_spi_espidf: one identical file) @ 49a7591, 5fbb4e0 | MIT | Leandruvisk__esp32_idf_74hc595, Leandruvisk__read_74HC595_spi_espidf | 3 |  | 3 / 24 |  |  |  | 1 / 13 | channel names: 74HC595 SER (data), CLK / SCK (shift clock), RCK (latch) |
| dutchmate | leonahi/DUTchMate @ 81a3fe8 | MIT | leonahi__DUTchMate | 8 | 15 / 57 |  |  |  |  |  | README: UART logs; channels PICO1_TX / PICO1_RX |
| serialtap | tfindlay-au/SerialTap @ 7c4703e | CERN-OHL-P-2.0 | tfindlay-au__SerialTap | 2 | 2 / 7 |  |  |  |  |  | README: the appliance UART; bench/captures/uart-* |
| open-sent | ucandevices/open-sent-c @ 06086e1 | MIT | ucandevices__open-sent-c | 1 |  |  | 1 / 20 |  |  |  | repository: SENT decoder; the one channel with traffic |
| synwit | Synwit-Co-Ltd/Scripts @ 200eb12 | Apache-2.0 | Synwit-Co-Ltd__Scripts | 1 |  |  |  | 2 / 40 |  |  | directory pwm_width, file 'DSLogic PWM.csv' |
| rusty-meter | markusdd/rusty_meter @ 6bd6b78 | MIT | markusdd__rusty_meter | 1 | 1 / 17 |  |  |  |  |  | data/victor_serial/raw_tx_data.vcd: the Victor meter's serial TX |
| oma68k | Lintaroh/OMA68k @ 077acb0 | MIT | Lintaroh__OMA68k | 7 |  |  |  |  |  | 59 / 77 | channel names: 68000 / YM2203 data, address, strobe and handshake lines (CPU clock left out) |
| scsi-pce | dshadoff/pcengine_scsi_sigrok_protocol_decoder + pcfx-devel/pcfx_scsi_sigrok_protocol_decoder @ b8f370f, 61291a2 | MIT | dshadoff__pcengine_scsi_sigrok_protocol_decoder, pcfx-devel__pcfx_scsi_sigrok_protocol_decoder | 22 |  |  |  |  |  | 232 / 2221 | READMEs: SCSI bus of the PC Engine / PC-FX CD-ROM; DSLogic probe names (one group: same project family) |
| pic-icsp | peterfillmore/sigrok-decoders @ ff8363c | MIT | peterfillmore__sigrok-decoders | 2 |  | 2 / 40 |  |  |  |  | PIC12F629 ICSP: PGC (clock) / PGD (data) |
| batteryless | amjadmajid/Distributed-Batteryless-Microphone @ 36f1578 | MIT | amjadmajid__Distributed-Batteryless-Microphone | 14 |  |  |  |  |  | 100 / 0 | logic-analyser traces of intermittently powered nodes' on / off state |
| dp3364s | amonbenson/dp3364s-driver @ 9d1488f | MIT | amonbenson__dp3364s-driver | 1 |  |  |  |  |  | 7 / 130 | README: LED-matrix panel lines (latch, output enable, colour data, row address); CLK left out |
| **total (39 sources, 365 files)** | | | | 365 | **188 / 1142** | **68 / 829** | **15 / 250** | **13 / 103** | **3 / 60** | **571 / 4464** | |

Totals: 858 wires (571 negative), 6848 chip windows, from 39 sources (36 with at least one chip window); 39 independent authors or organisations (9 sigrok-dumps fork authors, 30 GitHub repositories; scsi-pce and 74hc595 each group two repositories of one project). Phase 2 threshold (>= ~300 wires from >= 15 sources) is met.

Weak families: no new MANCH or ONEWIRE wire was found (the only ONEWIRE capture found, EmbLinkOs/EmbSIM ds18b20, is a copy of a sigrok-dumps file); PWMBIT gains 3 WS2812 wires (hutscape), PULSE 15 (SENT, Samsung IR). Negatives are dominated by scsi-pce (232 wires) and batteryless (100 wires, no chip window: on/off states change too rarely). Some labelled wires give no chip window (short bursts below N_MIN between 65,536-tick gaps): brlumen, lrademacher, bm13xx, batteryless, and most wheelwriter wires (94 wires, 84 windows).

Licences: MIT (most), 0BSD (nandgate/EventOS), Apache-2.0 (Synwit, MicrochipTech), BSD-3-Clause (TexasInstruments), CERN-OHL-P-2.0 (tfindlay-au/SerialTap, permissive). The 9 sigrok-dumps forks are open, unmerged pull requests / branches to a repository whose README releases dumps into the public domain; their dedication is by submission, not by a licence file in the fork (stated; they can be dropped as one group).

## Searched and not used
- EmbLinkOs/EmbSIM (Apache-2.0): every .sr file is byte-identical to a sigrok-dumps 0ad1347 file.
- Jaybee-/sigrok-dumps-1 (PD): its ps2 mouse capture is byte-identical to kamocat's.
- Leandruvisk/write_74HC595_spi_espidf (MIT): identical to read_74HC595_spi_espidf.
- nickma82/freezer-esp32-implant (MIT): README: raw captures may contain device IDs and are 'never published'.
- Cirromulus/HK-OneWire-Analyzer (MIT): custom Harman Kardon / B&O one-wire bus: no family.
- Erriez/ErriezOregonTHN128 (MIT): 433 MHz receiver output (OOK, noise between frames): OTHER.
- gastmaier/sigrok-dumps i3c (PD): I3C: SCL up to 12.5 MHz, too fast; no family.
- ZIMO-Elektronik, enkiusz avclan, stapelberg scs, fredilarsen / jcallano pjon, jsolla cec, hansfbaier adat, Sebbb 433 MHz (PD): protocols outside the families (OTHER).
- antonblanchard lpc, I-CAN-hack/flexray-analyzer, robbederks/q8_flexray_dumps: too fast for record.pasm.
- Krakonos / waveletboy i2s, harper23 sdcard, BenGardiner seven_segment (PD): new files in round-3 FRESH-TEST directories (locked).
- Harvie caliper, morri-od spdif, ginkgm udmx (PD): copies / re-saves of files already in sigrok-dumps.
- DCHHV/dchhv.github.io, hashgrem (MIT): CTF challenge captures (provenance unknown).
- saleae/logic2-automation (Apache-2.0): Saleae's test captures (simulated device); used only to check the .sal reader.
- gin66/FastAccelStepper (MIT): generated fixtures (make_fixtures.py).
- ruleechen/home-smart, saleae/extension-gyro-L3G4200D, benchuk/SmartHomeDIY, FutureJames, sully81, ewfuentes SDIO, xyphro I3C: channel roles or protocol not stated / custom.
- MooglyGuy/unsp, paulvelzeboer/alfa145-kwp71-esp32, ucandevices/SENTToUSB: decoded exports only (no edges).
- .logicdata (Logic 1): luigidifraia, iwanders/OBD9141, mcauser/micropython-ys-irtm, shuckc/pytexalarm, amjadmajid, damienmaguire, madGambol, ...: no documented format.
- Search: GitHub code search (sigrok / Saleae CSV and VCD headers, `digital.csv`, `.sal` / `.logicdata` mentions), repository search (logic analyser / Saleae / sigrok / PulseView captures), trees of ~550 permissively licensed candidate repositories, all 64 forks of sigrokproject/sigrok-dumps (every branch) and its 53 pull requests. Repositories without a licence (most hits) were not used.
