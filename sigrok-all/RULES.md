# sigrok-all: every stacked sigrok decoder, pre-registered

Written on 2026-12-11, **before any run of the new conversations**, in the
commit that adds this file. Nothing below changes after that commit; what we
learn goes in [RESULTS.md](RESULTS.md).

## Question

sigrok's libsigrokdecode at the pinned commit
`71f451443029322d57376214c330b518efd84f88` (the one every judge here uses)
has 131 decoders: 68 read logic signals, 63 are stacked on another decoder.
Six stacked ones are already checked in `sw/pemu/independent.py` (dmx512,
lin, midi, sbus_futaba, onewire_network, usb_packet). This campaign covers
**the other 57**: can Chronium hold a real device conversation, over a
protocol it already ships, that sigrok's own device decoder reads exactly as
the device's datasheet says it should?

These are not new wire protocols. The chip's part is the base protocol
(SPI, I2C, UART, JTAG, 1-Wire, MDIO, USB low speed, or one of four bases
written in the stranger test and sweep); the stacked decoder reads the
conversation on top. Results are reported in their own column and are
never added to any protocol count.

## The 57 decoders

Twelve of them (marked *) were already checked in `sw/pemu/stacked.py`
before this file was written; they are re-run here under the same rule and
counted in the 57, and that history is stated in the results.

**Batch 1, SPI (22):** ad5626, ad79x0, ade77xx, adf435x, adns5020, adxl345,
avr_isp, cc1101, enc28j60, ltc242x*, max72xx*, mrf24j40, nes_gamepad,
nrf24l01*, nrf905, rfm12, rgb_led_spi, sdcard_spi*, spiflash*, ssi32,
st25r39xx_spi, x2444m.

**Batch 2, I2C (17):** atsha204a, ds1307*, edid, eeprom24xx*, hdcp,
i2cdemux, i2cfilter, lm75*, ltc26x7, mcp230xx*, mlx90614, mxc6225xu,
nunchuk, pca9571, rtc8564, tca6408a, xfp.

**Batch 3, the rest (18):** UART: amulet_ascii, arm_etmv3, arm_itm,
arm_tpiu, modbus*, pan1321. JTAG: jtag_ejtag, jtag_stm32*. 1-Wire network:
ds2408, ds243x, ds28ea00*. MDIO: cfp. USB (usb_packet): usb_request. On the
stranger/sweep bases (agent-written programs, not shipped programs: weaker,
marked as such): eeprom93xx (microwire), sipi (lfast), ook_oregon and
ook_vis (ook), pjon (pjdl > pjon_link).

## Exclusions

- **z80** is not stacked and not in the 57; it is the one decoder of the
  131 that is physically impossible (27 channels; Chronium drives 15 output
  pins). Stated here so the "all of sigrok" count stays honest.
- **i2cdemux and i2cfilter** emit no annotations (Python output only), so
  they cannot be judged alone. They are judged **through a decoder stacked
  on them**: `i2c > i2cfilter > eeprom24xx` (filter set to the EEPROM's
  address, with traffic to a second device on the same bus that must be
  filtered out) and `i2c > i2cdemux > lm75`. GO for them is the GO of that
  top decoder. If the stand-in or sigrok-cli cannot stack on them, they are
  reported as harness faults, not dropped.
- No other exclusion is planned. If a conversation turns out impossible
  without new firmware or an RTL change, it is reported as FAIL with the
  reason, not removed.

## Method (one framework, one data entry per decoder)

`sw/pemu/sigrok_all.py` holds one **conversation** per decoder: the host
transactions (what the controller sends, from the device's datasheet), the
device replies (a small device model where the decoder reads data back),
and the **expected annotations of the stacked decoder**, written from the
datasheet and the conversation, not copied from decoder output. The
annotation *wording* follows the decoder's own format strings (we have to
spell the line the way sigrok prints it); the *values* in it come from the
spec. The same conversation runs on:

1. **the Python model** (cycle-exact), traces decoded by the stand-in
   (`sw/pemu/sigrok.py`, sigrok's decoders unmodified) and exported as `.sr`
   files for the real sigrok-cli built at the pinned commit (CI);
2. **the RTL** (`src/` at `v5-final`, unchanged) under cocotb, every host
   access over the chip's SPI port, on GitHub-hosted CI only; the RTL trace
   is decoded and judged by the same rule;
3. later, **the Basys 3 board** (`pemu.sigrok_all_board`, a stub tonight):
   captured with the XIAO sigrok-pico, judged by sigrok-cli.

**Roles.** Chronium is always the controller side (engine 0: spi_master,
i2c_master, uart_tx, jtag, onewire, mdio, usb_ls_tx, or the base's agent
program). The device side in simulation is a harness device model (Python),
recorded per decoder in RESULTS.md. For the board, where a decoder needs
both directions on SPI, the plan is engine 0 spi_master + engine 1
spi_device with a pin loopback; there is no I2C target program in
`sw/programs`, so I2C device replies on the board need a real part or the
XIAO, and this is recorded as such.

## GO rule (per decoder)

A decoder is **GO (PASS)** on a run when all hold:

1. the conversation ran to the end (every host-side assertion on the
   replies held);
2. the stacked decoder's annotations, in the classes the conversation
   names, **equal the expected list exactly** (order and text);
3. **no decoder warning or error annotations** from any decoder in the
   stack (the warning/error classes are listed in the code;
   a warning provoked on purpose must be named in the expected list).

Otherwise it is **FAIL**, unless it is a harness fault.

**Harness fault:** the failure is in our test machinery, not in the chip:
the stand-in or sigrok-cli crashes or cannot run that stack, the export or
CI infrastructure breaks, a device model of ours answers wrongly
(e.g. a wrong CRC we computed), or an expected value we wrote contradicts
the datasheet. A harness fault is reported as such, with the cause; it may
be fixed and re-run only in a marked follow-up, and the first result stays
in the table. A known decoder bug at the pinned commit is not a harness
fault: it is reported with a note and the check asserts what the decoder
actually does only where that differs from the datasheet in a way we name.

**Model and RTL are judged separately**; the real sigrok-cli must give
annotations identical to the stand-in on the model traces (as in
`sigrok.yaml`), or the decoder is marked "judges disagree".

## Publication

Every result is published, pass or fail, in [RESULTS.md](RESULTS.md) and
`docs/sigrok-all.md`: decoder, base, roles, model, RTL, notes.
