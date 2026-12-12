# sigrok-all: results

The rules are in [RULES.md](RULES.md) (committed before any run, unchanged).
These are **chip conversations over a protocol Chronium already ships**
(SPI: the shipped `spi_master` program on engine 0; I2C: the shipped
`i2c_master` program on engine 0; batch 3: the shipped UART, JTAG, 1-Wire,
MDIO and USB programs, plus four agent-written "stranger" programs, marked
weaker), not new wire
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

## RTL and sigrok-cli: see "RTL and the real sigrok-cli" at the end

(This section used to list the RTL and sigrok-cli steps as not done. Both ran
on 2026-12-12; the results are at the end of this file.)

## Batch 3, the rest (18): Python model, stand-in judge

Run: `cd sw && python3 -m pemu.sigrok_all --batch rest` (writes `.sr` files and
`manifest.json` to `build/sigrok-all/rest/`). The conversations and their
expected annotations were committed (`a2a6821a`) **before** the first run.

### First run (2026-12-12, commit a2a6821a): 14 PASS, 4 FAIL, 0 HARNESS-FAULT

This is the result of record. Labels are as the framework printed them;
diagnoses were made after the run.

| Decoder | Base | Device | First run | Diagnosis (after the run) |
|---|---|---|---|---|
| amulet_ascii | uart | Amulet LCD (ASCII protocol) | PASS | |
| arm_itm | uart | Cortex-M SWO, ITM/DWT packets | **FAIL** (last packet missing: 11 of 12) | Our harness, the host side: it waited 4 character times after its last `send()`. The TX FIFO (4 words) and the OSR can still hold 5 bytes at that point, so the trace ended before the last packet went out. |
| arm_tpiu | uart | CoreSight TPIU formatter | PASS | |
| arm_etmv3 | uart | ETMv3 trace port | **FAIL** (last packet missing: 6 of 7) | Our harness: the same short wait as arm_itm. The exception-exit byte was still in the FIFO. |
| modbus\* | uart | Modbus RTU server | PASS | |
| pan1321 | uart | PAN1321 Bluetooth module | PASS | |
| jtag_ejtag | jtag | MIPS EJTAG TAP | **FAIL** (register names shifted by one scan; CONTROL fields and PrAcc from the wrong scan) | The decoder, at the pinned commit. **Predicted in the conversation's notes before the run.** The jtag decoder sends `NEW STATE UPDATE-DR` before that scan's DR data, so jtag_ejtag labels each scan with the previous scan's register and data. The host assertions (IDCODE, IMPCODE, the fetch and store through PrAcc) held. |
| jtag_stm32\* | jtag | STM32F1 JTAG chain | PASS | |
| ds28ea00\* | onewire_link > onewire_network | DS28EA00 thermometer | PASS | |
| ds2408 | onewire_link > onewire_network | DS2408 8-channel switch | PASS | |
| ds243x | onewire_link > onewire_network | DS2432 EEPROM | PASS | |
| cfp | mdio | CFP module (clause 45) | PASS | |
| usb_request | usb_signalling > usb_packet | USB low-speed HID device | **FAIL** (host assertion: no answer from the device) | Our harness, the device model: pemu's `UsbLsMonitor` ends a packet only at the next line change after the EOP's J. The model therefore never saw the end of the host's SETUP DATA0 packet, and never answered. |
| eeprom93xx | microwire (stranger) | 93C46 EEPROM | PASS | |
| sipi | lfast (stranger) | SIPI (Zipwire) target | PASS | |
| ook_oregon | ook (stranger) | Oregon Scientific v2.1 sensors | PASS | |
| ook_vis | ook (stranger) | OOK frames | PASS | |
| pjon | pjdl (stranger) | PJON devices | PASS | |

\* = already checked in `sw/pemu/stacked.py` before RULES.md. Here they ran through
the same framework, with stacked.py's scenarios and device models. jtag_stm32's
field check is now an ordered list; stacked.py only checked membership.

### Follow-up 1 (fixes to our harness only): 17 PASS, 1 FAIL, 0 HARNESS-FAULT

There were two fixes, and no expected annotation was changed:

- The UART host now waits 10 character times (`UART_FLUSH`) after its last
  send, so the FIFO and the OSR have emptied before the trace ends. This
  touches every UART conversation that uses `uart_say`.
- The USB device model now ends a packet itself after one bit time of J
  following SE0, as a real device's receiver does.

All 18 were re-run: **17 PASS, 1 FAIL (jtag_ejtag, the predicted decoder
FAIL), 0 harness fault.** The first-run table above stays the result of record.

## Roles and judgment calls (batch 3)

- **UART** (amulet_ascii, arm_itm, arm_tpiu, arm_etmv3, modbus, pan1321):
  Chronium runs the shipped `uart_tx` on engine 0, on uo_out[4] at 32 clocks
  per bit. Where the device answers, the shipped `uart_rx` on engine 1
  (ui_in[3]) gives the host the replies for its assertions.
  - The Amulet and the PAN1321 are Python models.
  - For the three ARM trace decoders there is no device: Chronium plays the
    target's SWO/trace pin.
- **JTAG** (jtag_ejtag, jtag_stm32): Chronium is the probe, running the
  shipped `jtag` program. The TAP models change TDO on the falling TCK edge.
  - The EJTAG model's processor enters debug mode on EjtagBrk. It then does
    one fetch at the dmseg vector, the store that instruction makes, and the
    next fetch, all through PrAcc.
  - Its IDCODE 0x10000A6B is an example value, not a real part's.
- **1-Wire** (ds28ea00, ds2408, ds243x): Chronium is the master, running the
  shipped `onewire` program. The device models extend pemu's
  `OneWireDevice`.
  - The bus runs 4 clocks per µs and is decoded at the matching scaled
    sample rate, as in pemu.independent.
  - The DS2408 activity latch's power-up value (00) is assumed.
  - DS2432 Copy Scratchpad is left out, because it needs the secret and
    SHA-1.
- **MDIO** (cfp): Chronium is the station manager, running the shipped
  `mdio` program. The CFP model reuses pemu's PHY timing, with a clause 45
  header, an address register and post-read increment.
  - **Judgment call:** the program's read threshold Y is 0x2000 instead of
    0x6000. Clause 45 reads (OP 1x) then read, and address and write frames
    write. Y is the program's documented threshold register, so this is a
    configuration choice, not a firmware change.
- **USB** (usb_request): Chronium is the host. `usb_ls_tx` on engine 0
  sends; `usb_ls_rx` on engine 1 records the bus, and the host decodes that
  record for its assertions.
  - The host waits for each EOP by polling the pins, then sends its ACK.
  - On the board, that ACK has to start within 7.5 bit times.
  - usb_request calls every non-control transfer "BULK", including this
    interrupt IN. This is the decoder's wording, used as is.
- **Stranger bases** (eeprom93xx on microwire, sipi on lfast, ook_oregon and
  ook_vis on ook, pjon on pjdl): these run the agent-written programs in
  `stranger/<base>/`, not shipped programs. **They are weaker evidence than
  the rest.**
  - The microwire program has no input. The host therefore checks the 93C46
    model's memory instead of the data it reads. The write time is shortened
    to 100 µs.
  - SIPI: only the initiator's frames are decoded (one wire). The frames are
    chosen so that no LFAST header has 10 equal bits in a row (the decoder's
    edge timeout), and the harness asserts this.
  - OOK: the frames are not sent at Oregon's 1024 bit/s. The decoders do not
    depend on the rate.
  - PJON: no ACK is requested, so there are no replies.
- **Extra warning classes counted:** cs-error, sc-error and error-indication
  (modbus), info (ook), sync_loss (pjdl).

### Named decoder deviations (named before the run; the check asserts what the decoder does)

- amulet_ascii:
  - The get-variable commands are left out, because `handle_read` uses an
    undefined name (`pdata`).
  - SWVR parses nibbles as byte − 0x30, which is right only for 0–9, so the
    word value uses digits only.
  - The decoder ignores the channel direction.
- arm_itm:
  - A software-source string is shown only when a later packet breaks it,
    and it is dropped after a gap. The conversation follows the string with
    more than 16 character times of idle, then a non-printable packet.
  - The PC/function lookup (objdump) is not used.
- arm_etmv3: the `pc` class is not compared, because it needs the program
  image. Format-2 P-headers (cycle-accurate mode) are avoided.
- jtag_ejtag: the FAIL was predicted (see the first run above). It is not
  asserted away: the expected list is the spec's.
- jtag_stm32: the field check is filtered to the BS-TAP and manufacturer texts.
- ds2408:
  - After F5h and C3h, the decoder skips the first byte read, so there is one
    "Success" line and two "PIO sample" lines.
  - The pin-state byte after AAh (channel access write) gets no line.

## Totals over all 57 conversations

| | PASS | FAIL | HARNESS-FAULT |
|---|---|---|---|
| **First run (result of record)**: batch 1 + 2 + 3 | 17 + 15 + 14 = **46** | 2 + 2 + 4 = **8** | 3 + 0 + 0 = **3** |
| Latest run (after the harness fixes), 2026-12-12 | 22 + 15 + 17 = **54** | 0 + 2 + 1 = **3** | **0** |

There are 3 FAILs in the latest run. All three are decoder behaviour at the
pinned commit, and the host assertions held in each:

- mlx90614: predicted before the run.
- nunchuk: not predicted; found after the run.
- jtag_ejtag: predicted before the run.

Every other first-run FAIL or HARNESS-FAULT was in our harness or models (or,
for nrf905, a decoder crash, which the framework labels HARNESS-FAULT). The
latest row is from running all three batches once on the same code
(`--batch spi`, `i2c`, `rest`).

## RTL and the real sigrok-cli (all 57, CI, 2026-12-12)

Workflow: `.github/workflows/sigrok-all.yaml`. The workflow and the harness glue
(`test/test_sigrok_all_rtl.py`, `test/sigrok_all_rtl.py`, and `sigrok_all.run()`
split into record + `judge()` + `go()`) were committed in `95380105`, with a
one-shard manifest fix in `1c810524`, **before** the run of record. Two smoke runs on
ad5626 + mlx90614 (48906602511, 48911725006) are not counted.

- **Model:** `sigrok_all --batch spi|i2c|rest` on a GitHub runner (the current harness,
  i.e. after the batch follow-ups). Traces exported as `.sr`.
- **RTL:** `src/` checked equal to tag `v5-final` (f730c7fc) in every job. Verilator
  (OSS CAD Suite 2026-11-01), cocotb, `tb.v`, the same scenario and device model,
  **every host access over the chip's SPI port** (`test/rtl_bench.py`, SCK = clk/8).
  The RTL trace is judged by the same code (`sigrok_all.judge`). No lockstep with the
  model in this run. 8 shards.
- **sigrok-cli:** 0.7.2 + libsigrokdecode built at the pinned commit (sigrok.yaml's
  build and cache key), on every exported trace, model and RTL. Its annotations are
  judged by the same GO rule (`sigrok_all --cli-judge`) and compared with the
  stand-in's, all decoders and classes: any difference is **judges disagree**.

This is the **first RTL run** of these conversations, and it used the fixed harness
(after the batch 1 and batch 3 follow-ups). The model first runs above stay the
model's result of record.

### Run of record: 48913141967 (commit 7e4fbd72)

Full table: [ci-48913141967.md](ci-48913141967.md).

| | PASS | FAIL | HARNESS-FAULT | no trace |
|---|---|---|---|---|
| Model (stand-in) | 54 | 3 | 0 | |
| RTL (stand-in) | **50** | **6** | **1** | |
| sigrok-cli on the model traces | 52 | 5 | | |
| sigrok-cli on the RTL traces | 48 | 7 | | 2 |

sigrok-cli's annotations equalled the stand-in's on 55 of 57 model traces and 52 of
55 RTL traces. **Judges disagree:** i2cfilter and i2cdemux (both traces: sigrok-cli
exit 1, no annotations) and sipi (RTL trace only, one end sample).

Every non-PASS on the RTL, with the diagnosis made after the run:

| Decoder | RTL | Diagnosis (after the run) |
|---|---|---|
| mlx90614 | FAIL | The decoder, as on the model (below). sigrok-cli: the same. |
| nunchuk | FAIL | The decoder, as on the model. sigrok-cli: the same. |
| jtag_ejtag | FAIL | The decoder, as on the model. sigrok-cli: the same. |
| ad79x0 | FAIL (3 "Complete conversion" lines missing) | The decoder counts a frame's bits by time: `(CS rise - first bit) // bit time` must be exactly 16. Over SPI the host raises CS about 900 clocks after the last bit (the model bench: within one bit), and the two bytes have a 76-clock gap. The 16 bits on the wire are right and the voltages match. A host-speed effect against a timing-based decoder rule; not changed. |
| sipi | FAIL (frames garbled, 3 warnings) | Stranger base. The host pushes each frame's words while `lfast_tx` is already sending; over SPI the pushes are slower than the line, so the program runs dry inside a frame and the line stalls. A host-speed effect on our harness; not changed. On this broken trace the two judges differ by 6 samples on one payload end (judges disagree). |
| usb_request | FAIL (host assertion: no end of packet on the bus) | Our host polls the pins over SPI (one read is about 220 clocks) for an EOP whose SE0 lasts 67 clocks, so it misses it. The low-speed host as written needs a faster host than SPI gives; the ACK-within-7.5-bits rule (noted above) is the same limit. Not changed. |
| pan1321 | HARNESS-FAULT (RX FIFO: got 0 of 5 words) | Our device model: it sent its power-up message at a fixed clock after reset. Over SPI the host's setup takes much longer, so the message went out before `uart_rx` ran. |

### Follow-up 1 (harness fixes only): 48920606840 (fixes `fe65f55f`, run on `79eb60f1`)

Full table: [ci-48920606840.md](ci-48920606840.md). Two fixes, no expected annotation changed:

- pan1321: the device model times its power-up message from the host's TX going high.
- the sigrok-cli judge leaves annotation-less decoders (i2cfilter, i2cdemux) out of `-A`.
  sigrok-cli had exited 1 with no annotations; with the fix both pass and match the
  stand-in, so the cause was our command line, not the decoders.

| | PASS | FAIL | HARNESS-FAULT | no trace |
|---|---|---|---|---|
| Model (stand-in) | 54 | 3 | 0 | |
| RTL (stand-in) | **51** | **6** | **0** | |
| sigrok-cli on the model traces | 54 | 3 | | |
| sigrok-cli on the RTL traces | 51 | 5 | | 1 |

sigrok-cli's annotations equalled the stand-in's on **57 of 57** model traces and 55
of 56 RTL traces (sipi, the broken RTL trace above, is the one). The first-run table
stays the result of record.

### The three decoder bugs, in the real sigrok-cli

On mlx90614, nunchuk and jtag_ejtag, sigrok-cli built at the pinned commit gives
**exactly the stand-in's annotations** on both the model and the RTL traces, in both
runs, so the three FAILs are the decoders' behaviour, not our stand-in's. Upstream
HEAD of libsigrokdecode is still 71f45144 on 2026-12-12 (`git ls-remote`), so all
three are unfixed upstream. Causes in docs/sigrok-all.md.
