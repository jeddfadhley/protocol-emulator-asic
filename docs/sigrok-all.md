# sigrok-all: Chronium talking to devices that sigrok decodes

sigrok has 63 stacked decoders. Each one reads a device's conversation on top of a
bus decoder, such as an EEPROM over I²C or an SD card over SPI. Six were already
checked. This page covers the other 57.

For each one we asked one question. Can Chronium hold the device's conversation,
over a protocol it already ships, so that sigrok's own decoder reads it exactly as
the datasheet says?

These are conversations, not new wire protocols. They are never added to the
protocol count.

## Method

The rules were written and committed before any run
([RULES.md](../sigrok-all/RULES.md)). Each decoder has one conversation in
`sw/pemu/sigrok_all.py`.

- **Chronium** is the controller. It runs a shipped program: `spi_master`,
  `i2c_master`, `uart_tx`, `jtag`, `onewire`, `mdio` or the USB pair. Five decoders
  sit on bases from the stranger test, which run agent-written programs.
- **The device** is a Python model of the part.
- **The expected annotations** come from the datasheet. Only their wording follows
  the decoder's format strings.

A decoder passes when the conversation finishes, the annotations equal the expected
list exactly, and no decoder in the stack warns.

The same conversation ran in three places.

| Run | What runs | Judge |
|---|---|---|
| Model | The cycle-exact Python model of the chip | Our stand-in for libsigrokdecode, with sigrok's decoders unmodified |
| RTL | `src/` at tag `v5-final`, Verilator and cocotb, every host access over the chip's SPI port | The same stand-in and the same rule |
| sigrok-cli | Every model and RTL trace, exported as a `.sr` file | sigrok-cli 0.7.2 with libsigrokdecode built at the pinned commit 71f45144, by the same rule |

If sigrok-cli's annotations differ from the stand-in's on a trace, that trace is
marked **judges disagree**.

## Results

The first run of each step is the result of record. Fixes to our own harness
were then re-run as labelled follow-ups.

| Step | First run (of record) | Latest follow-up |
|---|---|---|
| Model | 46 PASS, 8 FAIL, 3 harness fault | 54 PASS, 3 FAIL |
| RTL ([run 48913141967](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48913141967)) | 50 PASS, 6 FAIL, 1 harness fault | 51 PASS, 6 FAIL ([run 48920606840](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48920606840)) |
| sigrok-cli, model traces | 52 PASS, 5 FAIL, 2 traces where the judges disagree | 54 PASS, 3 FAIL, all 57 identical to the stand-in |
| sigrok-cli, RTL traces | 48 PASS, 7 FAIL, 3 traces where the judges disagree | 51 PASS, 5 FAIL, 1 where the judges disagree |

The RTL run is the first RTL run of these conversations. It used the harness as
fixed after the model follow-ups. The model's own first runs were on 11 and
12 December ([RESULTS.md](../sigrok-all/RESULTS.md)).

In the table, an arrow shows the first run, then the latest. An asterisk marks
judges disagree. Decoders with a star were already checked in `sw/pemu/stacked.py`
before the rules were written.

| Decoder | Base | Chronium runs | Model | RTL | sigrok-cli, model trace | sigrok-cli, RTL trace | Notes |
|---|---|---|---|---|---|---|---|
| ad5626 | spi | spi_master | PASS | PASS | PASS | PASS |  |
| ad79x0 | spi | spi_master | PASS | FAIL | PASS | FAIL | RTL: decoder counts bits by time; the SPI host raises CS late |
| ade77xx | spi | spi_master | PASS | PASS | PASS | PASS |  |
| adf435x | spi | spi_master | PASS | PASS | PASS | PASS |  |
| adns5020 | spi | spi_master | PASS | PASS | PASS | PASS |  |
| adxl345 | spi | spi_master | PASS | PASS | PASS | PASS |  |
| avr_isp | spi | spi_master | FAIL → PASS | PASS | PASS | PASS | model first run: our device model |
| cc1101 | spi | spi_master | PASS | PASS | PASS | PASS |  |
| enc28j60 | spi | spi_master | PASS | PASS | PASS | PASS |  |
| mrf24j40 | spi | spi_master | PASS | PASS | PASS | PASS |  |
| nes_gamepad | spi | spi_master | PASS | PASS | PASS | PASS |  |
| nrf905 | spi | spi_master | HF → PASS | PASS | PASS | PASS | model first run: decoder crash on CHANNEL_CONFIG (left out after) |
| rfm12 | spi | spi_master | PASS | PASS | PASS | PASS |  |
| rgb_led_spi | spi | spi_master | FAIL → PASS | PASS | PASS | PASS | model first run: our device model |
| ssi32 | spi | spi_master | HF → PASS | PASS | PASS | PASS | model first run: our reply code; no public datasheet |
| st25r39xx_spi | spi | spi_master | PASS | PASS | PASS | PASS |  |
| x2444m | spi | spi_master | HF → PASS | PASS | PASS | PASS | model first run: our device model |
| ltc242x* | spi | spi_master | PASS | PASS | PASS | PASS |  |
| max72xx* | spi | spi_master | PASS | PASS | PASS | PASS |  |
| nrf24l01* | spi | spi_master | PASS | PASS | PASS | PASS |  |
| sdcard_spi* | spi | spi_master | PASS | PASS | PASS | PASS |  |
| spiflash* | spi | spi_master | PASS | PASS | PASS | PASS |  |
| atsha204a | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| edid | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| hdcp | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| i2cfilter | i2c | i2c_master | PASS | PASS | FAIL* → PASS | FAIL* → PASS | via eeprom24xx; sigrok-cli first run: our -A argument |
| i2cdemux | i2c | i2c_master | PASS | PASS | FAIL* → PASS | FAIL* → PASS | via lm75; sigrok-cli first run: our -A argument |
| ltc26x7 | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| mlx90614 | i2c | i2c_master | FAIL | FAIL | FAIL | FAIL | decoder bug (predicted before the run) |
| mxc6225xu | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| nunchuk | i2c | i2c_master | FAIL | FAIL | FAIL | FAIL | decoder bug (found after the run) |
| pca9571 | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| rtc8564 | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| tca6408a | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| xfp | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| ds1307* | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| eeprom24xx* | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| lm75* | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| mcp230xx* | i2c | i2c_master | PASS | PASS | PASS | PASS |  |
| amulet_ascii | uart | uart_tx | PASS | PASS | PASS | PASS |  |
| arm_itm | uart | uart_tx | FAIL → PASS | PASS | PASS | PASS | model first run: our host stopped too early |
| arm_tpiu | uart | uart_tx | PASS | PASS | PASS | PASS |  |
| arm_etmv3 | uart | uart_tx | FAIL → PASS | PASS | PASS | PASS | model first run: our host stopped too early |
| modbus* | uart | uart_tx | PASS | PASS | PASS | PASS |  |
| pan1321 | uart | uart_tx | PASS | HF → PASS | PASS | no trace → PASS | RTL first run: our model sent its hello too early |
| jtag_ejtag | jtag | jtag | FAIL | FAIL | FAIL | FAIL | decoder bug (predicted before the run) |
| jtag_stm32* | jtag | jtag | PASS | PASS | PASS | PASS |  |
| ds28ea00* | onewire_link | onewire | PASS | PASS | PASS | PASS |  |
| ds2408 | onewire_link | onewire | PASS | PASS | PASS | PASS |  |
| ds243x | onewire_link | onewire | PASS | PASS | PASS | PASS |  |
| cfp | mdio | mdio | PASS | PASS | PASS | PASS |  |
| usb_request | usb_signalling | usb_ls_tx/rx | FAIL → PASS | FAIL | PASS | no trace | RTL: host cannot poll a 67-clock SE0 over SPI |
| eeprom93xx | microwire | stranger microwire | PASS | PASS | PASS | PASS | weaker (stranger base) |
| sipi | lfast | stranger lfast | PASS | FAIL | PASS | FAIL* | weaker (stranger base). RTL: host too slow to keep the frame fed |
| ook_oregon | ook | stranger ook | PASS | PASS | PASS | PASS | weaker (stranger base) |
| ook_vis | ook | stranger ook | PASS | PASS | PASS | PASS | weaker (stranger base) |
| pjon | pjdl | stranger pjdl | PASS | PASS | PASS | PASS | weaker (stranger base) |

## The failures

**Three decoder bugs.** mlx90614, nunchuk and jtag_ejtag fail on the model and on
the RTL. The real sigrok-cli gives exactly the stand-in's annotations on every one
of these traces. The host checks on the replies held in all three. libsigrokdecode's
upstream HEAD is still 71f45144 on 12 December 2026, so none of the three is fixed.

| Decoder | Cause in the decoder |
|---|---|
| mlx90614 | After the repeated start it waits for `ADDRESS WRITE` and then `DATA WRITE` (`mlx90614/pd.py`, lines 63-68). An SMBus read word has `ADDRESS READ` and `DATA READ` there. So it never prints a temperature. |
| nunchuk | `handle_reg_0x05` sets `self.reg = 0` (`nunchuk/pd.py:127`). The caller then adds 1 (`pd.py:187`), and nothing resets it. Every read after the first starts at register 1, so the summary is lost. |
| jtag_ejtag | The jtag decoder emits `NEW STATE UPDATE-DR` (`jtag/pd.py:177`) before that scan's DR TDI data (`jtag/pd.py:211`). So jtag_ejtag labels each scan with the previous scan's register and data. |

**Three RTL-only failures.** Each comes from the host being slower over SPI. One
register access over the SPI port takes about 220 clocks. On the model bench it
takes one.

- **ad79x0.** The decoder counts a frame's bits by time. It needs the CS rise
  within one bit time of the 16th bit. Our host raises CS about 900 clocks later.
  The 16 bits on the wire and the voltages are right.
- **sipi.** The host feeds each frame while the program is already sending it. Over
  SPI the feed is slower than the line, so the frame stalls halfway. This is also the
  one trace where the judges disagree, by 6 samples on one payload end.
- **usb_request.** The host watches the pins for the end of each packet. The end
  marker lasts 67 clocks, and one pin read takes about 220. The host misses it.

None of these was changed after the run. Each is a host-timing limit of this
harness, not a wrong frame from the chip.

## Limits

- The device side is always our Python model, not a real part. The Basys 3 board
  step has not run.
- eeprom93xx, sipi, ook_oregon, ook_vis and pjon run on agent-written stranger
  programs, not shipped programs. They are weaker evidence.
- ssi32 has no public datasheet. Its conversation follows the decoder's source.
- Several conversations leave out commands that crash a decoder, or assert what a
  decoder prints where it differs from the datasheet. Each is named in
  [RESULTS.md](../sigrok-all/RESULTS.md) and was named before the run.
- The RTL run did not run the model in lockstep with the RTL.
- i2cfilter and i2cdemux print nothing themselves. They are judged through
  eeprom24xx and lm75 stacked on them.
