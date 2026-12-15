# Examiner notes: stepper_motor (receive round)

## Spec used
STEP/DIR has no formal standard. The de-facto spec is the STEP/DIR input of
common stepper drivers, which I take from memory (there is no network here):
- TI DRV8825 datasheet (https://www.ti.com/lit/ds/symlink/drv8825.pdf),
  "Timing Requirements" table + timing figure: f_STEP max 250 kHz,
  t_WH(STEP) >= 1.9 us, t_WL(STEP) >= 1.9 us, DIR setup and hold around
  the STEP rising edge >= 650 ns; and its Step/Direction indexer description:
  each STEP rising edge moves one (micro)step in the direction set by DIR.
- Allegro A4988 datasheet, "Timing" figure (STEP high/low >= 1 us, DIR
  setup/hold >= 200 ns) and Functional Description. All DRV8825 limits are
  stricter, so a signal inside them is valid for both.
I am fairly (not fully) sure of the exact DRV8825 numbers and of the section
titles; the TASK.md cites the table/figure by name, not by number.

## What the decoder shows; annotation class
sigrok's stepper_motor decoder counts STEP rising edges, sampling DIR at each
(high = +1, low = -1). It emits, for each step after the first, a speed
annotation (samplerate / interval: timing only, not message content) and a
position annotation (the cumulative position before that step). I chose
`position`: it encodes the direction of every step (except the very last,
which never gets a successor) and thus the move lengths and signs; speed
carries only timing. Options fixed: unit = steps (steps_per_mm unused, left
at its default 100). Texts are "%0.0f steps".

## What a message is (my decision)
The protocol has no frames. The natural unit a monitor reports is a move: a
burst of steps at one DIR level. A message is a signed int, +n (DIR high) or
-n (DIR low), 1 <= n <= 1023. Moves are separated by a dwell. Since the spec
does not define moves, the test defines the boundary in timing: steps inside
a move are <= 50 us apart, dwells are >= 200 us (4x margin), so any receiver
threshold between 50 and 200 us works. Two consecutive moves in the same
direction are always included (forced in messages()), so a receiver must use
the dwell, not just DIR changes; at least one reversal is forced too.
Payload: 1 direction bit + 10 count bits = 11 bits per message.

Message set (10-14 per test): always 1, 2, 1023 and one in 300..1023; the
rest log-uniform 1..~300; random signs. ~2000-2300 steps per test.

## Timing parameters (clocks are 20 ns)
| parameter | range | random | fast | slow | source |
|---|---|---|---|---|---|
| step interval in a move (rise to rise) | 4..50 us (200..2500 clk) | per move cruise rate; trapezoid ramp from a start interval in [cruise, 50 us] over 0..n/2 steps at each end; +-5 % jitter per interval, clamped | 4 us, no ramp/jitter | 50 us, no ramp/jitter | DRV8825 f_STEP max; 20 kHz floor is my choice |
| STEP high time | 1.9 us .. (min interval of move - 1.9 us) | per move | 1.9 us | max | DRV8825 t_WH, t_WL |
| DIR change time in the dwell | >= 650 ns after previous rise, >= 650 ns before next rise | uniform | latest (min setup) | earliest (min hold, STEP still high) | DRV8825 setup/hold |
| dwell between moves (rise to rise) | 200 us .. 1 ms | per gap | 200 us | 1 ms | my choice (see below) |
| lead idle / final idle | 40..200 us / 200 us..1 ms | uniform | min | max | my choice |

Why 20 kHz minimum step rate and 200 us..1 ms dwell: the spec gives no lower
step rate (a sender may step arbitrarily slowly) and no move boundary. Real
senders (CNC/3D-printer step generators with microstepping) run from a few
kHz to hundreds of kHz; I take the upper decade (20-250 kHz) to keep the
signal short (rules: shorter is better) while still spanning >12x in rate.
The dwell must sit clearly above the slowest step interval; 4x-20x is what a
controller pausing between moves produces. Jitter +-5 % models timer/ISR
latency of MCU step generators (no spec tolerance; this is a typical figure).

Signal length: ~0.5 M clocks (fast) to ~6.4 M clocks (slow); random runs
2-4.5 M. 50 MHz fits easily, so SAMPLERATE stays 50e6.

## Reply / receiver-only lines
None: STEP/DIR is one-way; there is no acknowledge. ENABLE/RESET/SLEEP/MSx
lines are driver configuration, not needed by the decoder, so not in the
signal (DIR and STEP only). DIR idles low; it returns low after the last move
so the signal ends in its start state.

## Unsure
- The exact datasheet numbers (from memory). The test is within both
  drivers' limits either way.
- The last step's direction is not visible in the decoder output (a decoder
  property); the swapped/idle checks still fail as required.
