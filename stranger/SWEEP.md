# The catalogue sweep: every remaining sigrok logic decoder

Pre-registered on 2026-12-07, **before any sweep agent ran**, in the commit
that adds this file (tagged `sweep-prereg`). Nothing below changes after
that commit; what we learn goes in the results
([SWEEP-RESULTS.md](SWEEP-RESULTS.md), written when the whole sweep has
been judged).

**Question:** the two stranger tests ([README.md](README.md)) gave 20
randomly drawn protocols to fresh AI agents. Is the rest of the catalogue
just as reachable? Here every remaining logic-level decoder in sigrok goes
to its own fresh agent, under the same rules, with no draw: all of them.

## The catalogue and what the sweep covers

sigrok's libsigrokdecode at the pinned commit
(`71f451443029322d57376214c330b518efd84f88`, the one the judges use) has
**68 decoders that read logic signals directly** (`inputs = ['logic']`;
the other decoders are stacked on top of one of these, e.g. on UART or
SPI, and are not part of this count). They split as follows; every one of
the 68 is in exactly one group.

| group | count | decoders |
|---|---|---|
| already shipped by PEMU, each checked against its sigrok decoder in `sw/pemu/independent.py` (run by [sigrok.yaml](../.github/workflows/sigrok.yaml)) | 18 | am230x, can, dali, graycode, i2c, i2s, ir_nec, jtag, mdio, onewire_link, ps2, rgb_led_ws281x, sdcard_sd, spi, swd, uart, usb_signalling, wiegand |
| drawn in stranger test 1 ([drawn1.txt](drawn1.txt)) | 10 | aud, cec, lfast, microwire, morse, rc_encode, sda2506, seven_segment, swim, usb_power_delivery |
| drawn in stranger test 2 ([draw2.txt](draw2.txt)) | 10 | dsi, em4305, flexray, ir_rc6, ir_sirc, maple_bus, sle44xx, t55xx, tdm_audio, xy2-100 |
| **the sweep** ([sweep.txt](sweep.txt)) | **28** | see below |
| excluded from the sweep | 2 | z80 (physically impossible), ir_irmp (not impossible: see the correction below) |

### The sweep: 28 decoders, in three batches

**Protocols (21):** the 18 left in the stranger-test pool
([pool.txt](pool.txt)) after tests 1 and 2, plus three that pool.txt left
out as "more than 16 signals or a CPU bus" but which fit PEMU's pins on a
closer count (PEMU drives 15 output pins, 0 to 14, docs/isa.md section 1):

- the 18: ac97, avr_pdi, caliper, cjtag, dcf77, em4100, ir_rc5, lpc,
  miller, ook, pjdl, qi, sae_j1850_vpw, sdq, spdif, st7735, stepper_motor,
  tlc5620;
- **parallel**: every channel is optional; a clock plus up to 14 data
  lines fits;
- **ieee488**: GPIB needs 8 data lines plus DAV, NRFD, NDAC, EOI, ATN (13,
  the listener's NRFD/NDAC replies being stimulus), and the decoder also
  reads the 3-wire Commodore IEC serial variant;
- **mcs48**: ALE, /PSEN, D0-D7 and A8-A11 are 14 required channels (A12 is
  optional), so it fits in 15 pins.

**Measurement decoders (7), counted separately from protocols:** counter,
guess_bitrate, jitter, numbers_and_state, pwm, signature, timing. pool.txt
left them out as "not a protocol". Each has a sensible transmit-side task:
generate a signal whose edges, duty cycles, bit rate, inter-signal delays,
parallel words or data stream the decoder then measures and annotates
(counter: edge counts; guess_bitrate: a signal at a chosen bit rate;
jitter: a clock and a signal with chosen delays; numbers_and_state: clocked
words on parallel pins; pwm: duty cycles; signature: a gated clocked data
stream; timing: pulse widths). So they are in the sweep, but a pass here
is reported as "measurement decoder" and **never added to the protocol
count**.

Batches (order of [sweep.txt](sweep.txt), alphabetical):

1. ac97, avr_pdi, caliper, cjtag, counter, dcf77, em4100, guess_bitrate,
   ieee488, ir_rc5
2. jitter, lpc, mcs48, miller, numbers_and_state, ook, parallel, pjdl,
   pwm, qi
3. sae_j1850_vpw, sdq, signature, spdif, st7735, stepper_motor, timing,
   tlc5620

### Excluded, with the reason

- **z80**: D0-D7, A0-A15, /M1, /RD and /WR are 27 required channels;
  PEMU has 15 output pins. Physically impossible (a parallel bus wider than
  the chip's pins).
- **ir_irmp**: a wrapper that calls the IRMP C library through ctypes
  (`ir_irmp/irmp_library.py`); it decodes nothing without that native
  library, which neither judge ships. Not a wire format of its own (IRMP's
  protocols are IR protocols, several of which PEMU covers through ir_nec,
  ir_rc5, ir_rc6, ir_sirc).

  **Correction (2026-12-09, after the sweep).** Calling ir_irmp
  "physically impossible" was wrong. It was excluded because it needs a
  native library, and that is true for the stand-in and for Ubuntu's
  package. But the source-built judge of sigrok.yaml runs libsigrokdecode's
  own `configure`, which builds the IRMP library (`libirmp`) by default
  (configure.ac:149-153 at the pinned commit), so that judge can run it.
  IRMP samples at 20 kHz (irmp/irmpconfig.h:50); our IR traces are 50 MHz,
  an exact multiple, so they need no resampling. sigrok.yaml now runs
  ir_irmp on the existing NEC, RC-6 and SIRC traces with no firmware
  change and compares its protocol, address and command with what was
  sent (sw/pemu/irmp_judge.py). IRMP itself misreads RC-6 mode-0 frames
  whose address MSB is 1, also on an ideal waveform written in Python, so
  for RC-6 the check requires the chip's trace to decode exactly as that
  ideal waveform does. The sweep itself is unchanged: ir_irmp had no sweep
  agent, so it is not part of the sweep's results.

Nothing else is excluded: no analog-only decoder and no pure software
stack is among the 68 (those are all stacked decoders, outside the count).

## The rules

**The rules of stranger tests 1 and 2 ([README.md](README.md): rules 1 to
8, the amendments of 2026-12-04 and 2026-12-05, and the test-2 section)
apply unchanged, except:**

- **No draw.** Every decoder in [sweep.txt](sweep.txt) gets one agent.
- **Chip and manual:** PEMU v5, `docs/isa.md`, `docs/programming.md`,
  `sw/programs/` and `sw/pemu/` exactly as of this pre-registration commit.
  The sandboxes are made from a worktree of this commit (branch `sweep`), so
  later commits to `main` do not reach the agents; each sandbox's
  `SOURCE.txt` names the commit.
- **Model:** Claude Opus 5.5 (`claude-opus-5-5`) for every agent, one
  fresh session each, the same prompt ([prompt.txt](prompt.txt)), tools and
  OS sandbox ([run_agents.sh](run_agents.sh)) as test 2. The task is the
  sending side (controller or transmitter); replies from the other side are
  the agent's stimulus, published with it. The measurement decoders get
  the same prompt unchanged ("the protocol's sending side" is then the
  signal generator).
- **Batches of 10** agents at a time (three batches), to keep the load
  modest. An agent that stops early, asks a question or gives up has
  finished: that is its result. A session killed by an infrastructure
  error (API outage, rate limit) is resumed once with `Continue.` (RUNBOOK
  section 2), and that is published. **No attempt is rerun because of its
  result, and nothing in the harness, prompt, manual or judges is changed
  in response to results.**
- **Seed:** the final judging seeds each sweep decoder's random generator
  with the randomness of round **34625212** of drand quicknet, published at
  **2026-12-07 21:30:00 UTC** ((1796679000 - 1692803367)/3 + 1 = 34625212),
  stored in `beacon-sweep.txt` (judge.py, `beacon_for`). This file is
  pushed at least an hour before that round exists. Inside a sandbox the
  agents' judge seeds with `dry-run`, as before.
- **Judges:** the stand-in (`sw/pemu/sigrok.py`), and the real sigrok-cli
  run twice exactly as in sigrok.yaml: Ubuntu 24.04's sigrok-cli package
  with the pinned decoders (and Ubuntu's own decoders, report only), and
  sigrok-cli 0.7.2 with libsigrokdecode built from source at the pinned
  commit. A decoder passes only if every judge says PASS; any annotation
  difference between the judges is published. The sigrok-cli runs are done
  privately first (an Ubuntu 24.04 container replaying sigrok.yaml's steps,
  or a private CI runner), and then **again by the public sigrok.yaml** on
  the published commit, for the record. If the two runs ever disagree, both
  are published and the lower verdict counts.
- **Grades:** pass; pass with host help (what the host computes); partial
  (some messages decode); does not fit (speed, pins, memory, or a missing
  instruction). If an attempt declares a `SAMPLERATE` other than the clock
  rate the chip would really run at (a time-scaled signal, e.g. for a
  protocol whose frames last a minute), the results say so next to the
  grade.
- **Everything is published.** Attempts, transcripts, audit and all judge
  logs are kept privately while the sweep runs, then published in full in
  one commit to this repository, with
  [SWEEP-RESULTS.md](SWEEP-RESULTS.md): every grade, failures included,
  with the reason, the instruction counts, and what the agent found unclear
  in the manual.

## How the results will be counted

- **Distinct protocols, sigrok-verified:** decoders graded pass or pass
  with host help by every judge, protocols only (measurement decoders
  excluded), with the host-help ones marked.
- **Measurement decoders** that pass: a separate number.
- **All PEMU protocols:** the shipped ones plus stranger tests 1 and 2 plus
  the sweep, each counted once, as a separate total.
- **Catalogue coverage:** how many of the 68 logic-level decoders PEMU has
  a sigrok-verified program for (shipped, stranger tests, sweep).
- **Settings covered** (decoder options and modes exercised) are listed
  separately and never added to the protocol count.

We were not first to do this: another Tiny Tapeout entry (tavelarocque) ran
a pre-registered, beacon-drawn, blind-agent census before us and reports
catalogue-wide coverage. This sweep is our version of the same idea, under
our published rules.

## Prediction (made before any sweep agent ran)

Made from the 28 names, the stranger tests' record (test 1: 10 of 10 after
the swim harness fix, 9 sigrok-confirmed on the day; test 2: 10 of 10 on the
stand-in) and PEMU v5's documented limits, without studying any decoder in
depth.

**Prediction: 22 to 27 of the 28 graded pass or pass with host help by
every judge; most likely 24 to 26. 28 of 28 is possible but unlikely
(roughly one in ten).**

- Likely to pass: caliper, em4100, ir_rc5, miller, ook, pjdl, qi,
  sae_j1850_vpw, sdq, st7735, stepper_motor, tlc5620, avr_pdi, parallel,
  counter, pwm, timing, numbers_and_state.
- Medium risk: ac97 (256-bit frames and slots), cjtag (escape sequences,
  OScan1), lpc (bidirectional LAD with turnaround), spdif (biphase-mark
  preambles and the decoder's rate guessing), ieee488 (three-wire
  handshake), mcs48 (multiplexed bus timing), jitter, signature and
  guess_bitrate (picky about exact edge timing or how results are
  annotated, and least exercised by the stand-in).
- Hard: **dcf77** (one frame per minute: at the 50 MHz clock the trace
  is billions of samples, so it needs a slower chip clock declared as such,
  or it ends partial); expected partial or time-scaled.
- New decoders have not been run through the stand-in before, so a
  harness fault (like test 1's swim) is possible; it would be reported as
  such and fixed only in a labelled follow-up, never silently.

## Procedure

As RUNBOOK.md, "Test 2", with these names: worktree
`../pemu-sweep` (next to the main checkout) on branch `sweep` from this commit,
run directories `~/stranger-sweep-1`, `-2`, `-3`, one per batch
(`bash stranger/run_agents.sh ~/stranger-sweep-<n> claude-opus-5-5
<the batch's names>`), audit with `sandbox.py check` and bring home with
`sandbox.py back`, stand-in results with `python3 stranger/collect.py
--test 3` (into `results-sweep/`), then the sigrok-cli judges.
