# Round 7 data hunt: real captures for the weak families (2026-12-06)

A data hunt only: no model was trained or evaluated, and nothing here decides round 7 (its rules are declared before any training). Aimed at the weak families of round 6: MANCH and ONEWIRE (no new real wire in round 6), PWMBIT (3), PERIODIC (thin), and negatives from sources other than scsi-pce / batteryless. FRESH-TEST, FRESH-IR and FRESH4 are untouched: no file here is in a FRESH directory, no locked file was opened, and every used file was checked by SHA-256 against round3_fresh_files.txt / round4_fresh4_files.txt (no match).
Code: `captures.py` (readers; new: Digilent WaveForms CSV, ALIENTEK `.atkdl`), `r7data.py` (sources, labels, duplicate rule, counts, fetch), `r7_files.json` (every used file: repository, commit, path, SHA-256, size, Git LFS flag), tests in `sw/tests/test_nn.py` (`test_capture_readers_r7`, `test_r7_labels`).

## How the data was handled
- Every file was downloaded at a pinned commit (raw file URLs, curl; Git LFS objects from media.githubusercontent.com at the same commit) into its own new directory `build/nn/r7_data/OWNER__REPO/`, and read only by our own parsers (`python3 -I` / `-s -E`). Nothing from a download was executed, imported or built. Repository trees were listed with blob-less, depth-1 git clones (`build/nn/r7_scan/`, no file contents).
- `python3 -s -E -m pemu.nn.r7data fetch` re-downloads exactly the used files and checks each SHA-256; `... counts` recomputes the table below.

## Readers (captures.py)
| format | reference | check |
|---|---|---|
| Digilent WaveForms CSV (`#` comment header, `Time (s),DIO 1,DIO 0`) | the files themselves (comment lines now skipped like sigrok's `;`) | synthetic test |
| ALIENTEK ATK-Logic `.atkdl` (DL16 Plus) | MichaelMIL/alientek-dl16 docs/protocol.md section 9 (MIT, worked out from the vendor's samples): zip, `channel.ini` (SamplingFrequency in kHz), `<ch>/channel.ini` (name, sample count), blocks `<ch>/0-<k>.bin` of 8 Mi samples LSB first, edge-free blocks left out | synthetic test (incl. a left-out block); the vendor samples decode to the signals their README states (UART 8.7 us bits, WS2812 0.3 / 0.9 us, USB PD 1.6 / 3.3 us) |
| all round-6 formats | R6_DATA.md | unchanged |

## Labels (as R6_DATA.md; r7data.py, per source)
Same rules as round 6: the capture's own analyzers (Async Serial -> NRZ; I2C / SPI / PS/2 -> BUS pair, the clock alone PERIODIC in training; SPI Enable -> negative) or channel names / READMEs; negatives are parallel-bus, strobe, chip-select, GPIO, step / direction, video pixel lines. Additions, declared here:
- a Saleae **Manchester** analyzer (any mode, incl. bi-phase mark) -> MANCH. USB Power Delivery (CC line, bi-phase mark code) is MANCH, as sigrok-dumps' usb_power_delivery is in round 3.
- `best_of`: a radio link recorded by two receivers side by side: one wire per file, the cleaner (larger 5th-percentile interval), kept only if that interval is >= 300 us (no receiver noise; files named noise / mangled left out).
- `active_one`: in files without channel names, the one channel with traffic (>= 100 edges) when the README names the single active line (as round 6 did for open-sent / enkiusz).
- **Duplicates**: besides identical bytes (also against sigrok-dumps 0ad1347 and every round-6 file), a wire that is the *same recording* as an earlier one (same edge count, >= 99% of the intervals equal within 0.5 us) is dropped, within a file (mirrored strobes, identical colour lines) and across files (re-saves, copies at another sample rate). Every candidate was also compared edge for edge with sigrok-dumps and the round-6 files (not the locked ones); that found re-saved copies (below) that byte hashes miss.
- **copyleft**: sources under GPL / MPL are clearly licensed but copyleft; they are marked so round 7 can keep or drop them as one group (round 6 used only permissive licences).
- Left out as in round 6: protocols outside the families, unnamed channels whose role is not stated, labelled wires whose median interval is under 6 clocks at 50 MHz, generated / CTF / simulated captures, decoded exports.

## Catalogue
Wires = labelled wires with >= 16 runs; win = chip windows at N_MIN 48 (CLKDIV auto, gap-cut), at most 20 per wire (K_TRAIN), as round 6. A BUS pair counts once (its clock adds one PERIODIC wire in training). Every source is a new directory under `build/nn/r7_data/` (alientek: one repository, vendor samples + the author's capture), so a split by source is possible.

| source | repository @ commit | licence | files | MANCH w / win | ONEWIRE | PWMBIT | PERIODIC | NRZ | BUS | UNKNOWN | labels from |
|---|---|---|---|---|---|---|---|---|---|---|---|
| usbpd-jimknopf | JimKnopfIoT/Sigrok-USB-PD-CC-line-captures @ 95d82d9 | MIT | 12 | 12 / 198 | | | | | | | README: USB PD CC-line captures (Hantek 4032L), 'all the communication was on the CC1 line'; channel CC1 or the one active channel |
| usbpd-briansune | briansune/USB-PD-Verilog @ 25d932f | MIT | 3 | 3 / 54 | | | | | | | Manchester analyzer in each .sal |
| usbpd-saleae | saleae/hla-usb-pd @ 32642f7 | MIT | 1 | 1 / 15 | | | | | | | README + Manchester analyzer (bi-phase mark, 300 kbit/s) on the CC signal |
| bep-433 | DusterTheFirst/tt07-bep-decode @ 7a14064 | Apache-2.0 | 16 | 16 / 50 | | | | | | | README / docs: Manchester thermostat protocol (433 MHz receiver outputs DIO 0 / DIO 1, Digilent Discovery 3); cleaner receiver per file |
| mvb | yeckel/sigrok_mvb_samples @ 9ad6bdc | GPL-2.0 (copyleft) | 3 | 3 / 60 | | | | | | | dumps/mvb/README: MVB train bus (Manchester) from one differential line |
| ds18b20 | villeneuve/libsigrokdecode-ds18b20 @ 5780594 | GPL-3.0 (copyleft) | 5 | | 5 / 36 | | | | | | README: DS18B20 / DS18S20 1-Wire dumps (Arduino), D0 |
| govee | owen282000/govee-tv-backlight-esp32 @ e88208c | MIT | 1 | | | 1 / 20 | | | | | docs/protocol.md: the strip's data line, 800 kHz WS2812-style bits, 8100-bit frames every 21 ms |
| alientek | MichaelMIL/alientek-dl16 @ 292ba79 | Apache-2.0 (vendor samples, (c) ALIENTEK) / MIT | 7 | 1 / 19 | | 1 / 20 | | 5 / 15 | 1 / 20 | | vendor_samples/README: USB PD CC, WS2812, UART, Modbus TX / RX, CAN, I2C SCL 7 / SDA 6; README: CH02 UART (capture_hello) |
| mcs04 | saleae/mcs04-analyzer @ e6b2e91 | MIT | 1 | | | | 2 / 40 | | | 5 / 86 | README: Dmitry Grinberg's Intel 4004 machine; clk1 / clk2 (two-phase clock), d0-d3, sync |
| vidgrok | stefanschramm/vidgrok @ b01c9d5 | GPL-3.0 (copyleft) | 4 | | | | 8 / 86 | | | 8 / 145 | file names / README: vsync 0, hsync 1, pixel data 2-4 (4 home computers) |
| mac-se | Frimples/macintosh-se-bus-timing @ 3d46d9f | MIT (LICENSE file) | 5 | | | | | | | 64 / 1145 | README: Macintosh SE 68000 bus probe names (/AS, /DTACK, R/W, /UDS, /LDS, PMCYC, A23-A19, A5-A3); C16M left out |
| grbl | stawel/grbl_output_analyzer @ 4c457b6 | MIT | 1 | | | | | | | 3 / 41 | README: grbl X / Y step and direction outputs |
| emotion | SergeyZh/emotion-control-re @ 524a2d9 | Apache-2.0 | 8 | | | | | | 4 / 60 | 8 / 24 | captures/CAPTURE-GUIDE: D0 SCLK, D1 MOSI, D3 CSn (PIC <-> CC2500 SPI) |
| ccd-jeep | majekw/sigrok-ccd-pd @ d5521d7 | GPL-2.0 (copyleft) | 2 | | | | | 2 / 17 | | | Chrysler CCD bus, async serial 7812.5 bit/s (Jeep ZJ dumps; the Voyager dumps are analog) |
| tuya | jkreucher/sigrok-decoder-tuyamcu @ ab335fd | GPL-3.0 (copyleft) | 3 | | | | | 5 / 19 | | | probe names WiFi Module / Split AC (Tuya MCU UART) |
| adamshal | adamshal/cranium-closed-loop @ 46066f8 | MIT | 1 | | | | | 2 / 10 | | | PHYSICAL-SETUP.md: channel 0 UART RX, 1 UART TX |
| gardtec | asmirnou/saleae-gardtec @ d7a2f81 | MIT | 2 | | | | | 4 / 60 | | | Async Serial analyzers |
| jeti | p2l2/JetiExBusSaleaeHLA @ f99d724 | MPL-2.0 (copyleft) | 4 | | | | | 4 / 69 | | | Async Serial analyzers |
| crsf | cruwaller/saleae_logic_decoders @ 91cd654 | GPL-3.0 (copyleft) | 1 | | | | | 2 / 22 | | | Async Serial analyzers |
| hla-stream | andreobi/HLA_Stream_Parser @ 4973c02 | MIT | 1 | | | | | 1 / 20 | | | Async Serial analyzer |
| g11-battery | sezgynus/g11-battery-protocol-emulation @ 9576de3 | MIT | 1 | | | | | 1 / 17 | | | Async Serial analyzer |
| f-steff | f-steff/ICS_Serial_HighLevelAnalyzer + ASCII_ANSI_Terminal_HighLevelAnalyzer @ cf47100, 66ef275 | MIT | 2 | | | | | 3 / 41 | | | Async Serial / SPI analyzers |
| gptechinno-i2c | GPTechinno/lm75a-i2c-hla + eeprom-i2c-ihex-hla @ 71576bd, 04c7a2f | MIT | 2 | | | | | | 2 / 8 | | I2C analyzers (same author as round 6's bm13xx) |
| siddacious | siddacious/i2c_transactions_hla @ 83dccce (Git LFS) | MIT | 6 | | | | | | 6 / 111 | | I2C analyzers |
| lazysig | MathewRupp/LazySig @ c408517 | MIT | 1 | | | | | | 1 / 13 | 1 / 1 | probe names CLK / MOSI / CS |
| usbpd-lukasz | lukasznowarkiewicz/USB-CC-analyzer-PCB @ f5ad152 | GPL-3.0 (copyleft) | 1 | 0 (labelled, 13 runs) | | | | | | | 'USB CC' with a Manchester analyzer; one short burst in 2.2 s |
| wuxx-dslogic | wuxx/dslogic @ 4a7c7ec | MIT | 1 | | | | | 0 (labelled, < 16 runs) | | | doc/uart.dsl, the one active channel |
| **total (27 sources, 25 with wires; 106 files)** | | | **93** | **36 / 396** | **5 / 36** | **2 / 40** | **10 / 126** | **29 / 290** | **14 / 212** | **89 / 1442** | |

Totals: 185 labelled wires (89 negative), 2,542 chip windows, from 25 sources with at least one wire (24 new independent authors: gptechinno-i2c shares its author with round 6's bm13xx; usbpd-saleae is Saleae's, mcs04 is Dmitry Grinberg's capture in a Saleae repository). 106 files are listed in r7_files.json (75 MB); the "files" column counts files with at least one counted wire.

Without the copyleft group (mvb, ds18b20, vidgrok, ccd-jeep, tuya, jeti, crsf, usbpd-lukasz): MANCH 33 wires from 5 sources, ONEWIRE 0, PWMBIT 2 (2 sources), PERIODIC 2 (1 source), negatives 81 (5 sources).

### Per family, plainly
- **MANCH** (was 0 new): 36 wires from 6 independent sources. Mostly USB Power Delivery CC lines (17 wires, 4 sources: four different people's chargers / devices plus ALIENTEK's sample), a 433 MHz thermostat link (16 short wires, one source; 50 windows only: frames are short) and MVB train-bus captures (3 wires, copyleft). No DALI, RC-5 / RC-6, S/PDIF, Ethernet-10 (too fast anyway) or DShot logic captures with a licence were found. Note: sigrok-dumps' own usb_power_delivery captures are in FRESH-TEST (locked); these are different recordings of other hardware (checked by hash and by edges).
- **ONEWIRE** (was 0): 5 wires, 1 source (DS18B20 / DS18S20 on an Arduino), and only under GPL-3.0. Nothing permissive exists that we could find: the other 1-Wire captures online are a non-commercial university lab file (CC BY-NC-SA), a Saleae forum demo without a licence, or copies of sigrok-dumps.
- **PWMBIT** (was 3): +2 wires, 2 sources (a Govee LED strip controller: long, continuous traffic, every window full; ALIENTEK's WS2812 sample). No DShot / SK6812 / TM1829 capture files found.
- **PERIODIC**: +10 wires: video hsync / vsync of four home computers (copyleft) and the 4004's two-phase clock (permissive). Both are long and continuous.
- **Negatives**: +89 wires from 6 sources (Mac SE 68000 bus, Intel 4004 bus, video pixel lines, grbl step / direction, an SPI chip select, CC2500 lines). Mac SE alone is 64 wires (after dropping mirrored strobes): it is a third large source, so round 7 should cap wires per negative source if it wants balance.
- Long, continuous traffic (wires that fill all 20 windows): govee, ALIENTEK WS2812, mvb, mcs04 clocks, half the vidgrok wires, 8 of 12 jimknopf USB PD wires, 46 of the Mac SE wires. Bursty, few-window wires: bep-433 (about 3 windows each), ds18b20 (about 7), the UART sources, emotion.

## Searched and not used
- Knio/pulseview_ir_sirc (GPL-2.0): both captures repeat sigrok-dumps ir/sirc edge for edge (re-saved: different bytes).
- rudi48/sigrok-gpib: repeats sigrok-dumps gpib/hp1631d edge for edge. hydrabus/st25r3916 dumps: byte-identical to sigrok-dumps nfc/st25r39xx.
- Bender1011001/logic-capture-tools (MIT): its gyro .sal is Saleae's extension-gyro capture (round 6 rejected it); its .dsl files are generated (equal to sigrok misc/demo).
- RedPitaya rp-api tests-decoder (licence does not cover that directory): README 'taken from sigrok dumps'.
- robacklin/sigrok, oxrok/oxrok, wannessels/sigrok-logicanalyzer-mcp and the sigrok-test forks (GPL-3.0): copies of sigrok-dumps / sigrok-test files, which may include re-saves of locked FRESH files: not opened.
- maxbarsukov/itmo: a real 1-Wire lab capture, but CC BY-NC-SA 4.0 (non-commercial).
- Saleae / DreamSourceLab forum attachments (e.g. 'demo-1-wire.sal'): no licence; Saleae's demos may be simulated.
- 18971181532/buslens (MIT): example VCD generated by its virtual slave.
- Farisshu, bobinHong, zdxddmx, devkgs (MIT): analog / decoded / no samplerate / too few edges.
- gcormier/megadesk (GPL-3.0): desk-controller LIN captures (NRZ, not a weak family); channel roles not checked; left for a later round. tim20190215/Protocol_Decoder (GPL-2.0): TPM SPI captures (BUS only); left for a later round.
- QuantumLeaps course / Super-Simple-Tasker: GPIO traces, AGPL-3.0 or unclear.
- Outside the families or roles not stated: raszpl/sigrok-disk (FM / MFM disk), DCC (littleyoda, joao404), Paxton (en4rab), OOK / X10 (lllLDBlll, juancgalvez), SDQ, SWI, PJON, KerryJB, cyrf6936, nigel-croft ad7616 (too few edges), BrijModi (test pattern), gb16001 BiSS (roles), peter--s (oscilloscope traces), mttjcksn I2S (too fast), MichaelMIL recordings (own .npz format, roles not stated), ALIENTEK SPI flash / 10 MHz PWM (too fast), SWD / MIPI DSI / DHT11 (outside the families).
- No licence: efcroasdell/Athena-8-Bit-Computer, kahache7/bitscope proxy. Decoded hex only: hutchx86 / TexhSB air-conditioner protocols.
- `.logicdata` (Logic 1, no documented format): robbederks/q8_flexray_dumps, aperepel PJON, AdrianoKF PPM, mpb27 NMEA, wizard97/iSkipper, TUDSSL/BFree, rusefi, ...
- Zenodo (blocked automated access), Kaggle / IEEE DataPort / figshare (web search): no labelled logic-capture dataset found; sigrok-dumps remains the only open collection. No new sigrok-dumps forks or pull requests since round 6.

## Search method
GitHub repository search (unauthenticated REST API; ~3,300 repositories from ~90 queries: logic analyser / sigrok / PulseView / Saleae / DSLogic, 1-Wire / DS18B20, Manchester / bi-phase / DALI / RC-5, USB PD, WS2812 / NeoPixel / DShot, LIN / DMX / CAN / SENT, reverse-engineering topics), then the trees of ~1,700 licensed repositories (blob-less clones) for capture files (.sr .sal .dsl .vcd .logicdata .atkdl, capture / digital CSV); Sourcegraph path search over its index (.sal / .sr / .dsl / .logicdata and 1-Wire / Manchester / WS2812 file names); web search for datasets and forum attachments. GitHub code search needs a login and was not used.

## What does not exist online (worth recording on the bench)
1-Wire with a permissive licence (any DS18B20 / iButton, several devices and pull-ups); DALI; RC-5 / RC-6 IR straight from a receiver; S/PDIF and other bi-phase-mark audio at modest rates; DShot (150 / 300); SK6812 / WS2811 at 400 kHz; long free-running clocks and PWM (fan, servo, crystal dividers); long negatives from small parallel buses other than 68000 / 4004 (e.g. 6502 / Z80 address lines, keypad matrices, LCD buses). Long, continuous recordings (seconds of steady traffic) matter most: short bursts give few or no chip windows.
