# Chronium as an instrument

## At a glance

- Exact timing lets Chronium **measure** other equipment, with firmware and host software only.
- **Timing X-ray:** send precisely damaged signals and map where a receiver stops understanding; the map's shape gives away its design.
- **Bit-error-rate tester** and **"What is this wire?"**, which names an unknown signal.
- All tested in simulation; no real part has been measured yet.

![Screen recording of the X-ray explorer painting both maps live; the counter of cells matching the prediction reaches 2,790 of 2,790](media/clips/xray-paint-live.gif)

**Try it:** the [X-ray explorer](xray-explorer/index.html) paints the maps live in your browser.

## Overview

Chronium was designed to *speak* protocols. Because its timing is exact to the
clock, and its pin-change instants are proven not to depend on data ([verification.md](verification-details.md#timing-non-interference-data-cannot-add-a-pin-write-instant-formalni_runsh)),
it can also *measure* other equipment. This page describes three
instruments made with firmware and host software only, no extra hardware.
(They were built and measured on the previous revision, which v5 runs
unchanged; the on-chip neural recogniser is in the
[write-up](writeup.md#not-only-protocols).)

| Instrument | What it does | Chip programs | Host code |
|---|---|---|---|
| [Timing X-ray](#1-the-timing-x-ray) | sends another chip precisely damaged signals and infers how its receiver is built from where it stops understanding | `replay` (11), `record` (12) or `uart_rx` (11) | [`xray.py`](../sw/pemu/more/xray.py), [`xray_fit.py`](../sw/pemu/more/xray_fit.py), [`xray_cli.py`](../sw/pemu/xray_cli.py) |
| [Bit-error-rate tester](#2-bit-error-rate-tester) | checks every bit of a standard PRBS-7 or PRBS-15 at up to 4.5 Mbit/s and reports where each error was | `prbs_tx` (3), `bert_rx` (14) | [`bert.py`](../sw/pemu/more/bert.py) |
| [What is this wire?](#3-what-is-this-wire) | records an unknown signal, names its protocol among 18 (or "a clock"), and loads the matching decoder | `record` (12), then a decoder; `pulse_bits` (7) is new | [`autodetect.py`](../sw/pemu/autodetect.py) |

**Read this first.** Almost every result on this page comes from
simulation: the Python model of the chip and the RTL, driving models of
other devices. The exception is "What is this wire?", which was also run
on public real logic-analyser captures (section 3), where it does much
worse. No live wire or real part has been measured with these instruments
yet. The
X-ray's simulated devices have invented parameters; they are not models of
particular products.

## 1. The timing X-ray

### The idea

A receiver decides what each bit is by sampling the line at certain
moments. Those moments are a design choice: how many ticks of its own clock
make a bit, which tick it samples, whether it takes a majority vote of
three samples, whether it checks the start bit again. None of this is in a
datasheet, but it decides which damaged signals the receiver still
understands.

Chronium can send a signal that is wrong in a precisely known way: a UART bit
3% too short, a 0.8 µs glitch at a chosen point inside bit 5, a WS2812 pulse
exactly 140 ns long. It then reads the device's answer. Sweeping the damage
over two axes gives a **shmoo map** of where the device still understands.
The edges of that map are the receiver's sampling moments, so the map gives
away how it is built.

This needs exact timing. A glitch placed 20 ns off would move the map's
edges by 20 ns, and the inference would be about the tester, not the
device. Chronium's edges are where the program puts them, every time.

### How one measurement works

One measurement (a "shot") runs on the chip with no host timing involved:

1. The host writes the stimulus into the packet RAM as a list of edges.
2. Engine 1 runs `replay`, which plays the edges out on pin 8 (`uo_out[0]`)
   by DMA, each on its clock.
3. Engine 0 reads the device's answer on pin 9 (`ui_in[1]`) into the other
   end of the RAM: `uart_rx` for a UART that echoes bytes back, `record`
   for the data a WS2812 LED forwards to the next LED.
4. The host reads the answer words.

The host chooses the shots and fits the models
([`xray_fit.py`](../sw/pemu/more/xray_fit.py)). For a UART the model family
is: oversampling N (4, 8 or 16 ticks a bit), which tick is sampled, one
sample or a 3-sample vote, whether the start bit is re-checked, and the
device's clock error. That is 88 architectures times 161 clock errors. For
each candidate the chance that a shot passes is computed exactly, which
gives a probability over all candidates. Each next shot is chosen where
the candidates disagree most (expected information gain).

### What a map shows

![Four shmoo maps for two simulated UARTs. Each map has glitch start (percent into a data bit) across and glitch width down. Blue cells: the UART still echoed the right byte. A white wedge in the middle marks the glitches that break the byte. For the 16-tick, 3-sample-vote UART the wedge has a flat floor at about 10% of a bit; for the 8-tick, one-sample UART it narrows to a point near 6%. The black fitted line follows the wedge's edge in every panel.](figures/xray-uart-glitch.png)

*Figure 1. Two simulated UARTs with invented parameters. A short low
glitch is placed inside a run of 1s, at every position and width; blue
means the device still echoed 0xFF. The black line is where the fitted
model passes half the time. Top: a 3-sample vote needs the glitch to cover
two samples, so the broken region has a flat floor at the width of two
sample spacings. Bottom: one sample, so the region narrows to a point.
Left to right, from bit 1 to bit 8, the region moves by the receiver's
clock error times 7 bits. The X-ray named both correctly, with their clock
errors.*

### Results

All numbers come from one run of
[`xray_study.py`](../sw/pemu/more/xray_study.py), with seeds, device counts
and success criteria fixed before the run. "Direct" drives the device
model straight from the edge lists (fast, so many devices); "bench" runs
the real firmware on the chip model (slow, so fewer devices).

| Question | Result |
|---|---|
| Hidden UART architecture recovered (N, sample tick, vote, start re-check) | **120 / 120** (100 direct, 20 bench) |
| UART clock error within 0.1% | 118 / 120 (median error 0.013%) |
| 95% interval contains the true clock error | 113 / 120 (94%): slightly overconfident |
| Hidden WS2812-style LED design recovered (threshold, oscillator period, reset time, output pulses) | **102 / 102** (90 direct, 12 bench); threshold within 11.5 ns |
| Baud-rate tolerance, **never used in the fit**, predicted then measured (5 classes) | both edges within **0.3%** |
| Uncertainty left after 20 shots (mean of 20 devices) | 1.4 bits adaptive, 5.1 bits for a fixed raster |
| Fingerprints, in family | UART 99 / 100 right (1 "unknown"); LED 60 / 60 right |
| Receivers built **outside** the model family (8 types, 10 each) | 59 / 80 called "unknown"; **21 misnamed** |

The last row is the real limit. The out-of-family receivers include
5-sample and 7-sample votes, samples at ticks 4, 8 and 12, a glitch filter
and clock jitter. Jittery and 12x or 32x designs were always called
"unknown". Most of the 21 misnamed were wider votes called "8x with a
3-sample vote": they reject nearly the same glitches as the class named,
and a glitch test cannot tell designs apart that reject the same glitches.

**A frame that tells two designs apart.** From two fitted models, the
X-ray writes one frame that one design passes and the other fails. For a
16x vote against a 16x single sample: predicted to pass 100% and 5%,
measured 8 / 8 and 1 / 8.

**Receivers whose insides we know.** For two receivers the answer to every
shot can be predicted exactly from their code, and the X-ray was checked
against those predictions cell by cell:

- Chronium's own `uart_rx`, predicted from its instruction timing with
  constants derived from the ISA spec: 3,483 map cells in 926 shots, every
  byte and framing flag compared, **0 differ**. This X-ray needs no wiring
  (on-chip loopback). The generic X-ray, not told what it was looking at,
  fitted N = 8, sample tick 4, no vote, clock error 0.00%, which is what
  the code says.
- sigrok's UART decoder (third-party, unmodified) at 115200 baud,
  predicted from its source's sample-point formula: 8,253 cells, **0
  differ**. The generic X-ray correctly says "unknown": sigrok samples
  once at a computed instant and has no oversampling clock.

![Three maps of Chronium's own uart_rx: glitch in frame bit 1, glitch in frame bit 8, and baud error against late rising edges. A staircase-shaped orange prediction line runs exactly along the boundary between blue (received right) and grey cells in each panel.](figures/xray-self-uart_rx.png)

*Figure 2. Chronium X-rays its own `uart_rx` (CLKDIV 9, real firmware,
loopback). The orange line is predicted from the program's instruction
timing alone; the staircase is the receiver's own tick. 3,483 cells, none
differ from the prediction.*

The same maps can be computed live in a browser with the
[X-ray explorer](xray-explorer/index.html): the real firmware on the
playground's chip model, the prediction overlaid with a running count of
matching cells, and simulated receivers whose hidden sample tick and clock
error can be changed with sliders (checked against this Python by
[`test_xray_explorer.py`](../sw/tests/test_xray_explorer.py)).

![The same three maps for sigrok's uart decoder at 115200 baud: the orange prediction follows the blue boundary, and a dashed line marks the source's sample point 217 clocks into the bit.](figures/xray-sigrok-uart.png)

*Figure 3. sigrok's UART decoder, which we did not write. The failing band
is one sample wide, 217 clocks into the bit, where its source says it
samples. 8,253 cells, none differ.*

![Three WS2812-style LED maps: high time of a 0 bit across, high time of a 1 bit down. Each has a blue rectangle where every bit is read right and a black threshold line. The first two LEDs also have an orange band one oscillator tick wide, and their labels give the inferred threshold, oscillator period, sample tick and reset time. The third LED's label gives its threshold and reset time and says no oscillator slower than one 20 ns Chronium clock was seen.](figures/xray-ws2812-variants.png)

*Figure 4. Three simulated LEDs with invented parameters (named after the
designs they resemble, not measured parts). Chronium reads what LED 1 forwards
and infers its threshold, the period of its internal oscillator (the
orange band, where bits read at random), and its reset time. The circle is
the datasheet's 400/800 ns.*

![Left: uncertainty in bits against number of shots, the adaptive curve falling much faster than the fixed raster. Right: five panels of baud-rate tolerance, predicted line against measured dots, for five UART classes.](figures/xray-learning.png)

*Figure 5. Left: choosing each shot where the candidates disagree most
learns a UART's design in far fewer shots than a fixed raster (mean of 20
devices). Right: the classic baud-rate tolerance test, never used in the
fit, predicted from the fitted model (line) and then measured (dots).*

### Running it

```bash
cd sw
python3 -m pemu.more xray                 # the 5 scenarios, on the model
python3 -m pemu.more.xray_study           # the study above (about 50 min)
python3 -m pemu.xray_cli self --sim       # X-ray Chronium's own uart_rx on the model
python3 -m pemu.xray_cli self             # the same on a board: no wiring
python3 -m pemu.xray_cli calibrate        # a wire from pin 8 to pin 9
python3 -m pemu.xray_cli ws2812           # pin 8 to an LED's DIN, its DOUT to pin 9
python3 -m pemu.xray_cli uart --baud 115200   # a UART that echoes every byte
```

The hardware commands are written but **have not been run on the FPGA or
on silicon**. `self` needs nothing connected, so it is the first thing to
try. Wiring and level shifting are in the docstring of
[`xray_cli.py`](../sw/pemu/xray_cli.py).

### Limits

- All results are from simulated devices with invented parameters.
- Inference is only as good as the model family. Outside it, the X-ray
  says "unknown" about three times in four, and otherwise names the
  nearest class (see above).
- Replay needs edges at least 6 clocks (120 ns) apart, which limits the
  narrowest glitch.
- Its 95% intervals cover the truth 94% of the time.

## 2. Bit-error-rate tester

A bit-error-rate tester (BERT) sends a known pseudo-random pattern over a
link and counts the bits that arrive wrong. Lab BERTs are expensive. Chronium's
takes 17 instructions.

**What it does.** Chronium's BERT checks every bit of a standard PRBS-7
(x^7 + x^6 + 1, the PRBS7 of OIF-CEI test patterns and common transceiver
pattern checkers) or ITU-T O.150 PRBS-15, at up to 4.5 Mbit/s, and reports
the exact position of each error.

- `prbs_tx` (3 instructions) uses the CRC unit as the pattern generator.
  Each bit takes exactly 11 ticks, with no branch, so every possible edge
  instant is fixed by the program.
- `bert_rx` (14 instructions) needs **no setup and no shared seed**. A PRBS
  obeys a recurrence (for PRBS-7, each bit is the XOR of the bits 6 and 7
  before it). The checker uses the CRC unit to compute that recurrence on
  the bits it *received*, so it locks after 7 bits, from any point in the
  stream, and also checks a pattern from someone else's generator. It
  pushes the time of every mismatch into the packet RAM by DMA.
- The host turns the times back into exact bit positions. One flipped bit
  shows up three times in the recurrence; the host undoes that, including
  for errors inside the first 7 bits.

**The host is correct however slowly it polls.** The checker keeps running
while the host reads over SPI, and the host re-arms the DMA before the RAM
can be overwritten. If reports are lost anyway (more errors between two
polls than the RAM and FIFO hold), the chip flags an overflow and the
report says where the record stops. A dead line (all zeros also satisfies
the recurrence) and bit slips are reported as such, never as made-up
errors.

**Results.** In simulation of the Python model and the RTL it found exactly
the injected errors in a 50,000-bit run: no errors in the 49,996 clean
bits, so BER < 6e-5 is demonstrated (95%). On silicon only run time limits
this: 3 x 10^9 bits (BER < 10^-9) take 11 minutes at 4.5 Mbit/s.

The 14 scenarios, each run on the model and on the RTL:

| Scenario | Checks |
|---|---|
| `bert_prbs7_reference`, `bert_prbs15_reference` | the transmitter's pin output is the standard sequence |
| `bert_loopback` | on-chip loopback at 4.5 Mbit/s: no errors |
| `bert_errors` | single, adjacent and spaced flipped bits: each at its exact position |
| `bert_external` | through a pin and a long wire with a 2-clock synchronizer |
| `bert_late_start` | the checker starts 1000 bits into the stream: it locks by itself |
| `bert_foreign_source` | a PRBS-7 from a generator that is not the chip |
| `bert_wrong_sequence` | negative control: a different polynomial is rejected |
| `bert_sync_window` | errors inside the first 7 bits are found too |
| `bert_ram_full` | more reports than the RAM holds: the loss is reported, not hidden |
| `bert_line_stuck` | the line dies after bit 500: reported as a dead line |
| `bert_long_run` | 50,000 bits, TIME wraps 8 times |
| `bert_jitter` | ±0.18 bit of edge jitter: no false errors |
| `bert_frequency_offset` | 20 ppm: clean for 20,000 bits; 200 ppm: slips reported as events |

```bash
cd sw && python3 -m pemu.more bert
```

**Limits.** There is no clock recovery: the bit phase is set once, at the
first edge. The far end must share Chronium's clock or be within a few tens of
ppm (at 100 ppm the first slip comes after about 5,500 bits; each is
reported and the checker re-locks). It tolerates about ±0.2 bit of edge
jitter. The fastest rate is 11 ticks a bit (4.545 Mbit/s at 50 MHz).

## 3. What is this wire?

Connect an unknown signal to `ui_in[1]` (and a second wire to `ui_in[2]`
for a two-wire bus). Chronium records it edge by edge with `record`, and the
host:

1. **names the protocol.** One fitter per protocol tries to explain the
   recording: it estimates the timing in a way that survives a glitch,
   slices the edges into bits and frames, and checks the protocol's own
   redundancy (stop bits and parity, NEC's inverted bytes, SENT's CRC-4,
   DShot's checksum, a PRBS recurrence, LIN's protected ID, PS/2 and
   Wiegand parity, I2C START and STOP). The protocol that explains most of
   the edges wins. A close second, or thin evidence, is reported as
   **ambiguous**; a poor fit is reported as **unknown**.
2. **loads the matching decoder** into engine 0, configured from the
   measured timing, and decodes the live traffic that follows. Where no
   on-chip decoder fits, the host decodes a fresh recording itself.
3. **exports a VCD file** for PulseView or GTKWave (see
   [Opening a run in PulseView](verification-details.md#opening-a-run-in-pulseview-swpemuexport_pulseviewpy)).

**18 protocols, and "a clock":** UART (5 to 9 data bits, with or
without parity), DMX512, S.BUS, NEC and Sony SIRC infrared, SENT, IrDA,
DShot, WS2812, PWM, 1-Wire, Manchester (and its Ethernet-style framing),
I2C, SPI modes 0-3, PRBS, LIN, PS/2 and Wiegand; a wire that is just a
clock (an SPI or I2C clock alone, a square wave) is named as one. An IR
LED's drive recorded directly (bursts of a 36-40 kHz carrier) is
demodulated and its envelope classified. A new 7-instruction program,
`pulse_bits`, decodes the pulse-width codes (DShot, WS2812).

**Results in simulation.** Seeds and trial counts were declared in
[`test_autodetect.py`](../sw/tests/test_autodetect.py) before the first
run; about 3,000 trials.

| Signals | First run | After the real-capture round |
|---|---|---|
| Clean signals, 17 protocols (classifier only / end to end on the chip model) | **100%** / 100% | 99.2% / 100% |
| With per-edge jitter and one glitch (classifier only / end to end) | **98.6%** / 87.8% | 97.7% / 85.6% |
| Signals it does not support, or only generically (random NRZ, CAN, USB low speed, RC-5, noise...) | **99.4%** right | 99.2% |

The drop after the real-capture round is mostly one tie: 12 of 100
simulated 1-Wire recordings now come out as DMX512 (both explain every
edge; DMX now wins ties, which real DMX captures needed). It was left as
it is because the real-capture TEST split had already been run.

Genuine look-alikes are flagged as ambiguous rather than guessed: an NEC
infrared frame is also a valid UART signal. sigrok's own decoders, run on
the exported VCD files with the *detected* parameters, read the same data
(UART, I2C, NEC). The 17 end-to-end scenarios (record, classify, load the
decoder, decode live) pass on the model and on the RTL.

**Results on real captures.** Simulation flatters: the signals there are
clean, start idle and are sampled finely. On real logic-analyser captures
it does much worse. These are public [sigrok-dumps](https://github.com/sigrokproject/sigrok-dumps)
files, turned into the recordings `record` would make (the neural-net
classifier's windows: CLKDIV chosen so that at most 1 interval in 32
wraps, 1,022 runs a window), split into VAL and TEST by directory
([`realcaptures.py`](../sw/pemu/realcaptures.py)). All changes were
tuned on VAL only; the TEST metrics were declared before the change, and
TEST was run once at the end, for the code before and after. "Family" is
the coarse class (NRZ serial, Manchester, pulse codes, pulse-width bits,
1-Wire, periodic, two-wire bus); a "clock" row is the clock wire of a bus
on its own, whose right answer is "periodic".

| TEST (362 windows) | Before | After |
|---|---:|---:|
| NRZ serial (89: UART, DMX512, LIN, CAN, USB...) | 65.2% | 65.2% |
| Manchester (3) | 33.3% | 33.3% |
| Pulse codes (24: NEC, SIRC, SENT, IrDA, Wiegand) | 8.3% | 8.3% |
| Pulse-width bits (24: WS2812) | 0% | 8.3% |
| 1-Wire (4) | 0% | **100%** |
| Periodic (116, mostly a bus clock alone) | 12.9% | 27.6% |
| Two-wire bus (102: I2C, SPI, PS/2) | 8.8% | **66.7%** (I2C 59/74) |
| **Overall** | **23.5%** | **46.1%** |
| Per-family mean | 18.4% | 44.2% |
| Answered (not "unknown") | 39.8%, right 59.0% | 63.8%, right **72.3%** |
| Confident (not unknown, not ambiguous) | 19.3%, right 62.9% | 37.8%, right 76.6% |
| No line code at all (parallel-bus lines etc., 50), answered "unknown" | 78.0% | **64.0%** (worse) |
| Fitter crashes (`fit_spi`) | 14 windows | 0 |

VAL (143 windows, the split the changes were tuned on): 29.4% before,
58.0% after. What changed: a fitter no longer requires the recording to
start idle (real captures often trigger in the middle of a frame), I2C
takes same-sample edges in I2C's own order, SPI tolerates two samples per
half clock, a clock answer, the UART bit time is not doubled when one-bit
runs are rare, 1-Wire accepts read slots, DMX is not discounted for
all-zero channels, 5-, 6- and 9-bit UART, Sony SIRC, carrier
demodulation (repairing gaps that wrapped at 16 bits), a CLKDIV advice
note when intervals approach the 16-bit limit, and the fit_spi crash.

What still fails on TEST (195 windows): protocols it has no rule for
(104: a bus clock alone that is not regular enough, CAN, USB low speed,
RC-6, Wiegand on one wire); captures sampled too coarsely to time the
edges (29: WS2812 at 4-6 MHz, I2C and SPI at 1-3 samples a half clock);
intervals that wrapped at 16 bits (16); recordings that still do not
start where a fitter can (15); IR captures of the LED drive it could not
demodulate (12); constant data that is just a periodic wave (6); too short
(3); and 10 that are supported and well sampled but still not accepted.
It also says something about 36% of non-protocol wires (14 points worse
than before: more of them now look like a clock or a UART). NEC infrared
went from 1 to 0 of 15, and 2 UART windows were lost.

```bash
cd sw
python3 -m pemu.autodetect uart --vcd uart.vcd   # one random signal, on the model
python3 -m pemu.more autodetect                  # the 17 scenarios
python3 tests/test_autodetect.py                 # the declared simulated study
python3 -m pemu.realcaptures SIGROK_DUMPS VAL    # real captures (data not in the repo)
```

**Limits.**

- The caller chooses CLKDIV; the host only advises a larger one when
  intervals approach the 16-bit limit (a gap of 65,536 ticks or more wraps
  and reads as a short one).
- One recording holds 127 edges (63 per wire for two wires), so a long
  frame may not fit whole.
- Edges closer than 6 ticks are lost, so 10 Mbit/s Ethernet, USB full
  speed and coarse captures of fast buses cannot be recorded.
- CAN, USB, RC-6 and S/PDIF are not recognised.
- On real captures it is right about half the time and answers about two
  thirds of the time; when it answers it is right 72% of the time. It has
  not yet been tried on a live wire with the chip.

**v5: the on-chip neural recogniser.** On v5 a small neural recogniser
runs on the chip as engine firmware on the shared multiply-accumulate
unit, bit-exact with its reference on all 80 test vectors. Round 3
(`sw/pemu/nn/ROUND3.md`, gates declared beforehand) was right 98.3% of the
time when it answered, on 71% of 162 fresh real wires, but failed its
simulated-accuracy gate (89.7% against 95%). The first shipped network,
round 6's `r6_ft`, failed its sealed test on unseen captures (12 Dec,
`sw/pemu/nn/ROUND8-FRESH4.md`). Round 9 (`sw/pemu/nn/ROUND9.md`, rule
pushed before training) replaced it with network N1 and a vote that also
accepts a single clean window. Cross-validated on 1,366 real wires, N1 is
right 97% of the time when it answers, names 28% of wires right and
refuses 92% of junk wires. No sealed test is left, so these figures are
optimistic: expect a fresh test to come in lower.

![How the chip recognises a wire: a window of up to 128 runs, 83 features, an integer network with 83 inputs, 16 hidden and 7 outputs, then a vote over up to 5 windows; the answer is a class or not sure. Cross-validated on 1,366 real wires: 97 percent of its answers right, 28 percent of wires named right, 92 percent of junk wires refused. The first version's sealed test: 6 right of 11 answers.](figures/v5-recogniser.svg)

*How the chip recognises a wire. The network has 83 inputs, 16 hidden and 7 outputs; the vote answers when every answering window of up to 5 names the same class and either two or more windows answer, or exactly one answers and none says not sure. The numbers are grouped 5-fold cross-validation ([result](../sw/pemu/nn/round9_result.json)) on data earlier rounds partly looked at.* *The first version, `r6_ft`, had a sealed test (12 Dec, [rule published first](https://github.com/jeddfadhley/protocol-emulator-asic/blob/7fc05bb4/sw/pemu/nn/ROUND8-FRESH4.md)): on 69 unseen real wires it answered 11 and got 6 right, and failed the declared targets. [Every wire](../sw/pemu/nn/round8_fresh4_result.json)*

![The recogniser as three programs, one per engine, using 477, 494 and 464 of 512 instruction words, sharing one multiply-accumulate unit.](figures/v5-recogniser-split.svg)

*The recogniser is three programs, one per engine, passing the shared MAC along with flags.*

## How these were checked

| Check | BERT | Autodetect | X-ray |
|---|---|---|---|
| Scenarios, Python model | 14 / 14 | 17 / 17 | 5 / 5 |
| Scenarios, RTL over the real SPI pins | 14 / 14 | 17 / 17 | 5 / 5 |
| Timed gate-level, 3 corners | 11 / 11 (the 3 longest runs: RTL only) | 17 / 17 | 5 / 5 |
| Larger study (model and direct simulation) | 50,000-bit run | ~3,000 declared trials | `xray_study.py`, figures above |
| Real captures (public logic-analyser files) | - | 362 TEST windows, run once: 46.1% | - |
| Third-party decoder | - | sigrok on exported VCDs | sigrok's UART decoder predicted cell by cell |

Each instrument was also reviewed by a separate, sceptical AI reviewer
before these numbers were written; what the reviews found is in
[ai-usage.md](ai-usage.md#reviewing-the-december-instruments).
