# dsi receive round: examiner's notes

## Sources
DSI (Digital Serial Interface) is Tridonic's proprietary lighting control
protocol. It came before DALI and has no open standard. I had no network, so
these facts come from what I know of Tridonic's DSI documentation, with
DALI (IEC 62386-101, physical layer: bit timing, stop condition, settling
time) used wherever DSI gives no figure:
- one-way, controller to ballasts; no backward frame and no reply;
- biphase (Manchester) coding; forward frame = start bit + 8 data bits
  (the level) + stop, the line idles high (bus voltage present);
- 1200 baud in half-bits, i.e. 600 bit/s, TE = 833.3 us (twice DALI's 416.7 us).
The sigrok decoder agrees: it hardcodes a bit time of 1666.7 us and only
decodes a 9-bit frame (start + 8) into data.

## Settings
- Channel `dsi` -> bit 16 (ui_in[0]).
- Option polarity = `active-low`. It is the decoder's only setting that is
  consistent with a line idling high: its initial idle level is high, and the
  stop condition (two high halves) equals the idle level. With `active-high`
  the decoder takes the line as idling low after the first frame. I chose
  `active-low` because the real bus idles high (powered) and the sender pulls it low.
- Wire coding that results (the decoder takes a bit's value as the level of
  its second half): 1 = low then high, 0 = high then low (IEEE 802.3-style
  Manchester); the start bit is a 0, so its first half has the idle level
  and the first falling edge is mid-start-bit. DALI's start bit is a 1 with
  the opposite convention; the decoder is the referee for the wire format,
  so the sheet states the wire levels explicitly rather than "like DALI".
- Annotation class `raw`: it shows the start bit and the whole data byte in
  hex. `level` shows the level as a floored percentage, which loses
  information; `bit` shows single bits. Expected texts per frame:
  start bit text, then the data byte text.
- 17-bit frames: the decoder makes no data annotation for them, and DSI has
  only 8-bit frames, so none are sent.

## Messages
9 frames (a message = int 0..255, payload 8 bits): always 0x00 and 0xFF,
one of 0x55/0xAA, one of 0x01/0x80, one of 0x7F/0xFE (alternating bits,
single bit at either end, long runs), and 4 random values; shuffled. That
covers all edge patterns: long runs of one value (an edge every TE) and
alternating bits (2 TE without an edge). The test uses 9 frames, not 12,
because each DSI frame takes ~40 ms (2M clocks). 9 frames is 14-19M clocks,
well under 40M, so 50 MHz is kept.

## Timing (TE nominal = 41,666.7 clocks)
| parameter | random draw | fast | slow | basis |
|---|---|---|---|---|
| frame half-bit rate | uniform 0.92..1.08 TE per frame | 0.9 TE | 1.1 TE | IEC 62386-101 transmitter half-bit ±10 % (DSI gives none) |
| per-half-bit variation | ±2 % TE each, clamped to 0.9..1.1 TE | none | none | same ±10 % bound; jitter of a real sender |
| idle after a frame (end of last data bit to next start) | uniform 22..30 TE | 22 TE | 30 TE | 22 TE = DALI minimum settling time between forward frames; max is my choice |
| lead idle | 2,000 clocks fixed | same | same | not a protocol parameter |
The 4 TE stop condition is part of the idle gap. The maximum gap (30 TE,
25 ms) has no spec basis. DSI controllers repeat the level frame regularly,
and a short maximum keeps the signal short ("do not pad"). Edge times are
kept as exact fractions and rounded to the nearest clock.

Decoder margin (checked by reading pd.py): it counts a half-bit for each
edge, or adds one after 1.5 TE without an edge. It therefore accepts half-bits
from about 0.75 to 1.25 TE, and the ±10 % range lies inside that.

## Unsure
- The exact DSI figures (tolerance, settling time, the start bit convention)
  are not openly published. I took the timing from DALI and the bit
  convention from what the decoder accepts; the sheet states both
  plainly so the receiver does not depend on either source.
- DSI only has an 8-bit level frame, so messages don't vary in length.
