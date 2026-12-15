# Task: Morse code receiver on Chronium (receive round)

**Protocol.** International Morse code, keyed on/off (already demodulated: one logic line). Public spec:
https://www.itu.int/rec/R-REC-M.1677 (Recommendation ITU-R M.1677-1, 10/2009, Part I: 1.1.1-1.1.3 signs, 2 spacing).
You have no network; the facts below are the ones the judge relies on.

**Your role.** Receiver (listener). Listen only: the chip must never drive a signal pin; Morse has no reply.

**Chip clock.** 500 kHz (one clock = 2 us). Lowered from 50 MHz because one Morse transmission at the
standard speed lasts about 45-54 s, which cannot fit the test's 40,000,000-clock limit at 1 MHz or above.

**Pins.** Keyed line on ui_in[0]: 1 = key down (tone on, a mark), 0 = key up (a space). Idle 0.

**Settings fixed for this test.** Nominal speed 20 words per minute by the PARIS standard (50 units per
word): nominal unit 60 ms = 30,000 clocks. Active high.

**One message.** One word: a Python `str` of 1 to 12 characters, each one of the 52 characters of
M.1677-1 1.1.1-1.1.3, written as `A`-`Z`, `É` (U+00C9, 1.1.1 "accented e"), `0`-`9` and
`. , : ? ' - / ( ) " = + @` (apostrophe U+0027, quotation mark U+0022). Example: `"K796A5\""`.
Across one test the ten words use each of the 52 characters exactly once (ten messages).
**Payload bits of one message:** 6 x number of characters (one of 52 characters each).

**What the sender puts on the wire.** One transmission (M.1677-1 Part I):
- the starting signal `-.-.-` (1.1.3, "to precede every transmission"), then a word space;
- the ten messages, in order, one word each, separated by word spaces;
- the end-of-work signal `...-.-` (1.1.3), then at least a word space of idle.
The starting and end-of-work signals are not messages: do not return them. Codes (1.1, `.` dot, `-` dash):
A .- B -... C -.-. D -.. E . É ..-.. F ..-. G --. H .... I .. J .--- K -.- L .-.. M -- N -. O ---
P .--. Q --.- R .-. S ... T - U ..- V ...- W .-- X -..- Y -.-- Z --..
1 .---- 2 ..--- 3 ...-- 4 ....- 5 ..... 6 -.... 7 --... 8 ---.. 9 ----. 0 -----
`.` .-.-.- `,` --..-- `:` ---... `?` ..--.. `'` .----. `-` -....- `/` -..-. `(` -.--. `)` -.--.-
`"` .-..-. `=` -...- `+` .-.-. `@` .--.-.
Spacing (section 2), in units: dot mark 1, dash mark 3, space inside a letter 1, between letters 3,
between words 7. There is no other gap between messages: a message ends at a word space.

**Timing the sender may use.** The spec fixes only the ratios above; these are the variations of real
senders (keyer or hand key) that the signal uses, and your receiver must work over all of them:
- speed 19 to 21 WPM (unit 57.1 ms to 63.2 ms, 28,571 to 31,579 clocks), fixed for the transmission;
- weighting: every mark longer and every space shorter by the same w, |w| <= 0.1 unit;
- jitter: each mark and each space then independently scaled by (1 + j), |j| <= 5 %;
- idle before the starting signal: at least 3,000 clocks (2,000 lead + 1,000) plus 0 to 7 units.
Worst cases, in nominal 60 ms units: dot 0.81-1.22, dash 2.62-3.43, space in a letter 0.81-1.22,
between letters 2.62-3.43, between words 6.24-7.85.

**Host.** Your handin.py defines `async def setup(bench)` (load and start
the firmware; the signal is idle until it returns; at most 2,000,000 clocks)
and `async def receive(bench, info)`. The signal starts 2,000 clocks after
setup() returns and plays while receive() runs; `info["clocks"]` is its
length and `info["messages"]` how many messages it carries. receive()
returns the list of messages, in order, each exactly as "One message"
defines, at most 2,000,000 clocks after the signal ends. While receive()
runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4):
the host may read at most 4 W + 64 words from the chip (every read counts,
status polls too) and write at most W + 16; it may not read PIN_IN, and
may not write pin registers or pin configuration. The firmware does the
receiving: finding edges, recovering bits and timing, and assembling
fields happen on the chip. The host only collects words and splits or
joins them into the message's fields (shifts, masks, byte order); it may
drop check fields. Decoding samples, durations or line codes on the host
is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's
signal with timing inside the limits above, plays it into the pins on the
reference model at this clock and compares your returned list with the
messages sent: all right, in order, none missing, none extra. It then
reruns the same hand-in on the chip's RTL, where every host access goes
over SPI and takes about 220 clocks (1 to 3 on the model): firmware that
needs the host to empty a FIFO quickly can pass on the model and lose data
on the chip. You get one hand-in; there is no second.
