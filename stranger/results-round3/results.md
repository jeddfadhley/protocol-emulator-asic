Seeded with the drand randomness `30255df0de34969c30df07bd100168f00dddbe06d84ac50419efb2474f95ab97`.

| protocol | judges | messages shown | other texts | warnings/errors | instructions loaded | .pasm (instructions) | clocks | NOTES.md |
|---|---|---|---|---|---|---|---|---|
| `am230x` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 40/40 | 0 | 0 | 6, 39 | am230x_ctrl.pasm: 6, am230x_sensor.pasm: 39 | 2329640 | yes |
| `can` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 31/31 | 0 | 0 | 55 | can_tx.pasm: 55 | 105604 | yes |
| `dali` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 18/18 | 0 | 0 | 12 | dali_tx.pasm: 12 | 7750838 | yes |
| `graycode` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 64/64 | 0 | 0 | 37 | gray_tx.pasm: 37 | 13615 | yes |
| `i2c` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 49/49 | 0 | 0 | 28 | i2c_tx.pasm: 28 | 100030 | yes |
| `i2s` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 16/16 | 0 | 0 | 12 | i2s_tx.pasm: 12 | 8728 | yes |
| `ir_nec` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 8/8 | 0 | 0 | 62 | nec_tx.pasm: 62 | 1050809 | yes |
| `jtag` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 20/20 | 0 | 0 | 27 | jtag.pasm: 27 | 5148 | yes |
| `mdio` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 20/20 | 0 | 0 | 15 | mdio_master.pasm: 15 | 41512 | yes |
| `onewire_link` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 88/88 | 0 | 0 | 61 | onewire_master.pasm: 61 | 664879 | yes |
| `ps2` | stand-in PASS; Ubuntu decoders (report only) FAIL (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 16/16 | 0 | 0 | 13 | ps2_dev_tx.pasm: 13 | 738033 | yes |
| `rgb_led_ws281x` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 27/27 | 0 | 0 | 10 | ws281x_tx.pasm: 10 | 64779 | yes |
| `sdcard_sd` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 27/27 | 0 | 0 | 36 | sd_host.pasm: 36 | 29618 | yes |
| `spi` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 79/79 | 0 | 0 | 5 | spi_tx.pasm: 5 | 4468 | yes |
| `swd` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 24/24 | 0 | 0 | 64 | swd_host.pasm: 64 | 24943 | yes |
| `uart` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 25/25 | 0 | 0 | 6 | uart_tx.pasm: 6 | 111105 | yes |
| `usb_signalling` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 488/488 | 0 | 0 | 108 | usb_ls_tx.pasm: 108 | 23245 | yes |
| `wiegand` | stand-in PASS; Ubuntu decoders (report only) PASS (anns differ); Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 8/8 | 0 | 0 | 46 | wiegand_tx.pasm: 46 | 3843064 | yes |
| `z80` | stand-in PASS; Ubuntu decoders (report only) PASS; Ubuntu sigrok-cli PASS; sigrok-cli 0.7.2 PASS | 60/60 | 0 | 0 | 26 | z80_bus.pasm: 26 | 13975 | yes |

*judges*: PASS needs every judge to say PASS (amendment of 2026-12-05); the Ubuntu-decoders run is report only. *messages shown*: expected texts the stand-in's decoder showed, in order; *other texts*: the other texts of that class it showed. The grade and its reason are set by hand from NOTES.md and the transcript.
