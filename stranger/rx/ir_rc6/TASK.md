# Task: RC-6 (mode 0) infrared remote receiver on Chronium (receive round)

**Protocol.** Philips RC-6 infrared remote control protocol, mode 0 (RC6-0-16).
Public spec: https://www.sbprojects.net/knowledge/ir/rc6.php (SB-Projects "Philips
RC-6 Protocol": Modulation, Protocol, Leader, Trailer bit, Mode 0, Signal free time;
it summarises the Philips RC-6 specification). Also Wikipedia "RC-6".
You have no network; the facts below are the ones the judge relies on.

**Your role.** Receiver: you see what an IR receiver module outputs. Listen only:
the chip must never drive a signal pin. RC-6 has no reply, acknowledge or handshake.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** The demodulated IR line on ui_in[0]. Active low: idle high; low while the
sender's 36 kHz carrier is on (a "mark"), high otherwise (a "space").

**Settings fixed for this test.** Carrier 36 kHz (already removed: you see only the
envelope). Time unit t = 16 carrier periods = 444.44 us nominal (22,222 clocks).
Mode 0 only (mode bits 000), 8-bit address, 8-bit command.

**One message.** One received frame, a dict of three ints:
`{"toggle": 0 or 1, "address": 0-255, "command": 0-255}`.
Example: `{"toggle": 1, "address": 4, "command": 12}`. Repeated frames of a held key
are separate messages (same toggle): return every frame, in order.
**Payload bits of one message:** 17 (1 toggle + 8 address + 8 command).

**What the sender puts on the wire for one frame** (SB-Projects, Protocol / Mode 0):
(1) leader: mark 6t, space 2t; (2) start bit, always 1; (3) mode field, 3 bits, MSB
first: 000; (4) trailer bit = toggle bit, double length; it flips on each new key
press and stays the same while a key is held; (5) address (control) field, 8 bits,
MSB first; (6) command (information) field, 8 bits, MSB first; (7) signal-free time
of at least 6t. Bit coding (Manchester, RC-6 sense, opposite to RC-5): a 1 is mark
then space, a 0 is space then mark, each half t (2t for the trailer bit). Equal
adjacent halves merge, so inside a frame marks and spaces last 1t, 2t or 3t. A frame
is 52t (about 23.1 ms). There is no checksum.

**Timing the sender may use.** The spec gives nominal times only; the test uses the
tolerance of real senders and receiver modules, all combined:
- Sender time base (carrier and t), per frame: +-3 % of nominal (t = 431 to 458 us).
- Receiver-module mark stretch, per frame: every mark ends 0 to 3 carrier periods
  (0 to 86 us) late, shortening the following space by the same amount.
- Edge jitter: each edge independently +-0.5 carrier period (+-14 us).
- Signal-free time between frames, from the end of the last mark to the next leader:
  7.0 to 14.0 ms (spec minimum 6t = 2.67 ms; this test never goes below 7.0 ms; real
  held-key repeats are 106.7 ms = 240t start to start). The line is idle for at least
  1,000 clocks before the first frame and stays idle after the last.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the
firmware; the signal is idle until it returns; at most 2,000,000 clocks) and `async
def receive(bench, info)`. The signal starts 2,000 clocks after setup() returns and
plays while receive() runs; `info["clocks"]` is its length and `info["messages"]` how
many messages it carries. receive() returns the list of messages, in order, each
exactly as "One message" defines, at most 2,000,000 clocks after the signal ends.
While receive() runs, with W = the sum over the messages of (ceil(payload bits / 8)
+ 4): the host may read at most 4 W + 64 words from the chip (every read counts,
status polls too) and write at most W + 16; it may not read PIN_IN, and may not
write pin registers or pin configuration. The firmware does the receiving: finding
edges, recovering bits and timing, and assembling fields happen on the chip. The
host only collects words and splits or joins them into the message's fields
(shifts, masks, byte order); it may drop check fields. Decoding samples, durations
or line codes on the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with
timing inside the limits above, plays it into the pins on the reference model at
this clock and compares your returned list with the messages sent: all right, in
order, none missing, none extra. It then reruns the same hand-in on the chip's RTL,
where every host access goes over SPI and takes about 220 clocks (1 to 3 on the
model): firmware that needs the host to empty a FIFO quickly can pass on the model
and lose data on the chip. You get one hand-in; there is no second.
