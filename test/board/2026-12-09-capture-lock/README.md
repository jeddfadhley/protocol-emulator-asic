# Ten protocols from the board on the lock bitstream, decoded by sigrok-cli, 2026-12-09

Chronium on a Basys 3, loaded with the lock-commit bitstream (lock-candidate 05ab6850), sends ten protocols on pin 7 (Pmod JA10); a XIAO RP2040 on GP3 records it at up to 200 MHz. Each capture is decoded by sigrok-cli (built from source) with the decoders at the pinned commit, the decoded payload must equal what was sent, every edge is compared with the Python model, and every timing limit is measured from the raw samples. WS2812 runs the retimed firmware (d41a6622).

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-09-capture-lock` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/uart_slow_pin7.sr` | `uart:tx=uio7:baudrate=115741` | uart=tx-data | 50 items, 0 warnings | PASS |
| `captures/uart_fast_pin7.sr` | `uart:tx=uio7:baudrate=231481` | uart=tx-data | 32 items, 0 warnings | PASS |
| `captures/uart_mbd_pin7.sr` | `uart:tx=uio7:baudrate=1562500` | uart=tx-data | 60 items, 0 warnings | PASS |
| `captures/ws2812.sr` | `rgb_led_ws281x:din=uio7:wireorder=grb:textorder=grb` | rgb_led_ws281x=rgb | 6 items, 0 warnings | PASS |
| `captures/can_1m.sr` | `can:can_rx=uio7:nominal_bitrate=1000000` | can=id, can=dlc, can=data | 10 items, 0 warnings | PASS |
| `captures/can_500k.sr` | `can:can_rx=uio7:nominal_bitrate=500000` | can=id, can=dlc, can=data | 5 items, 0 warnings | PASS |
| `captures/dmx.sr` | `uart:rx=uio7:baudrate=250000:stop_bits=2.0,dmx512` | dmx512=break, dmx512=startcode, dmx512=chan_data | 8 items, 2 warnings | PASS |
| `captures/onewire.sr` | `onewire_link:owr=uio7,onewire_network` | onewire_network=text | 7 items, 0 warnings | PASS |
| `captures/nec.sr` | `ir_nec:ir=uio7:polarity=active-low` | ir_nec=addr, ir_nec=addr-inv, ir_nec=cmd, ir_nec=cmd-inv, ir_nec=repeat-code | 5 items, 0 warnings | PASS |
| `captures/dali.sr` | `dali:dali=uio7:polarity=active-low` | dali=raw | 6 items, 0 warnings | PASS |

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| uart_slow_pin7: largest edge error against the model, after the ppm fit | none | 0 ns, n = 1 | INFO | analysis/uart_slow.json (informational; sample period 40 ns) |
| uart_fast_pin7: largest edge error against the model, after the ppm fit | none | 4.308 ns, n = 1 | INFO | analysis/uart_fast.json (informational; sample period 5 ns) |
| uart_mbd_pin7: largest edge error against the model, after the ppm fit | none | 5.144 ns, n = 1 | INFO | analysis/uart_mbd.json (informational; sample period 5 ns) |
| ws2812: largest edge error against the model, after the ppm fit | none | 6.766 ns, n = 1 | INFO | analysis/ws2812.json (informational; sample period 5 ns) |
| can_1m: largest edge error against the model, after the ppm fit | none | 9.2 ns, n = 1 | INFO | analysis/can_1m.json (informational; sample period 10 ns) |
| can_500k: largest edge error against the model, after the ppm fit | none | 0 ns, n = 1 | INFO | analysis/can_500k.json (informational; sample period 10 ns) |
| dmx: largest edge error against the model, after the ppm fit | none | 75.77 ns, n = 1 | INFO | analysis/dmx.json (informational; sample period 100 ns) |
| onewire: largest edge error against the model, after the ppm fit | none | 193.8 ns, n = 1 | INFO | analysis/onewire.json (informational; sample period 200 ns) |
| nec: largest edge error against the model, after the ppm fit | none | 626.3 ns, n = 1 | INFO | analysis/nec.json (informational; sample period 1000 ns) |
| dali: largest edge error against the model, after the ppm fit | none | 1,045.7 ns, n = 1 | INFO | analysis/dali.json (informational; sample period 1000 ns) |
| UART bit rate (uart_slow_pin7) vs 115,200 Bd +-2.3 % | 112,550.4 to 117,849.6 bit/s | 115,740.7 bit/s, n = 305 | PASS | 8N1 with 16x oversampling: the stop bit's middle is 9.5 bits after the start edge, so the total mismatch must stay under (0.5 - 1/16) / 9.5 = 4.6 %; half of it, 2.3 %, to the sender |
| UART bit rate (uart_fast_pin7) vs 230,400 Bd +-2.3 % | 225,100.8 to 235,699.2 bit/s | 231,480.6 bit/s, n = 183 | PASS | 8N1 with 16x oversampling: the stop bit's middle is 9.5 bits after the start edge, so the total mismatch must stay under (0.5 - 1/16) / 9.5 = 4.6 %; half of it, 2.3 %, to the sender |
| UART bit rate (uart_mbd_pin7) vs 1,562,500 Bd +-2.3 % | 1,526,562.5 to 1,598,437.5 bit/s | 1,562,500 bit/s, n = 391 | PASS | 8N1 with 16x oversampling: the stop bit's middle is 9.5 bits after the start edge, so the total mismatch must stay under (0.5 - 1/16) / 9.5 = 4.6 %; half of it, 2.3 %, to the sender |
| WS2812 T0H, 0-bit high | 200 to 500 ns | 360 to 365 ns, n = 94 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| WS2812 T1H, 1-bit high | 550 to 850 ns | 720 to 730 ns, n = 50 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| WS2812 T0L, 0-bit low | 650 to 950 ns | 835 to 840 ns, n = 93 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| WS2812 T1L, 1-bit low | 450 to 750 ns | 470 to 480 ns, n = 50 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| CAN bit rate (can_1m) vs 1,000,000 bit/s +-1.58 % | 984,200 to 1,015,800 bit/s | 1,000,102.1 bit/s, n = 55 | PASS | largest oscillator tolerance any CAN bit timing allows, 1.58 % (Bosch, The Configuration of the CAN Bit Timing, 1999) |
| CAN bit rate (can_500k) vs 500,000 bit/s +-1.58 % | 492,100 to 507,900 bit/s | 500,000 bit/s, n = 33 | PASS | largest oscillator tolerance any CAN bit timing allows, 1.58 % (Bosch, The Configuration of the CAN Bit Timing, 1999) |
| DMX break | 92,000 to ... ns | 99,900 ns, n = 1 | PASS | ANSI E1.11 (DMX512-A) transmitter timing: break >= 92 us |
| DMX mark after break | 12,000 to ... ns | 12,000 ns, n = 1 | PASS | ANSI E1.11 (DMX512-A) transmitter timing: MAB >= 12 us |
| DMX bit rate vs 250 kbit/s (bit 3.92-4.08 us) | 245,098 to 255,102 bit/s | 250,000 bit/s, n = 30 | PASS | ANSI E1.11 (DMX512-A) transmitter timing |
| 1-Wire tLOW1, write-1/read low | 1,000 to 15,000 ns | 6,000 ns, n = 48 | PASS | Maxim DS18B20 datasheet, AC electrical characteristics (standard speed) |
| 1-Wire tLOW0, write-0 low | 60,000 to 120,000 ns | 60,000 ns, n = 48 | PASS | Maxim DS18B20 datasheet, AC electrical characteristics (standard speed) |
| 1-Wire tRSTL, reset low | 480,000 to ... ns | 481,800 to 482,000 ns, n = 2 | PASS | Maxim DS18B20 datasheet, AC electrical characteristics (standard speed) |
| 1-Wire tRSTH, high after reset | 480,000 to ... ns | 482,000 ns, n = 2 | PASS | Maxim DS18B20 datasheet, AC electrical characteristics (standard speed) |
| 1-Wire tREC, recovery high | 1,000 to ... ns | 10,000 to 69,000 ns, n = 95 | PASS | Maxim DS18B20 datasheet, AC electrical characteristics (standard speed) |
| NEC leader burst | 8,280,000 to 9,720,000 ns | 8,999,000 to 9,000,000 ns, n = 2 | PASS | NEC timing (9 ms + 4.5 ms leader, 562.5 us unit) with the 8 % tolerance of sigrok's ir_nec decoder (the decoder calls it arbitrary: no tolerance is published) |
| NEC leader space | 4,140,000 to 4,860,000 ns | 4,501,000 ns, n = 1 | PASS | NEC timing (9 ms + 4.5 ms leader, 562.5 us unit) with the 8 % tolerance of sigrok's ir_nec decoder (the decoder calls it arbitrary: no tolerance is published) |
| NEC repeat space | 2,070,000 to 2,430,000 ns | 2,250,000 ns, n = 1 | PASS | NEC timing (9 ms + 4.5 ms leader, 562.5 us unit) with the 8 % tolerance of sigrok's ir_nec decoder (the decoder calls it arbitrary: no tolerance is published) |
| NEC bit burst | 517,500 to 607,500 ns | 562,000 ns, n = 34 | PASS | NEC timing (9 ms + 4.5 ms leader, 562.5 us unit) with the 8 % tolerance of sigrok's ir_nec decoder (the decoder calls it arbitrary: no tolerance is published) |
| NEC 0-bit space | 517,500 to 607,500 ns | 563,000 ns, n = 16 | PASS | NEC timing (9 ms + 4.5 ms leader, 562.5 us unit) with the 8 % tolerance of sigrok's ir_nec decoder (the decoder calls it arbitrary: no tolerance is published) |
| NEC 1-bit space | 1,552,500 to 1,822,500 ns | 1,688,000 ns, n = 16 | PASS | NEC timing (9 ms + 4.5 ms leader, 562.5 us unit) with the 8 % tolerance of sigrok's ir_nec decoder (the decoder calls it arbitrary: no tolerance is published) |
| DALI half bit, low | 375,000 to 458,333 ns | 416,000 to 417,000 ns, n = 22 | PASS | IEC 62386-101: 1200 bit/s +-10 %, so a half bit of 416.7 us +-10 % |
| DALI half bit, high | 375,000 to 458,333 ns | 416,000 to 417,000 ns, n = 18 | PASS | IEC 62386-101: 1200 bit/s +-10 %, so a half bit of 416.7 us +-10 % |

## Notes

- Correction (spec audit): WS2812 here is the d41a6622 program (a 1 = 6 ticks high + 4 low) measured against the WS2812 table only. Against the WS2812B V5 datasheet (T1L 580-1000 ns) its T1L of 470 to 480 ns fails. The shipped program was changed after this run (a 1 = 6 high + 5 low, T1L 600 ns at 50 MHz) and has no board capture yet. The captures, measured values and verdicts in this record are unchanged.
- Push-pull copies: 1-Wire and DALI normally drive the bus open-drain (PIN_OE); these runs use copies with pindirs turned into pins and the levels inverted. No device answered: no ACK, no presence pulse, CAN's ACK slot is recessive.
- Replayed waveforms: NEC and DMX have no transmit program on the chip. replay.pasm plays a host-computed edge list: the chip places each edge, the waveform comes from the host.
- 64 idle samples are added in front of each trace (the capture starts at the trigger edge); they are the only samples not measured.
- analysis/*.json: each edge against the Python model's edge (from the trigger, after a straight-line ppm fit).
- Pins wired at the time: Chronium pin 7 to XIAO GP3, pin 12 to GP29, XIAO GP4 to pin 9; the shipped programs that need two or more probe pins (SPI, I2C) or a device were not run.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
