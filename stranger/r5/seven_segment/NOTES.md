# Examiner notes: seven_segment (Round 5)

## Sources
- Wikipedia, "Seven-segment display" (https://en.wikipedia.org/wiki/Seven-segment_display):
  "Concept and visual structure" (segments a-g, DP, their positions),
  "Implementations" (common anode vs common cathode), the hexadecimal
  encoding tables (the "gfedcba" convention, bit 0 = a).
- A common-anode LED digit datasheet, e.g. Kingbright SA52-11 series,
  internal circuit diagram (segment lit = its cathode pin pulled low).
- Cited from memory; no network in this session. Section titles may be
  worded slightly differently in the current revisions.
There is no formal protocol standard for a directly driven 7-segment digit;
the "protocol" is: one line per segment, the static line levels are the
displayed character.

## Settings
- **Common anode** (`polarity = common-anode`), all eight lines on **uio 0-7**
  (a..g on 0..6, DP on 7). Reason: the decoder's DP channel makes eight lines
  and uo_out has only seven pins, so at least DP needs a uio pin. uio pins
  float to the pull-up before setup. With common anode, released/high = dark,
  so the display is blank from reset onwards, which is how a real
  common-anode digit on a sinking driver behaves. Common cathode with DP on
  uio would light DP at power-up (pull-up), and any mix of uo_out (reset
  low) and uio (pulled up) lights something before setup; either would
  give the decoder an unpredictable leading character. Common anode is at
  least as common as common cathode in real parts.
  The task template says uio is for lines the other side also drives; here
  no side but the chip drives them, but eight lines need uio. Decided and
  told the programmer in TASK.md.
- **DP channel used**: the decimal point is a real field of almost every
  LED digit; leaving it out would test only 7 of 8 bits.
- **show_unknown = yes**: every steady state of the lines produces a text
  (a char or '#'), so glitches, intermediate states while segments switch
  on different clocks, or a wrong level during setup cannot pass silently.
- **Annotation class**: `decoded-digit`, the decoder's only class.
- **Clock**: 50 MHz; a message is ~1.3 ms = 65k clocks, far below 40 M.

## Message, payload, expected texts
- One message = int 1..255, bit i = segment a..g, bit 7 = DP ("gfedcba"
  order as in Wikipedia's tables, plus DP as bit 7). Payload 8 bits ->
  5 host words per message.
- 0 excluded: a blank message is indistinguishable from the blank gap.
- messages(): 10-14 messages; always 0xFF (all lit), 0x80 (DP alone), one
  single segment, 0x7F (all segments no DP), one pattern not in any font
  (decoder shows '#', with or without '.'), one known pattern whose
  segment-reversed image reads differently (so a wrong bit order always
  shows); the rest random known characters with random DP; one message is
  repeated back to back (tests blanking between messages).
- The decoder reports a steady state when the next change happens. Expected
  texts: ' ' (blank from trace start), then message, ' ', message, ... ,
  last message. The blank after the last message is never closed, so it
  is not reported. expected() uses a copy of the decoder's character table
  (only in hidden.py; nothing from it is in TASK.md).

## Timing limits (limits())
No public spec gives display timing, so these are this test's fixed
settings, stated in TASK.md; the transmitter must meet them:
- show time 1.000..1.250 ms per message (a 1 ms display slot is the order of
  a multiplexed LED digit's refresh slot; the upper bound makes the time a
  firmware property and bounds MAX_CLOCKS; 25% window is easy to hit and
  rejects flashes);
- blank >= 0.250 ms between messages (so repeated messages are visible as two);
  no maximum, because the gap partly depends on how fast the host delivers;
- blank at start and end of the trace; no pattern-to-pattern change without
  blank; number of lit displays = number of messages.
Unsure: whether imposing timing on a static display is "the spec". I decided
a test with no timing would accept 1-clock flashes, which no real display
driver could use, so a stated minimum/maximum is necessary; the numbers are
mine and are written in TASK.md as settings, not as spec facts.

## MAX_CLOCKS / TAIL_CLOCKS
Longest correct trace: 2 ms setup + 14 x (1.25 ms + 2 ms host-paced blank)
= 47.5 ms = 2.4 M clocks; x2 margin -> 5,000,000. TAIL 10,000 clocks: the
last message is closed by the change to blank, which finish() must reach.

## Broken waveforms
- reversed_segment_order: bit 0 sent on g ... bit 6 on a (wrong bit order).
- common_cathode_levels: lit = high, idle low (wrong polarity).
- show_too_short: each pattern 0.1 ms (texts right, limit fails).
- blank_gap_too_short: 1 us blank between messages (limit fails).
- segments_staggered: lines updated one per clock (stray characters).
- decimal_point_lost: DP never driven.
