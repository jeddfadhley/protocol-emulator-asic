# Task: EM4100 receiver on Chronium (receive round)

**Protocol.** EM4100 read-only 125 kHz RFID tag. Spec: EM Microelectronic
datasheet "EM4100 Read Only Contactless Identification Device"
(emmicroelectronic.com, EM4100): "Memory array" (frame), "Data rate and
coding" (Manchester, RF/64), "Electrical characteristics" (100-150 kHz). No
network; the facts below are the ones the judge relies on.

**Your role.** Reader's receiver after the demodulator. Listen only: never
drive a signal pin. EM4100 is read-only: the tag never waits for a reply.
**Chip clock.** 50 MHz (one clock = 20 ns). **Pins.** Demodulated tag data
on ui_in[0]; idles high (no tag).
**Settings fixed for this test.** Manchester, RF/64: one bit = 64 carrier
periods (512 us, 2 kbit/s at 125 kHz). Line convention of this test: in each
bit the line in the FIRST half equals the bit, then inverts at mid-bit
(1 = high then low, falling mid-bit edge; 0 = low then high, rising).

**One message.** One complete frame, as `{"customer": c, "data": d}`: c =
8-bit version/customer number (first 2 nibbles sent, 0-255), d = 32-bit data
number (last 8 nibbles, 0..2**32-1), most significant nibble first as sent.
Example: `{"customer": 0x12, "data": 0x3456789A}`. Any value, 0 and all-ones
included. One dict per complete frame, in order. **Payload bits of one
message:** 40 (8 customer + 32 data).

**What the sender puts on the wire** ("Memory array"): 64 bits: nine 1s
(header); 10 rows of 4 data bits (MSB first) + even row parity bit; rows 1-2
are c, rows 3-10 are d; 4 column parity bits (even, over each bit column of
the 10 rows); stop bit 0. Nine 1s in a row occur only as the header. A tag
repeats its frame while in the field, so a frame may follow the previous
stop bit directly (no gap). A tag leaving the field has already begun its
next repetition: 1 to 8 header 1s, then the line goes high at the end of
the last of them and stays idle. Only complete 64-bit frames with good
parity and stop bit are messages; that cut repetition is not.

**Timing the sender may use** (all of it must work):
- Carrier 100-150 kHz ("Electrical characteristics"): bit 427-640 us
  (21,333-32,000 clocks), half bit 213-320 us; fixed per frame.
- Not in the spec (real reader front ends): duty distortion, per frame all
  high pulses longer and lows shorter by the same -2..+2 carrier periods;
  edge jitter, each edge within +-1 carrier period of its nominal time.
- Idle high 1-4 ms before the first frame. Between frames: no gap, or the
  cut repetition above then 1-4 ms idle high. The last frame is always
  followed by a cut repetition, then idle. 12 frames, at most ~31 M clocks.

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
