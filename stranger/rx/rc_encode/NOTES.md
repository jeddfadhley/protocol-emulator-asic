# rc_encode receive round: examiner's notes

## Sources
- EV1527 OTP encoder datasheet (Silvan Chip Electronics): "Code word"
  (preamble/sync + C0..C19 + D0..D3), "Code bits" (0 = short high/long low,
  1 = long high/short low, 1:3 ratio; sync = 1 unit high, 31 units low),
  "Oscillator" (bit unit set by an external resistor Rosc, so an RC tolerance).
  Working from memory: I had no network, so I could not check the exact URL or
  section titles. The URL in TASK.md is a datasheet search page, not a fixed PDF.
- Common practice for real senders: 350 us nominal unit (the usual 433 MHz fob
  setting; the same value that common open-source receivers use as their
  "protocol 1" default).
- The sigrok decoder was used only to choose options and to prove the signal.

## Settings
- Line coding `xx1527`, remote `none`. The decoder offers this and PT2262-style
  tri-state coding. I chose EV1527 because it is the most common encoder in
  today's 433 MHz remotes, and its 24 binary bits make a clean message.
  With `xx1527`, the decoder forces its 1527 model on.
- Pin: data on ui_in[0] (bit 16), idle low, active high (encoder DOUT, which
  keys the transmitter).
- Clock 50 MHz. The longest signal is the slow corner: 10 words, T = 400 us,
  4 ms extra gaps, 27.45 M clocks. That fits in 40 M, so the clock was not lowered.
- N = 10 messages: the template asks for about 8 to 16, and each word takes
  1.9 to 2.6 M clocks, so I kept the count near the bottom of that range.

## Annotation class
`code-word-addr` ("Address 0x.. .. .."). It carries 20 of the 24 bits; the
bit classes are split per value, and `code-word-data` carries only 4 bits.
I checked the data bits separately once with `code-word-data` (.tmp/chk.py):
they matched for random timing and both corners, with no undecodable bits.

## Message
`{"address": 0..0xFFFFF, "data": 0..15}`. Bit i is the i-th bit sent in its
field (C0 and D0 go first; that is the datasheet's order and also how the decoder
weighs them). Payload is 24 bits, so W = 7 words per message.
Each seed includes two extreme addresses (from 0, 0xFFFFF, 0x55555, 0xAAAAA,
1, 0x80000) and extreme data (0, 0xF, single bits, alternating patterns).
About 20 % of words repeat the previous one, like a held key. One pair has the
same address with different data (one fob, two keys). The rest are random.
Data 0 is included even though a real fob sends it only if wired that way;
it is a legal code word on the wire.

## Framing decision (unsure point)
The datasheet draws a word as preamble (sync) first, then data. The encoder
sends words back to back, so the stream is ... sync, word, sync, word ...
The decoder starts counting at the first edge and needs an edge after the 24th bit,
so it can only read a stream that starts with data and puts a sync after each word.
A monitor sees exactly that when it joins a running transmission, and
a 1-bit at the end would otherwise have no closing edge. So I decided: no leading
sync, and every word is followed by its sync pulse (1 T high, 31 T low). TASK.md
says this plainly. No reply exists in this protocol.

## Timing parameters (random: drawn per word / per edge; corners held)
| parameter | range | why | fast | slow |
|---|---|---|---|---|
| bit unit T (per word) | 300 to 400 us | RC oscillator: Rosc, VDD and temperature move the unit. The datasheet gives no single tolerance, and real 350 us fobs vary by about +-10 to 15 %. I chose +-14 %, which keeps short (<=1.1 T) and long (>=2.9 T) pulses apart at any T. | 300 | 400 |
| high-pulse width distortion (per word) | +-0.05 T | output stage or slicer asymmetry seen on real lines; the bit period is unchanged | -0.05 T | +0.05 T |
| edge jitter (per edge) | +-0.5 us | sender output timing noise | rise late, fall early (highs shortest) | the opposite |
| extra idle after sync low | 0 (50 %) or 0 to 4 ms | key held means back to back (spec minimum is the 31 T sync low); a new press adds idle. Capped at 4 ms so the test does not pad | 0 | 4 ms |
| lead idle | 1,000 to 50,000 clocks | anything; at least 1,000 for the judge | 1,000 | 50,000 |

T varies per word as if each word came from a different fob. This is harder
than one fob, but within the stated range. Ratios at the corners: the
worst bit is 1.05 T against 2.95 T, about 2.8, well inside the decoder's 1.5 to 5
window. The sync low is 31 T, much longer than the decoder's 8 T skip.

## Selftest
`python3 stranger/kit/selftest.py stranger/rc_encode/hidden.py` reports SELFTEST OK.
