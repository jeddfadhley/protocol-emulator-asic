# Round 6: the blind attempts on the board (pre-registration)

Written and pushed **before any board run of this round**, on branch
`round6-board`. The commit that adds this file, and its push time, are the
pre-registration; they are recorded in [round6/PREREG](round6/PREREG) by the
next commit, which changes nothing else. Nothing below changes after that
push. What happens goes in ROUND6-BOARD-RESULTS.md.

## Why

Every blind count so far comes from simulation: the reference model (judge
1 and 2 of the rounds) and the lock RTL through its real SPI port
([RTL-SPI-ALL-RESULTS.md](RTL-SPI-ALL-RESULTS.md): 65 of 68). A reviewer's
fair objection is that this is "simulation, transmit only". Round 6 runs
the same attempts, unchanged, on the Basys 3 FPGA with the lock Chronium
design, records the real pins with a separate logic analyser, and gives the
recording to the same sigrok decoders by the same rule.

**What the count means (owner decision, 2026-12-10, before any run).** The
Round 6 board count is the project's main blind-test claim, whatever N
turns out to be, worded "N of M capturable attempts decode from the real
board's pins". The simulation rounds (strict 67 of 68 on the model, 60 at
the first attempt, 65 of 68 on the RTL through SPI) stay published in full
and are described as the qualification path that led to it.

## The attempt set

The 68 attempts of [rtl-spi-all.txt](rtl-spi-all.txt), listed with their
source commits in [round6/attempts.txt](round6/attempts.txt): the 60
counted by the end of Round 3 ([blind60.txt](blind60.txt)) from main at
`05cb9175`, and Round 4's 8 from `0c807580` (`origin/stranger-round4`),
including `ir_irmp-r4`, whose labelled follow-up passed (run 48418378555).
Before each attempt runs, the runner checks with `git diff --quiet <ref> --
stranger/<name>` that the folder is byte-identical to its source commit, and
refuses otherwise. Attempts, seeds and `judge.py` are not edited. Each
scenario gets the judge's own generator,
`random.Random(f"{name}:{judge.beacon_for(name)}")`, so the board gets the
messages its round judged.

**Round 5.** Round 5 (pre-registered in ROUND5-PREREG.md on branch
`stranger-round5`) is paused at the time of writing and has no official
result yet. When it finishes, its attempts that pass Round 5's official judges are
added by rule: the same `round6.py dry` and `plan` (this commit's code,
unchanged) classify them, and the classification is committed and pushed
before any of them runs on the board. They are reported as a separate line
("Rounds 1-4" and "with Round 5"), never mixed into the Rounds 1-4 count.
If the Round 5 attempt format differs from `attempt.py`, they are not run in
Round 6 and this is reported.

## The board and the host path

- **Bitstream.** Basys 3, `pemu_basys3.bit` from the basys3 workflow run
  48342849115 on commit `05ab6850` (the lock: `src/` and
  `sw/pemu/model.py` on this branch are identical to it), SHA-256
  `350824c426b26107e8bfeba8608a2a78b23e7fb39195bd9e5123b09ba91dff4f`.
  It is the bitstream of the 9 Dec board runs. Loaded into SRAM with
  `openFPGALoader -b basys3`; `round6_start.sh` refuses any other hash.
- **Chip clock.** 50 MHz from the board's PLL. The bridge's `C` reply must
  say 50,000,000 Hz (within 0.01 %) or the runner stops.
- **Host path.** The Basys 3's FTDI USB-serial channel at 1,000,000 Bd 8N1
  into the bitstream's UART-to-SPI bridge, which drives Chronium's SPI host
  port (`ui_in[4..6]`, `uo_out[7]`) inside the FPGA
  ([docs/fpga.md](../docs/fpga.md)). Host code: `pemu.fpga.SerialLink` and
  `pemu_board.Pemu`, as every earlier board run. Register writes are posted
  (6 bytes on the wire each); reads wait for the reply.
- **The host link is slower than the chip's SPI port.** At 1,000,000 Bd a
  posted write is 6 bytes, 60 us: 16,667 writes/s, 33,333 data bytes/s.
  That is 6.8 % of the 490,196 data bytes/s that SPI at clk/8 delivers
  (RTL-SPI-ALL-RESULTS.md). A read also waits for a USB round trip. The run
  measures both at its start (2,000 posted writes and 200 reads;
  `link.json`) and reports them next to the 490 kB/s SPI limit. The dry
  run below models the link as 500 clocks per wire byte and 1 ms per read
  round trip.
- **Inputs.** JC1, JC2, JC3 and JC4 (`ui_in[1]`, `ui_in[2]`, `ui_in[3]`,
  `ui_in[7]`) are wired to GND (JC5). The judge's model reads 0 on every
  input with no device, and `ui_in[7]` is the reset strap: grounded, the
  pins reset as in the judge's model (strap 0). Nothing else is connected
  to the board except the four probe wires and a ground wire to the XIAO.
- **No devices.** Device models an attempt attaches (`b.gpio`, `b.ui`) do
  not exist on the board; the bench accepts and ignores them. `run_until`
  needs a device model and raises on the board.

## The capture

- **Analyser.** Seeed XIAO RP2040 running sigrok-pico (pico-coder
  `9b7d1442`, unchanged, digital-32 mode), built from source in run
  48420945838, UF2 SHA-256
  `ee604e8c6da9a9fda4d81c8d20592e62f9d4642e163e8479742daa256d61177f`.
- **Capture tool.** sigrok-cli `0.8.0-git-f44dd91` with libsigrok
  `0bc24877` (it has the `raspberrypi-pico` driver; no release does), the
  build of run 48420945838 / the same commits on the Mac. It only records;
  it does not judge.
- **Channels.** Four: sigrok-pico channels D2, D3, D4, D5 = XIAO GPIO 0, 1,
  2, 3 = XIAO pins D6, D7, D8, D10. sigrok-pico needs its channels
  contiguous from GPIO 0, and four channels give it the fastest modes.
  Each attempt's decoder pins are wired to these four in ascending pin
  order (pin list sorted, first pin to D2). The wiring groups are fixed
  below.
- **Start.** Untriggered. The runner resets Chronium (bridge `R`), starts
  `sigrok-cli -d raspberrypi-pico:conn=<port> -C D2,D3,D4,D5 -c
  samplerate=<R> --samples <N> -o raw.sr -l 3`, and starts the scenario
  when the driver logs `Entering fixed sample mode` (an `sr_info` line,
  shown at `-l 3`, that libsigrok's `raspberrypi-pico` driver prints just
  before it sends the `F` start command whenever no trigger is set, for
  burst and stream alike). There is no pre-trigger buffer: the
  samples between that moment and the attempt's first edge are the
  pre-trigger. The judged trace keeps 20 ms before the first edge and 20 ms
  after the last (fewer if the capture holds fewer).
- **Two kinds of capture.**
  - **burst:** N = 400,000 samples at R = 10, 15, 20, 30, 40, 60, 100 or
    120 MHz, held in the XIAO's RAM (sigrok-pico's 1-4 channel limit is
    400k samples at up to 120 MHz). The window is N / R (3.3 to 40 ms).
  - **stream:** R = 5, 2, 1, 0.5, 0.2 or 0.1 MHz, N = R x the capture
    length in [round6/plan.json](round6/plan.json); the device streams
    run-length-encoded samples over USB. 5 MHz is the fastest stream shown
    to work on this XIAO (9 Dec, 50/50 UART bytes and WS2812 colours; 10 MHz
    lost data). Capture length: max(3 x, +5 s) the dry run's scenario time.
- **Conversion.** The raw file is converted by `round6.py` (no other step):
  channel k becomes the Chronium pin it is wired to, at its trace bit (the
  judge's layout), the trace is cut as above, and it is written as a sigrok
  session file. The decoder is given the capture rate x `SAMPLERATE` / 50
  MHz, the attempt's own clock declaration, as in the rounds: `dcf77` (10
  kHz), `ir_nec` (1 MHz) and `ir_irmp-r4` (2 MHz) declared slower chip
  clocks, run at 50 MHz on the board, and are judged time-scaled, as on the
  RTL.

## How each attempt's capture is chosen (decided now, applied by code)

`python3 sw/board/round6.py dry` runs every attempt on the reference model
**under board conditions**: the same `BoardBench`, `Pemu` and `SerialLink`
code as the board, talking to `ModelSerial`, a stand-in for the serial port
that runs the model behind the bridge's byte protocol (500 clocks per wire
byte, 1 ms per read round trip), no devices, strap 0. It records the pins,
samples them as the XIAO would (random phase, +-4 ns jitter per sample),
converts, decodes with the stand-in and writes a witness folder. Then, per
attempt, in this order:

1. **CHANNELS** if the decoder reads more than 4 pins, or pin 15 (the SPI
   MISO, not on a header).
2. **STIMULUS** if the decoder reads a `ui_in` bit (driven by a device
   model); or the attempt attaches a device model or calls `run_until`, and
   without the device the scenario raises or the model's own pins (one
   sample per clock, no capture) fail judge.py's rule. The bench cannot
   produce replies: the XIAO is the analyser.
3. **The pulse rule (Nyquist plus margin).** The shortest pulse on the
   decoder's pins in the dry run (time between two changes of one pin)
   must span at least 4 samples: R >= 4 / shortest pulse.
4. **Candidates**, tried in order: stream rates from 5 MHz down (a lower
   one only if a higher one breaks the USB or length rule), then burst
   rates from the lowest up whose window holds 1.5 x the dry run's span
   from the start line to the last edge, + 5 ms. **USB rule** (stream): in
   every half buffer (219,968 samples), sigrok-pico's encoder (modelled from
   `send_slices_D4`) may send at most half of what 400 kB/s carries while
   the other half fills. **Length rule:** at most 50,000,000 samples.
5. The chosen candidate is the first whose simulated capture passes the
   stand-in **and** also passes at half its rate (2x margin, as
   BOARD-BLIND.md); failing that, the first that passes.
6. **RATE** (cannot capture) if no candidate meets rules 3-4, or if the
   model's own pins pass judge.py's rule at one sample per clock but no
   candidate's capture does.
7. Otherwise the attempt is **capturable**. If no candidate passes and the
   model's own pins also fail under board conditions, it is still
   capturable; it runs at the first candidate, and its predicted verdict
   is FAIL, cause "host timing".

CHANNELS, STIMULUS and RATE together are the **cannot-capture** class. It
is declared here, per attempt, with the reason, is reported separately and
is never counted as a pass, nor in M.

**Host-bandwidth limited, declared now.** `lfast`, `flexray` and `dcf77`
failed on the RTL because SPI at clk/8 cannot feed them
(RTL-SPI-ALL-RESULTS.md, failure cause (a)). The board's host link is
slower still. They are expected to fail. They count in M and show as
failures, unless rules 1-6 put them in the cannot-capture class for a
separate reason (stated in the table).

## The judges and the verdict

Judge.py's rule, unchanged, by two judges on the same converted capture:

1. the stand-in (`sw/pemu/sigrok.py`, decoders at the pinned commit
   `71f451443029322d57376214c330b518efd84f88`), run by the runner;
2. sigrok-cli 0.7.2 built with libsigrokdecode at the pinned commit
   (sigrok.yaml's build and cache key; with libirmp for `ir_irmp-r4`), run
   on GitHub by [round6-judge.yaml](../.github/workflows/round6-judge.yaml)
   (`pemu.sigrok_cli compare` on `stranger/round6/board/manifest.json`).

These are the judges of RTL-SPI-ALL.md. The decoder id, its channel
mapping, options and stack are the attempt's own. Only the sample rate
differs (above).

**PASS** needs all of: the scenario runs to its end without raising; the
capture is complete; both judges give PASS: the texts of the attempt's
ANNOTATION class equal the scenario's list exactly, and no annotation class
names a warning or an error. Anything else is **FAIL**, except a harness
fault.

## Reruns, timeouts, harness faults

- **Harness fault:** the link to the board fails (a `LinkError` or serial
  error), sigrok-cli fails or exits non-zero, the start line never comes
  (20 s), the scenario ends after the capture window does, or a group's
  wiring check fails.
- An attempt with a harness fault is rerun with the same seed and the same
  capture, **at most 2 times** (3 tries). Every try is kept and reported
  (`<name>.try<k>.harness.json`). After 3 faulted tries the attempt is a
  **harness fault**: reported by name, kept in M, not in N.
- **A FAIL is never rerun.** A decoder FAIL is the result.
- **Timeouts.** A scenario that runs past its limit (plan.json: 10 x the
  dry run's time, at least 60 s; 30 s for bursts) is stopped and is a FAIL
  ("scenario raised TimeoutError"), not a harness fault.
- **Wiring check,** before each group's first attempt: each wired pin is
  driven high alone for 30 ms in channel order (PIN_OE/PIN_OUT writes) and
  captured at 1 MHz; each channel must show exactly its own pulse. Then
  Chronium is reset, so the check leaves nothing behind.
- The runner refuses to start if `round6.py`, `round6_start.sh`,
  `plan.json`, `attempts.txt`, `judge.py`, `sigrok.py` or `sigrok_cli.py`
  differ from the pre-registration commit.

## Headline (fixed wording)

"**N of M capturable attempts decode from the board's pins**", M = the
capturable attempts below, N = those that PASS both judges. Reported with
it, separately: the cannot-capture attempts by class, the harness faults by
name, the measured host link throughput, and the Round 5 line.

## Evidence

Each attempt writes a witness folder `stranger/round6/board/<name>/`
(format: `sw/pemu/witness.py`): the raw XIAO capture
(`captures/raw/<name>.sr`), the converted capture (`captures/<name>.sr`),
the stand-in's decode, the sigrok-cli log, the run record and
`SHA256SUMS`. `python3 tools/check_witness.py stranger/round6/board/*/`
re-hashes and re-decodes them; round6-judge.yaml does so with sigrok-cli
0.7.2. Every result is published, failures included.

## The dry run and the plan (fixed by this commit)

`round6.py dry` (all 68) then `round6.py plan`, which writes
[round6/plan.json](round6/plan.json) and the tables below. The witness
folders and records are in [round6/dry/](round6/dry/).

**Result.** **M = 37 capturable** attempts. **31 cannot capture** (not in
M): 15 RATE, 9 STIMULUS, 7 CHANNELS. The dry run predicts 31 of the 37 PASS
and 6 FAIL: `usb_power_delivery`, `morse`, `rc_encode`, `dcf77`, `miller`
and `ook`, all "host timing" (rule 7: the model's own pins fail judge.py's
rule under the board's host link, before any capture). The prediction is
not the claim; the board count is.

Of the three host-bandwidth-limited attempts, `dcf77` is capturable and
predicted FAIL; `lfast` and `flexray` are RATE (their shortest pulses need
20 and 40 MHz, and their spans do not fit a 400,000-sample burst window).

**Wiring.** Three groups. In each group all four wires are mapped, in the
group's ascending pin order, so an attempt's trace may show group pins its
decoder does not read; the cut (20 ms around the first and last change)
counts changes on any wired pin. `spdif` passes the dry run at 15 MHz but
not at half of it (rule 5's second choice).

### Dry-run record and deviations

- **Runner.** `sw/board/round6.py` as committed here, SHA-256
  `a31d1a6fd6d554186e5ada7ef00f780d12b835a8e15786be63c928bbd053affc`.
- **First attempt, discarded.** A dry run started about 09:40 GMT on
  10 Dec ran code older than a 09:49 edit of `round6.py`. It was stopped and
  is not used (not committed).
- **Main run.** 11:42 to 17:38 GMT on 10 Dec, `-j 3`, `round6.py`
  SHA-256 `d120c7bd...82b18f3`. It was paused (SIGSTOP) during the 10 Dec
  lab session and an owner pause, then resumed. The model counts its own
  clocks, so pauses do not change results. 66 of 68 finished.
- **Two attempts raised inside the runner (harness, not verdicts):**
  - `spdif`: the stand-in's spdif decoder raised `SamplerateError('Short
    pulses detected')` during rule 5's half-rate check (7.5 MHz). The
    runner did not catch it.
  - `ir_irmp-r4`: `libirmp.dylib` was not loaded. The decoder opens it
    by bare name, and the sandbox the run used strips `DYLD_LIBRARY_PATH`.
- **Fixes, before this commit.**
  - `decode()` in `round6.py` now treats a decoder that raises as a
    FAIL, as `judge.py` does. A library that cannot load still raises, as a
    harness fault. This is the only code change since the main run.
  - The pinned `libirmp.dylib` (SHA-256 `1217cb7a...d261d30bd`, the
    Round 4 build) is copied into the working directory (the repo root),
    where the decoder's `dlopen("libirmp.dylib")` finds it.
    `round6_start.sh` does the same, with a hash check, for the board run.
- **Rerun of the two.** About 19:20 GMT on 10 Dec, `-j 2`, with the
  committed code. `spdif`: CAPTURE, burst 15 MHz, predicted PASS (FAIL at
  the half-rate check). `ir_irmp-r4`: CAPTURE, stream 5 MHz, predicted PASS.
- **The other 66 were not rerun.** The code change only adds a path for a
  decoder exception. Any such exception aborted the attempt's whole dry
  run, as it did for `spdif`, so none of the 66 finished records met one.
  Their results are what the committed code gives. No attempt, seed,
  judge or decoder changed.

### Wiring groups

| group | XIAO pin (GPIO, sigrok channel) <- Basys 3 (Chronium pin) | attempts |
|---|---|---|
| 1 | D6 (GP0, D2) <- JA1 (pin 0); D7 (GP1, D3) <- JB1 (pin 8); D8 (GP2, D4) <- JB2 (pin 9); D10 (GP3, D5) <- JB7 (pin 12) | `usb_power_delivery`, `morse`, `rc_encode`, `em4305`, `ir_sirc`, `ir_rc6`, `t55xx`, `dsi`, `caliper`, `counter`, `dcf77`, `em4100`, `miller`, `ook`, `sae_j1850_vpw`, `sdq`, `spdif`, `stepper_motor`, `am230x`, `dali`, `ir_nec`, `onewire_link`, `ps2`, `rgb_led_ws281x`, `uart`, `usb_signalling`, `pjdl-r4`, `qi-r4`, `ir_rc5-r4`, `ir_irmp-r4` |
| 2 | D6 (GP0, D2) <- JB1 (pin 8); D7 (GP1, D3) <- JB2 (pin 9); D8 (GP2, D4) <- JB3 (pin 10); D10 (GP3, D5) <- JB4 (pin 11) | `sda2506`, `microwire`, `sle44xx`, `xy2-100`, `graycode` |
| 3 | D6 (GP0, D2) <- JA1 (pin 0); D7 (GP1, D3) <- JA2 (pin 1) | `i2c`, `wiegand` |

### Every attempt

| round | attempt | class | capture | samples | min pulse (clocks) | dry-run board span | prediction | reason / note |
|---|---|---|---|---|---|---|---|---|
| test1 | `cec` | STIMULUS | - | - | 30000 | 71.3 ms | - | the scenario needs its device model (attached 1, run_until 0); without it: scenario raised RuntimeError('ACK bits 0x3, expected 0x0') |
| test1 | `aud` | CHANNELS | - | - | 2 | 21.1 ms | - | decoder reads 6 pins [8, 9, 10, 11, 12, 13]; the bench has 4 channels |
| test1 | `lfast` | RATE | - | - | 10 | 41.4 ms | - | host-bandwidth limited (RTL-SPI-ALL-RESULTS.md). shortest pulse 10 clocks (200 ns) needs >= 20.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 41.4 ms |
| test1 | `seven_segment` | CHANNELS | - | - | 33 | 16.1 ms | - | decoder reads 7 pins [7, 8, 9, 10, 11, 12, 13]; the bench has 4 channels |
| test1 | `usb_power_delivery` | CAPTURE | stream 5 MHz | 25231230 | 80 | 41.9 ms | FAIL (5/8) | the model's own pins fail judge.py's rule under the board's host timing (one sample per clock, no capture) |
| test1 | `morse` | CAPTURE | stream 5 MHz | 25151285 | 128 | 28.1 ms | FAIL (0/18) | the model's own pins fail judge.py's rule under the board's host timing (one sample per clock, no capture) |
| test1 | `rc_encode` | CAPTURE | stream 5 MHz | 25042765 | 40 | 8.3 ms | FAIL (0/10) | the model's own pins fail judge.py's rule under the board's host timing (one sample per clock, no capture) |
| test1 | `sda2506` | CAPTURE | stream 5 MHz | 25085384 | 40 | 17.0 ms | PASS (24/24) |  |
| test1 | `microwire` | CAPTURE | burst 15 MHz | 400000 | 14 | 14.0 ms | PASS (288/288) |  |
| test2 | `sle44xx` | CAPTURE | stream 5 MHz | 25087330 | 500 | 16.7 ms | PASS (12/12) |  |
| test2 | `em4305` | CAPTURE | stream 1 MHz | 5123937 | 200 | 123.9 ms | PASS (34/34) |  |
| test2 | `ir_sirc` | CAPTURE | stream 5 MHz | 26445255 | 30000 | 254.4 ms | PASS (7/7) |  |
| test2 | `ir_rc6` | CAPTURE | stream 5 MHz | 26386925 | 22224 | 251.0 ms | PASS (8/8) |  |
| test2 | `tdm_audio` | RATE | - | - | 4 | 14.1 ms | - | shortest pulse 4 clocks (80 ns) needs >= 50.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 14.1 ms |
| test2 | `t55xx` | CAPTURE | stream 1 MHz | 5281574 | 200 | 281.6 ms | PASS (8/8) |  |
| test2 | `maple_bus` | RATE | - | - | 10 | 13.3 ms | - | shortest pulse 10 clocks (200 ns) needs >= 20.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 13.3 ms |
| test2 | `xy2-100` | CAPTURE | burst 20 MHz | 400000 | 12 | 9.3 ms | PASS (24/24) |  |
| test2 | `flexray` | RATE | - | - | 5 | 77.3 ms | - | host-bandwidth limited (RTL-SPI-ALL-RESULTS.md). shortest pulse 5 clocks (100 ns) needs >= 40.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 77.3 ms |
| test2 | `dsi` | CAPTURE | stream 5 MHz | 26097290 | 41664 | 173.8 ms | PASS (16/16) |  |
| sweep | `ac97` | RATE | - | - | 2 | 7.8 ms | - | shortest pulse 2 clocks (40 ns) needs >= 100.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 7.8 ms |
| sweep | `avr_pdi` | STIMULUS | - | - | 4 | 25.6 ms | - | without its device models the model's own pins do not decode (judge.py's rule, one sample per clock): the bench cannot produce the replies |
| sweep | `caliper` | CAPTURE | stream 5 MHz | 25065950 | 150 | 12.8 ms | PASS (16/16) |  |
| sweep | `counter` | CAPTURE | burst 30 MHz | 400000 | 8 | 5.1 ms | PASS (183/183) |  |
| sweep | `dcf77` | CAPTURE | stream 5 MHz | 25181000 | 1000 | 36.2 ms | FAIL (2/177) | host-bandwidth limited (RTL-SPI-ALL-RESULTS.md). the model's own pins fail judge.py's rule under the board's host timing (one sample per clock, no capture) |
| sweep | `em4100` | CAPTURE | stream 5 MHz | 25539995 | 12800 | 104.8 ms | PASS (3/3) |  |
| sweep | `guess_bitrate` | RATE | - | - | 448 | 8.9 ms | - | the model's own pins decode at one sample per clock, but no capture the XIAO can make does (tried: stream 5 MHz; burst 10 MHz; burst 15 MHz; burst 20 MHz) |
| sweep | `ieee488` | STIMULUS | - | - | - | 2.7 ms | - | decoder reads ui_in bits [16, 17], driven by a device model |
| sweep | `lpc` | CHANNELS | - | - | 4 | 53.4 ms | - | decoder reads 6 pins [0, 1, 2, 3, 4, 5]; the bench has 4 channels |
| sweep | `mcs48` | CHANNELS | - | - | 4 | 16.7 ms | - | decoder reads 14 pins [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13]; the bench has 4 channels |
| sweep | `miller` | CAPTURE | stream 5 MHz | 25124610 | 116 | 20.7 ms | FAIL (0/12) | the model's own pins fail judge.py's rule under the board's host timing (one sample per clock, no capture) |
| sweep | `numbers_and_state` | CHANNELS | - | - | 2 | 17.7 ms | - | decoder reads 15 pins [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14]; the bench has 4 channels |
| sweep | `ook` | CAPTURE | burst 15 MHz | 400000 | 14 | 12.7 ms | FAIL (176/272) | the model's own pins fail judge.py's rule under the board's host timing (one sample per clock, no capture) |
| sweep | `parallel` | CHANNELS | - | - | 4 | 18.9 ms | - | decoder reads 10 pins [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]; the bench has 4 channels |
| sweep | `pwm` | RATE | - | - | 10 | 8.1 ms | - | the model's own pins decode at one sample per clock, but no capture the XIAO can make does (tried: burst 20 MHz) |
| sweep | `sae_j1850_vpw` | CAPTURE | stream 5 MHz | 25250119 | 3200 | 39.0 ms | PASS (42/42) |  |
| sweep | `sdq` | CAPTURE | stream 5 MHz | 25093329 | 100 | 17.0 ms | PASS (41/41) |  |
| sweep | `signature` | RATE | - | - | 4 | 26.5 ms | - | shortest pulse 4 clocks (80 ns) needs >= 50.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 26.5 ms |
| sweep | `spdif` | CAPTURE | burst 15 MHz | 400000 | 16 | 7.4 ms | PASS (31/31) |  (passes the dry run at this rate but not at half of it) |
| sweep | `stepper_motor` | CAPTURE | burst 30 MHz | 400000 | 9 | 4.8 ms | PASS (134/134) |  |
| sweep | `timing` | RATE | - | - | 5 | 39.9 ms | - | shortest pulse 5 clocks (100 ns) needs >= 40.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 39.9 ms |
| sweep | `tlc5620` | RATE | - | - | 8 | 6.5 ms | - | shortest pulse 8 clocks (160 ns) needs >= 25.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 6.5 ms |
| round3 | `am230x` | CAPTURE | stream 5 MHz | 25271119 | 400 | 52.7 ms | PASS (40/40) |  |
| round3 | `can` | STIMULUS | - | - | 100 | 25.6 ms | - | the scenario needs its device model (attached 1, run_until 0); without it: scenario raised AssertionError('ACKed 0 of 12 frames') |
| round3 | `dali` | CAPTURE | stream 5 MHz | 25784685 | 20832 | 140.8 ms | PASS (18/18) |  |
| round3 | `graycode` | CAPTURE | stream 5 MHz | 25119175 | 3000 | 23.8 ms | PASS (64/64) |  |
| round3 | `i2c` | CAPTURE | stream 5 MHz | 26350785 | 75 | 265.9 ms | PASS (49/49) |  |
| round3 | `i2s` | RATE | - | - | 4 | 12.0 ms | - | shortest pulse 4 clocks (80 ns) needs >= 50.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 12.0 ms |
| round3 | `ir_nec` | CAPTURE | stream 5 MHz | 25175465 | 560 | 33.2 ms | PASS (8/8) |  |
| round3 | `jtag` | STIMULUS | - | - | 4 | 4.6 ms | - | decoder reads ui_in bits [16], driven by a device model |
| round3 | `mdio` | STIMULUS | - | - | 12 | 3.0 ms | - | the scenario needs its device model (attached 1, run_until 0); without it: scenario raised AssertionError('frame 6C6F FFFF: read back 6C6F FFFF, expected data 9656') |
| round3 | `onewire_link` | CAPTURE | stream 5 MHz | 25101810 | 375 | 15.9 ms | PASS (88/88) |  |
| round3 | `ps2` | CAPTURE | stream 5 MHz | 25095410 | 2000 | 17.2 ms | PASS (16/16) |  |
| round3 | `rgb_led_ws281x` | CAPTURE | burst 10 MHz | 400000 | 20 | 7.5 ms | PASS (27/27) |  |
| round3 | `sdcard_sd` | STIMULUS | - | - | 6 | 4.3 ms | - | the scenario needs its device model (attached 1, run_until 0); without it: scenario raised TimeoutError('dry run: over 400000000 clocks') |
| round3 | `spi` | RATE | - | - | 3 | 21.0 ms | - | shortest pulse 3 clocks (60 ns) needs >= 66.67 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 21.0 ms |
| round3 | `swd` | STIMULUS | - | - | 8 | 5.7 ms | - | the scenario needs its device model (attached 1, run_until 0); without it: scenario raised AssertionError([7]) |
| round3 | `uart` | CAPTURE | stream 5 MHz | 25061810 | 432 | 10.4 ms | PASS (25/25) |  |
| round3 | `usb_signalling` | CAPTURE | burst 10 MHz | 400000 | 33 | 9.8 ms | PASS (488/488) |  |
| round3 | `wiegand` | CAPTURE | stream 5 MHz | 25417730 | 2750 | 75.1 ms | PASS (8/8) |  |
| round3 | `z80` | CHANNELS | - | - | 6 | 50.6 ms | - | decoder reads 13 pins [0, 1, 2, 3, 4, 7, 8, 9, 10, 11, 12, 13, 14]; the bench has 4 channels |
| round4 | `jitter-r4` | RATE | - | - | 1 | 9.9 ms | - | shortest pulse 1 clocks (20 ns) needs >= 200.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 9.9 ms |
| round4 | `pjdl-r4` | CAPTURE | stream 5 MHz | 25186015 | 2200 | 35.1 ms | PASS (5/5) |  |
| round4 | `st7735-r4` | RATE | - | - | 2 | 58.4 ms | - | shortest pulse 2 clocks (40 ns) needs >= 100.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 58.4 ms |
| round4 | `cjtag-r4` | RATE | - | - | 4 | 15.6 ms | - | shortest pulse 4 clocks (80 ns) needs >= 50.00 MHz: above the 5 MHz stream limit, and no burst window (400,000 samples) holds 1.5 x the predicted span of 15.6 ms |
| round4 | `qi-r4` | CAPTURE | stream 5 MHz | 26215715 | 12500 | 228.2 ms | PASS (6/6) |  |
| round4 | `swim-r4` | STIMULUS | - | - | - | 0.0 ms | - | the scenario needs its device model (attached 1, run_until 1); without it: scenario raised NotImplementedError('run_until needs a device model; the board has none') |
| round4 | `ir_rc5-r4` | CAPTURE | stream 5 MHz | 26172030 | 43059 | 230.4 ms | PASS (16/16) |  |
| round4 | `ir_irmp-r4` | CAPTURE | stream 5 MHz | 25328420 | 1120 | 35.8 ms | PASS (8/8) |  |

