# LIRC raw pulse/space transmitter (timing) on Chronium

## Claimed grade: pass

All messages. The firmware makes every edge. The host only writes each
message's 16-bit values (durations p0..pN, then gap) unchanged, one FIFO
write per value: n+1 writes per message, against a limit of 2(n+1)+4. It
does not subtract, scale or reorder anything. Waiting for FIFO room uses
only STATUS reads, which are free. finish() makes no writes.

## Design

- One program on engine 0, `timing_tx.pasm`, with **9 instructions**. No other
  programs.
- CLKDIV = 49, so one tick = 50 clocks = 1 us at 50 MHz. A value v is v ticks.
- 1-bit side-set at pin 8 (uo_out[0]) drives the line. Every instruction carries
  its side value, so the level changes only on the tick of the first
  instruction of a phase.
- Each phase is `out x,16` (1) + `mov x, x + y` with Y = 0xFFFC, so x = v-4
  (1) + `jmp x--` loop (v-3) + `pull` of the next value (1) = v ticks. The
  smallest value, 50, gives x = 46, so x never underflows.
- Pulses, spaces and gaps simply alternate: a message is an odd count of
  values (pulse first) plus a gap, so the whole stream alternates
  high/low/high/... and the firmware never has to know where one message
  ends.
- Start: a `pull side 0` before the wrap loop holds the line low until the
  first value arrives. End: after the last gap the low-phase `pull` stalls
  with side 0, so the line stays low.
- setup() writes PIN_CLR for pin 8 so idle is low whatever the reset strap is.
  It also loads and configures the engine and starts it.
- finish() polls STATUS until the TX FIFO is empty and the engine is stalled.
  That only happens on the final pull, after the last gap has run out.

## How I checked the waveform

`check.py` (in this folder) makes random message sets. They have 1, 3, a
random odd count, or 81 values. Values are near 50, near 65535, small, or
random, and each set totals at most 300 ms. It runs them through
`stranger/kit/run_handin.py --trace` and decodes pin 8 (bit 8 of the trace)
on its own. It checks:
- the line is low at clock 0 and the first edge rises;
- the number of edges is the number of values minus the last gap, plus one;
- every run between consecutive edges is exactly value x 50 clocks, with the
  right level, in message order (gaps included and the next message's first
  pulse right after);
- the line is low after the last edge;
- the runner reports "host rule: OK".

Results:
- The NEC repeat example and 8 random sets (up to 153 timed runs and 14M
  clocks) all matched to the clock.
- A dense set of 13 messages of 81 values, mostly 50 us, stresses the host's
  refill rate. All 1065 timed runs were exact. That set also held some
  65535 us values, so it ran to about 970 ms (48.5M clocks), far past
  TASK.md's 300 ms. It still shows that long runs stay exact.
- To check the checker, I added 1 us to one value in a saved message file.
  It reported FAIL at that run (2700 clocks against 2750).

Worst case for the clock budget: at most 15M clocks of signal (300 ms, the
last gap included, which finish() waits out), plus setup and a 1000-clock
tail. That is well under 35M.

## Hard, missing or unclear in the manual

- programming.md "Assembler": `python3 -m pemu.asm --timing` fails here
  (`No module named 'pemu.timing'`). timing-table.md and the example programs
  it names are also absent. I counted the ticks by hand instead (above).
- isa.md 2.1 says side-set is driven on stalled ticks. This matters a lot
  here: a blocking `pull side 1` would raise the line early while it waits.
  So each value is pulled in the last tick of the phase before it, with that
  phase's side value. The point is in the manual but easy to miss.
- The model bench's `HostApi.send` (sw/pemu/hostapi.py) gives up after
  100,000 polls, about 300k clocks. One value can last 3.3M clocks, so I
  wrote my own polling loop with `bench.run(200)` between reads.

## Decisions I was unsure about

- **The last message's gap.** The host does not know which message is the
  last, so it sends that gap too. The line stays low through it, and finish()
  waits it out. TASK.md says that gap is not timed, so either way should pass.
- **Host speed on the RTL bench.** Host writes go over SPI there, at roughly
  a few hundred clocks per word. The smallest value is 2500 clocks and the
  FIFO is 4 deep, so the host stays well ahead. If the host ever ran dry,
  the stalled pull would stretch a phase, but by the numbers that cannot
  happen.
- **Whether `mov x, x + y` with Y = -4 counts as host computation.** Y is a
  constant set in setup(), not part of any message, so I count it as
  firmware configuration. Every value goes to the chip as given.
