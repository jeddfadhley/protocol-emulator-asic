# Examiner notes: r5pwb

**Settings.** The spec has one mode and one timing set, so nothing to choose;
the decoder has no options. DATA on trace bit 8 (uo_out[0]): a push-pull wire
only the transmitter drives (section 1), so not a uio pin. No peers.

**Clock.** 50 MHz. The longest frame (16 bytes, all ones, at the slowest
legal timings) is about 4.4 ms = 220,000 clocks, far below 40M.

**Annotation class.** `frame`: one text per frame with every data byte
("FRAME XX XX ..."). It carries the whole message and also the frame
boundaries (a frame split or merged changes the texts), which `byte` or `bit`
would not.

**Messages.** 12 per run: fixed shapes with rng-drawn content — [0x00]
(shortest, all zeros), 16 x 0xFF (longest, all ones), [0x80, 0x01] (catches
bit order), 0xAA/0x55 alternation, a run of 0x00/0xFF bytes, one random
byte, 16 random bytes — plus 5 random frames of 1..16 random bytes; the order
is shuffled. Payload bits = 8 per byte.

**MAX_CLOCKS** = 10M (200 ms). Worst correct transmitter at the slowest legal
timings: ~4.6 ms per message incl. the 150 us gap, x16 bytes max per
message, 12 messages = ~55 ms (2.8M clocks); 10M is > 3x, leaving room for
setup and host writes. **TAIL_CLOCKS** = 10,000 (200 us): longer than the
decoder's 100 us end-of-frame gap and the spec's 150 us (section 4).

**Limits** (transmitter tolerances, inclusive bounds, in clocks):
- start 35..45 us, bit 0 8..12 us, bit 1 18..22 us (section 2);
- low between pulses within a frame 8..12 us (section 2);
- low before a start pulse (after a previous pulse) >= 150 us (section 4);
- >= 150 us low from the last falling edge to the end of the trace (section
  4), trace starts and ends low (section 1).
A pulse is classed by the tolerance bands; a pulse matching none fails. A
low gap before a non-start pulse must be 8..12 us. The decoder itself only
applies section 5's receiver windows (5/15/30/60 us, 100 us gap), so these
are not redundant.

**Broken waveforms.**
- `slow_clock`: every time 25% long (start 50, 0 = 12.5, 1 = 25, low 12.5
  us). Decodes correctly; caught by limits (section 2).
- `lsb_first`: bytes LSB first; wrong texts (section 3).
- `short_eof_gap`: 110 us between frames. Decoder ends frames (>100 us) and
  decodes correctly; caught by the section 4 limit.
- `long_low`: 15 us low between pulses. Decodes correctly; caught by the
  section 2 low tolerance.
- `no_start`: start pulse missing from frames after the first; decoder warns
  and texts are missing.

**Unsure / decisions.**
- Section 4's "at least 150 us" is read as also applying after the last
  frame: the trace must show it. With TAIL_CLOCKS = 200 us a hand-in whose
  finish() returns at the last falling edge (or later) passes; one that
  returns earlier relies on the wire still being driven correctly anyway.
- The low between the start pulse and the first bit is read as one of
  section 2's "low 10 us before the next pulse of the same frame".
- Leading idle before the first frame has no minimum (the spec gives none);
  only that DATA is low at trace start (section 1, idles low).
- Tolerance bounds are inclusive ("+-2 us" includes exactly 8 and 12 us).
