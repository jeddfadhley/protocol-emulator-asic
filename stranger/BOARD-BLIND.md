# Blind programs on the board: pre-registration

This note is written before any board run. It says which blind programs run
on the Basys 3, what may change, how the captures are judged and what
counts. It is committed before the first capture. After that, only the
results section at the end changes.

## The question

The stranger rounds asked fresh AI agents to write Chronium programs for a
sigrok decoder, without help. Each round judged them on the Python model
(stranger/judge.py), with the stand-in decoder and then the real sigrok-cli.
Do the same programs, unchanged, work on real hardware? The Basys 3 runs the
chip and a XIAO RP2040 records the pin. The same decoders then judge the
recorded pin.

## Which programs

**Round 3** ([ROUND3.md](ROUND3.md), results in
[ROUND3-RESULTS.md](ROUND3-RESULTS.md)) has 19 attempts. All 19 passed every
public judge on the model. Only Chronium pin 7 (Pmod JA10 to XIAO GP3) is
wired, so only attempts whose decoder reads one output pin can run. Six do:

| attempt | its pin | capture | note |
|---|---|---|---|
| uart | 0 | stream, 1.28 us | |
| dali | 12 | stream, 1.28 us | |
| rgb_led_ws281x | 8 | triggered, 10 ns, 3.6 ms | |
| ir_nec | 8 | triggered, 640 ns, 230 ms | time-scaled (below) |
| am230x | 0 | triggered, 320 ns, 115 ms | open drain, both ends on the chip |
| onewire_link | 0 | triggered, 320 ns, 115 ms | open drain; the modelled slave is absent |

The other 13 do not run in this test:

| attempt | pins | why not |
|---|---|---|
| can | 0 | one pin, but the scenario needs a second CAN node to ACK (it asserts every frame was ACKed) |
| ps2 | 8, 9 | needs a second wire (could use pins 7 and 13) |
| mdio | 0, 1 | needs a second wire and a PHY device |
| sdcard_sd | 0, 8 | needs a second wire and a card device |
| swd | 0, 8 | needs a second wire and a target device |
| i2c | 0, 1 | needs two open-drain wires and a target device |
| wiegand | 0, 1 | needs two adjacent open-drain wires |
| usb_signalling | 8, 9 | needs two adjacent wires (one data bit drives the pair) |
| spi | 8, 9, 10 | needs three wires |
| i2s | 8, 9, 10 | needs three wires |
| jtag | 9, 10, 11 + TDO in | needs three wires and a TAP device |
| graycode | 8-11 | needs four wires |
| z80 | 0-14 | needs thirteen wires |

**Round 4** ([ROUND4.md](ROUND4.md)) runs tonight. Its attempts arrive in
`stranger/<decoder>-r4/`. Every round-4 attempt that passes its round's
judges and whose decoder reads one output pin gets the same treatment. By
decoder, those are pjdl, qi, swim, ir_rc5 and ir_irmp. swim may need a
target device. The board judge's Ubuntu sigrok-cli may lack ir_irmp's
library. jitter, st7735 and cjtag need more wires. The list is fixed when
round 4's results are published, before any round-4 board run.

## What stays the same

- **The attempt.** `stranger/<name>/` is byte-identical to the round's
  published commit: round 3 is `86728abdfdb632e8da06189ea624f7ba53226b1d`,
  round 4 is `origin/stranger-round4`. The runner checks this with
  `git diff --quiet` before every run and refuses on any difference.
- **The host data.** The scenario gets the round judge's random generator,
  seeded with `judge.beacon_for(name)`. Here judge.py is round 4's, which
  seeds round-3 names exactly as round 3 did. So the chip gets the same
  messages the round judged.
- **The host code.** The attempt's own `scenario()` runs unchanged. Its
  register writes and reads go to the board over the FPGA's serial bridge.
  `run(n)` waits n / 50 MHz.
- **The verdict rule.** judge.py's rule, unchanged. The decoder's texts of
  the attempt's ANNOTATION class must equal the list the scenario returned.
  No annotation class may name a warning or an error. A scenario that
  raises is a FAIL. The decoder id, its options and its stack are the
  attempt's own.

## What changes

1. **The pin.** The attempt's pin P moves to pin 7, in the host's register
   writes only:
   - **PINMAP:** any of OUT_BASE, SET_BASE, SIDE_BASE or IN_BASE equal to P
     becomes 7.
   - **PINCFG:** JMP_PIN equal to P becomes 7.
   - **PIN_OUT, PIN_OE, PIN_SET, PIN_CLR, PIN_LATE:** bit P moves to bit 7.

   The bases are host-set configuration (docs/isa.md, engine registers 0x2
   and 0x3). The programs name pins relative to the bases, so no
   instruction changes. Every rewritten write is logged in
   `<name>.json` (`remapped_writes`).
2. **Pin 7 driven.** Pin 7 is uio[7]. Where P was 8-14 (uo_out, always
   driven), the runner writes PIN_OE = 1 << 7 once after reset and keeps
   bit 7 set in any later PIN_OE write. This is the only write the runner
   adds.
3. **No devices.** Device models the attempt attaches to the model bench
   (`b.gpio`, `b.ui`) do not exist on the board. Of the six, only
   onewire_link attaches one: a slave that answers resets with a presence
   pulse. Its expected texts are the bits the master writes, which do not
   depend on the slave. Without the slave, every reset goes unanswered. In
   round 3 the model already ran some resets with no slave present.
4. **Host timing.** Board writes and reads take serial-link and USB time,
   so the gaps between host actions grow. None of the six depends on host
   timing for its waveform: they use FIFO polling, DMA, or chip-paced
   frames.
5. **Pull-up.** am230x and onewire_link are open drain. On the board the
   released line is pulled up by the Basys 3's JA pull-up
   (fpga/basys3/basys3.xdc), not by the model's ideal pull-up.
6. **Time scale (ir_nec).** The attempt declares a 1 MHz chip clock
   (`CLK = 1_000_000`, `SAMPLERATE = 1e6`) and computes its clock divider
   from that, so its waveform is 50 times faster at 50 MHz. The round judged
   it at one sample per chip clock with a declared 1 MHz rate, and its grade
   carries "time-scaled". Here every decoder gets the XIAO's sample rate
   times SAMPLERATE / 50 MHz. For the five 50 MHz attempts that is the true
   rate. For ir_nec it is the same scaling as in the round. Its board result
   is time-scaled too and is labelled so.

## Capture and judges

- **Capture.** The XIAO RP2040 samples pin 7 (sw/xiao/probe.py).
  - **Stream:** every 1.28 us, sent to the Mac over USB with sequence
    numbers. Any overrun or sequence gap makes the run a FAIL of the rig,
    not of the attempt, and it is rerun.
  - **Triggered:** 360,000 samples from the first edge to the trigger level.
    64 idle samples are added in front for the decoder; they are the only
    samples not measured.
  - **Cut:** streams are cut to 20 ms before the first edge and 20 ms after
    the last.
  - **Sample periods:** each is the coarsest period at which the dry run
    passes, with at least 2x margin. 1.28 us failed for ir_nec, am230x and
    onewire_link (onewire_link's decoder warns below 1 MHz), which is why
    those three use triggered captures.
- **Judge 1, the stand-in** (sw/pemu/sigrok.py, decoders at the pinned
  commit), run on the Mac by the runner.
- **Judge 2, the real sigrok-cli** (Ubuntu 24.04 package, decoders at the
  pinned commit), run on GitHub by `.github/workflows/board-capture.yaml`
  when a branch `board-capture-judge-blind-*` is created. It reads
  `stranger/board-blind/board/manifest.json` and applies the same rule
  (`python -m pemu.sigrok_cli compare`).
- Round 3 also had a third judge, sigrok-cli 0.7.2 built from source. It
  is not run here.

## What counts

- **Board pass:** both judges PASS on the board capture.
- **Rig failure, rerun allowed:** a run with a stream gap or overrun, an
  incomplete capture, or a window warning (edges up to the end of the
  buffer). It is rerun with the same seed and a larger `--div`. Both runs
  are reported.
- **Board fail:** any other FAIL. It is reported with the decoder's output
  and is not rerun to get a pass. A second run is allowed only to tell a
  rig fault from a chip or attempt fault, and both runs are reported.
- **Headline:** "N of 6 round-3 blind programs pass on the board", plus
  round 4's count when it runs. The 13 that need more wires or devices are
  listed as not run, not as failures.

## Dry run (model, no board)

`python3 board_blind.py model` runs the same code on the Python model
(sw/pemu/model.py, unchanged) under the board's conditions:
- reset strap high;
- no devices;
- 3,000 clocks per host write (60 us of serial link) and 50,000 per read
  (1 ms of USB);
- pin 7 resampled exactly as the XIAO samples it.

It writes `board-blind/model/` (`.sr` files, manifest, per-attempt JSON)
and `board-blind/seconds.json` (stream length per attempt: 3 x the dry
run's time + 10 s).

Dry run, 2026-12-09, the stand-in judge (`board-blind/model/`):

| attempt | round 3 (model) | dry run | messages | samples | span used / window |
|---|---|---|---|---|---|
| uart | PASS | PASS | 25/25 | 8,454 at 1.28 us | stream |
| dali | PASS | PASS | 18/18 | 122,653 at 1.28 us | stream |
| rgb_led_ws281x | PASS | PASS | 27/27 | 360,064 at 10 ns | 1.1 / 3.6 ms |
| ir_nec | PASS (time-scaled) | PASS (time-scaled) | 8/8 | 360,064 at 640 ns | 31.6 / 230 ms |
| am230x | PASS | PASS | 40/40 | 360,064 at 320 ns | 46.1 / 115 ms |
| onewire_link | PASS | PASS | 88/88 | 360,064 at 320 ns | 10.3 / 115 ms |

All six verdicts match the round's model verdicts. No attempt shows a
warning or error annotation. The real sigrok-cli has not judged the dry-run
files: sigrok-cli is not installed on the Mac.

The ir_nec span depends on host read latency. The dry run assumed 1 ms per
read and the attempt makes 28 reads. If the board's reads are much slower
(an FTDI latency timer of 16 ms would add about 0.45 s), the 230 ms window
can run out. The runner then warns. The rule above allows a rerun with
`--mode stream --div 128` (640 ns, no length limit). That stream rate is
twice the one used so far and is not yet proven on the XIAO. Any overrun or
gap shows in the run's JSON and counts as a rig failure. 1.28 us is not
an option for ir_nec: it fails in the dry run.

Sampling checks on the same dry-run edges: am230x fails at 1.28 us (32 of
40 bytes) and passes at 640 ns and finer. ir_nec fails at 1.28 us and
passes at 640 ns and finer. onewire_link warns at 1.28 us and passes
cleanly at 320 ns and finer.

## Results

Board run, 2026-12-09 23:20 GMT. Bitstream: basys3 run 48342849115 (lock-candidate 05ab6850), sha256 350824c4...1dff4f. Runner commit 0b2f6d6f. The pre-registered files were not changed. The stand-in judge ran on the Mac. The real sigrok-cli judge on GitHub has not run yet.
Output: `board-blind/board/` (`run.log`, `manifest.json`, per-attempt `.json` and `.sr`).

| attempt | board (stand-in judge) | messages | samples | note |
|---|---|---|---|---|
| uart | PASS | 25/25 | 118,997 at 1.28 us (stream) | |
| dali | PASS | 18/18 | 143,363 at 1.28 us (stream) | |
| rgb_led_ws281x | PASS | 27/27 | 360,064 at 10 ns | |
| ir_nec | FAIL | 6/8 | 360,064 at 640 ns | time-scaled; the first 6 match in order, the window ended before the last 2 |
| am230x | FAIL | 20/40 | 360,064 at 320 ns | the first 20 match in order, the window ended before the rest |
| onewire_link | PASS | 88/88 | 360,064 at 320 ns | no slave on the board |

**Board: 4 of 6 round-3 blind programs pass.** The 13 that need more wires or devices were not run.

What the two FAILs show (these are measurements, not a re-grade):
- In both, every decoded message is correct and in order. The decoded list stops early.
- The scenarios took 0.84 s and 0.81 s on the board. The fixed windows are 230 ms (ir_nec) and 115 ms (am230x).
- The board's host reads are slower than the 1 ms the dry run assumed, which is the risk named above for ir_nec. The runner did not print a window warning: the last edge sits at 0.92 and 0.88 of the window, not at its end.
- The allowed rerun (`--mode stream --div 128`, 640 ns) failed in the rig for both: the XIAO's stream code raised a UnicodeError and returned no samples. Run 2026-12-09 23:21, attempted once each.
- No other sample period fits: 1.28 us fails in the dry run, and a triggered capture at 640 ns or finer holds at most 230 ms.
- Under the rules above, both stay FAILs as recorded. Telling a rig fault from a chip fault needs a capture longer than the scenario, for example the XIAO stream at 640 ns once it works.
