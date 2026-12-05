# Rule-based baseline: autodetect on real captures

`sw/pemu/nn/rules_baseline.py` runs PEMU's existing rule-based recogniser
("What is this wire?", `sw/pemu/autodetect.py`, classify / classify2)
on the real captures the neural net's data gate uses: sigrok-dumps through
`sigrok_dumps.py`, CLKDIV "auto", 1,022-run windows, 2 per wire, and the same
VAL/TEST split by directory. The single-wire recordings match the net's word
for word (the script checks this). The script rebuilds two-wire buses on one
shared timeline, because classify2 needs that. The net's column is
`weights.json` as of commit 6f9281f. **Nothing in autodetect was tuned or
changed, on VAL or on TEST.** A fitter that raised an exception counted as
"no fit".

    cd sw && python3 -m pemu.nn.rules_baseline <sigrok-dumps dir> --failures [--strict]

## Summary

The rules get **23.5 % of TEST windows right at family level (net 72.9 %)**,
29.4 % of VAL (net 80.4 %). On the 167 TEST windows they claim to handle
("in scope") they get 44.9 %, against the net's 74.3 %. Their one advantage: they say "unknown" to
78 % of non-protocol wires (net 52 %). When they answer they are right 59 %
of the time, or 87 % without lone clock wires (a lone clock is also a valid
Manchester or UART stream).

Their correct answers come almost all from UART (51/55 fine on TEST), PWM
and SPI. I2C (1/74), WS2812 (0/24), NEC (1/15), DMX512 (0/12) and 1-Wire
(0/4) almost never succeed.

The 277 TEST failures (tags in the table below):
- **45 % rule gaps by design:** 96 lone clock wires (no "clock" answer),
  then CAN, USB low speed, SIRC, RC-6, 5/6/9-bit UART, one-wire Wiegand.
- **28 % capture artefacts:** 46 undersampled (WS2812 at 4–6 MHz, I2C/SPI at
  1–3 samples per half clock), 12 IR carrier captures (not a receiver's
  output), 16 with wrapped intervals, 3 too short.
- **22 % one strict rule:** I2C, PS/2, NEC, 1-Wire and WS2812 reject a
  recording that does not *start* idle, and many captures trigger on the
  first falling edge. Trimming to the first idle period (diagnostic, seen on
  TEST, not a tuned result) recovers 43 of 62 (VAL 5 of 11).
- **4 not identifiable by timing:** one repeated byte is a periodic wave.
- **10 residual rule failures.**

CLKDIV with no wrap at all (`--strict`) gives TEST 26.4 % (n = 284); the
chip's own window (127 edges, 63 per wire) gives 23.5 %.

**On chip: not worth building.** grid_T + UART framing (about 240 lines of
Python), fit_pwm (23) and fit_spi (60) keep 81 of the 85 correct TEST
answers. fit_pwm could be engine firmware: one streaming pass, about 30–40
instructions. The UART grid fit could not: min/median searches and
round(L/T) over about 12 framing and polarity passes need more live state
than X and Y. As hardware, using the shared multiplier for L·(1/T), it is
about 150 flops plus an adder, comparators and a 30-state FSM: roughly
20–25k µm², 1–1.5 TT tiles (±2×), for about a third of the net's accuracy.
The rules belong on the host as the second stage. When they answer and
agree with the net's family they are right 89 % (TEST) and 93 % (VAL) of the
time, at 23–31 % coverage. They add the fine protocol and its parameters.

## Tables (CLKDIV auto, 1,022-run windows)

| family | TEST n | rules | net | VAL n | rules | net |
|---|---:|---:|---:|---:|---:|---:|
| NRZ | 89 | 0.652 | 0.888 | 54 | 0.685 | 0.796 |
| MANCH | 3 | 0.333 | 1.000 | 19 | 0.053 | 0.474 |
| PULSE | 24 | 0.083 | 0.250 | 1 | 1.000 | 1.000 |
| PWMBIT | 24 | 0.000 | 0.542 | 1 | 0.000 | 0.000 |
| ONEWIRE | 4 | 0.000 | 0.250 | 10 | 0.100 | 0.900 |
| PERIODIC (incl. clock alone) | 116 | 0.129 | 0.784 | 29 | 0.034 | 0.931 |
| BUS | 102 | 0.088 | 0.696 | 29 | 0.034 | 0.897 |
| **overall** | 362 | **0.235** | **0.729** | 143 | **0.294** | **0.804** |
| per-family mean | | 0.184 | 0.630 | | 0.272 | 0.714 |
| without clock-alone rows | 260 | 0.304 | | 114 | 0.360 | |
| in scope (implemented protocol, >= 1 frame, >= 4 samples/run, no IR carrier) | 167 | 0.449 | 0.743 | 68 | 0.559 | 0.838 |

| answering vs coverage | TEST | VAL |
|---|---|---|
| answered (not "unknown") | 39.8 % covered, 59.0 % right | 43.4 %, 67.7 % |
| confident (not unknown, not ambiguous) | 19.3 %, 62.9 % | 23.8 %, 64.7 % |
| answered, no clock-alone rows | n = 91, 86.8 % | n = 48, 85.4 % |
| rules answer and agree with the net | 23.2 %, 89.3 % | 30.8 %, 93.2 % |
| negatives rejected ("unknown") | 78.0 % of 50 (net 52.0 %) | 86.5 % of 37 (net 45.9 %) |
| same windows: both right / rules only / net only / neither | 75 / 10 / 189 / 88 | 41 / 1 / 74 / 27 |

Fine protocol (autodetect's own names, on protocols it implements, no clock
rows): **TEST 31.0 % (n = 232), VAL 37.4 % (n = 99).**

| protocol, TEST | right | protocol, TEST | right |
|---|---|---|---|
| UART | 51/55 | SPI | 8/26 |
| PWM | 9/14 | I2C | 1/74 |
| DMX512 | 0/12 (7 as UART) | WS2812 | 0/24 |
| NEC IR | 1/15 | IrDA SIR | 0/4 |
| 1-Wire | 0/4 | PS/2 | 0/2 |
| SENT, Manchester | 1/1 each | gaps (CAN, USB, SIRC, RC-6, ...) | 0/28 |

| failure tag (first match) | TEST | VAL | what it is |
|---|---:|---:|---|
| gap | 124 | 41 | no rule for it: clock alone 96 / 28, CAN, USB, SIRC, RC-6, S/PDIF, 5/6/9-bit UART, 1-wire Wiegand |
| start | 62 | 11 | the window does not start at the idle level the fitter requires: rule strictness, 43 / 5 fixed by trimming |
| undersampled | 46 | 20 | < 4 samples per 10th-percentile run: capture artefact |
| wrap | 16 | 13 | intervals over 65,535 ticks in the window: ranging artefact (on a pair it also skews the two wires) |
| carrier | 12 | 8 | IR capture of the modulated LED drive (NEC, RC-5): capture artefact |
| constant | 4 | 2 | one repeated byte (DMX all 0 / all 255): genuinely not identifiable by timing |
| short | 3 | 2 | less than one checkable frame |
| rule | 10 | 4 | supported, well captured, still rejected |

Also found: fit_spi raises `ValueError: max() iterable argument is empty`
(autodetect.py, in the `spans` comprehension) on 68 recordings from 24
captures. These are mostly I2C pairs, tried as SPI. The script counts each
one as "no fit". autodetect.py was not edited.
