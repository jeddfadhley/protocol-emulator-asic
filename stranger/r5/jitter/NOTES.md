# Examiner notes: jitter (Round 5)

## What the "protocol" is
sigrok's jitter decoder is not a wire protocol: it measures, for each edge of a
reference clock, the time until the following edge of a "resulting signal".
There is no public spec with framing or tolerances. I therefore defined a test
pattern a real lab setup produces when characterising clock-to-output delay /
jitter (a clocked device whose output follows the clock after a delay), and took
the vocabulary from public standards:
- IEEE Std 181-2011, Transitions, Pulses and Related Waveforms, §3 (definitions
  of transition, period, pulse duration, and delay between transitions of two
  waveforms). I am not certain of the sub-clause numbers, so TASK.md cites §3.
- JEDEC JESD65B, Definition of Skew Specifications for Standard Logic Devices
  (propagation delays t_PLH, t_PHL, measured input edge to output edge of the
  same direction). Section numbers not cited for the same reason.
The waveform itself (gated clock bursts, SIG = CLK delayed by d_i per cycle) is
my definition, written in full in TASK.md.

## Settings
- clk_polarity = sig_polarity = rising: rising-to-rising is the usual t_PLH
  clock-to-output measurement for rising-edge-clocked logic.
- Annotation class `jitter` (the measured delay values): the only class that
  carries message content; the two "missed" classes only flag errors.
- Pins: CLK = 8 (uo_out[0]), SIG = 9 (uo_out[1]); the chip drives both, nothing
  else drives them.
- Clock 50 MHz. The longest single burst (100 Hz, 2 cycles) is 1,000,000 clocks,
  far below 40,000,000, so no lowering.

## Messages
`{"period": P, "delays": [...]}` in chip clocks. P from the decade reference
frequencies 5 MHz .. 100 Hz (10 .. 500,000 clocks; 10 MHz omitted because its
half period is not a whole number of 20 ns clocks). 12 messages: one at every
period, with forced extremes and the decoder's unit boundaries reached by the
real range (d = 1 and P/2-1; 49/50/51 clocks = 980 ns/1000 ns/1.02 us at
P=500; 50,000/50,001 or 249,999 at 100 Hz for the ms range), plus six random
ones (100 Hz excluded there to bound trace length). 1..8 delays per burst
(1..4 at 1 kHz, 2 at 100 Hz). d < P/2 keeps SIG's fall before the next CLK rise,
so a delayed copy of the clock is always well formed.

Payload bits: 20 per number (values up to 500,000 need 19 bits; I count a 20-bit
field per number), so the budget is ceil(20(n+1)/8)+4 words, enough for two
16-bit words per number.

## Limits (all exact, in chip clocks)
The generator is digital and every time in the message is in whole 20 ns
clocks, so there is no analogue tolerance to grant; the "spec tolerance" is
zero. This matters because the decoder's text resolution is coarse in the us
and ms ranges (0.1 us = 5 clocks, 0.1 ms = 5000 clocks), so limits() checks the
delays exactly itself. Checked: CLK high = P/2 (IEEE 181 pulse duration);
period = P inside a burst (IEEE 181 period); SIG rise = CLK rise + d and SIG fall
= CLK fall + d (JESD65B t_PLH = t_PHL); between bursts the next CLK rise is at
least one period P after the last one; edge counts match; both lines low at
start and end of trace. I decided gaps longer than P are fine (gated clock),
because a hand-in needs host time between messages.

MAX_CLOCKS = 12,000,000: bursts plus minimum gaps are at most about 2.5M clocks
(100 Hz: 1M; 1 kHz: up to 7 bursts x 4 x 50,000 = 1.4M; rest small), so ~4.8x
margin for host time. TAIL_CLOCKS = 2,000: the decoder emits each value at the
SIG rising edge and keeps nothing open; finish() must return after the last SIG
fall (stated in TASK.md).

## Broken waveforms
- sig_late_by_one: SIG one clock late on both edges (off-by-one delay loop).
- period_short: clock period P-1 (loop overhead not counted).
- delay_from_falling_edge: delay counted from CLK's falling edge.
- gap_too_short: next burst starts right after SIG falls, before a full period.

## Unsure
- Whether "exact" is the right tolerance: I chose it because every quantity is
  defined in chip clocks. A 1-clock error is a real generator bug here.
- Pins 8-14 start at the reset-strap level; I require CLK/SIG low on the first
  recorded clock, assuming the bench holds ui_in[7] low (default).
