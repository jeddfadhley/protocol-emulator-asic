# All 68 blind attempts on the lock RTL through the real SPI port: results

Method and pass rule: [RTL-SPI-ALL.md](RTL-SPI-ALL.md), committed and pushed in b30a38e2
before the run. Run: [48439202059](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48439202059)
(workflow [rtl-spi-all.yaml](../.github/workflows/rtl-spi-all.yaml), commit b30a38e2,
69 jobs, all completed). Every job first checked that `src/` and `sw/pemu/model.py`
equal the lock commit 05ab6850 and that the attempt directory equals its source
commit (05cb9175 for the 60, 0c807580 for round 4).

## Headline

**65 of 68 pass through real SPI on the lock RTL.**

- **RTL/model mismatch: none.** In all 68 attempts the RTL's pins and host read
  data equalled the reference model's on every clock, 155,376,762 clocks and 596,126 host reads in total.
- **Failures: `lfast`, `flexray` and `dcf77`.** All three are host-speed limits
  (cause (a)). None is a harness fault (c), and none is a mismatch (b).
- **Judges.** On 67 of the 68 RTL traces, sigrok-cli 0.7.2 and the stand-in gave
  identical annotations. On `lfast`'s failing trace they differ by 7 samples in
  the end of one payload annotation; both judges say FAIL.
- **`ir_irmp-r4`.** It passes both judges here, with sigrok-cli 0.7.2 and libirmp.

## Per attempt

SCK is clk/8, the manual's maximum. A host register access costs 204 clocks
through SPI, so one access per 204 clocks is available: 245,098 accesses/s, or
490,196 data bytes/s at 50 MHz. The required and available bandwidth for the
three failures are in the failure analysis below. Every passing attempt met its
host-rate needs, by construction of the verdict. Run ID for every row:
48439202059.

| round | attempt | chip clock / SCK | RTL clocks | RTL pins = model every clock | stand-in on RTL trace | sigrok-cli 0.7.2 on RTL trace | verdict |
|---|---|---|---|---|---|---|---|
| test1 | `cec` | 50 MHz / 6.25 MHz | 38,217,927 | yes (38,217,927 clocks) | PASS (4/4, 0 warn) | PASS | **PASS** |
| test1 | `aud` | 50 MHz / 6.25 MHz | 22,807 | yes (22,807 clocks) | PASS (24/24, 0 warn) | PASS | **PASS** |
| test1 | `lfast` | 50 MHz / 6.25 MHz | 36,403 | yes (36,403 clocks) | FAIL (144/192, 58 warn) | FAIL (anns differ) | **FAIL** |
| test1 | `seven_segment` | 50 MHz / 6.25 MHz | 24,563 | yes (24,563 clocks) | PASS (33/33, 0 warn) | PASS | **PASS** |
| test1 | `usb_power_delivery` | 50 MHz / 6.25 MHz | 505,379 | yes (505,379 clocks) | PASS (8/8, 0 warn) | PASS | **PASS** |
| test1 | `morse` | 50 MHz / 6.25 MHz | 175,131 | yes (175,131 clocks) | PASS (18/18, 0 warn) | PASS | **PASS** |
| test1 | `rc_encode` | 50 MHz / 6.25 MHz | 60,489 | yes (60,489 clocks) | PASS (10/10, 0 warn) | PASS | **PASS** |
| test1 | `sda2506` | 50 MHz / 6.25 MHz | 44,723 | yes (44,723 clocks) | PASS (24/24, 0 warn) | PASS | **PASS** |
| test1 | `microwire` | 50 MHz / 6.25 MHz | 23,423 | yes (23,423 clocks) | PASS (288/288, 0 warn) | PASS | **PASS** |
| test2 | `sle44xx` | 50 MHz / 6.25 MHz | 334,987 | yes (334,987 clocks) | PASS (12/12, 0 warn) | PASS | **PASS** |
| test2 | `em4305` | 50 MHz / 6.25 MHz | 5,833,639 | yes (5,833,639 clocks) | PASS (34/34, 0 warn) | PASS | **PASS** |
| test2 | `ir_sirc` | 50 MHz / 6.25 MHz | 14,231,783 | yes (14,231,783 clocks) | PASS (7/7, 0 warn) | PASS | **PASS** |
| test2 | `ir_rc6` | 50 MHz / 6.25 MHz | 13,661,767 | yes (13,661,767 clocks) | PASS (8/8, 0 warn) | PASS | **PASS** |
| test2 | `tdm_audio` | 50 MHz / 6.25 MHz | 14,711 | yes (14,711 clocks) | PASS (40/40, 0 warn) | PASS | **PASS** |
| test2 | `t55xx` | 50 MHz / 6.25 MHz | 13,791,523 | yes (13,791,523 clocks) | PASS (8/8, 0 warn) | PASS | **PASS** |
| test2 | `maple_bus` | 50 MHz / 6.25 MHz | 41,221 | yes (41,221 clocks) | PASS (24/24, 0 warn) | PASS | **PASS** |
| test2 | `xy2-100` | 50 MHz / 6.25 MHz | 23,735 | yes (23,735 clocks) | PASS (24/24, 0 warn) | PASS | **PASS** |
| test2 | `flexray` | 50 MHz / 6.25 MHz | 77,887 | yes (77,887 clocks) | FAIL (610/296, 0 warn) | FAIL | **FAIL** |
| test2 | `dsi` | 50 MHz / 6.25 MHz | 10,458,215 | yes (10,458,215 clocks) | PASS (16/16, 0 warn) | PASS | **PASS** |
| sweep | `ac97` | 50 MHz / 6.25 MHz | 25,235 | yes (25,235 clocks) | PASS (78/78, 0 warn) | PASS | **PASS** |
| sweep | `avr_pdi` | 50 MHz / 6.25 MHz | 26,503 | yes (26,503 clocks) | PASS (14/14, 0 warn) | PASS | **PASS** |
| sweep | `caliper` | 50 MHz / 6.25 MHz | 129,683 | yes (129,683 clocks) | PASS (16/16, 0 warn) | PASS | **PASS** |
| sweep | `counter` | 50 MHz / 6.25 MHz | 10,149 | yes (10,149 clocks) | PASS (183/183, 0 warn) | PASS | **PASS** |
| sweep | `dcf77` | 0.01 MHz / 0.00125 MHz | 1,810,000 | yes (1,810,000 clocks) | FAIL (117/177, 0 warn) | FAIL | **FAIL** |
| sweep | `em4100` | 50 MHz / 6.25 MHz | 5,084,423 | yes (5,084,423 clocks) | PASS (3/3, 0 warn) | PASS | **PASS** |
| sweep | `guess_bitrate` | 50 MHz / 6.25 MHz | 312,935 | yes (312,935 clocks) | PASS (11/11, 0 warn) | PASS | **PASS** |
| sweep | `ieee488` | 50 MHz / 6.25 MHz | 30,561 | yes (30,561 clocks) | PASS (61/61, 0 warn) | PASS | **PASS** |
| sweep | `lpc` | 50 MHz / 6.25 MHz | 29,031 | yes (29,031 clocks) | PASS (16/16, 0 warn) | PASS | **PASS** |
| sweep | `mcs48` | 50 MHz / 6.25 MHz | 16,315 | yes (16,315 clocks) | PASS (24/24, 0 warn) | PASS | **PASS** |
| sweep | `miller` | 50 MHz / 6.25 MHz | 405,487 | yes (405,487 clocks) | PASS (12/12, 0 warn) | PASS | **PASS** |
| sweep | `numbers_and_state` | 50 MHz / 6.25 MHz | 16,315 | yes (16,315 clocks) | PASS (49/49, 0 warn) | PASS | **PASS** |
| sweep | `ook` | 50 MHz / 6.25 MHz | 28,563 | yes (28,563 clocks) | PASS (272/272, 0 warn) | PASS | **PASS** |
| sweep | `parallel` | 50 MHz / 6.25 MHz | 17,667 | yes (17,667 clocks) | PASS (45/45, 0 warn) | PASS | **PASS** |
| sweep | `pwm` | 50 MHz / 6.25 MHz | 99,641 | yes (99,641 clocks) | PASS (40/40, 0 warn) | PASS | **PASS** |
| sweep | `sae_j1850_vpw` | 50 MHz / 6.25 MHz | 2,206,983 | yes (2,206,983 clocks) | PASS (42/42, 0 warn) | PASS | **PASS** |
| sweep | `sdq` | 50 MHz / 6.25 MHz | 251,767 | yes (251,767 clocks) | PASS (41/41, 0 warn) | PASS | **PASS** |
| sweep | `signature` | 50 MHz / 6.25 MHz | 24,031 | yes (24,031 clocks) | PASS (12/12, 0 warn) | PASS | **PASS** |
| sweep | `spdif` | 50 MHz / 6.25 MHz | 53,635 | yes (53,635 clocks) | PASS (31/31, 0 warn) | PASS | **PASS** |
| sweep | `stepper_motor` | 50 MHz / 6.25 MHz | 59,546 | yes (59,546 clocks) | PASS (134/134, 0 warn) | PASS | **PASS** |
| sweep | `timing` | 50 MHz / 6.25 MHz | 1,343,592 | yes (1,343,592 clocks) | PASS (200/200, 0 warn) | PASS | **PASS** |
| sweep | `tlc5620` | 50 MHz / 6.25 MHz | 9,563 | yes (9,563 clocks) | PASS (16/16, 0 warn) | PASS | **PASS** |
| round3 | `am230x` | 50 MHz / 6.25 MHz | 2,336,083 | yes (2,336,083 clocks) | PASS (40/40, 0 warn) | PASS | **PASS** |
| round3 | `can` | 50 MHz / 6.25 MHz | 120,831 | yes (120,831 clocks) | PASS (31/31, 0 warn) | PASS | **PASS** |
| round3 | `dali` | 50 MHz / 6.25 MHz | 7,757,333 | yes (7,757,333 clocks) | PASS (18/18, 0 warn) | PASS | **PASS** |
| round3 | `graycode` | 50 MHz / 6.25 MHz | 28,119 | yes (28,119 clocks) | PASS (64/64, 0 warn) | PASS | **PASS** |
| round3 | `i2c` | 50 MHz / 6.25 MHz | 109,019 | yes (109,019 clocks) | PASS (49/49, 0 warn) | PASS | **PASS** |
| round3 | `i2s` | 50 MHz / 6.25 MHz | 18,787 | yes (18,787 clocks) | PASS (16/16, 0 warn) | PASS | **PASS** |
| round3 | `ir_nec` | 1 MHz / 0.125 MHz | 1,067,859 | yes (1,067,859 clocks) | PASS (8/8, 0 warn) | PASS | **PASS** |
| round3 | `jtag` | 50 MHz / 6.25 MHz | 43,551 | yes (43,551 clocks) | PASS (20/20, 0 warn) | PASS | **PASS** |
| round3 | `mdio` | 50 MHz / 6.25 MHz | 69,971 | yes (69,971 clocks) | PASS (20/20, 0 warn) | PASS | **PASS** |
| round3 | `onewire_link` | 50 MHz / 6.25 MHz | 680,675 | yes (680,675 clocks) | PASS (88/88, 0 warn) | PASS | **PASS** |
| round3 | `ps2` | 50 MHz / 6.25 MHz | 743,839 | yes (743,839 clocks) | PASS (16/16, 0 warn) | PASS | **PASS** |
| round3 | `rgb_led_ws281x` | 50 MHz / 6.25 MHz | 80,419 | yes (80,419 clocks) | PASS (27/27, 0 warn) | PASS | **PASS** |
| round3 | `sdcard_sd` | 50 MHz / 6.25 MHz | 57,161 | yes (57,161 clocks) | PASS (27/27, 0 warn) | PASS | **PASS** |
| round3 | `spi` | 50 MHz / 6.25 MHz | 18,103 | yes (18,103 clocks) | PASS (79/79, 0 warn) | PASS | **PASS** |
| round3 | `swd` | 50 MHz / 6.25 MHz | 60,751 | yes (60,751 clocks) | PASS (24/24, 0 warn) | PASS | **PASS** |
| round3 | `uart` | 50 MHz / 6.25 MHz | 116,041 | yes (116,041 clocks) | PASS (25/25, 0 warn) | PASS | **PASS** |
| round3 | `usb_signalling` | 50 MHz / 6.25 MHz | 53,038 | yes (53,038 clocks) | PASS (488/488, 0 warn) | PASS | **PASS** |
| round3 | `wiegand` | 50 MHz / 6.25 MHz | 3,855,675 | yes (3,855,675 clocks) | PASS (8/8, 0 warn) | PASS | **PASS** |
| round3 | `z80` | 50 MHz / 6.25 MHz | 49,107 | yes (49,107 clocks) | PASS (60/60, 0 warn) | PASS | **PASS** |
| round4 | `jitter-r4` | 50 MHz / 6.25 MHz | 389,541 | yes (389,541 clocks) | PASS (16/16, 0 warn) | PASS | **PASS** |
| round4 | `pjdl-r4` | 50 MHz / 6.25 MHz | 1,156,163 | yes (1,156,163 clocks) | PASS (5/5, 0 warn) | PASS | **PASS** |
| round4 | `st7735-r4` | 50 MHz / 6.25 MHz | 49,459 | yes (49,459 clocks) | PASS (14/14, 0 warn) | PASS | **PASS** |
| round4 | `cjtag-r4` | 50 MHz / 6.25 MHz | 53,459 | yes (53,459 clocks) | PASS (14/14, 0 warn) | PASS | **PASS** |
| round4 | `qi-r4` | 50 MHz / 6.25 MHz | 11,861,241 | yes (11,861,241 clocks) | PASS (6/6, 0 warn) | PASS | **PASS** |
| round4 | `swim-r4` | 50 MHz / 6.25 MHz | 415,853 | yes (415,853 clocks) | PASS (32/32, 0 warn) | PASS | **PASS** |
| round4 | `ir_rc5-r4` | 50 MHz / 6.25 MHz | 11,535,539 | yes (11,535,539 clocks) | PASS (16/16, 0 warn) | PASS | **PASS** |
| round4 | `ir_irmp-r4` | 2 MHz / 0.25 MHz | 3,077,207 | yes (3,077,207 clocks) | PASS (8/8, 0 warn) | PASS | **PASS** |

## Failure analysis

For each failure the evidence has two parts:

1. **RTL equals the model.** The RTL equalled the model on every clock of the
   failing run, under the same SPI traffic.
2. **The model fails the same way with a slow host.** On the judge's own model
   bench, every host access was delayed by 203 clocks, so that it costs the 204
   clocks of an SPI access. The model then fails exactly as the RTL does, with the
   same counts. The tool is [test/host_rate.py](../test/host_rate.py),
   `python3 test/host_rate.py <attempt>`, run on the Mac.

The failures therefore come from the host interface's speed, not from chip
timing and not from the RTL.

| attempt | what the host must do | required | available through SPI (clk/8) | model, host access +203 clocks | largest delay per access that passes |
|---|---|---|---|---|---|
| `lfast` | refill the TX FIFO during transmission: 107 writes in 19,125 clocks | 279,739 writes/s = 559,477 B/s (average over the active stream; densest 64 writes: 1,155,963 B/s) | 245,098 writes/s = 490,196 B/s, polls not counted | FAIL, 144 of 192 decoded, 0 in place, 58 warnings (RTL: 144 decoded, 58 warnings) | +125 clocks |
| `flexray` | refill the TX FIFO during transmission: 181 writes in 19,076 clocks | 474,418 writes/s = 948,836 B/s (average over the active stream) | 245,098 writes/s = 490,196 B/s | FAIL, 610 decoded where 296 were expected, 0 in place (RTL: 610) | +75 clocks |
| `dcf77` | set-up before the first pulse: 75 writes and their polls, at the attempt's declared 10 kHz chip clock | refill: 8 writes in 3 minutes, so close to 0 B/s; set-up must finish inside the scenario's 2 s lead-in | 49 accesses/s = 98 B/s at 10 kHz (SCK 1.25 kHz) | FAIL, 117 of 177 decoded, 58 in place (RTL: 117 of 177) | +50 clocks |

- **`lfast` and `flexray`: refill bandwidth.** These programs consume host data
  faster than SPI at clk/8 can deliver it, even counting only the writes and not
  the status polls between them. The TX FIFO runs dry, and the frames on the pin
  break.
- **`dcf77`: set-up latency at a slow declared clock, not refill rate.** The
  attempt runs the chip at 10 kHz, so that a DCF77 minute fits in simulation, and
  the SPI limit scales with the chip clock. Set-up through SPI then takes about
  3.5 s of chip time. The scenario allows a 2 s lead-in and ends at a fixed time.
  The pin therefore idles low for about 5.5 s before the first pulse, and the
  dcf77 decoder does not sync on the first minute marker. It decodes minutes 2
  and 3 (117 bits) instead of 1 to 3 (177). On the model bench, letting the trace
  run 40,000 clocks longer after the scenario returns does not change this (118
  decoded, first minute still missed), so it is not a cut-off at the end.

## Second configuration

None was run. clk/8 is the fastest SCK the manual allows, so no faster legal SCK
exists. The three attempts load and refill through single-register writes, and
preloading their data would change the attempt, which the pre-registration
forbids. The strict count, 65 of 68, is the only count.

## Reproduce

- One attempt: `python3 test/stranger_rtl.py --sim verilator <attempt>`. Add
  `STRANGER_EXPORT=<dir>` to also write the RTL trace for
  `python -m pemu.sigrok_cli compare <dir>/manifest.json`.
- The table: `python3 test/rtl_spi_all.py UP CLI`, run on the `rtl-spi-all-verdicts`
  artifact of the run.
