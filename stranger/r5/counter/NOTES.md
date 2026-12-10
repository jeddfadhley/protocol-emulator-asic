# Examiner notes: counter (Round 5)

## What "the protocol" is
sigrok's counter decoder is a generic edge counter with an optional reset
line, not a bus protocol, and no standards document defines it. To make it a
transmitter task with a real-world reading, I picked the most common thing
such a trace comes from: a pulse source driving a standard binary counter
IC with an asynchronous active-LOW clear. My spec reference is the
74HC161/74HC163 family data sheet (NXP/Nexperia 74HC161): pin description
(CP = clock input, /MR = master reset, active LOW), function table (count on
the LOW-to-HIGH edge of CP; /MR LOW clears and overrides the clock), and
dynamic characteristics (recovery time t_rec from /MR to CP). This is the
reference named in TASK.md. I wrote it from memory, with no network.

## Settings (decoder options), and why
- data channel = pin 8 (uo_out[0]); reset channel = pin 9 (uo_out[1]).
  Only the chip drives these lines, so they go on the dedicated outputs.
- data_edge = rising: '161 family CP counts rising edges. The decoder's
  default is "any", but a real counter does not count both edges.
- reset_edge = falling: /MR is active LOW, so asserting it is a falling
  edge. This is also the decoder's default.
- divider 0, edge_off 0, word_off 0, dead_cycles 0, start_with_reset no.
  These are the plain counter: cleared to 0, every pulse counted, no grouping.
- Annotation: edge_count. It shows every count 1..N, so it carries N
  exactly. word_count would only show N/divider, and word_reset has no content.

## Messages
One message = int N, the pulse count, 1..65535 (a 16-bit count field, the
usual width of a cascaded counter or timer). Payload bits = 16, so the host
may write 6 words. Every draw contains the extremes 1, 2, 255, 256 (the
8-bit boundaries) and 65535, plus 7 log-uniform values in 3..4096,
shuffled: 12 messages. I left out N = 0 (a clear with no pulses): the
reader could not tell whether it happened, so it would test nothing.
Expected texts: "1".."N" for each message, in order.

## Clock and length
50 MHz: the shortest frame is a few clocks. The most pulses a draw can hold
is 94,721. At a 1 us pulse period (generous: the chip can toggle a pin every
clock) plus clears, that is < 4.8 M clocks, so MAX_CLOCKS = 10 M gives
> 2x margin. No spec sets a minimum pulse rate. So the 1 us figure in
TASK.md is only advice on fitting the trace budget, and limits() does not
check it. TAIL_CLOCKS = 1000: the decoder writes each count at its own edge,
so nothing is left open at the end.

## Limits (limits()) and sources
1. No CP rising edge while /MR is LOW (function table: an asserted
   asynchronous clear overrides the clock). The decoder counts such edges
   and only clears on the falling edge, so it cannot see this mistake.
2. Recovery time /MR -> CP (dynamic characteristics, t_rec): the first
   rising edge after a clear must be at least one clock after /MR goes
   HIGH. I am NOT sure of the data sheet's exact t_rec figure. From memory
   it is in the low tens of ns at 4.5 V, so roughly one 20 ns clock. At one
   sample per 20 ns, the recording can only say "same clock" (< 20 ns, fail)
   or "a later clock" (>= 20 ns, pass), so 1 clock is the resolution-limited
   form of this limit. It is not a tighter number of my own.
Minimum pulse widths (t_W for CP and /MR, data sheet: about 16-20 ns at 4.5 V
as I recall) are met by any level that lasts one sample, so I check nothing
more. I did not invent a gap or a maximum-rate limit that no spec gives.

## Broken waveforms (BROKEN)
- missing_last_pulse: fence-post loop, N-1 pulses. The texts fail.
- no_clear_between: the clear pulse is never sent and counts run on. The texts fail.
- reset_active_high: wrong clear polarity. /MR idles LOW and is pulsed HIGH.
  The decoder still clears on the trailing falling edge, so the texts
  MATCH. Limit 1 catches it, because every pulse is sent while the clear
  is held.
- no_recovery: the first pulse rises in the same clock as /MR's release.
  The texts match; limit 2 catches it.

## Unsure / decided
- The spec choice (74HC161-style clear + count) is mine; the decoder has no
  protocol of its own. The power-up state (outputs LOW = clear held) is
  allowed as long as no CP edge happens during it.
- The first message's clear is required by TASK.md. The judge cannot check
  it, because the counter is already clear after power-up and the decoder
  starts at 0. Leaving it out is harmless on real hardware too.
