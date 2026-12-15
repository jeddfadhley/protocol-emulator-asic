# Task: Sony SIRC infrared remote receiver on Chronium (receive round)

**Protocol.** Sony SIRC (Serial Infra-Red Control), the Sony IR remote protocol. Public spec:
https://www.sbprojects.net/knowledge/ir/sirc.php (SB-Projects "Sony SIRC Protocol": Features,
Modulation, Protocol, the 12/15/20-bit versions, repeat). You have no network; the facts below
are the ones the judge relies on.

**Your role.** Receiver, behind an IR receiver module (40 kHz demodulator). Listen only: the
chip must never drive a signal pin; the sender does not wait for any reply (SIRC has none).

**Chip clock.** 50 MHz (one clock = 20 ns). **Pins.** The demodulated IR line on ui_in[0]. Idle HIGH (no carrier). It is LOW while the
40 kHz carrier burst is on (a "mark") and HIGH between bursts (a "space"); the module removes
the carrier, so you never see 40 kHz.

**Settings fixed for this test.** Unit time T = 600 us nominal; start mark 4T; a mark of 2T
is a 1, a mark of T is a 0; every mark is followed by a space of T (Modulation, Protocol).
All three frame lengths occur: 12, 15 and 20 bits.

**One message** = one frame, a dict: `{"bits": 12, "command": c, "address": a}` (c 0..127,
a 0..31), `{"bits": 15, "command": c, "address": a}` (c 0..127, a 0..255), or
`{"bits": 20, "command": c, "address": a, "extended": e}` (c 0..127, a 0..31, e 0..255).
No "extended" key in 12-/15-bit frames. Example: `{"bits": 20, "command": 46, "address": 9, "extended": 131}`.
Every frame on the wire is one message, even when it repeats the previous one (a held key
sends the same frame again): report each frame, in order.
**Payload bits of one message:** its data bits, i.e. "bits" (12, 15 or 20).

**What the sender puts on the wire for one message** (Protocol; 12/15/20-bit versions).
A start mark of 4T, a space of T, then the data bits, each a mark (2T for 1, T for 0)
followed by a space of T. Data bits in order: the 7-bit command, least significant bit
first; then the address, LSB first (5 bits in the 12-bit version, 8 bits in the 15-bit
version); in the 20-bit version, after the 5-bit address, an 8-bit extended field, LSB
first. There is no stop bit, length field or check field: the frame ends with the space
after its last mark, and the line stays idle until the next start mark. The receiver learns
the frame length (12, 15 or 20) by counting the bits.

**Timing the sender may use.** The spec gives T = 0.6 ms and no tolerance; this test uses
what real remotes and IR receiver modules do:
- T is 570 to 630 us (600 us +-5 %), drawn anew for each frame, constant within it.
- Each mark, as it appears on the pin, may be up to 60 us longer or shorter than nominal
  (4T, 2T or T), the space after it shorter or longer to match; this includes up to +-12 us
  of jitter on every edge (demodulator delay, carrier-cycle granularity). At the extremes a
  0 mark is 510-690 us, a 1 mark 1080-1320 us, a space 510-690 us, a start mark 2220-2580 us.
- Frames are sent every 45 ms, start to start (spec: repeat period), i.e. 75 T: 42.75 to
  47.25 ms. So the idle gap after a frame's last mark is at least about 5.7 ms, while no
  space inside a frame exceeds 690 us.
- The line is idle (high) when the signal starts; the first start mark begins 0.1 to 2.1 ms
  later. After the last frame the line stays idle.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the
signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench,
info)`. The signal starts 2,000 clocks after setup() returns and plays while receive() runs;
`info["clocks"]` is its length and `info["messages"]` how many messages it carries.
receive() returns the list of messages, in order, each exactly as "One message" defines, at
most 2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the
messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the
chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN,
and may not write pin registers or pin configuration. The firmware does the receiving:
finding edges, recovering bits and timing, and assembling fields happen on the chip. The
host only collects words and splits or joins them into the message's fields (shifts, masks,
byte order); it may drop check fields. Decoding samples, durations or line codes on the host
is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing
inside the limits above, plays it into the pins on the reference model at this clock and
compares your returned list with the messages sent: all right, in order, none missing, none
extra. It then reruns the same hand-in on the chip's RTL, where every host access goes over
SPI and takes about 220 clocks (1 to 3 on the model): firmware that needs the host to empty
a FIFO quickly can pass on the model and lose data on the chip. You get one hand-in; there
is no second.
