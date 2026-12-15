# Blind-judge controls

The blind test ([stranger/README.md](../stranger/README.md)) passes an attempt when sigrok's
decoder shows the expected texts exactly, with no warning or error annotation. A judge like that
is only worth something if it rejects traces and programs that are wrong. This page tests that, and
reruns all 60 blind passes on the chip's RTL.

Results, generated from CI records only: [blind-controls-results.md](blind-controls-results.md).

## What is checked

The 60 attempts are the blind passes counted in
[ROUND3-RESULTS.md](../stranger/ROUND3-RESULTS.md) ("Counts"), listed in
[stranger/blind60.txt](../stranger/blind60.txt): test 1 (9), test 2 (10), the sweep (22) and
round 3 (19).

`stranger/judge.py` is not changed. [stranger/controls.py](../stranger/controls.py) runs it
unchanged (`judge.py --export`) to get the judged pin trace and the expected texts, then judges
changed copies by the same rule with both judges: the stand-in (`sw/pemu/sigrok.py`) and
sigrok-cli 0.7.2 with libsigrokdecode built at the pinned commit. A copy is rejected if either
judge says FAIL. The unchanged trace is judged the same way first and must pass, so a rejection
comes from the change.

**Wire faults** (three per attempt, on the judged trace, near its middle edge, so with expected
texts on both sides):

| fault | one-wire protocols | several wires |
|---|---|---|
| flip | the wire inverted for one unit interval T (its shortest run) in the nearest run at least 3T long | the data wire (second-busiest) inverted across one rising and one falling edge of the busiest wire, where the data wire is otherwise steady |
| shift | one edge moved 0.6 T later | one data-wire edge moved past the next two busiest-wire edges |
| cut | the wire held at its idle (final) level from its middle edge to the end | the busiest wire (the clock, on clocked buses) held the same way |

The faults are placed by these rules alone; the decoder is never consulted to choose them.

**Firmware changes** (four per attempt): the attempt's `.pasm` files changed in one place, then
run through `judge.judge()` from `judge.py` itself, with the judge's own seed. Three changes move
one number in an instruction or `.define` by +1 or -1 (a delay, a bit count, a pin, a mask); one
swaps two adjacent instructions. All such changes are listed and drawn in an order fixed by the
protocol name (`random.Random("program-controls:<proto>")`); a change the assembler refuses, or
that assembles to the same program, is skipped and the next one is taken. A run that gives no
verdict within max(600 s, 6 times the clean run) counts as rejected and is counted separately.

Some changes do not change what the wire carries (for example a bit of an output field that no
decoder channel reads). The judge is right to accept those. Each accepted change is listed in the
results and classified below by reading the program.

**RTL**: each of the 60 attempts runs unchanged on the RTL in Verilator (`test/test_stranger_rtl.py`
via [stranger-rtl.yaml](../.github/workflows/stranger-rtl.yaml), `set=blind60`), every host access
over the SPI port, with the reference model clocked alongside and compared on every clock. The
verdict is the stand-in decoder's on the RTL's trace. The job first checks that `src/` and
`sw/pemu/model.py` equal the lock commit `05ab6850`.

## Results

Controls: run [48421981714](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48421981714)
(an identical earlier run, 48399629388, gave the same counts). RTL: run
[48399534695](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/48399534695).
Every number below is in [blind-controls-results.md](blind-controls-results.md), which lists each
accepted control.

| check | result |
|---|---|
| clean replay of the judged trace | 60 of 60 pass under both judges |
| wire faults rejected | 150 of 178 (2 of the planned 180 could not be placed: no data edge with room to move) |
| one-place firmware changes rejected | 118 of 238 (2 of the 118 gave no verdict within the time limit) |
| the stand-in and sigrok-cli disagree | on none of the 416 controls |
| blind passes that decode on the lock RTL | 57 of 60; the RTL equals the model on every clock in all 60 |

**The judge is weak in three places.** These follow from its rule (exact texts of one annotation
class, no warning or error annotation), not from the stand-in: sigrok-cli agrees on every control.

1. *It reads one annotation class.* 12 of the 28 accepted wire faults changed the decoder's
   output in a class the judge does not read (for example the right channel of `i2s`, whose
   judged class is `left`; `i2c`, `mdio`, `ps2`, `sdcard_sd`, `z80`, `am230x`, `onewire_link`,
   `rgb_led_ws281x`, `dcf77`, `em4100`). Several accepted firmware changes do the same:
   `i2s` (`out pins, 1` -> `2` in the right-channel loop) and `tdm_audio` (slot length) corrupt
   data the judged class does not cover.
2. *Decoders are tolerant.* The other 16 accepted wire faults left every annotation unchanged:
   the decoder does not sample at the moved edge or inverted cell (0.6 T shifts on
   `em4305`, `t55xx`, `ir_sirc`, `ir_nec`, `sdq`, `can`, `miller`, `guess_bitrate`; long-pulse
   protocols where one T is a small part of a symbol, `dsi`, `dali`, `usb_power_delivery`;
   clocked buses where the flip missed the sampling edge, `aud`, `tdm_audio`, `swd`; an edge of a
   wire the decoder does not count, `counter` reset, `ieee488` handshake). 82 of the 120 accepted
   firmware changes only retime the wires (the same sequence of wire values; the median largest
   change of one interval is 11%). A one-tick change to a delay is inside every timed decoder's
   tolerance, as it is in a real receiver; these are mostly harmless.
3. *It does not check the wire outside the messages, or setup and hold.* 11 accepted firmware
   changes leave the decoder's wires identical (an unused output bit, an equivalent order).
   10 change the wires only before the first or after the last judged message (for example
   `uart` with `pull` and the start bit swapped ends with the line held low; `t55xx`, `em4305`,
   `flexray`, `sle44xx` end differently). 17 change the wires inside the message stream and are
   still accepted. Read one by one (Claude's reading of the programs, not a separate run): some
   change the clock pattern where no bit is sampled (`mdio` extra MDC edge with MDIO released,
   `parallel` and `ps2` swaps); some put a data change on the same clock as the sampling edge,
   which the decoder (sampling the trace at that clock) accepts but real hardware would not
   (`numbers_and_state` `out pins, 14 side 0` -> `side 1`, `ps2` stop bit); `sle44xx` adds an I/O
   fall while CLK is high before the stop; `maple_bus` sends one extra bit pair after the
   checksum; `sda2506`, `signature`, `xy2-100`, `tlc5620`, `z80` change a control line at the end
   of a frame.

So a pass means the judged annotation class came out exactly; it does not mean the whole
waveform is right. Real setup and hold, line state between and after messages, and annotation
classes other than the judged one are not checked.

**RTL.** dcf77, flexray and lfast decode on the model but not on the RTL. In all three the RTL
equals the model on every clock under the same host traffic; the host is slower over SPI (one
register write is about 220 clocks) than on the model bench (1 clock). lfast and flexray drain
the TX FIFO faster than SPI refills it (already published for draws 1 and 2); dcf77 declares a
10 kHz chip clock, at which SPI host timing makes it miss the first minute marker (as
[SWEEP-RESULTS.md](../stranger/SWEEP-RESULTS.md) reports).

## Round 5

Round 5's controls ran on its 68 hand-ins with Round 5's judge, which adds the hidden test's
spec limits to the rule above. They were sealed before any control ran and run on branch
`round5-controls` (Round 5's pre-registration had named this branch; the owner moved them so
`stranger-round5` stays as judged). Rules, prediction and deviations:
[ROUND5-CONTROLS.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/942c0f9e/stranger/ROUND5-CONTROLS.md)
(seal `2382952a`). Results, generated from the records of GitHub run
[49435013498](https://github.com/jeddfadhley/protocol-emulator-asic/actions/runs/49435013498):
[ROUND5-CONTROLS-RESULTS.md](https://github.com/jeddfadhley/protocol-emulator-asic/blob/942c0f9e/stranger/ROUND5-CONTROLS-RESULTS.md).

Nine controls per hand-in: the three wire faults above, two message faults (the judge is told one
value of the middle message was different, or that it was never sent) and four one-place firmware
changes drawn as above. 5 of the 612 could not be made, so 607 ran.

| check | result |
|---|---|
| clean replay of the judged trace | 68 of 68 pass under both judges |
| controls rejected (a control is rejected if any judge says FAIL, the sealed rule) | 514 of 607; predicted 434, range 390 to 480 |
| rejected by every judge | the same 514 |
| the stand-in and sigrok-cli disagree | on none of the 607 |
| accepted, read one by one | 93: tolerance 79, ignored 8, weakness 6 |

47 of the rejections came from the spec limits alone: the decoder's texts were right. The 6
weaknesses: `ieee488` (a listener's NRFD edge moved, and ATN pulsed true before a message with
no command bytes), `lpc` (a moved LAD3 edge gives a reserved START code), `signature` (each
window opens one clock edge early), and `sle44xx` (a read cut short with no break, and a changed
address the decoder's text does not carry). Each is in the results file with its reading.

## How to rerun

```
gh workflow run stranger-rtl.yaml --ref blind-controls -f set=controls   # controls, 20 shards
gh workflow run stranger-rtl.yaml --ref blind-controls -f set=blind60    # RTL, 60 jobs
python3 tools/blind_controls_page.py --controls-run <id> --rtl-run <id>  # the results page
python3 stranger/controls.py run --out OUT spi uart                      # a local run, stand-in only
```
