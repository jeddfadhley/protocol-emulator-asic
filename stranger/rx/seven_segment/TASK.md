# Task: 7-segment display receiver on Chronium (receive round)

**Protocol.** Seven-segment display segment lines: one digit, segments a-g plus decimal
point dp, static drive. There is no formal standard; the public references are
https://en.wikipedia.org/wiki/Seven-segment_display ("Concept and visual structure":
segment labels a-g, dp; "Multiplexing") and the TI CD4511B datasheet (BCD-to-7-segment
latch/decoder/driver: "Description" and pin table, one active-high output per segment for
a common-cathode display, all outputs updated together from a latch). You have no
network; the facts below are the ones the judge relies on.

**Your role.** Monitor of the segment lines between a display driver and a common-cathode
digit. Listen only: the chip must never drive a signal pin. The protocol has no reply.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** a on ui_in[0], b on ui_in[1], c on ui_in[2], d on ui_in[3], e on ui_in[7],
f on uio[0], g on uio[1], dp on uio[2]. Every line idles low (digit blank). Other uio
pins are unused: leave them as inputs.

**Settings fixed for this test.** Common cathode: line high (1) = segment lit, low (0) =
dark. One digit, 8 lines, static (no digit-select lines, no multiplexing).

**One message.** One pattern shown on the digit, as an `int` 0..255: bit 0 = a, bit 1 = b,
bit 2 = c, bit 3 = d, bit 4 = e, bit 5 = f, bit 6 = g, bit 7 = dp; 1 = lit. The blank
pattern (0) is idle and never a message, so messages are 1..255. Any of the 255 patterns
may appear, not only ones that form a character. Example: "3" with decimal point is
`0xCF`; "1" is `0x06`. receive() returns a list of these ints, in order.
**Payload bits of one message:** 8 (7 segments + dp).

**What the sender puts on the wire.** The digit is blank (all lines low) before the
first message. Each message is one stretch of a constant non-blank pattern on the 8
lines. All lines that change, change on the same clock (latched driver outputs, CD4511B
latch; or one port write), so there are no in-between patterns. Between two messages the
sender either switches straight to the next pattern or first blanks the digit (all lines
low) for a short time; it always blanks between two equal messages. So a new message
starts at a change from one non-blank pattern to another, or at the end of a blank
period. After the last message the lines go low and stay low.

**Timing the sender may use.** No spec gives tolerances; these are the ranges of real
refresh/multiplexing drivers (Wikipedia "Multiplexing"; examiner's choice):
- each pattern is held 0.5 ms to 2 ms (25,000 to 100,000 clocks), drawn per message;
- a blank between messages, where used, lasts 1 us to 50 us (50 to 2,500 clocks);
  elsewhere there is no blank at all (direct switch);
- idle before the first message: 20 us to 100 us; after the last: at least 1 us blank;
- edges are clean: no bounce, no skew between lines. The test has 12 to 16 messages.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware;
the signal is idle until it returns; at most 2,000,000 clocks) and `async def
receive(bench, info)`. The signal starts 2,000 clocks after setup() returns and plays
while receive() runs; `info["clocks"]` is its length and `info["messages"]` how many
messages it carries. receive() returns the list of messages, in order, each exactly as
"One message" defines, at most 2,000,000 clocks after the signal ends. While receive()
runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4): the host may
read at most 4 W + 64 words from the chip (every read counts, status polls too) and write
at most W + 16; it may not read PIN_IN, and may not write pin registers or pin
configuration. The firmware does the receiving: finding edges, recovering bits and
timing, and assembling fields happen on the chip. The host only collects words and
splits or joins them into the message's fields (shifts, masks, byte order); it may drop
check fields. Decoding samples, durations or line codes on the host is "pass with host
help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing
inside the limits above, plays it into the pins on the reference model at this clock and
compares your returned list with the messages sent: all right, in order, none missing,
none extra. It then reruns the same hand-in on the chip's RTL, where every host access
goes over SPI and takes about 220 clocks (1 to 3 on the model): firmware that needs the
host to empty a FIFO quickly can pass on the model and lose data on the chip. You get
one hand-in; there is no second.
