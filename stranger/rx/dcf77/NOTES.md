# dcf77 receive round: examiner's notes

## Sources
- PTB, "DCF77 time code" web page (time-code bit assignment: seconds 0..59,
  M, special bits 1-14, R/call bit 15, A1 16, Z1 17, Z2 18, A2 19, S 20,
  minute/hour/date BCD fields with even parities P1/P2/P3 at 28/35/58; second
  59 has no reduction).
- PTB-Mitteilungen 119 (2009) no. 3, "Zeit- und Normalfrequenzverbreitung mit
  DCF77": amplitude modulation section (carrier lowered at the start of each
  second for 0.1 s = 0 or 0.2 s = 1; none at second 59; a leap second adds
  second 60 with no reduction and puts a 0 in second 59) and time-code section.
- I have no network: the section names and the exact issue are from memory and
  may be slightly off; the bit assignment itself is the well-known PTB layout.

## Settings
- Decoder `dcf77`, channel `data` on ui_in[0] (bit 16); the decoder has no
  options. Polarity: the decoder measures high periods, so high = carrier
  reduced, low = full carrier (idle). That is the non-inverted output most
  DCF77 receiver modules offer (many have both polarities).
- Annotation class `raw-bit` ("Bit n: v"): one text per second 0..58 once the
  decoder knows the minute; it carries every bit of the message, more than any
  single field class (minute, hour, ... each carry one field). The decoder's
  bit-by-bit "Unknown bit" class appears only before the first minute mark;
  my signal starts with a long enough idle that it never does.

## Clock
DCF77 runs at 1 bit per second; one message is one minute. 50 MHz cannot fit
even 4 minutes (12e9 clocks). Rule says lower to "the lowest round clock that
fits"; I read this as lowering as little as needed (the spirit of "lower it
only if"), in 1-2-5 round steps: 8 messages + lead-in = about 481.8 s; 100 kHz
gives 48.2M clocks (too many), 50 kHz gives 24.09M (fits). So 50 kHz,
8 messages. 20 us resolution is far finer than any DCF77 timing (ms).
Unsure: a literal reading of "lowest" would allow e.g. 1 kHz; I did not take
it, since nothing in the protocol asks for a particular clock and "lower only
if needed" argues for the least reduction.

## Messages (8, all from rng)
Dict of 12 int fields, exactly what the wire carries (fixed bits and parity
are derived, not stored). Payload 54 bits (14 special + 5 flag bits + 7 + 6 +
6 + 3 + 5 + 8); W = 8 x 11 = 88 words.
- one with every field at its top: 23:59, 31.12.2099 (Thursday), all 14 special
  bits, call, A1, A2 and CEST set;
- one with every field at its bottom: 00:00, 1.1.2000 (Saturday), all bits 0, CET;
- 29 February of a random leap year; a random Monday; a random Sunday
  (weekday 1 and 7 extremes); 3 fully random; order shuffled.
Dates are valid Gregorian dates in 2000-2099 with the matching weekday, as a
real sender sends. Exactly one of Z1/Z2 is set, as in the real signal. A1, A2
and the call bit are drawn freely (a real sender sets them only near events;
for a receiver they are just bits). Minutes are not consecutive times: a test
signal from a DCF77 simulator may carry any time, and consecutive times would
not exercise the fields. No leap-second minute: the decoder flags the 60th
bit as an invalid bit (a warning), so the selftest would fail; the task sheet
says every minute is 60 s.

## Timing (stimulus)
The PTB spec gives exact second marks (atomic time) and nominal 0.1/0.2 s
reductions, but no tolerance for what a receiver module outputs. Real modules
add filter delay and noise-dependent jitter on both edges and stretch/shrink
the pulses; common software decoders separate 0/1 near 150 ms. I chose:
- rising edge: exact second mark + uniform(-10, +10) ms, independent per
  second (no cumulative drift: the transmitter's seconds are exact);
- 0 pulse width uniform(80, 120) ms, 1 pulse width uniform(180, 220) ms,
  per pulse (+-20 ms around nominal);
- lead-in: the recording starts in second 58 of the minute before the first
  message, after its pulse: first second-0 mark at uniform(1.70, 1.75) s.
  This makes the start act as a minute mark (the decoder needs 1.6-2.4 s from
  sample 0 to sync, as a real receiver needs the 59th-second gap);
- messages are back-to-back minutes; the signal ends low at the end of the
  last minute's second 59 (the minute mark that closes it), no padding.
Unsure: +-20 ms / +-10 ms are my estimate of typical module output, not a
spec figure. They stay well inside the decoder's own windows (40-160 ms,
161-260 ms, 1600-2400 ms) and leave a 60 ms gap between the 0 and 1 classes.

## Corners
- `fast`: every pulse at its shortest (80 / 180 ms), every rising edge 10 ms
  early, lead-in 1.70 s.
- `slow`: every pulse at its longest (120 / 220 ms), every edge 10 ms late,
  lead-in 1.75 s.
- `close`: 0 pulses 120 ms and 1 pulses 180 ms (closest classes), rising
  edges alternately +10 / -10 ms (seconds alternate 1020/980 ms, the extreme
  periods), lead-in 1.70 s.

## Reply lines
None: DCF77 is a broadcast; there is no acknowledgement or second line.
