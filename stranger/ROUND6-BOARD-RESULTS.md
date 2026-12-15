# Round 6: results

Round 6 ran the earlier rounds' attempts, unchanged, on an FPGA board and
judged a recording of the real pins. The rules, the 37 attempts, the capture
plan and the prediction are in [ROUND6-BOARD.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/0212cd9b/stranger/ROUND6-BOARD.md),
pre-registered in commit `0212cd9b` on branch `round6-board` (pushed
2026-12-10 19:23 UTC, before any board run; [round6/PREREG](round6/PREREG)).
Nothing there was changed.

**Result: 19 of 37 capturable attempts decode from the board's pins, by the
stand-in judge only.** 14 failed. 4 were harness faults, where the test rig
failed and no verdict was reached. The prediction was 31 passes.

**The second judge never ran.** The pre-registered rule needs two judges for
a PASS: the stand-in and sigrok-cli 0.7.2 on GitHub. Only the stand-in has
judged. Under that rule the 19 is a one-judge count, not 19 PASSes. Every
"PASS" on this page means "PASS by the stand-in".

The cause of the gap is the host link. Each read from the board took 16 ms on
the Mac. The dry run had modelled 1 ms. Programs that wait on the host ran out
of data in the middle of a frame. The captures show this cause for 6 of the 9
unexpected failures. It is not proven for the other 3.

Four more limits up front. The chip was an FPGA build, not silicon. No run on
a 1 ms link exists. The pre-registration predicted 6 FAILs, and one of them,
`ook`, became a harness fault instead. The run's manifest misnames the folders
of 4 retried attempts. [Limits](#limits)

## What ran

The attempts are the transmitters that fresh AI agents wrote in the earlier
rounds. Round 6 ran them unchanged on a Basys 3 FPGA board. A separate logic
analyser recorded the real pins. The same sigrok decoders judged the recording
by the same rule.

The pre-registration sorted the 68 attempts before the run. A dry run on the
reference model classed 37 as capturable. The other 31 need more channels, a
faster analyser or a device that answers. They are listed there and count for
nothing here.

The board run took 17 minutes, from 19:46 to 20:03 GMT on 10 Dec 2026. The
three wiring groups ran in order. Each group passed its wiring check first.

## The rules

All four were fixed before the run.

- **PASS** needs the scenario to finish, a complete capture, and both judges to agree with the scenario's own message list.
- **A FAIL is never rerun.** A decoder FAIL is the result.
- **A harness fault** is rerun with the same seed, twice at most. After three faulted tries the attempt stays in the 37 and is not a pass.
- **The headline wording** was fixed in advance: N of M capturable attempts, N being those that pass both judges. This page cannot give that N, because one judge ran.

## Verdicts

The judge is the stand-in alone. "Messages" is decoded in order, out of expected. "Predicted" is the dry run's verdict.

| group | attempt | capture | predicted | board | messages | note |
|---|---|---|---|---|---|---|
| 1 | usb_power_delivery | stream 5 MHz | FAIL | FAIL | 0/8 | |
| 1 | morse | stream 5 MHz | FAIL | FAIL | 0/18 | |
| 1 | rc_encode | stream 5 MHz | FAIL | FAIL | 0/10 | |
| 1 | em4305 | stream 1 MHz | PASS | **FAIL** | 0/34 | unexpected |
| 1 | ir_sirc | stream 5 MHz | PASS | **FAIL** | 0/7 | unexpected |
| 1 | ir_rc6 | stream 5 MHz | PASS | PASS | 8/8 | |
| 1 | t55xx | stream 1 MHz | PASS | PASS | 8/8 | |
| 1 | dsi | stream 5 MHz | PASS | PASS | 16/16 | |
| 1 | caliper | stream 5 MHz | PASS | **FAIL** | 9/16 | unexpected |
| 1 | counter | burst 30 MHz | PASS | harness fault | - | 3 tries |
| 1 | dcf77 | stream 5 MHz | FAIL | FAIL | 1/177 | |
| 1 | em4100 | stream 5 MHz | PASS | **FAIL** | 0/3 | unexpected |
| 1 | miller | stream 5 MHz | FAIL | FAIL | 0/12 | |
| 1 | ook | burst 15 MHz | FAIL | harness fault | - | 3 tries |
| 1 | sae_j1850_vpw | stream 5 MHz | PASS | **FAIL** | 2/42 | unexpected |
| 1 | sdq | stream 5 MHz | PASS | PASS | 41/41 | |
| 1 | spdif | burst 15 MHz | PASS | PASS | 31/31 | try 3 |
| 1 | stepper_motor | burst 30 MHz | PASS | PASS | 134/134 | try 2 |
| 1 | am230x | stream 5 MHz | PASS | PASS | 40/40 | |
| 1 | dali | stream 5 MHz | PASS | PASS | 18/18 | |
| 1 | ir_nec | stream 5 MHz | PASS | PASS | 8/8 | |
| 1 | onewire_link | stream 5 MHz | PASS | PASS | 88/88 | |
| 1 | ps2 | stream 5 MHz | PASS | PASS | 16/16 | |
| 1 | rgb_led_ws281x | burst 10 MHz | PASS | PASS | 27/27 | try 2 |
| 1 | uart | stream 5 MHz | PASS | PASS | 25/25 | |
| 1 | usb_signalling | burst 10 MHz | PASS | PASS | 488/488 | |
| 1 | pjdl-r4 | stream 5 MHz | PASS | **FAIL** | 0/5 | unexpected |
| 1 | qi-r4 | stream 5 MHz | PASS | **FAIL** | 0/6 | unexpected |
| 1 | ir_rc5-r4 | stream 5 MHz | PASS | PASS | 16/16 | |
| 1 | ir_irmp-r4 | stream 5 MHz | PASS | **FAIL** | 2/8 | unexpected, try 3 |
| 2 | sda2506 | stream 5 MHz | PASS | PASS | 24/24 | |
| 2 | microwire | burst 15 MHz | PASS | harness fault | - | 3 tries |
| 2 | sle44xx | stream 5 MHz | PASS | PASS | 12/12 | |
| 2 | xy2-100 | burst 20 MHz | PASS | harness fault | - | 3 tries |
| 2 | graycode | stream 5 MHz | PASS | PASS | 64/64 | |
| 3 | i2c | stream 5 MHz | PASS | PASS | 49/49 | |
| 3 | wiegand | stream 5 MHz | PASS | **FAIL** | 0/8 | unexpected |

| predicted | PASS | FAIL | harness fault |
|---|---|---|---|
| PASS, 31 | 19 | 9 | 3 |
| FAIL, 6 | 0 | 5 | 1 |

The prediction named 6 FAILs: `usb_power_delivery`, `morse`, `rc_encode`,
`dcf77`, `miller` and `ook`. Five failed as predicted. `ook` reached no
verdict: it is one of the 4 harness faults. So the 14 FAILs are 5 predicted
and 9 unexpected.

## The cause

The runner measured the link at the start of each run. A read round trip took 16.0 ms every time. The dry run modelled 1 ms.

Chronium's transmit queue holds four words. Many attempts send a word, read the status register, then send the next. Each read now cost 16 ms, so the queue emptied mid-frame. The engine waited. The pin held still until the next word arrived.

The Mac's FTDI driver is the source. On the same port, the Apple driver measured 15.99 ms. The pyftdi library with the chip's latency timer set to 1 measured 1.00 ms.

The Mac was also heavily loaded during group 1. Load does not explain a fixed 16 ms step. Attempts in the same group passed under the same load.

## Evidence, failure by failure

We compared each board capture with the dry run's capture of the same attempt. The host sent the same number of register writes in all 37.

| attempt | edges, model / board | gaps only on the board | what the decoder saw | link shown? |
|---|---|---|---|---|
| ir_sirc | 253 / 253 | 6, from 3.7 to 13.6 ms | 2 of 7 frames, the two with no gap | yes |
| wiegand | 220 / 220 and 244 / 244 | 15, from 12.3 to 14.9 ms | each code split in two halves, bits correct | yes |
| caliper | 768 / 768 and 156 / 156 | 8, all near 15.7 ms | 9 of 16 readings in order, two timeouts | yes |
| sae_j1850_vpw | 348 / 348 | 15, from 13.3 to 15.3 ms | first 2 bytes correct, "Short data phase" | yes |
| qi-r4 | 496 / 496 | 5, from 4.9 to 10.9 ms | 4 packets, one parity error | yes |
| ir_irmp-r4 | 544 / 544 | 6, from 7.2 to 15.1 ms real time | 2 of 8 in order, some frames misread | yes |
| em4305 | not comparable | frames 31 to 38 ms apart, model 13 ms | no frame completes | partly |
| pjdl-r4 | 208 / 216 | 12, from 13.4 to 47.7 ms | bytes correct, frames split after 4 bytes | partly |
| em4100 | 293 / 297 | 12, from 1.4 to 17.3 ms | nothing decoded | partly |

**Six are shown.** The board sent every edge the model sent, in the same order. The only difference is a handful of pauses, none longer than 16 ms. For `ir_sirc` we also reran the model with 16 ms reads. Its pauses matched the board's to within 0.5 ms, frame by frame.

**Three are not fully shown.** Every `em4305` frame on the board is a correct prefix of the model's frame, cut short. Its carrier hides the edge comparison. `pjdl-r4` and `em4100` show the same pauses but a few more edges than the model. We have not explained the extra edges. The split after four bytes in `pjdl-r4` matches the four-word queue.

**The passes had the pauses too.** `uart` shows 6 board-only gaps near 15.7 ms and still decodes. Its pauses fell between bytes, where UART allows idle. Five passes show no board-only gap at all, and four of those made no reads.

**The four harness faults share the cause.** Each is a short burst capture sized from the dry run. The slow reads made each scenario outlast its window, every try.

| attempt | window | scenario in the model | scenario on the board | reads |
|---|---|---|---|---|
| counter | 13 ms | 5 ms | 74 to 90 ms | 3 |
| ook | 27 ms | 13 ms | 154 to 162 ms | 9 |
| microwire | 27 ms | 14 ms | 179 to 182 ms | 10 |
| xy2-100 | 20 ms | 9 ms | 109 to 118 ms | 6 |

The five predicted failures failed as the dry run said. Their programs need data faster than the serial link can write it, at any read latency.

## What this says about the chip

In 19 attempts the stand-in read every message from the real pins. In 6 more
the board sent the model's edges in order, with pauses added. We found no
wrong bit in those six. The pauses come from the host being late, and the chip
cannot prevent that.

The round does not show that the 9 would pass on a faster link. Only a new run
can show that. Under the rules these 9 are FAILs, and the one-judge count is 19.

## Deviations

- **One judge.** The second judge, sigrok-cli 0.7.2 on GitHub, did not run. The board captures were not committed, so its workflow had nothing to read.
- **The manifest misnames 4 folders.** `spdif`, `stepper_motor`, `rgb_led_ws281x` and `ir_irmp-r4` reached their verdict on a retry. Their witness folders are named `<name>.try<k>`. The manifest lists them as `<name>/`, which does not exist. The second judge reads the manifest, so it cannot find these 4 as recorded.
- **`ir_irmp-r4`, tries 1 and 2.** Try 1 crashed the runner in the decode step, after the capture was saved. The start script had put a second `libirmp` build ahead of the pinned one. Try 2 raised because try 1's folder was not empty. Neither cause is on the pre-registered list of harness faults. Both were treated as harness faults and recorded by hand afterwards. The owner approved try 3 at the time. Try 3 used the pinned library and failed on the decoder's verdict.
- **Three stand-in passes needed a retry.** `spdif`, `stepper_motor` and `rgb_led_ws281x` first overran their windows by a few milliseconds. The rule allows the reruns. Every try is kept.
- **Four runner starts.** The group 1 run died at its last attempt, `ir_irmp-r4`. Groups 2 and 3 were separate starts after rewiring.
- **`ook`** was predicted to fail and never reached a verdict.
- **No Round 5 line.** The pre-registration asks for a "with Round 5" line. Round 5's attempts were not run on the board.

## Limits

- **One judge of two.** A PASS needs both. The 19 is the stand-in's count.
- **FPGA, not silicon.** The design is the frozen Chronium RTL in a Basys 3.
- **Transmit only.** No attempt had a device answering. Inputs were tied to ground.
- **37 of 68.** The other 31 could not be captured with four channels, this analyser and no device.
- **Cause is inferred for three.** `em4305`, `pjdl-r4` and `em4100` fit the pattern and are not shown edge for edge.
- **The 16 ms model was run for one attempt.** A full sweep of all 37 at 16 ms was not run.
- **The 1 ms figure is a note.** The measurement was 50 reads, once, and its output was not saved. That the 16 ms is FTDI's default latency timer is our reading, not a measurement.
- **Agents could read the decoders.** This is unchanged from the earlier rounds.
- **Three attempts were judged time-scaled (added 14 Dec 2026).** `ir_nec`, `ir_irmp-r4` and `dcf77` declare chip clocks of 1 MHz, 2 MHz and 10 kHz. On the 50 MHz board they ran 50, 25 and 5,000 times faster than real time. As [the pre-registration](https://github.com/jeddfadhley/protocol-emulator-asic/blob/0212cd9b/stranger/ROUND6-BOARD.md) set out, the decoder was given the 5 MS/s capture rate divided by the same factor: 100 kS/s, 200 kS/s and 1 kS/s. So the `ir_nec` pass shows the right timing pattern, not a signal a real IR receiver would read. The other two failed. Rounds 7c and 7d used the same runner and the same rule.

## Files

Small text records are in this repository. The path `<repo>` in `run.log` replaces a local machine path. Nothing else in the copied files was changed.

| what | where |
|---|---|
| Pre-registration | [ROUND6-BOARD.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/0212cd9b/stranger/ROUND6-BOARD.md) at commit `0212cd9b`, [round6/PREREG](round6/PREREG) |
| Run log and link measurement | [round6/board/run.log](round6/board/run.log), [round6/board/link.json](round6/board/link.json) |
| Verdict records, 33 | [round6/board/](round6/board/)`<name>.board.json` |
| Harness fault records, 18 | [round6/board/](round6/board/)`<name>.try<k>.harness.json` |
| Dry-run captures | [stranger/round6/dry/](https://github.com/jeddfadhley/protocol-emulator-asic/tree/0212cd9b/stranger/round6/dry) at commit `0212cd9b` |
| Board captures and witness folders, 22 MB | not published |
| Manifest, 1.1 MB | not published |
| Diagnosis notes and the latency script | not published |
