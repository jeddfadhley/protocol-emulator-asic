# sigrok-all: results

The rules are in [RULES.md](RULES.md) (committed before any run, unchanged).
These are **chip conversations over a protocol Chronium already ships**
(SPI: the shipped `spi_master` program on engine 0; I2C: the shipped
`i2c_master` program on engine 0), not new wire
protocols. They are reported in their own column and **never added to any
protocol count**. The device side is always a Python model of ours.

Code: `sw/pemu/sigrok_all.py`. Run: `cd sw && python3 -m pemu.sigrok_all --batch spi`
(writes `.sr` files and `manifest.json` to `build/sigrok-all/spi/` for the
sigrok-cli check in CI).

## Batch 1, SPI (22): Python model, stand-in judge

The conversations and their expected annotations were committed
(`ea9d6369`) **before** the first run.

### First run (2026-12-11, commit ea9d6369): 17 PASS, 2 FAIL, 3 HARNESS-FAULT

This is the result of record. Diagnoses were made after the run.

| Decoder | Device | First run | Diagnosis (after the run) |
|---|---|---|---|
| ad5626 | AD5626 12-bit DAC | PASS | |
| ad79x0 | AD7920 12-bit ADC | PASS | |
| ade77xx | ADE7758 energy meter | PASS | |
| adf435x | ADF4351 synthesizer | PASS | |
| adns5020 | ADNS-5020 mouse sensor | PASS | |
| adxl345 | ADXL345 accelerometer | PASS | |
| avr_isp | ATmega328P (ISP) | **FAIL** (host assertion: signature read wrong) | Our harness, the device model: at power-up the model treated the pulled-up SCK as a rising edge, so it took in one stray bit and every byte after it was off by one. The chip's trace had no such edge. |
| cc1101 | CC1101 | PASS | |
| enc28j60 | ENC28J60 | PASS | |
| mrf24j40 | MRF24J40 | PASS | |
| nes_gamepad | NES pad (CD4021) | PASS | |
| nrf905 | nRF905 | **HARNESS-FAULT** (the stand-in could not run the stack: TypeError) | The decoder, at the pinned commit: `handle_CC` adds a `(value, ss, es)` tuple to an int, so it raises on every CHANNEL_CONFIG command. Under RULES.md this is a known decoder bug, not a harness fault. The framework labels every crash inside a decoder HARNESS-FAULT, so the first-run label stays as printed. |
| rfm12 | RFM12B | PASS | |
| rgb_led_spi | WS2801 string | **FAIL** (host assertion: LED colours off by one bit) | Our harness, the device model: the same power-up stray edge as avr_isp. |
| ssi32 | Bosch SSI32 | **HARNESS-FAULT** (the conversation crashed: IndexError) | Our harness: the reply function indexed past the end of the 4-byte ACK. |
| st25r39xx_spi | ST25R3916 | PASS | |
| x2444m | X2444 NOVRAM | **HARNESS-FAULT** (the conversation crashed: IndexError) | Our harness, the device model: at power-up the model took the floating-high CE (active high) as a select, then crashed on the resulting empty frame. |
| ltc242x\* | LTC2421 | PASS | |
| max72xx\* | MAX7219 | PASS | |
| nrf24l01\* | nRF24L01+ | PASS | |
| sdcard_spi\* | SDHC card | PASS | |
| spiflash\* | MX25L1605D | PASS | |

\* = already checked in `sw/pemu/stacked.py` before RULES.md. They were re-run here
through the same framework with stacked.py's scenarios and device models,
and the comparison is now stricter: ltc242x is compared as exact text
(stacked.py compared values within 1 LSB) and nrf24l01 in order (stacked.py
compared sorted lists).

### Follow-up 1 (fixes to our harness only): 22 PASS

The fixes: the device models (`Dev`, the WS2801 chain) now take their first
sample as the power-up level, not as an edge; the X2444 model ignores an
empty frame; the ssi32 reply is bounds-checked; the nRF905 conversation
leaves out CHANNEL_CONFIG, because the decoder cannot decode it at this
commit. No expected annotation was changed. All 22 were re-run, because the
`Dev` change touches every model built on it: **22 PASS, 0 FAIL, 0 harness
fault.** The first-run table above stays the result of record.

## Roles and judgment calls (batch 1)

- **Controller:** Chronium, `spi_master` (mode 0, MSB first, CLKDIV 3), chip
  select on a host GPIO (or used as LATCH / LE / CE / RESET).
- **Device:** one Python model per part (`sigrok_all.py`, next to each
  conversation). The models are ours. Where a model injects an outside
  event, it says so: nRF905 packet received, ST25R3916 tag ATQA in the FIFO.
- **SPI modes:** ADE7758 and ST25R3916 are CPHA=1 parts. `spi_master`
  holds MOSI steady across the falling edge and samples MISO on the falling
  edge, so CPHA=1 devices work with the shipped program; they are decoded
  with cpha=1. ADXL345 and ADNS-5020 are mode-3 parts run on Chronium's
  mode-0 clock. Both modes sample on the same edges; for these two parts
  the first MISO bit of a frame is never data.
- **NES pad:** the decoder wants CPOL=1 on the pad's CLK. The board needs
  **one inverter** between Chronium's SCK and the pad. The trace is decoded
  on Chronium's SCK as mode 0, which gives the same sampling instants.
  Without the inverter the CD4021 shifts on the wrong edge and the A
  button is lost.
- **ADNS-5020:** SDIO is tied to MOSI and MISO. For the data byte of a
  read, the host turns off MOSI's output enable.
- **AVR ISP:** RESET (on the CS pin) is held low and no chip select is
  decoded, as on a real ISP header.
- **ssi32:** there is **no public datasheet**. The conversation follows the
  message layout in the decoder's own source. This makes it a weaker check
  than the others.
- **X2444:** the data bit order is modelled MSB first, as the decoder
  packs it. This is not checked against the datasheet.

### Named decoder deviations (the check asserts what the decoder does)

- ad79x0: VIN = code/4095 × VREF; the datasheet gives code/4096. The
  expected text uses the decoder's formula and is asserted to be within
  1 LSB of the datasheet value.
- ltc242x: the same, with code/(2^20−1).
- cc1101: a single register read labels the status byte's count as
  "bytes free in TX FIFO". The decoder tests for `'Single read'`, but its
  command name is `'Read'`. The value (0) is the datasheet's RX count.
- rfm12: P16=1 is printed as "interrupt input"; the datasheet says VDI
  output. The frequency (Axxx) and synchron-pattern (CExx) commands are left
  out because the decoder crashes on them (IndexError / NameError). The
  `interpretation` class (the decoder's own change tracking) is not compared.
- nrf905: CHANNEL_CONFIG crashes the decoder (see the first run above).
- spiflash: the RDID line is not compared, because it names the part as
  MX25L3205D from a REMS-keyed table. Its ID fields are compared.
- adns5020 prints Delta_Y 0xFD (−3) as 253, the raw register value; this
  is wording, not a deviation.

## Batch 2, I2C (17): Python model, stand-in judge

Run: `cd sw && python3 -m pemu.sigrok_all --batch i2c` (writes `.sr` files and
`manifest.json` to `build/sigrok-all/i2c/`). The conversations and their
expected annotations were committed (`105c7495`) **before** the first run.

### First run (2026-12-11, commit 105c7495): 15 PASS, 2 FAIL, 0 HARNESS-FAULT

This is the result of record. Diagnoses were made after the run.

| Decoder | Device | First run | Diagnosis (after the run) |
|---|---|---|---|
| atsha204a | ATSHA204A crypto element | PASS | |
| edid | EDID 1.3 monitor (DDC) | PASS | |
| hdcp | HDMI sink, HDCP 1.4 + 2.2 | PASS | |
| i2cfilter | M24C32 + DS1307 on one bus (`i2c > i2cfilter > eeprom24xx`) | PASS | The filter does real work: the same trace decoded without it gives 8 eeprom24xx lines instead of 4, because the DS1307's traffic shows up as EEPROM writes and reads. |
| i2cdemux | LM75 (`i2c > i2cdemux > lm75`) | PASS | |
| ltc26x7 | LTC2607 dual 16-bit DAC | PASS | |
| mlx90614 | MLX90614 IR thermometer | **FAIL** (no annotations) | The decoder, at the pinned commit. This was predicted in the conversation's notes before the run. The decoder (its own comment says "Quick hack") waits for ADDRESS WRITE + DATA WRITE after the repeated start. The datasheet's SMBus read word has ADDRESS READ + DATA READ there, so it never prints a temperature. The host assertions (LSB, MSB and PEC of both reads) held. |
| mxc6225xu | MXC6225XU orientation sensor | PASS | |
| nunchuk | Wii Nunchuk | **FAIL** (the second read is shifted by one register) | The decoder, at the pinned commit. `handle_reg_0x05` sets `self.reg = 0` and `decode()` then adds 1. So every read after the first starts at register 1, and the summary is lost. The first read matched all 10 register lines. The host assertions held. Found after the run; not named beforehand. |
| pca9571 | PCA9571 output expander | PASS | |
| rtc8564 | RTC-8564 JE/NB | PASS | |
| tca6408a | TCA6408A I/O expander | PASS | |
| xfp | XFP 10GBASE-LR module | PASS | |
| ds1307\* | DS1307 RTC | PASS | |
| eeprom24xx\* | M24C32 EEPROM | PASS | |
| lm75\* | LM75 | PASS | |
| mcp230xx\* | MCP23017 | PASS | |

\* = already checked in `sw/pemu/stacked.py` before RULES.md. They were re-run here through
the same framework, with stacked.py's scenarios, device models and expected lists.

**No follow-up run.** There was no harness fault and no bug in our models.
Both FAILs are decoder behaviour at the pinned commit, so under RULES.md they stay FAIL.
We did not change the conversations to suit the decoder.

## Roles and judgment calls (batch 2)

- **Controller:** Chronium, the shipped `i2c_master` program on engine 0
  (pemu.stacked's `i2c_setup` / `i2c_xfer`). A read uses a repeated START and
  NAKs its last byte.
- **Device:** a Python target per part (`I2cDev` in `sigrok_all.py`, open
  drain on SDA/SCL). Its first sample sets the power-up levels; it is never an
  edge or a START (the batch 1 lesson). The four starred parts use
  pemu.stacked's models unchanged.
- **Board:** there is no I2C target program in `sw/programs`, so on the board
  every device side needs a real part or the XIAO (RULES.md).
- **ATSHA204A wake:** the wake is the address byte 0x00, which no device ACKs.
  At 100 kHz it holds SDA low for 80 µs, which meets t_WLO ≥ 60 µs. On the board
  this needs a slower I2C clock divider for that one byte. The model wakes on it.
- **HDCP:** the model has no keys. Ri', the certificate and H' are fixed
  patterns; only the message framing and lengths are from the spec. There are two
  sessions: the first steps of a 1.4 authentication, then a 2.2 AKE
  (AKE_Init, AKE_Send_Cert with 534 bytes, AKE_No_stored_km, AKE_Send_H_prime).
- **EDID:** the block is built here from E-EDID 1.3, field by field
  (vendor ID "PMU", which is unassigned, so the decoder prints no company name).
- **i2cdemux:** only the LM75 is on the bus. libsigrokdecode passes every
  demux stream to every decoder stacked on it, so a second device would reach
  lm75 too. That is how the library works, not something the chip does.
- **Nunchuk:** the decoder knows only the old init (40 00). After that init a
  real Nunchuk sends its bytes obfuscated, and the model does the same.
- **XFP:** the AUX thresholds are left at 0, because the decoder's AUX threshold
  branch raises on any non-zero value (`"%d" % name`). The OUI is 0.

### Named decoder deviations (named before the run; the check asserts what the decoder does)

- atsha204a: the wake reply (04 11 33 43) is annotated as "Count: 4" only.
  Status is decoded only after a RESET or COMMAND word address.
- edid: green and white chromaticity lose their low two bits (wrong shifts).
  The expected text uses the upper 8 bits and is asserted to be within 3/1024 of the value.
- ltc26x7: VOUT = code/65535 × VREF; the datasheet gives code/65536. The expected
  text uses the decoder's formula and is asserted to be within 1 LSB of the datasheet value.
- mxc6225xu: the DETECTION text drops its PD line (`ann =` where it should be
  `+=`); XOUT/YOUT are printed unsigned (−5 as 251).
- nunchuk: the data is shown as wire bytes, without undoing the obfuscation its
  own init turns on. The `[00]` write before each read is warned as a 1-byte
  init sequence; this warning is named and expected.
- rtc8564: the read/write class names are swapped. Texts are compared over both
  classes, so the swap does not change the check.
- xfp: TX bias = value/500000 mA (the spec's 2 µA LSB gives value/500), so 100 mA
  prints as 0.1 mA. The serial-encoding list stops at the first gap (0xB0
  prints as 64B/66B alone). A length of 0 prints as "(standard)" (wording).
- eeprom24xx (and i2cfilter through it): a one-byte random read is labelled
  "Sequential random read", as already named in pemu.stacked.
- mlx90614: the FAIL was predicted in the notes (see the table above). It is not
  asserted away: the expected list is the datasheet's.

## Not yet done (next steps)

- **sigrok-cli (CI):** `build/sigrok-all/spi/manifest.json` has the same
  layout as `pemu.sigrok_cli` exports (`P`/`A` arguments, stand-in rows).
  `python3 -m pemu.sigrok_cli compare build/sigrok-all/spi/manifest.json`
  should work as is. It needs a step in `.github/workflows/sigrok.yaml` that
  runs `pemu.sigrok_all --batch spi` before the compare. Not run yet.
- **RTL step (cocotb, GitHub-hosted CI only, `src/` at `v5-final`
  unchanged):** this needs a cocotb test that runs each conversation's
  `scenario(bench)` against the RTL bench. The scenarios use only the
  host API (`setup/start/write/send/drain/run`, `gpio` devices), which the
  RTL bench should provide as in the other RTL suites. The RTL trace must
  then be recorded with `sigrok.Trace`, and `sigrok_all.run`'s judging step
  run on it; that means splitting `run()` into record and judge, so the
  judge can take a trace from either bench. Points to check: the CS-pin GPIO
  writes and the OE switch in the middle of a frame (ADNS-5020) over the
  RTL host bus; the 600 µs WS2801 latch wait (30k clocks, which is fine);
  `nrf24l01`'s CE on uio[6]. Not started.
- Batch 2 (I2C, 17): model side done (above). Its sigrok-cli compare and RTL
  step are not run yet; the same notes as batch 1 apply
  (`build/sigrok-all/i2c/manifest.json`; check that sigrok-cli can stack on
  i2cdemux, which registers its outputs at decode time).
- Batch 3 (the rest, 18): not started.
