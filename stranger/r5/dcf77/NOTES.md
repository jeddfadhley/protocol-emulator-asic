# dcf77 examiner notes

## Spec sources (no network; from memory of the public documents)
- [PTB-TC] PTB, "DCF77 time code" web page (ptb.de, Dissemination of legal time, DCF77),
  sections "Amplitude modulation" (second marks: carrier reduced to about 15 % at the start
  of each second for 0.1 s = 0 / 0.2 s = 1; no reduction in second 59 = minute marker;
  a 61st second with a mark only in a leap-second minute) and "Time code" (bit table 0-58).
- [PTB-M] D. Piester, A. Bauch, et al., "Time and Standard Frequency Dissemination with DCF77:
  from 1959 to 2009 and beyond", PTB-Mitteilungen 119 (2009) No. 3: the same coding scheme,
  and that the second marks are generated from the atomic time scale UTC(PTB).
- I cite these by section heading, not number: I cannot check the numbering offline.

## Clock: 1 kHz
One DCF77 minute (the shortest frame) is 60 s = 3e9 clocks at 50 MHz, more than the
40,000,000 limit, so the clock had to come down. 1 kHz is the lowest round clock at which every
DCF77 duration (1 s, 0.2 s, 0.1 s) and the decoder's whole-millisecond arithmetic are exact
whole clocks (1 clock = 1 ms). I read "the lowest round clock that fits" as "fits the protocol's
timing". The highest clock that keeps one frame under 40M clocks (500 kHz) would make a
12-minute trace 360M samples. That is too much for the Python decoder and the RTL rerun.
The engines count 1000-tick seconds easily at CLKDIV 0 (16-bit X/Y). Host SPI writes take
roughly 128+ clocks, which is about 0.13 s each at 1 kHz. A minute lasts 60 s, so 10 words
per minute is no problem, and the TX FIFO (4 words) or the packet RAM can buffer them.

## Settings, annotation, messages
- The decoder has no options. DATA = uo_out[0] (pin 8), high = carrier reduced (the usual
  demodulated module output, and what the decoder expects: high pulse 40-260 ms).
- ANNOTATION = "raw-bit": one text per numbered bit 0-58 ("Bit c: v"), so it carries every
  field, flag and parity bit. Each per-field class carries only one field.
- Message = one minute's time code as a dict of plain binary ints. BCD conversion and parity
  must happen on the chip (the host rule forbids protocol work on the host).
- 12 messages per seed: 6 fixed extremes (2099-12-31 23:59 with every flag and special bit
  set; 2000-01-01 00:00 with every bit clear; 2096-02-29 19:39; 2088-08-28 18:58 (8s);
  alternating special bits 0x2AAA/0x1555; month 11 / hour 20 / minute 40) and 6 random dates
  2000-2099 with random time, flags and special bits, then shuffled. Weekdays are the real
  ISO weekdays (1 = Monday), so every date is consistent.
- Z1 = cest, Z2 = not cest: always one of the two valid combinations. A1/A2/call are
  free bits; the spec ties A1 to the hour before a DST change, but the transmitter only sends
  what it is given. No real leap second is ever inserted: that minute has a mark in second 59,
  which the decoder reports as an invalid bit 59.
- Payload bits 48: binary width of each field's range (14 + 4 flags + 6 + 5 + 5 + 3 + 4 + 7).
  Z2, bits 0/20 and the parities carry no extra information. So the host gets 10 words.
- Special bits 1-14: I chose "bit i-1 of `special` in second i" (LSB first, like every other
  field). The spec does not define an integer form for them, so TASK.md states it.

## Framing (my decision, not from the spec)
The decoder numbers bits only after it sees a 1.6-2.4 s gap between rising edges, and it
measures the first edge from sample 0. A real receiver also needs one minute marker first.
So the recording is: carrier only (low) for >= 3 s after reset, one lead-in mark (second 58
of the previous minute, 0.1 or 0.2 s, value not judged), then the first message's second 0
exactly 2 s later, and minutes back to back. Why ">= 3 s"? A first edge between 1.6 s and
2.4 s after reset would make the decoder sync on the lead-in and emit an extra "Bit 0". The
judge's setup time (SPI writes on the RTL) is unknown, so the firmware itself must wait.
Above 2.4 s nothing can go wrong; 3 s is a round value. After the last message the line stays
low. TAIL_CLOCKS = 3 s covers the end of the last mark and the missing second 59.

## Limits (all in limits(), [PTB-TC] Amplitude modulation)
- mark lengths 100 / 200 clocks, start-to-start 1000 clocks, 2000 across the minute marker.
- Tolerance +-1 clock (1 ms). The spec gives nominal durations generated from the atomic
  clock, with errors far below 1 ms. I could not recall a published tolerance figure.
  So the only honest tolerance is the trace's resolution. It is not tighter than the spec,
  and any looser value would be my invention. A chip clocked exactly can be cycle-exact.
- Count of marks exactly 1 + 59 x N, first mark >= clock 3000, line low at reset and at the end.
- MAX_CLOCKS 2,000,000: a correct trace is about 728,000 clocks plus setup (> 2.5x margin).

## Broken waveforms
- binary_not_bcd: fields as plain binary instead of BCD (texts differ).
- msb_first: BCD fields sent highest weight first (texts differ).
- odd_parity: P1-P3 odd instead of even (texts differ).
- mark_in_second_59: no minute marker (decoder never re-syncs; bit 59 warnings).
- second_1pct_long: 1.010 s seconds (decoder accepts; limits catch).
- marks_10ms_long: 110 / 210 ms marks (decoder accepts; limits catch).

## Unsure
- The section names of the PTB page and the paper are from memory.
- The exact transmitter tolerance: see Limits. If the spec does state, say, a +-x ms figure,
  +-1 ms may be tighter than it is for x > 1.
- Clock choice reading of "lowest round clock that fits": see Clock.
