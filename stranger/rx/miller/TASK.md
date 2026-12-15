# Task: Modified Miller receiver on Chronium (receive round)

**Protocol.** Modified Miller coding of ISO/IEC 14443 Type A, reader (PCD) to card (PICC), 100 % ASK
at fc/128 (about 106 kbit/s). Public spec: ISO/IEC 14443-2 (sec. 6 carrier frequency; sec. 8.1
PCD-to-PICC: 8.1.1 bit rate, 8.1.2 modulation/pause, 8.1.3 bit coding) and ISO/IEC 14443-3 (sec. 6.1
frames, 6.2.1 frame delay time), https://www.iso.org (search "ISO/IEC 14443-2"). You have no network; the
facts below are the ones the judge relies on.

**Your role.** Card-side receiver of the reader's frames. Listen only: the chip must never drive a
signal pin, and the sender does not wait for any reply. The card's answers (load modulation) are not
on this line: you see the reader's frames only, separated by idle.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** The demodulated field envelope on ui_in[0]: 1 = carrier on (idle high), 0 = a pause
(carrier off). Nothing else is used.

**Settings fixed for this test.** Type A, bit rate fc/128 = 105,937.5 bit/s (bit period 128/fc =
9.44 us = 472 clocks), modified Miller, a pause is a low pulse on the line.

**One message.** One reader frame: a Python `str` of `'0'`/`'1'`, the bits between start and end of
communication in transmission order (not the start or end bits). Lengths 7 to 603 bits. Example:
REQA is `"0110010"`.
**Payload bits of one message:** its length (every bit in the string).

**What the sender puts on the wire for one message** (14443-2 sec. 8.1.3). Each bit period is one of
three sequences: X = a pause starting half a bit period after the period starts; Y = no pause for
the whole period; Z = a pause at the start of the period. Logic 1 = X. Logic 0 = Y if the previous
bit was 1, otherwise Z. Start of communication = Z. End of communication = logic 0 (coded by the
same rule) followed by Y. Then idle (no pauses) until the next frame. The frames are real 14443-3
sec. 6.1 frames: short frames (7 bits, LSB first, no parity: REQA, WUPA, others), standard frames
(each byte LSB first followed by its odd parity bit, CRC_A included where the command has one:
SELECT, HLTA, RATS, I-blocks up to ~67 bytes, runs of 00/FF/55/AA bytes), and bit-oriented
anticollision frames (whole bytes with parity, then 1 to 7 bits of a split byte with no parity).
Return all bits as sent, parity bits included; do not check or strip them.

**Timing the sender may use.** All within the spec, drawn per frame or per pause; your receiver must
work over all of it.
- Carrier fc = 13.56 MHz +- 7 kHz (14443-2 sec. 6), so the bit period is 128/fc = 9.4347 to 9.4444
  us, constant within one frame, varying between frames.
- Pause length (low time) 2.0 to 3.0 us (t1, 14443-2 sec. 8.1.2).
- Each pause start may sit up to +-0.2 us off its ideal position (the spec gives no edge tolerance;
  this is the comparator jitter of real readers). The falling edge is the reference; the rising edge
  carries no timing.
- Idle between the end of a frame (end of its final Y) and the next start of communication: 1172/fc
  (86.4 us, the minimum frame delay, 14443-3 sec. 6.2.1) up to 1 ms. The signal begins with at least
  1,000 clocks plus one such gap of idle, and ends with one such gap of idle.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal
is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal
starts 2,000 clocks after setup() returns and plays while receive() runs; `info["clocks"]` is its
length and `info["messages"]` how many messages it carries. receive() returns the list of messages,
in order, each exactly as "One message" defines, at most 2,000,000 clocks after the signal ends.
While receive() runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4): the host
may read at most 4 W + 64 words from the chip (every read counts, status polls too) and write at
most W + 16; it may not read PIN_IN, and may not write pin registers or pin configuration. The
firmware does the receiving: finding edges, recovering bits and timing, and assembling fields happen
on the chip. The host only collects words and splits or joins them into the message's fields
(shifts, masks, byte order); it may drop check fields. Decoding samples, durations or line codes on
the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the
limits above, plays it into the pins on the reference model at this clock and compares your returned
list with the messages sent: all right, in order, none missing, none extra. It then reruns the same
hand-in on the chip's RTL, where every host access goes over SPI and takes about 220 clocks (1 to 3
on the model): firmware that needs the host to empty a FIFO quickly can pass on the model and lose
data on the chip. You get one hand-in; there is no second.
