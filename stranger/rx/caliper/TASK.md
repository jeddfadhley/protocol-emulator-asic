# Task: digital caliper (24-bit) receiver on Chronium (receive round)

**Protocol.** Serial data output of cheap generic ("Chinese") digital calipers,
24-bit format. Public descriptions: http://www.shumatech.com/support/chinese_scales.htm
(Chinese scales: data port, clock/data signals, frame timing) and
https://www.instructables.com/id/Reading-Digital-Callipers-with-an-Arduino-USB/
(24-bit format: bit layout, sign and inch bits). No formal standard exists; where
the sources give no tolerance, the ranges below are those real calipers show.
You have no network; the facts below are the ones the judge relies on.

**Your role.** Receiver (the PC/microcontroller side of the caliper port). Listen
only: the chip must never drive a signal pin. The caliper has no reply of any kind.

**Chip clock.** 50 MHz (one clock = 20 ns). 6 messages per test (one frame per 100-150 ms).

**Pins.** CLK on ui_in[0], DATA on ui_in[1], as seen behind the usual inverting
transistor level shifter: both idle low. **Settings.** 24-bit format, normal output rate.

**One message.** A dict `{"value": v, "negative": s, "inch": u}`: `v` int 0..65535
(the 16-bit count), `s` and `u` bools (True/False). Units: mm frames count
0.01 mm, inch frames count 0.0005 in (shown value = v/100 mm or v/2000 in, minus if
`s`). A zero may come in either unit; any value 0..65535 may occur.
Example: `{"value": 12345, "negative": True, "inch": False}` (-123.45 mm).
**Payload bits of one message:** 18 (16 value bits + sign bit + unit bit).

**What the sender puts on the wire for one message** (instructables, "the
protocol"; shumatech, "signals"). One frame = 24 CLK pulses, one bit each. A bit is
the DATA level at the CLK rising edge (DATA high = 1). DATA changes only while
CLK is low; it is stable at every rising edge. Bits go out least significant
first: bits 0-15 = `v` (bit 0 first), bit 20 = sign (1 = negative), bit 23 =
unit (1 = inch, 0 = mm); bits 16-19, 21, 22 are sent as 0. There is no start
bit, preamble, parity or checksum: a frame is recognised only by the long idle
before it. After the 24th pulse CLK stays low and DATA returns low. Each frame is one message.

**Timing the sender may use** (oscillator-derived; real calipers spread ~±25 %):
- CLK period 10-16 us, per frame (constant within it but for jitter); high 25-50 %.
- DATA changes 10-50 % of the CLK low time after the falling edge (so it is
  set up at least ~3.5 us before the rising edge). Edge jitter up to ±0.2 us.
- Frame start to next frame start: 100-150 ms (the idle between frames is
  therefore at least ~99.6 ms; the gap between pulses inside a frame is never
  more than 16.2 us).
- Before the first frame the lines are idle for 20 us to 1 ms (after the
  2,000-clock lead described below).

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
