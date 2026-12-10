# All 68 blind attempts on the lock RTL through the real SPI port: pre-registration

Written and pushed before any result of this run exists. The results go in
[RTL-SPI-ALL-RESULTS.md](RTL-SPI-ALL-RESULTS.md).

## Why

The official blind grades come from the judge's model bench
([judge.py](judge.py)), where one host register write costs 1 clock. On the
chip, the host writes through the SPI port, and one register write costs
about 220 clocks. Draws 1 and 2 (20 attempts) and the sweep replay were run on
the RTL through SPI before; no run has covered all 68. This run does.

## What runs

- **Attempts.** The 68 listed in [rtl-spi-all.txt](rtl-spi-all.txt): the 60 counted in
  [ROUND3-RESULTS.md](ROUND3-RESULTS.md) ([blind60.txt](blind60.txt): tests 1 and 2, the
  sweep, round 3), from main at 05cb9175, and round 4's 8 (`<decoder>-r4`, including
  `ir_irmp-r4`), from `origin/stranger-round4` at 0c807580. Each attempt directory
  is byte-identical to its source commit. The workflow checks this with
  `git diff --exit-code` before it runs the attempt. Attempts are not edited, and
  neither are their seeds nor round 4's `judge.py`.
- **RTL.** `src/` and `sw/pemu/model.py` are identical to the lock commit 05ab6850. The
  workflow checks this before each attempt runs.
- **Simulator.** Verilator from OSS CAD Suite 2026-11-01, the same pin as
  `stranger-rtl.yaml`, driven by cocotb through
  [test/test_stranger_rtl.py](../test/test_stranger_rtl.py). The workflow is
  [rtl-spi-all.yaml](../.github/workflows/rtl-spi-all.yaml), one job per attempt.
- **Clock.** The chip clock period is one sample of the attempt's trace. It is
  50 MHz for 65 attempts. Three attempts declare a slower chip clock in their
  own `attempt.py`: `dcf77` uses 10 kHz, `ir_nec` uses 1 MHz and `ir_irmp-r4` uses
  2 MHz. They run at that declared clock.
- **Host.** Every register access the attempt makes goes over the full chip's
  SPI pins (CS_N `ui_in[4]`, SCK `ui_in[5]`, MOSI `ui_in[6]`, MISO `uo_out[7]`), bit
  by bit, in mode 0. SCK is clk/8, which is 6.25 MHz at 50 MHz. That is the
  maximum the manual allows ([docs/isa.md](../docs/isa.md), "The maximum SCK rate
  is `clk / 8`"). The SPI slave samples SCK with the chip clock, so the limit
  is in chip clocks: SCK is 1.25 kHz for `dcf77`, 125 kHz for `ir_nec` and
  250 kHz for `ir_irmp-r4`. A single-word write is 3 bytes: 24 SCK periods of
  8 clocks, plus CS_N set-up and release. That is 204 clocks in this bench
  ([test/rtl_bench.py](../test/rtl_bench.py), `transfer`).
- **Seed.** The judge's own generator: `random.Random(f"{attempt}:{judge.beacon_for(attempt)}")`.
- **SRAM power-up.** Every word is zero (`PEMU_MEMINIT` unset), as in every earlier
  RTL rerun. No clock cap.
- **Reference model in lockstep.** The Python model is clocked beside the RTL and
  fed the same pins and the same host bus operations. Every clock, the RTL's
  pins must equal the model's, and every host read must return the same data.

## Pass rule

The judges are the same as in the blind rounds. An attempt passes only if all
three of these hold:

1. its scenario runs to the end on the RTL bench without raising;
2. the stand-in decoder ([sw/pemu/sigrok.py](../sw/pemu/sigrok.py)) gives the PASS of
   `judge.py`'s rule on the RTL trace: the texts of the attempt's annotation class
   equal the attempt's expected list exactly, and no annotation's name contains
   "warning" or "error";
3. sigrok-cli 0.7.2, built with libsigrokdecode at the pinned commit (the build
   and cache key of `sigrok.yaml`), gives PASS by the same rule on the same RTL
   trace, which is exported as a sigrok session file.

The headline is "N of 68 pass through real SPI on the lock RTL". A lockstep
difference is reported apart from the count, as an RTL/model mismatch.

## Publishing

Every result is published, failures included, with the run ID. Nothing is
rerun to change a verdict. If the harness fails, the fault is reported, and any
rerun after a fix is labelled as a rerun, with both run IDs.

## Failure analysis (decided now)

Every failure gets one of three causes:

- **(a) Host bandwidth.** The program needs host data faster than SPI at clk/8
  can deliver it. This is a limit of the host interface, not of chip timing.
  The evidence is the attempt's required host rate (bytes/s, from its host
  accesses on the model bench) compared with SPI capacity. A second piece of
  evidence comes from running the same attempt on the model bench with every
  host access delayed by the SPI cost (`test/stranger_slowhost.py`). If the
  model then fails the same way, and the RTL equalled the model every clock,
  the cause is the host's speed.
- **(b) RTL/model mismatch.** The RTL's pins or read data differ from the model's.
  This is critical: it is reported at once, before anything else.
- **(c) Harness fault.** A fault in the bench, the export or the workflow. It is
  reported as a harness fault.

## A second configuration, kept apart

clk/8 is already the fastest SCK the manual allows, so no faster legal SCK
exists to try. A second configuration is run only if it is legitimate for that
attempt and needs no edit to the attempt. It is labelled as a separate
configuration and never counted in the strict N of 68.
