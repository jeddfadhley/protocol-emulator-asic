# Stranger round 5: results

Judged 14 Dec 2026, three days after the registered schedule. Every deviation
from the pre-registration is in [ROUND5-DEVIATIONS.md](ROUND5-DEVIATIONS.md)
(sections 1 to 9); the deviations table at the end keeps the first entry.

**65 of 68 pass** every judge with no host help and no breach. Prediction (written before any session): 50 of 68, range 42 to 58; the result is above the range. Grades: fail 2, pass 65, pass with host help 1. Breaches: 0 (predicted 0).

## Record

| step | when (UTC) | commit / run | result |
|---|---|---|---|
| hand-ins and programmer audit pushed | 11 Dec 01:07:21 | `4fa8316d` | 68 hand-ins, all sessions exit 0 |
| deviations (judging starts late) pushed | 14 Dec 19:14:08 | `8a8d4380` | ROUND5-DEVIATIONS.md section 4 |
| hand-in reviewer session | 14 Dec 19:14:14-19:20:39 | `9ede1760` | [review.md](results-round5/review.md): 68 decoders, 1 host help (avr_pdi), 0 breaches |
| seed stored | 14 Dec 19:21:15 | `cb8371cc` | drand quicknet 34729012, `cd78b987...b9ec15`, four relays agree |
| judge 1 (model, stand-in) + 3 (limits, host words) | 14 Dec 19:22-20:40 | `1e2ef45b`, [judge1/](results-round5/judge1/) | **68 of 68 PASS** |
| judge 2 (sigrok-cli: Ubuntu package with pinned decoders; 0.7.2 built at the pinned commit) | 15 Dec | sigrok.yaml set=round5 rerun [49464691117](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49464691117), the result of record (deviations 6 and 9; first run 49386261810 cancelled at GitHub's 6 h cap) | **68 of 68 PASS** (67 apt and source, ir_irmp source only); the run's `source` job fails on a step outside Round 5 (deviation 9) |
| judge 4 (RTL, Verilator, lock `05ab6850`) | 14-15 Dec | stranger-rtl.yaml set=round5 run [49386267443](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49386267443) | 63 PASS, 2 FAIL (spi, wiegand: deviation 8), 3 harness faults (ac97, microwire, swd); their labelled rerun [49498730089](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49498730089) (deviation 7): 3 PASS. Pins equal the model's on every clock in every run |
| controls (blind-controls) | not run with the round | - | not done then (ROUND5-DEVIATIONS.md section 4); run afterwards: [ROUND5-CONTROLS-RESULTS.md](ROUND5-CONTROLS-RESULTS.md) |


## Verdicts

Judge 2 runs Ubuntu's sigrok-cli with the decoders at the pinned commit (apt) and
sigrok-cli 0.7.2 with libsigrokdecode built at the pinned commit (source); ir_irmp
only the source build. Judge 4 runs on the lock commit's RTL (`05ab6850`).
The review's host-help findings are in [review.md](results-round5/review.md).

| decoder | 1 model (+3 limits, host words) | 2 sigrok-cli | 4 RTL | host help | breach | grade |
|---|---|---|---|---|---|---|
| ac97 | PASS (17309 clocks) | apt PASS, source PASS | PASS (rerun 49498730089; first run: harness fault) | none | no | **pass** |
| am230x | PASS (6410003 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| aud | PASS (10965 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| avr_pdi | PASS (140612 clocks) | apt PASS, source PASS | PASS | host help | no | **pass with host help** |
| caliper | PASS (11116810 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| can | PASS (132389 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| cec | PASS (66581283 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| cjtag | PASS (20630 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| counter | PASS (276153 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| dali | PASS (19659426 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| dcf77 | PASS (727518 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| dsi | PASS (12090943 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| em4100 | PASS (20012696 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| em4305 | PASS (10767641 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| flexray | PASS (50317 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| graycode | PASS (1433989 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| guess_bitrate | PASS (970887 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| i2c | PASS (721498 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| i2s | PASS (58414 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| ieee488 | PASS (195769 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| ir_irmp | PASS (67959199 clocks) | PASS (source build only) | PASS | none | no | **pass** |
| ir_nec | PASS (62901110 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| ir_rc5 | PASS (46545307 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| ir_rc6 | PASS (50003587 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| ir_sirc | PASS (28816418 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| jitter | PASS (1229932 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| jtag | PASS (13872 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| lfast | PASS (34881 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| lpc | PASS (2818 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| maple_bus | PASS (575270 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| mcs48 | PASS (3184 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| mdio | PASS (20237 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| microwire | PASS (2053779 clocks) | apt PASS, source PASS | PASS (rerun 49498730089; first run: harness fault) | none | no | **pass** |
| miller | PASS (1729496 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| morse | PASS (1258602 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| numbers_and_state | PASS (10446 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| onewire_link | PASS (4354482 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| ook | PASS (41907634 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| parallel | PASS (117110 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| pjdl | PASS (18883635 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| ps2 | PASS (2375860 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| pwm | PASS (1722152 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| qi | PASS (25879643 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| rc_encode | PASS (25804104 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| rgb_led_ws281x | PASS (559094 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| sae_j1850_vpw | PASS (4006085 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| sda2506 | PASS (6942996 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| sdcard_sd | PASS (785582 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| sdq | PASS (567725 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| seven_segment | PASS (741024 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| signature | PASS (175305 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| sle44xx | PASS (3557008 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| spdif | PASS (275114 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| spi | PASS (184727 clocks) | apt PASS, source PASS | FAIL (13 texts, 12 expected: CS# starts low without the reset strap, which only the model bench applied; deviation 8) | none | no | **fail** |
| st7735 | PASS (8307 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| stepper_motor | PASS (1129578 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| swd | PASS (73394 clocks) | apt PASS, source PASS | PASS (rerun 49498730089; first run: harness fault) | none | no | **pass** |
| swim | PASS (1061237 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| t55xx | PASS (11638205 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| tdm_audio | PASS (51140 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| timing | PASS (14274726 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| tlc5620 | PASS (19204 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| uart | PASS (818817 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| usb_power_delivery | PASS (776852 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| usb_signalling | PASS (39841 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| wiegand | PASS (56788225 clocks) | apt PASS, source PASS | FAIL (limit: 3.90 us pulse at clock 0, D0/D1 start low without the reset strap, which only the model bench applied; deviation 8) | none | no | **fail** |
| xy2-100 | PASS (16150 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |
| z80 | PASS (4506 clocks) | apt PASS, source PASS | PASS | none | no | **pass** |

## Deviations from the pre-registration

| When (UTC) | What | Effect on the result |
|---|---|---|
| 10 Dec 08:45 | All round 5 processes paused with SIGSTOP (pause-0845.sh; pids and resume command in ~/stranger-r5-driver/pause.log) so the Mac was free for the owner's lab session. Scheduled to resume at 20:00 the same day (nohup job, logged to the same file). | Wall-clock only: SIGSTOP freezes the processes without changing their inputs, prompts or hidden tests. Any per-session wall-clock timeout that counts paused time must be reported with the affected sessions. |
