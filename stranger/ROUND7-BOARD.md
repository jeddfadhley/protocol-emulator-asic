# Round 7: the Round 6 attempts on a 1 ms host link (pre-registration)

Written and pushed **before any board run of this round**, on branch `round7-board`. The commit that adds this file, and its push time, are the pre-registration. They are recorded in [round7/PREREG](round7/PREREG) by the next commit, which changes nothing else. Nothing below changes after that push. What happens goes in ROUND7-BOARD-RESULTS.md.

## Why

Round 6 ran 37 blind-written transmitters on the FPGA board. 19 passed the stand-in judge. The pre-registration, [ROUND6-BOARD.md](ROUND6-BOARD.md), had predicted 31.

The host link caused the gap. A read from the board took 16.0 ms through the Mac's FTDI driver. The dry run had modelled 1 ms. Programs that wait on the host ran out of data mid-frame.

Round 7 asks one question. Do the same attempts decode when the link's read latency is 1 ms?

Round 7 is a new round, not a rerun. Round 6's count stays 19 of 37. Every report of Round 7's count states Round 6's beside it, never instead of it.

## The one change

The host talks to the board through pyftdi over libusb, with the FTDI latency timer set to 1 ms. Round 6 used the macOS FTDI serial driver, whose reads took 16 ms.

| | Round 6 | Round 7 |
|---|---|---|
| Serial driver | macOS FTDI driver, `/dev/cu.usbserial-*` | pyftdi 0.57.2, pyusb 1.3.1, URL `ftdi://0x0403:0x6010/2` |
| Latency timer | driver default | `set_latency_timer(1)` |
| Read round trip | 15.99 ms measured | 1.00 ms measured (see "The link") |
| Baud rate | 1,000,000 Bd 8N1 | the same |

`pemu.fpga.SerialLink` and `pemu_board.Pemu` are unchanged. `SerialLink` receives the pyftdi serial object through its existing `ser` argument.

## What stays the same

| item | value |
|---|---|
| Attempts | the 37 capturable attempts of Round 6, from `stranger/round7/attempts.txt`, a byte copy of `stranger/round6/attempts.txt`, SHA-256 `caa4a2f5458d938e7133a6cc73810ecb2a69d6d525eb6e7a4e49a4b1dfd6b6c0` |
| Programs | byte-identical to their source commits, `05cb9175` and `0c807580`, checked by `git diff --quiet` before each attempt |
| Seeds | the judge's own generator, `random.Random(f"{name}:{judge.beacon_for(name)}")`, as in Round 6 |
| Capture plan | `stranger/round7/plan.json`, a byte copy of `stranger/round6/plan.json`, SHA-256 `6a134bfd386cda764249f439b5cf5dc9a278f6ab2b501c6d3580d788ce9667de` |
| Bitstream | `pemu_basys3.bit`, SHA-256 `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f` |
| Chip clock | 50 MHz |
| Analyser | Seeed XIAO RP2040 with sigrok-pico, UF2 SHA-256 `ee604e8c6da9a9fda4d81c8d20592e62f9d4642e163e8479742daa256d61177f` |
| Capture tool | sigrok-cli `0.8.0-git-f44dd91` with libsigrok `0bc24877` |
| Inputs | JC1 to JC4 wired to GND at JC5 |
| Judges | the stand-in at decoder commit `71f45144`, and sigrok-cli 0.7.2 on GitHub |
| `judge.py` | SHA-256 `152933608e3d76bc2a5bcf5b0ad91c84f0aa12038a03d237d7ac90baebcccc4c` |
| Runner code path | `sw/board/round6.py`, unchanged since `0212cd9b`, SHA-256 `a31d1a6fd6d554186e5ada7ef00f780d12b835a8e15786be63c928bbd053affc`. `round7.py` imports it and calls its capture, conversion, decode, scenario and link-measurement code |

The 31 attempts that Round 6 classed as cannot-capture are not run. No new dry run is made. Round 6's dry run already models a 1 ms read, so it is this round's model.

## Harness fixes

Each fixes a runner fault recorded in Round 6. None of them changes a capture, a decode or a verdict rule.

1. **The pinned `libirmp` loads first.** Round 6's start script put another build ahead of it, and the decode step crashed. `round7_start.sh` puts the pinned build (SHA-256 `1217cb7a...d261d30bd`) first on `DYLD_LIBRARY_PATH`. Then `round7.py preflight`, with no board, decodes `ir_irmp-r4`'s dry-run capture in a child process. It must decode 8 of 8, and every `libirmp` the child loaded must hash to the pinned build. Tested 11 Dec: it passes with the pinned build first. With the prefix's build first, the child crashes (signal 11), as Round 6's try 1 did.
2. **Each try gets its own folder from the start.** Try k of an attempt writes only `<name>.try<k>/` and `<name>.try<k>.*.json`. k is one more than any try number already on disk, so a try is never reused. No file or folder is ever overwritten. In Round 6 a retry found the first try's folder and raised.
3. **The manifest names the folder of the try that was judged.** The verdict file `<name>.board.json` carries its own manifest entry, and `manifest.json` is built from the verdict files. Round 6's manifest named the wrong folder for four attempts.
4. **The second judge runs.** Round 6 promised sigrok-cli 0.7.2 on GitHub. It has not run, because the board folder was never committed. After the last group, `round7_judge.sh` commits `stranger/round7/board/`, pushes it, starts [round7-judge.yaml](../.github/workflows/round7-judge.yaml) and prints the table with both judges. The job is Round 6's with one fix: it re-checks the witness folders that the manifest names. Round 6's job skipped every folder with `.try` in its name.

Output goes to `stranger/round7/board/`, one witness folder per try, in Round 6's format. Every result is published, failures and harness faults included. The runner refuses to start if any of these differ from the pre-registration commit: `round7.py`, `round7_start.sh`, `round7_judge.sh`, `round6.py`, `round7-judge.yaml`, `plan.json`, `attempts.txt`, `judge.py`, `sigrok.py`, `sigrok_cli.py`, `witness.py`, `fpga.py`, `pemu_board.py`. It also refuses if the two copied files differ from Round 6's.

## The link

**Read latency, measured.** 1.00 ms median. 50 reads on 10 Dec at 21:36 UTC (output not saved). Then the overnight pyftdi soak of 11 Dec, which logs 200 `identify()` round trips every few minutes: median 0.999 to 1.000 ms, 99th percentile 1.03 to 1.64 ms, from 00:14 to 00:47 UTC. The soak ran the chip's self-checks (check, lockstep, BERT). It ran none of the 37 attempts.

**Write throughput over pyftdi is not yet measured.** Neither the 10 Dec test nor the soak times register writes. Round 6's Apple driver wrote about 13,800 registers a second (`link.json`). If pyftdi writes slower, some attempts can fail for a new reason. The run measures it at its start, with Round 6's code (2,000 posted writes and 200 reads), and saves it in `link-<k>.json`. It is reported beside the count. It is not a gate.

**The gate.** The runner stops before any attempt if the read round trip is above 2 ms. A stop at the gate is not a run. `round7_start.sh` also checks the link before it starts the runner (`round7.py check-link`).

The Mac runs no other heavy job during the round. The board's overnight soak ends before the round starts. The runner logs the load average at the start of each group and of each try. Round 6's group 1 ran at a load average above 100.

## Rules

They are Round 6's rules, unchanged. The text of record is ROUND6-BOARD.md, sections "The judges and the verdict" and "Reruns, timeouts, harness faults".

- **PASS** needs all of: the scenario runs to its end without raising, the capture is complete, and both judges give PASS. The texts of the attempt's annotation class equal the scenario's list exactly. No annotation class names a warning or an error. Anything else is **FAIL**, except a harness fault.
- **A harness fault** is any of these. The link to the board fails. sigrok-cli fails or exits non-zero. The start line never comes in 20 s. The scenario ends after the capture window does. A group's wiring check fails.
- An attempt with a harness fault is rerun with the same seed and the same capture, **at most 2 times**. Every try is kept and reported. After 3 faulted tries the attempt is a harness fault. It is reported by name and kept in M, not in N.
- **A FAIL is never rerun.** A decoder FAIL is the result.
- **Timeouts.** A scenario that runs past its limit in `plan.json` is stopped and is a FAIL.
- **Wiring check,** before each group's first attempt. Each wired pin is driven high alone for 30 ms and captured at 1 MHz. Each channel must show exactly its own pulse. Up to 3 checks per group, as Round 6. Each check keeps its own capture.

**Two clarifications, new in Round 7.** They say how the runner applies the rules. They are not new rules.

- **"The link fails" over pyftdi.** A `LinkError` or serial error, as in Round 6, and also these pyftdi and libusb errors: `FtdiError`, `FtdiFeatureError`, `UsbToolsError`, `USBError`, `USBTimeoutError`, `NoBackendError`.
- **A runner crash is a harness fault**, under the same limit of 3 tries. This covers an exception in the runner's own code outside the scenario and the decoder, and a runner process that ends during a try (crash, kill or Ctrl-C). On the next start the try has a `.started.json` file and no outcome. The runner records it as a harness fault before the next try. A scenario that raises is still a FAIL. A decoder that raises is still a FAIL. A decoder library that cannot load is a harness fault, as in Round 6.

## Headline

"**N of 37 capturable attempts decode from the board's pins over a 1 ms host link. Over the Mac's default 16 ms link, 19 of 37 did.**" N is the number that PASS both judges. The harness faults are reported by name beside it, with the measured link figures, including the write rate.

Round 6's 19 is a stand-in count. Its second judge has not run. If it runs and changes the 19, the new figure replaces 19 in this sentence, and the change is stated.

## Wiring groups

Copied from Round 6's `plan.json`. The XIAO's GND goes to a board ground in every group. JC1 to JC4 stay wired to GND at JC5 throughout.

| group | XIAO pin (GPIO, sigrok channel) <- Basys 3 (Chronium pin) | attempts |
|---|---|---|
| 1 | D6 (GP0, D2) <- JA1 (pin 0). D7 (GP1, D3) <- JB1 (pin 8). D8 (GP2, D4) <- JB2 (pin 9). D10 (GP3, D5) <- JB7 (pin 12) | 30: `usb_power_delivery`, `morse`, `rc_encode`, `em4305`, `ir_sirc`, `ir_rc6`, `t55xx`, `dsi`, `caliper`, `counter`, `dcf77`, `em4100`, `miller`, `ook`, `sae_j1850_vpw`, `sdq`, `spdif`, `stepper_motor`, `am230x`, `dali`, `ir_nec`, `onewire_link`, `ps2`, `rgb_led_ws281x`, `uart`, `usb_signalling`, `pjdl-r4`, `qi-r4`, `ir_rc5-r4`, `ir_irmp-r4` |
| 2 | D6 (GP0, D2) <- JB1 (pin 8). D7 (GP1, D3) <- JB2 (pin 9). D8 (GP2, D4) <- JB3 (pin 10). D10 (GP3, D5) <- JB4 (pin 11) | 5: `sda2506`, `microwire`, `sle44xx`, `xy2-100`, `graycode` |
| 3 | D6 (GP0, D2) <- JA1 (pin 0). D7 (GP1, D3) <- JA2 (pin 1) | 2: `i2c`, `wiegand` |

## Prediction

Written before any Round 7 run. The prediction is not the claim. The board count is.

**Point prediction: 31 PASS, 6 FAIL, 0 harness faults.** This is Round 6's dry run, which models a 1 ms read.

**Range we would not be surprised by: 26 to 31 PASS.** Three things could lower it. The write rate over pyftdi is unmeasured. Three failures of Round 6 are not fully explained. Seven burst captures have windows sized from the model, and the board ran slower than the model even with no reads.

Reasons, by letter:

- **A.** Passed on the board in Round 6 over the slower link.
- **B.** Failed in Round 6 from pauses alone. The board sent the model's edges in order, with gaps of 16 ms or less added. The model passes at 1 ms.
- **C.** Failed in Round 6 in the same pattern, without an edge-for-edge match. The model passes at 1 ms. Lower confidence.
- **D.** The model fails at 1 ms reads. The program needs data faster than the serial link writes it. Failed the same way in Round 6.
- **E.** Harness fault in Round 6. The scenario outlasted its burst window at 16 ms reads. The model fits the window at 1 ms.

| group | attempt | capture | Round 6 model | Round 6 board | Round 7 prediction | reason |
|---|---|---|---|---|---|---|
| 1 | usb_power_delivery | stream 5 MHz | FAIL 5/8 | FAIL 0/8 | FAIL | D |
| 1 | morse | stream 5 MHz | FAIL 0/18 | FAIL 0/18 | FAIL | D |
| 1 | rc_encode | stream 5 MHz | FAIL 0/10 | FAIL 0/10 | FAIL | D |
| 1 | em4305 | stream 1 MHz | PASS 34/34 | FAIL 0/34 | PASS | C. Frames were correct prefixes, cut short |
| 1 | ir_sirc | stream 5 MHz | PASS 7/7 | FAIL 0/7 | PASS | B. A 16 ms model reproduced the pauses |
| 1 | ir_rc6 | stream 5 MHz | PASS 8/8 | PASS 8/8 | PASS | A |
| 1 | t55xx | stream 1 MHz | PASS 8/8 | PASS 8/8 | PASS | A |
| 1 | dsi | stream 5 MHz | PASS 16/16 | PASS 16/16 | PASS | A |
| 1 | caliper | stream 5 MHz | PASS 16/16 | FAIL 9/16 | PASS | B |
| 1 | counter | burst 30 MHz | PASS 183/183 | harness fault | PASS | E. Window 13 ms, model scenario 5 ms. Fault risk |
| 1 | dcf77 | stream 5 MHz | FAIL 2/177 | FAIL 1/177 | FAIL | D. Declared host-bandwidth limited in Round 6 |
| 1 | em4100 | stream 5 MHz | PASS 3/3 | FAIL 0/3 | PASS | C. Board showed 4 more edges than the model |
| 1 | miller | stream 5 MHz | FAIL 0/12 | FAIL 0/12 | FAIL | D |
| 1 | ook | burst 15 MHz | FAIL 176/272 | harness fault | FAIL | D, if captured. Window 27 ms, model scenario 13 ms |
| 1 | sae_j1850_vpw | stream 5 MHz | PASS 42/42 | FAIL 2/42 | PASS | B |
| 1 | sdq | stream 5 MHz | PASS 41/41 | PASS 41/41 | PASS | A |
| 1 | spdif | burst 15 MHz | PASS 31/31 | PASS 31/31, try 3 | PASS | A. Fault risk. Fails the model at half the rate |
| 1 | stepper_motor | burst 30 MHz | PASS 134/134 | PASS 134/134, try 2 | PASS | A. Fault risk |
| 1 | am230x | stream 5 MHz | PASS 40/40 | PASS 40/40 | PASS | A |
| 1 | dali | stream 5 MHz | PASS 18/18 | PASS 18/18 | PASS | A |
| 1 | ir_nec | stream 5 MHz | PASS 8/8 | PASS 8/8 | PASS | A |
| 1 | onewire_link | stream 5 MHz | PASS 88/88 | PASS 88/88 | PASS | A |
| 1 | ps2 | stream 5 MHz | PASS 16/16 | PASS 16/16 | PASS | A |
| 1 | rgb_led_ws281x | burst 10 MHz | PASS 27/27 | PASS 27/27, try 2 | PASS | A. Fault risk |
| 1 | uart | stream 5 MHz | PASS 25/25 | PASS 25/25 | PASS | A |
| 1 | usb_signalling | burst 10 MHz | PASS 488/488 | PASS 488/488 | PASS | A |
| 1 | pjdl-r4 | stream 5 MHz | PASS 5/5 | FAIL 0/5 | PASS | C. Bytes were correct, frames split after 4 bytes |
| 1 | qi-r4 | stream 5 MHz | PASS 6/6 | FAIL 0/6 | PASS | B |
| 1 | ir_rc5-r4 | stream 5 MHz | PASS 16/16 | PASS 16/16 | PASS | A |
| 1 | ir_irmp-r4 | stream 5 MHz | PASS 8/8 | FAIL 2/8, try 3 | PASS | B |
| 2 | sda2506 | stream 5 MHz | PASS 24/24 | PASS 24/24 | PASS | A |
| 2 | microwire | burst 15 MHz | PASS 288/288 | harness fault | PASS | E. Window 27 ms, model scenario 14 ms. Fault risk |
| 2 | sle44xx | stream 5 MHz | PASS 12/12 | PASS 12/12 | PASS | A |
| 2 | xy2-100 | burst 20 MHz | PASS 24/24 | harness fault | PASS | E. Window 20 ms, model scenario 9 ms. Fault risk |
| 2 | graycode | stream 5 MHz | PASS 64/64 | PASS 64/64 | PASS | A |
| 3 | i2c | stream 5 MHz | PASS 49/49 | PASS 49/49 | PASS | A |
| 3 | wiegand | stream 5 MHz | PASS 8/8 | FAIL 0/8 | PASS | B. Each code was split in two, bits correct |

Totals: 31 PASS and 6 FAIL predicted. By reason: 19 A, 6 B, 3 C, 6 D, 3 E. "Round 6 board" is the stand-in's verdict.

"Fault risk" marks a burst capture that may overrun its window. In Round 6 the scenario started 3.9 ms after the capture did. Burst scenarios with no reads took about 2 to 3.5 times the model's time. The burst windows are not widened: that would be a second change.

## Runner and tests

| file | SHA-256 |
|---|---|
| `sw/board/round7.py` | `1a3787ed16497dbaef38820fcb4eccabdf4d8e31d326070491fbde51610362c5` |
| `sw/board/round7_start.sh` | `4d5363aeacb08cebd7179888683d37726702144aa7ed22f905e863febf27a6e0` |
| `sw/board/round7_judge.sh` | `b3b37af62a48a536806c3643f7f1051cd3e7ddb8b5c42f89d4669d8309b700c7` |
| `.github/workflows/round7-judge.yaml` | `b72a4bbde34050810b656b095709c123e870d501ec3a614e0889ea33120aa996` |
| `sw/board/test_round7.py` | `545b6716a29f202a43c3a290262464b0fa9dc311f60b4d1bebd94b13db4893ec` |

`round7.py` adds only the link, the folder rules, the crash rule, the gate and the preflight. Everything else is a call into `round6.py`.

**Tested without the board** on 11 Dec, before this commit: `python3 -m unittest sw/board/test_round7.py`, 16 tests, all pass. They run real attempts on Round 6's fake board: the reference model behind the bridge's byte protocol, with a simulated capture. The link is opened through the pyftdi code path, with a stand-in for the pyftdi port. They check these:

- The link is opened at `ftdi://0x0403:0x6010/2`, 1,000,000 Bd, latency timer 1.
- The gate stops a 16 ms link before any attempt and passes a 1 ms link.
- A pass on try 1 is judged in `<name>.try1/`, and the manifest points there. The witness folder passes `tools/check_witness.py`.
- Two faulted tries, then a verdict on try 3. The manifest points at `<name>.try3/`.
- Three faulted tries make a harness fault. No fourth try runs, even after a restart.
- A FAIL is never rerun.
- A runner exception is a harness fault and is retried.
- A runner killed mid-try is recorded as a harness fault on the next start. Its files are kept.
- Try numbers are never reused, and no file or witness folder is overwritten.
- The runner refuses without `PREREG`, and refuses any other link setting.

No board was touched. No attempt was run on the board.

## Commands

The run goes one group at a time, with a rewire between groups. Once, before group 1:

```
python3 -m pip install pyftdi==0.57.2 pyusb==1.3.1
```

Then, from the repo root on branch `round7-board`, one command per group:

```
ROUND6_TOOLS=<folder with pemu_basys3.bit and sigrok-prefix/> sw/board/round7_start.sh --group 1
ROUND6_TOOLS=<folder> sw/board/round7_start.sh --group 2
ROUND6_TOOLS=<folder> sw/board/round7_start.sh --group 3
```

`round7_start.sh` checks the bitstream hash and the Python packages. It puts the pinned `libirmp` first and runs `round7.py preflight`. It loads the bitstream with `openFPGALoader -b basys3`, checks the link and finds the XIAO. Then it runs:

```
python3 sw/board/round7.py run --link ftdi://0x0403:0x6010/2 --latency-timer 1 --xiao <port> --group <n>
```

The runner measures the link, applies the gate, asks for the group's wiring, checks it and runs the group's attempts. If it stops for any reason, the same command restarts it. Judged attempts are skipped, and an unfinished try is recorded as a harness fault.

After group 3:

```
sw/board/round7_judge.sh
```

It rebuilds `manifest.json` and re-checks the judged witness folders. It commits `stranger/round7/board/` and pushes `round7-board`. It starts the GitHub judge by pushing the branch `round7-judge-<UTC time>`. It waits for the job, downloads `judge.txt` and prints the table with both judges.

## Limits

- **Designed after Round 6's result.** The change was chosen because Round 6 failed. Round 7 cannot replace Round 6's count.
- **Same seeds.** The messages are the ones Round 6 already sent. That keeps the comparison to one change.
- **A 1 ms link is a choice of host setup.** A user on the Mac's default driver gets 16 ms.
- **The write rate over pyftdi is unmeasured before the run.** See "The link".
- **FPGA, not silicon. Transmit only. 37 of 68.** These are unchanged from Round 6.
