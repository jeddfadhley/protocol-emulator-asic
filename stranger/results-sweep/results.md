Seeded with the drand randomness `05bf8826c1065ce7344b3772afa28c661fa16d41a5832a95afa2f4d0eb309921`.

| protocol | judges | messages shown | other texts | warnings/errors | instructions loaded | .pasm (instructions) | clocks | NOTES.md |
|---|---|---|---|---|---|---|---|---|
| `ac97` | stand-in PASS; sigrok-cli not read | 78/78 | 0 | 0 | 16 | ac97_out.pasm: 16 | 6472 | yes |
| `avr_pdi` | stand-in PASS; sigrok-cli not read | 14/14 | 0 | 0 | 23 | pdi_tx.pasm: 23 | 7883 | yes |
| `caliper` | stand-in PASS; sigrok-cli not read | 16/16 | 0 | 0 | 8 | caliper_tx.pasm: 8 | 124577 | yes |
| `cjtag` | stand-in PASS; sigrok-cli not read | 8/8 | 0 | 0 | 57 | cjtag_oscan1.pasm: 57 | 58581 | yes |
| `counter` | stand-in PASS; sigrok-cli not read | 183/183 | 0 | 0 | 7 | counter_tx.pasm: 7 | 4092 | yes |
| `dcf77` | stand-in PASS; sigrok-cli not read | 177/177 | 0 | 0 | 58 | dcf77_tx.pasm: 58 | 1810000 | yes |
| `em4100` | stand-in PASS; sigrok-cli not read | 3/3 | 0 | 0 | 53 | em4100_tx.pasm: 53 | 5070073 | yes |
| `guess_bitrate` | stand-in PASS; sigrok-cli not read | 11/11 | 0 | 0 | 7 | nrz_frames.pasm: 7 | 304076 | yes |
| `ieee488` | stand-in PASS; sigrok-cli not read | 61/61 | 0 | 0 | 11 | gpib_talker.pasm: 11 | 24892 | yes |
| `ir_rc5` | FAIL: attempt.py does not load | - | - | - | - | - | - | yes |
| `jitter` | stand-in PASS; sigrok-cli not read | 23/23 | 0 | 0 | 6 | jitter_tx.pasm: 6 | 212256 | yes |
| `lpc` | stand-in PASS; sigrok-cli not read | 16/16 | 0 | 0 | 24 | lpc_host.pasm: 24 | 2245 | yes |
| `mcs48` | stand-in PASS; sigrok-cli not read | 24/24 | 0 | 0 | 6 | mcs48_fetch.pasm: 6 | 654 | yes |
| `miller` | stand-in PASS; sigrok-cli not read | 12/12 | 0 | 0 | 22 | miller_tx.pasm: 22 | 397370 | yes |
| `numbers_and_state` | stand-in PASS; sigrok-cli not read | 49/49 | 0 | 0 | 3 | parallel_tx.pasm: 3 | 491 | yes |
| `ook` | stand-in PASS; sigrok-cli not read | 272/272 | 0 | 0 | 16 | ook_tx.pasm: 16 | 21894 | yes |
| `parallel` | stand-in PASS; sigrok-cli not read | 45/45 | 0 | 0 | 6 | parallel_tx.pasm: 6 | 1299 | yes |
| `pjdl` | stand-in PASS; sigrok-cli not read | 5/5 | 0 | 0 | 14 | pjdl_tx.pasm: 14 | 1582028 | yes |
| `pwm` | stand-in PASS; sigrok-cli not read | 40/40 | 0 | 0 | 8 | pwm_tx.pasm: 8 | 84077 | yes |
| `qi` | stand-in PASS; sigrok-cli not read | 8/8 | 0 | 0 | 46 | qi_tx.pasm: 46 | 15775619 | yes |
| `sae_j1850_vpw` | stand-in PASS; sigrok-cli not read | 42/42 | 0 | 0 | 37 | j1850_vpw_tx.pasm: 37 | 2196006 | yes |
| `sdq` | stand-in PASS; sigrok-cli not read | 41/41 | 0 | 0 | 14 | sdq_tx.pasm: 14 | 245357 | yes |
| `signature` | stand-in PASS; sigrok-cli not read | 12/12 | 0 | 0 | 8 | signature_tx.pasm: 8 | 7683 | yes |
| `spdif` | stand-in PASS; sigrok-cli not read | 31/31 | 0 | 0 | 40 | spdif_tx.pasm: 40 | 34928 | yes |
| `st7735` | stand-in PASS; sigrok-cli not read | 12/12 | 0 | 0 | 12 | st7735_tx.pasm: 12 | 11232 | yes |
| `stepper_motor` | stand-in PASS; sigrok-cli not read | 134/134 | 0 | 0 | 11 | stepper.pasm: 11 | 49418 | yes |
| `timing` | stand-in PASS; sigrok-cli not read | 200/200 | 0 | 0 | 10 | edges_tx.pasm: 10 | 1312712 | yes |
| `tlc5620` | stand-in PASS; sigrok-cli not read | 16/16 | 0 | 0 | 7 | tlc5620.pasm: 7 | 3430 | yes |

*judges*: PASS needs every judge to say PASS (amendment of 2026-12-05); the Ubuntu-decoders run is report only. *messages shown*: expected texts the stand-in's decoder showed, in order; *other texts*: the other texts of that class it showed. The grade and its reason are set by hand from NOTES.md and the transcript.
