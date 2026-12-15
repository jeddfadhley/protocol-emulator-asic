# Examiner notes: timing (Round 5)

## What "the protocol" is

sigrok's `timing` decoder is a measuring tool, not a protocol decoder: it
reports the time between every two successive edges of one line. It has no
spec of its own, so I had to choose a real protocol whose content *is* the
time between edges. I chose raw infrared timing as LIRC transmits it:

- Linux kernel docs, `Documentation/userspace-api/media/rc/lirc-dev-intro.rst`,
  section "LIRC modes", LIRC_MODE_PULSE: a transmit buffer is a list of
  pulse/space durations in microseconds, odd count, starting and ending
  with a pulse; pulses and spaces are marked only by their position.
- `lirc-write.rst`: write() in pulse mode sends that list.
- `lircd.conf(5)`, the `gap` parameter: the long space after each code.

This is a real, widely used format (lircd, ir-ctl, every rc-core IR TX
driver), and with it each interval the decoder shows comes straight from
the message.

## Decisions

- **Carrier off, envelope on the pin, pulse = high, idle low.** With a
  38 kHz carrier the decoder would report every carrier half-cycle and the
  message content would be buried in thousands of identical texts. The
  envelope is what a transmitter feeds an external modulator or an LED
  driver with its own carrier. "Pulse = emitter on" is from LIRC_MODE_PULSE.
  High = on is my choice (the common non-inverted LED driver). I state it
  in TASK.md, and limits() checks it, because the decoder (any-edge) cannot
  see polarity.
- **Message = {"durations": odd list, "gap": int}.** The gap is part of the
  message, so the next message's first edge has a known time and every
  interval in the trace is fixed by the messages. The last message's gap
  is closed by no edge, so it is not timed. The line only has to stay low.
- **Values 50..65535 us, 16 bits each.** 16 bits covers every practical IR
  duration (NEC's 9 ms header, Sony's 45 ms frame period). LIRC itself
  allows up to 24 bits, but most lircd gaps also fit in 16 bits. 50 us is
  about two carrier cycles at 38 kHz, the shortest burst an IR receiver
  could meaningfully see. Payload bits = 16 x (number of durations + 1).
- **Message mix (12 per test, shuffled):** shortest pulse / longest space /
  shortest gap [50, 65535, 50] + gap 50; the longest pulse 65535 alone;
  [1000, 999, 1001, 1000, 999] (exercises the ms/us and Hz/kHz boundaries
  of the text); an NEC repeat code [9000, 2250, 562]; a Sony SIRC 12-bit
  frame (2400 header, 600 spaces, 600/1200 pulses, random command/address,
  LSB first); a burst of 61-81 short values (50-400 us); 6 random lists of
  1-31 values (log-uniform 50-3000 us, gaps 50-15000). Random lists are
  redrawn until the whole set fits 300 ms. Lengths 1 to 81 values.
  The extremes message is never last, so its 50 us gap is timed.
- **Options:** edge=any (every pulse and space), format=full,
  delta=no, avg_period=100 (default; the average texts are another class).
- **Annotation class `time`:** the full text gives the duration to 1 ns
  (us range) or 1 us (ms range), plus the frequency to 3 decimals. It
  carries the most information. The terse class rounds to a whole unit.
- **Clock 50 MHz.** The longest frame is about 66 ms (3.3M clocks), far below
  40M, so there is no reason to lower it.
- **MAX_CLOCKS = 35M:** at most 300 ms of wire time = 15M clocks, x2 =
  30M, plus 5M for setup and host latency. TAIL_CLOCKS = 50,000 (1 ms):
  every interval closes at an edge, so the decoder needs no idle to close
  anything. The tail only shows that the line stays low.

## Limits (limits())

- Exact durations: every run between the first and last edge must be
  exactly value x 50 clocks, in order, with pulses high and spaces and gaps
  low. Source: LIRC_MODE_PULSE / lirc-write, where values are durations in
  microseconds. The LIRC transmit documents give no tolerance (the 25-30 %
  tolerances in lircd are receiver-side matching, not a transmitter
  allowance), and at 50 MHz every value is a whole number of clocks. So the
  requirement is exact. The decoder already enforces this to the clock in
  the us range and, via the frequency digits, nearly so in the ms range.
  limits() makes it uniform.
- Polarity / idle: low before the first pulse and after the last. The
  decoder cannot see this.

## Broken waveforms

- `inverted_polarity`: active-low driver assumed. All intervals are right,
  so only limits() catches it.
- `one_tick_long_over_1ms`: +20 ns on every value >= 1 ms (an off-by-one
  in an outer delay loop).
- `gap_ignored`: the next message starts 2 us after the last pulse (the
  firmware starts as soon as data arrives).
- `rounded_to_10us`: values truncated to 10 us units (a coarser timer).

## Unsure

- Choosing LIRC raw timing for a protocol-less decoder is my judgement.
  The rest (exactness, polarity) follows from that choice and is stated in
  TASK.md.
- Exact timing with 0 tolerance is strict, but the decoder's own text in
  the us range already demands it, so a looser limit would be inconsistent.
- The host-to-chip feed rate on the RTL bench is unknown to me. The
  shortest values (50 us = 2500 clocks) and the 4-word FIFO / packet RAM
  should leave the programmer enough room, but streaming across message
  boundaries is the real difficulty of this task.
