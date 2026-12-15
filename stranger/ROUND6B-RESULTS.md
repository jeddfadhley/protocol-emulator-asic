# Round 8 (files: round6b): results

Pre-registration: [ROUND6B-PREREG.md](ROUND6B-PREREG.md), commit `4982533b`, pushed 15 Dec 2026 at 20:45:04Z, before any board run ([PREREG](round6b/PREREG)). The owner predicted **34 PASS, range 30 to 36**.

## Headline

**36 of 37 capturable attempts decode from the Basys 3's pins with `send()` carried by the chip's packet RAM and DMA, by both judges.**

With `send()` carried word by word over USB, 19 of 37 decoded in [Round 6](ROUND6-BOARD-RESULTS.md) by one judge, 21 in Round 7c (the result of record for that method) and 27 in Round 7d, both by both judges. Those counts stand. This count is never added to them.

The result is above the predicted 34 and at the top of the range. The one FAIL, `dcf77`, was classed C in advance: it fails on the model with either `send()`. Its program declares a 10 kHz chip clock, at which its own SPI host traffic misses the first minute marker ([RTL-SPI-ALL-RESULTS.md](RTL-SPI-ALL-RESULTS.md)).

## Runs

- Board: Basys 3, bitstream SHA-256 `350824c4…` (Rounds 6 to 7d), lock RTL. Analyser: XIAO RP2040 running sigrok-pico.
- Group 1, 30 attempts; group 2, 5 attempts; group 3, 2 attempts. Every wiring check and input check passed first time. Every attempt is try 1.
- Second judge: sigrok-cli 0.7.2 on GitHub, run [49646688995](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49646688995). It agreed with the stand-in judge on all 37. The witness check reports 37 of 37 witnesses hold.

## Control (uncounted, declared in the pre-registration)

With the same board and wiring, `rc_encode` and `miller` ran with the old `send()`, word by word over USB. Both FAIL, as predicted: 0 of 10 and 0 of 12 ([control/](round6b/control/)). Minutes earlier, with the new `send()`, both passed. The change of `send()` made the difference, not the board or the wiring.

## Notes, in the order they happened

1. Before the run, an uncounted link check on the board passed: a 0.999 ms read round trip and a 200-word send in 6.5 ms. No hand-in program ran.
2. The preflight first failed twice because Claude launched it without the start script's library path. It then passed (8 of 8) when launched as the start script does. Preflight decodes a dry-run capture and runs no hand-in on the board.
3. The XIAO had to be flashed with the sigrok-pico firmware twice, before any wiring check.
4. The runner's log header says "round7d run" because the runner is a byte copy of Round 7d's. It records this round's pre-registration commit.

## Both judges, every attempt

| attempt | capture | stand-in | sigrok-cli 0.7.2 | verdict | notes |
|---|---|---|---|---|---|
| `usb_power_delivery` | stream 5 MHz | PASS | PASS | **PASS** | 8/8 in order, 0 warnings |
| `morse` | stream 5 MHz | PASS | PASS | **PASS** | 18/18 in order, 0 warnings |
| `rc_encode` | stream 5 MHz | PASS | PASS | **PASS** | 10/10 in order, 0 warnings |
| `em4305` | stream 1 MHz | PASS | PASS | **PASS** | 34/34 in order, 0 warnings |
| `ir_sirc` | stream 5 MHz | PASS | PASS | **PASS** | 7/7 in order, 0 warnings |
| `ir_rc6` | stream 5 MHz | PASS | PASS | **PASS** | 8/8 in order, 0 warnings |
| `t55xx` | stream 1 MHz | PASS | PASS | **PASS** | 8/8 in order, 0 warnings |
| `dsi` | stream 5 MHz | PASS | PASS | **PASS** | 16/16 in order, 0 warnings |
| `caliper` | stream 5 MHz | PASS | PASS | **PASS** | 16/16 in order, 0 warnings |
| `counter` | burst 30 MHz | PASS | PASS | **PASS** | 183/183 in order, 0 warnings |
| `dcf77` | stream 5 MHz | FAIL | FAIL | **FAIL** | 2/177 in order, 0 warnings |
| `em4100` | stream 5 MHz | PASS | PASS | **PASS** | 3/3 in order, 0 warnings |
| `miller` | stream 5 MHz | PASS | PASS | **PASS** | 12/12 in order, 0 warnings |
| `ook` | burst 15 MHz | PASS | PASS | **PASS** | 272/272 in order, 0 warnings |
| `sae_j1850_vpw` | stream 5 MHz | PASS | PASS | **PASS** | 42/42 in order, 0 warnings |
| `sdq` | stream 5 MHz | PASS | PASS | **PASS** | 41/41 in order, 0 warnings |
| `spdif` | burst 15 MHz | PASS | PASS | **PASS** | 31/31 in order, 0 warnings |
| `stepper_motor` | burst 30 MHz | PASS | PASS | **PASS** | 134/134 in order, 0 warnings |
| `am230x` | stream 5 MHz | PASS | PASS | **PASS** | 40/40 in order, 0 warnings |
| `dali` | stream 5 MHz | PASS | PASS | **PASS** | 18/18 in order, 0 warnings |
| `ir_nec` | stream 5 MHz | PASS | PASS | **PASS** | 8/8 in order, 0 warnings |
| `onewire_link` | stream 5 MHz | PASS | PASS | **PASS** | 88/88 in order, 0 warnings |
| `ps2` | stream 5 MHz | PASS | PASS | **PASS** | 16/16 in order, 0 warnings |
| `rgb_led_ws281x` | burst 10 MHz | PASS | PASS | **PASS** | 27/27 in order, 0 warnings |
| `uart` | stream 5 MHz | PASS | PASS | **PASS** | 25/25 in order, 0 warnings |
| `usb_signalling` | burst 10 MHz | PASS | PASS | **PASS** | 488/488 in order, 0 warnings |
| `pjdl-r4` | stream 5 MHz | PASS | PASS | **PASS** | 5/5 in order, 0 warnings |
| `qi-r4` | stream 5 MHz | PASS | PASS | **PASS** | 6/6 in order, 0 warnings |
| `ir_rc5-r4` | stream 5 MHz | PASS | PASS | **PASS** | 16/16 in order, 0 warnings |
| `ir_irmp-r4` | stream 5 MHz | PASS | PASS | **PASS** | 8/8 in order, 0 warnings |
| `sda2506` | stream 5 MHz | PASS | PASS | **PASS** | 24/24 in order, 0 warnings |
| `microwire` | burst 15 MHz | PASS | PASS | **PASS** | 288/288 in order, 0 warnings |
| `sle44xx` | stream 5 MHz | PASS | PASS | **PASS** | 12/12 in order, 0 warnings |
| `xy2-100` | burst 20 MHz | PASS | PASS | **PASS** | 24/24 in order, 0 warnings |
| `graycode` | stream 5 MHz | PASS | PASS | **PASS** | 64/64 in order, 0 warnings |
| `i2c` | stream 5 MHz | PASS | PASS | **PASS** | 49/49 in order, 0 warnings |
| `wiegand` | stream 5 MHz | PASS | PASS | **PASS** | 8/8 in order, 0 warnings |

Cannot capture (declared in advance, not counted in M):

| attempt | class | reason |
|---|---|---|
| `cec` | STIMULUS | the scenario needs its device model (attached 1, run_until 0); without it: scenario raised RuntimeError('ACK bits 0x3, expected 0x0') |
| `aud` | CHANNELS | decoder reads 6 pins [8, 9, 10, 11, 12, 13]; the bench has 4 channels |
| `lfast` | RATE | shortest pulse 10 clocks (200 ns) needs >= 20.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 41.4 ms |
| `seven_segment` | CHANNELS | decoder reads 7 pins [7, 8, 9, 10, 11, 12, 13]; the bench has 4 channels |
| `tdm_audio` | RATE | shortest pulse 4 clocks (80 ns) needs >= 50.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 14.1 ms |
| `maple_bus` | RATE | shortest pulse 10 clocks (200 ns) needs >= 20.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 13.3 ms |
| `flexray` | RATE | shortest pulse 5 clocks (100 ns) needs >= 40.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 77.3 ms |
| `ac97` | RATE | shortest pulse 2 clocks (40 ns) needs >= 100.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 7.8 ms |
| `avr_pdi` | STIMULUS | without its device models the model's own pins do not decode (judge.py's rule, one sample per clock): the bench cannot produce the replies |
| `guess_bitrate` | RATE | the model's own pins decode at one sample per clock, but no capture the XIAO can make does (tried: stream 5 MHz; burst 10 MHz; burst 15 MHz; burst 20 MHz) |
| `ieee488` | STIMULUS | decoder reads ui_in bits [16, 17], driven by a device model |
| `lpc` | CHANNELS | decoder reads 6 pins [0, 1, 2, 3, 4, 5]; the bench has 4 channels |
| `mcs48` | CHANNELS | decoder reads 14 pins [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]; the bench has 4 channels |
| `numbers_and_state` | CHANNELS | decoder reads 15 pins [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]; the bench has 4 channels |
| `parallel` | CHANNELS | decoder reads 10 pins [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]; the bench has 4 channels |
| `pwm` | RATE | the model's own pins decode at one sample per clock, but no capture the XIAO can make does (tried: burst 20 MHz) |
| `signature` | RATE | shortest pulse 4 clocks (80 ns) needs >= 50.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 26.5 ms |
| `timing` | RATE | shortest pulse 5 clocks (100 ns) needs >= 40.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 39.9 ms |
| `tlc5620` | RATE | shortest pulse 8 clocks (160 ns) needs >= 25.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 6.5 ms |
| `can` | STIMULUS | the scenario needs its device model (attached 1, run_until 0); without it: scenario raised AssertionError('ACKed 0 of 12 frames') |
| `i2s` | RATE | shortest pulse 4 clocks (80 ns) needs >= 50.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 12.0 ms |
| `jtag` | STIMULUS | decoder reads ui_in bits [16], driven by a device model |
| `mdio` | STIMULUS | the scenario needs its device model (attached 1, run_until 0); without it: scenario raised AssertionError('frame 6C6F FFFF: read back 6C6F FFFF, expected data 9656') |
| `sdcard_sd` | STIMULUS | the scenario needs its device model (attached 1, run_until 0); without it: scenario raised TimeoutError('dry run: over 400000000 clocks') |
| `spi` | RATE | shortest pulse 3 clocks (60 ns) needs >= 66.67 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 21.0 ms |
| `swd` | STIMULUS | the scenario needs its device model (attached 1, run_until 0); without it: scenario raised AssertionError([7]) |
| `z80` | CHANNELS | decoder reads 13 pins [0, 1, 2, 3, 4, 7, 8, 9, 10, 11, 12, 13, 14]; the bench has 4 channels |
| `jitter-r4` | RATE | shortest pulse 1 clocks (20 ns) needs >= 200.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 9.9 ms |
| `st7735-r4` | RATE | shortest pulse 2 clocks (40 ns) needs >= 100.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 58.4 ms |
| `cjtag-r4` | RATE | shortest pulse 4 clocks (80 ns) needs >= 50.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 15.6 ms |
| `swim-r4` | STIMULUS | the scenario needs its device model (attached 1, run_until 1); without it: scenario raised NotImplementedError('run_until needs a device model; the board has none') |

Judged try and witness folder:

| attempt | try | folder |
|---|---|---|
| `am230x` | try 1 | `am230x.try1/` |
| `caliper` | try 1 | `caliper.try1/` |
| `counter` | try 1 | `counter.try1/` |
| `dali` | try 1 | `dali.try1/` |
| `dcf77` | try 1 | `dcf77.try1/` |
| `dsi` | try 1 | `dsi.try1/` |
| `em4100` | try 1 | `em4100.try1/` |
| `em4305` | try 1 | `em4305.try1/` |
| `graycode` | try 1 | `graycode.try1/` |
| `i2c` | try 1 | `i2c.try1/` |
| `ir_irmp-r4` | try 1 | `ir_irmp-r4.try1/` |
| `ir_nec` | try 1 | `ir_nec.try1/` |
| `ir_rc5-r4` | try 1 | `ir_rc5-r4.try1/` |
| `ir_rc6` | try 1 | `ir_rc6.try1/` |
| `ir_sirc` | try 1 | `ir_sirc.try1/` |
| `microwire` | try 1 | `microwire.try1/` |
| `miller` | try 1 | `miller.try1/` |
| `morse` | try 1 | `morse.try1/` |
| `onewire_link` | try 1 | `onewire_link.try1/` |
| `ook` | try 1 | `ook.try1/` |
| `pjdl-r4` | try 1 | `pjdl-r4.try1/` |
| `ps2` | try 1 | `ps2.try1/` |
| `qi-r4` | try 1 | `qi-r4.try1/` |
| `rc_encode` | try 1 | `rc_encode.try1/` |
| `rgb_led_ws281x` | try 1 | `rgb_led_ws281x.try1/` |
| `sae_j1850_vpw` | try 1 | `sae_j1850_vpw.try1/` |
| `sda2506` | try 1 | `sda2506.try1/` |
| `sdq` | try 1 | `sdq.try1/` |
| `sle44xx` | try 1 | `sle44xx.try1/` |
| `spdif` | try 1 | `spdif.try1/` |
| `stepper_motor` | try 1 | `stepper_motor.try1/` |
| `t55xx` | try 1 | `t55xx.try1/` |
| `uart` | try 1 | `uart.try1/` |
| `usb_power_delivery` | try 1 | `usb_power_delivery.try1/` |
| `usb_signalling` | try 1 | `usb_signalling.try1/` |
| `wiegand` | try 1 | `wiegand.try1/` |
| `xy2-100` | try 1 | `xy2-100.try1/` |
