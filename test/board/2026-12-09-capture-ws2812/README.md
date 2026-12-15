# WS2812 from the board after the timing fix, 2026-12-09

Chronium on a Basys 3 runs ws2812.pasm at CLKDIV 5 (1.2 us bits, 6 LEDs, GRB) on pin 7 (Pmod JA10); a XIAO RP2040 on GP3 records it at 200 MHz (5 ns samples). Two runs, one after the other. The decoded colours must equal what was sent, and every high and low time is measured from the raw samples against the WS2812 and WS2812B datasheet windows. This rechecks test/board/2026-12-09-capture, whose T0L and T1L were outside the windows before the firmware fix. Correction (spec audit, docs/spec-audit.md): this run measured the program as it was then (a 1 = 6 ticks high + 4 low). Its PASS holds against the two tables it used, but not against the current WS2812B V5 datasheet, whose T1L minimum is 580 ns; the measured T1L of 475 to 480 ns is under it. The program was changed after this run (a 1 = 6 high + 5 low, 600 ns at 50 MHz); a recapture with the changed program is pending (next lab session).

Verdict: **PASS**. Re-check: `python3 tools/check_witness.py test/board/2026-12-09-capture-ws2812` (add `--control` to also break copies on purpose).

## Captures (re-decoded by sigrok-cli)

| capture | decoder (-P) | classes read | expected | verdict |
|---|---|---|---|---|
| `captures/ws2812_run1.sr` | `rgb_led_ws281x:din=uio7:wireorder=grb:textorder=grb` | rgb_led_ws281x=rgb | 6 items, 0 warnings | PASS |
| `captures/ws2812_run2.sr` | `rgb_led_ws281x:din=uio7:wireorder=grb:textorder=grb` | rgb_led_ws281x=rgb | 6 items, 0 warnings | PASS |

## Limits next to measured values

| parameter | limit | measured (min to max, n) | verdict | source |
|---|---|---|---|---|
| ws2812 run1: largest edge error against the model, after the ppm fit | none | 0 ns, n = 1 | INFO | analysis/ws2812_run1.json (informational; sample period 5 ns) |
| run1: WS2812 T0H, 0-bit high | 200 to 500 ns | 360 ns, n = 94 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| run1: WS2812 T1H, 1-bit high | 550 to 850 ns | 720 ns, n = 50 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| run1: WS2812 T0L, 0-bit low | 650 to 950 ns | 840 ns, n = 93 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| run1: WS2812 T1L, 1-bit low | 450 to 750 ns | 480 ns, n = 50 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| run1: WS2812B T0H, 0-bit high | 250 to 550 ns | 360 ns, n = 94 | PASS | WS2812B datasheet, earlier Worldsemi table (not V5): 0 = 0.4 us high / 0.85 us low, 1 = 0.8 us high / 0.45 us low, each +-150 ns |
| run1: WS2812B T1H, 1-bit high | 650 to 950 ns | 720 ns, n = 50 | PASS | WS2812B datasheet, earlier Worldsemi table (not V5): 0 = 0.4 us high / 0.85 us low, 1 = 0.8 us high / 0.45 us low, each +-150 ns |
| run1: WS2812B T0L, 0-bit low | 700 to 1,000 ns | 840 ns, n = 93 | PASS | WS2812B datasheet, earlier Worldsemi table (not V5): 0 = 0.4 us high / 0.85 us low, 1 = 0.8 us high / 0.45 us low, each +-150 ns |
| run1: WS2812B T1L, 1-bit low | 300 to 600 ns | 480 ns, n = 50 | PASS | WS2812B datasheet, earlier Worldsemi table (not V5): 0 = 0.4 us high / 0.85 us low, 1 = 0.8 us high / 0.45 us low, each +-150 ns |
| ws2812 run2: largest edge error against the model, after the ppm fit | none | 3.901 ns, n = 1 | INFO | analysis/ws2812_run2.json (informational; sample period 5 ns) |
| run2: WS2812 T0H, 0-bit high | 200 to 500 ns | 360 to 365 ns, n = 94 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| run2: WS2812 T1H, 1-bit high | 550 to 850 ns | 720 to 725 ns, n = 50 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| run2: WS2812 T0L, 0-bit low | 650 to 950 ns | 835 to 840 ns, n = 93 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| run2: WS2812 T1L, 1-bit low | 450 to 750 ns | 475 to 480 ns, n = 50 | PASS | WS2812 datasheet (Worldsemi; the Adafruit copy cited in sigrok's rgb_led_ws281x/pd.py): 0 = 0.35 us high / 0.8 us low, 1 = 0.7 us high / 0.6 us low, each +-150 ns |
| run2: WS2812B T0H, 0-bit high | 250 to 550 ns | 360 to 365 ns, n = 94 | PASS | WS2812B datasheet, earlier Worldsemi table (not V5): 0 = 0.4 us high / 0.85 us low, 1 = 0.8 us high / 0.45 us low, each +-150 ns |
| run2: WS2812B T1H, 1-bit high | 650 to 950 ns | 720 to 725 ns, n = 50 | PASS | WS2812B datasheet, earlier Worldsemi table (not V5): 0 = 0.4 us high / 0.85 us low, 1 = 0.8 us high / 0.45 us low, each +-150 ns |
| run2: WS2812B T0L, 0-bit low | 700 to 1,000 ns | 835 to 840 ns, n = 93 | PASS | WS2812B datasheet, earlier Worldsemi table (not V5): 0 = 0.4 us high / 0.85 us low, 1 = 0.8 us high / 0.45 us low, each +-150 ns |
| run2: WS2812B T1L, 1-bit low | 300 to 600 ns | 475 to 480 ns, n = 50 | PASS | WS2812B datasheet, earlier Worldsemi table (not V5): 0 = 0.4 us high / 0.85 us low, 1 = 0.8 us high / 0.45 us low, each +-150 ns |

## Notes

- Correction (spec audit): the WS2812B rows were first labelled 'Worldsemi V5'; they use the earlier WS2812B table (0.4/0.85 and 0.8/0.45 us, each +-150 ns), not the V5 one, and are now labelled so. The WS2812B V5 datasheet ('Data transfer time') gives T0H 220-380 ns, T1H 580-1000 ns, T0L and T1L 580-1000 ns, RES > 280 us. Against it, T0H (360-365 ns), T1H (720-725 ns) and T0L (835-840 ns) pass and T1L (475-480 ns) fails. The captures, measured values and verdicts recorded below are unchanged.
- Decodes: sigrok-cli was not installed on the bench computer, so decode/*.txt hold the stand-in decoder's annotations (sw/pemu/sigrok.py, the format sigrok-cli prints). On the earlier run the stand-in's ws2812 annotations were identical to sigrok-cli's (run 48370602267). A check with sigrok-cli installed re-decodes the captures and compares.
- 64 idle samples are added in front of each trace (the capture starts at the trigger edge); they are the only samples not measured.
- analysis/*.json: each edge against the Python model's edge (from the trigger, after a straight-line ppm fit): 288 of 288 edges within one sample in both runs.
- No LED strip was connected: this checks the waveform, not an LED's response.

Files: `witness.json` (the record), `run.txt` (commands), `ledger.txt` (commit, bitstream, board, probe), `SHA256SUMS` (every file). `run.txt`, `ledger.txt` and this page are generated from `witness.json`.
