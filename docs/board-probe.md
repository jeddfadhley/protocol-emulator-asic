# Board timing with a XIAO RP2040 (no scope)

This page times two of Chronium's edges on the Basys 3 without an
oscilloscope or a logic analyser. A Seeed XIAO RP2040 drives the inputs.
Its PIO also samples the outputs once per system clock. The method is a
sampled edge timer, not a scope:
- every time it reports is a whole number of samples (5 ns at the 200 MHz
  used here, 8 ns at 125 MHz);
- it sees a logic level after the RP2040's 2-flop input synchroniser, not a
  voltage;
- it cannot show rise times, ringing or levels.

Files:
- `sw/xiao/probe.py`, the MicroPython program (PIO capture, DMX source,
  self-test stand-ins);
- `sw/pemu/boardprobe.py`, the Mac-side runner (mpremote) and the analysis;
- `sw/tests/test_boardprobe.py`, checks on the model, no hardware.

## Wiring

One ground and four signals, all on one side of the XIAO.

| XIAO pin (printed) | RP2040 | Basys 3 | Chronium pin | Direction |
|---|---|---|---|---|
| GND | – | JC5 | ground | |
| D8 | GP2 | JC3 | 11, `ui_in[3]`, reflex IN | XIAO drives |
| D10 | GP3 | JB2 | 9, `uo_out[1]`, reflex OUT | XIAO reads |
| D9 | GP4 | JC2 | 10, `ui_in[2]`, DMX in | XIAO drives |
| D7 | GP1 | JB8 | 13, `uo_out[5]`, WS2812 out | XIAO reads |

Never connect 3V3 or 5V. The XIAO drives only Basys inputs (JC2, JC3).
The DMX frame marker is GP5, which is not on a XIAO header.

## Commands

From `sw`, with the Basys 3 and the XIAO both on USB:

```
python3 -m pemu.boardprobe selftest   # XIAO only: stand-ins on GP20-24
python3 -m pemu.boardprobe reflex     # traffic none, hammer, imem
python3 -m pemu.boardprobe bridge
python3 -m pemu.boardprobe all        # reflex, bridge, then the VGA demo back
```

Each run writes a text report, the JSON of every histogram and a PNG to
the `--out` folder.

## How it measures

**Reflex** (claim: docs/reflex-bench.md). The setup is
`reflexbench --traffic none`. Engine 0 runs `reflex.pasm`, and engine 1
toggles pin 10. For each event the XIAO restarts one state machine, which:
- drives IN high for 1,024 cycles, then low;
- from the next cycle on, samples IN (its own pin, read back) and OUT
  together on every cycle, 64 samples back to back.

The delay is the first sample with OUT high minus the first sample with IN
low. Both pass through the same kind of synchroniser, so its 2 cycles
cancel.

The XIAO's crystal is not locked to the Basys 3's 100 MHz, so the IN edge
falls at every phase of the 50 MHz chip clock. If the claim holds, the
delay is spread evenly over a band one clock wide.

For `hammer` and `imem`, a thread on the Mac runs `reflexbench`'s own
traffic rounds while the XIAO measures.

**Bridge** (claim: docs/bridge.md, 1,983-1,989 clocks on a board). The setup
is `dmx_bridge.setup` with channels 1-30. The XIAO then sends DMX at
250 kbit/s on D9:
- break 100 µs, mark after break 12 µs, start code 0, 30 slots;
- a frame every 2.56 ms, every value changing each frame.

The DMX state machine also drives GP5 high for the one bit before the start
bit of slot 30. Three state machines start on that marker:
- one samples the DMX pin (calibration);
- one samples the WS2812 pin, 128 cycles placed over the predicted window;
- one counts 2-cycle steps until the WS2812 pin rises (a coarse
  cross-check, which also re-centres the window if it missed).

The latency is the WS2812 sample time minus the DMX sample time.

## What the numbers mean

- **Band width.** Suppose the delay really is spread evenly over a width W.
  Then each sample bin wholly inside the band holds ts/W of the events, so
  W = ts / (mean share of the inner bins). The edge bins then place the
  band's ends. This fit gives the width to well under one sample with a
  few thousand events. It rests on one assumption: the phase between the
  two clocks is uniform. The XIAO self-test checks the assumption against
  a stand-in of known width.
- **Absolute position.** Between the XIAO's own output and its read-back
  there is a pad delay of a few ns, which is not measured. So the absolute
  times are good to about ±1 sample, and they include the Basys 3's input
  and output pad delays. Comparisons between traffic modes in the same run
  share that offset.
- **The DMX read-back** can land one sample later from frame to frame at
  200 MHz (the self-test showed index 31 or 32): the round trip from pad
  out to synchroniser is close to one 5 ns cycle. This adds up to one
  sample to individual bridge latencies.

## XIAO self-test (2026-12-09, 200 MHz)

The stand-ins run on GP20-24, which are not on the XIAO's headers.

- **Reflex.** A copy of `reflex.pasm` runs on a second PIO block at
  49.9 MHz (one tick = 20.04 ns). Over 3,000 edges:
  - bins 45-60 ns held 720, 731, 777 and 753 edges, and the 65 ns bin 19.
    Those 19 are the fractional divider's occasional 5-cycle tick, 0.8 %
    expected;
  - fitted width 19.9 ± 0.4 ns;
  - IN read back at sample 4 every time.
- **Bridge.** A stand-in waits for the DMX start bit and pulses the
  WS2812 pin after 320 ticks at 8.33 MHz (one tick = 120.05 ns). Over 499
  frames:
  - measured 38.665 to 38.785 µs;
  - fitted width 121 ± 5 ns.

## Board results

Not run yet.
