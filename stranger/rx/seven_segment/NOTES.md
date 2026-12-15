# Examiner notes: seven_segment (receive round)

## What the "protocol" is
A 7-segment display has no bus protocol and no formal standard. What sigrok's decoder
reads is the static level of the segment lines a-g (+ optional dp): every time any line
changes, it reports the pattern that was shown until then. Sources I rely on (from
memory, no network):
- Wikipedia "Seven-segment display": "Concept and visual structure" (segment names a-g,
  dp, layout) and "Multiplexing" (refresh/digit timing of real drivers).
- TI CD4511B datasheet (BCD-to-7-segment latch/decoder/driver): one active-high output
  per segment for common-cathode displays; outputs come from a latch, so they change
  together.

## Settings
- Common cathode (active-high lines): the CD4511-style and most MCU-driven case, and the
  decoder's default. Option `polarity=common-cathode`.
- dp is wired (8 lines): it is part of what a display shows and adds a message bit.
- `show_unknown=yes`: so every one of the 255 non-blank patterns gives an annotation
  ('#' or '#.'), which lets the test send arbitrary patterns, not just characters, and
  still prove every message with the decoder. This is a decoder display option only;
  it does not change the signal.
- Annotation class `decoded-digit` (the only one).
- Pins: a-d -> ui_in[0..3], e -> ui_in[7], f, g, dp -> uio[0..2] (8 lines > 5).
- Clock 50 MHz (signals are 0.33 M to 1.6 M clocks, far below 40 M).

## Messages
A message is the 8-bit pattern (bit0=a .. bit6=g, bit7=dp), int 1..255. 8 payload bits.
The blank pattern is the idle state, so it is not a message (a receiver could not tell
a blank message from the gap). Different patterns map to the same character in the
decoder (e.g. two '7's), so the raw pattern, not the character, is the message: that is
what the wire carries. 12-16 messages per test; always included: 0xFF (all lit),
0x7F (all a-g), 0x80 (dp alone), a single segment, a single segment + dp, a non-character
pattern, a digit, a character with dp, and one back-to-back repeat; the rest uniform in
1..255.

## Message boundaries / blanking
A message is a maximal run of one constant non-blank pattern. The sender switches
directly to the next pattern, or blanks first (anti-ghosting blank, as multiplexed
drivers do). Two equal consecutive messages are only separable with a blank, so the
sender always blanks before a repeat. Where it blanks is decided by the messages (before
a repeat and before every 3rd message), not by rng, so expected() (which sees only the
messages) can list the blank (' ') annotations; only the blank *lengths* are random.
Expected texts: ' ' for the leading idle, then each message's text, with ' ' for each
blank in between. The trailing blank is not annotated (no edge follows it).

## Timing (no spec tolerance: chosen from real drivers)
| parameter | range | random | fast | slow |
|---|---|---|---|---|
| hold per pattern | 0.5-2 ms | uniform per message | 0.5 ms | 2 ms |
| blank, where used | 1-50 us | uniform per blank | 1 us | 50 us |
| lead idle | 1000 clocks (20 us) - 100 us | uniform | 20 us | 100 us |
| trailing blank | 1-100 us | uniform | 1 us | 100 us |
Hold: a multiplexed display refreshes at ~60-250 Hz per frame with 2-8 digits, giving
0.5-2 ms+ per digit slot; a static display shown to a human holds far longer (tens of
ms or more), which would only make the signal longer to simulate without testing
anything new, so I use the multiplex slot range. Blank: typical anti-ghosting blanking
is microseconds to tens of microseconds.
Edge skew between lines: none. A latched driver (CD4511, 74HC595) or one GPIO port
write changes all lines on the same clock; with skew, real transient patterns would
appear on the wire and the decoder would (correctly) report them, so there would be no
well-defined message. Stated in TASK.md.

## Unsure
- Whether to model skew or bounce: decided no (above).
- The hold range is an examiner choice; a static display could hold much longer. The
  receiver should not depend on the hold length anyway, which the corners cover 4x.
- Reply/ack: the protocol has none; nothing waits.
