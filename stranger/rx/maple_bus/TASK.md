# Task: SEGA Maple bus receiver on Chronium (receive round)

**Protocol.** SEGA Dreamcast Maple bus. Public spec: Marcus Comstedt, http://mc.pp.se/dc/maplebus.html
(frame format, header word, checksum) and http://mc.pp.se/dc/maplewire.html (lines, start/end
patterns, bit phases, byte order). You have no network; the facts below are the ones the judge relies on.

**Your role.** Bus monitor. Listen only: the chip must never drive a signal pin, and the sender does
not wait for any reply. Maple has no acknowledge bit; a reply is just another frame. The signal is a
sequence of frames as a monitor on the bus sees them (commands and replies have the same format).

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** SDCKA on ui_in[0], SDCKB on ui_in[1]. Both idle high (pulled up).

**Settings fixed for this test.** Normal frames only (start pattern with 4 SDCKB pulses; no CRC,
occupancy or reset patterns). Nominal 2 Mbit/s; senders vary (see Timing).

**One message.** A dict `{"command": c, "recipient": r, "sender": s, "data": [w0, w1, ...]}`: c, r, s
are ints 0-255 (any value may occur); `data` is a list of 0 to 255 ints, each a 32-bit word, in wire
order. The length byte is `len(data)`; the checksum is not part of the message.
Example: `{"command": 3, "recipient": 0, "sender": 32, "data": [0x12345678]}`.
**Payload bits of one message:** 32 (header word) + 32 x len(data).

**What the sender puts on the wire for one frame** (maplebus.html frame format; maplewire.html):
- Header word (command<<24 | recipient<<16 | sender<<8 | length), the data words, 1 checksum byte.
  Each word goes least significant byte first, each byte most significant bit first (so the first
  bytes are length, sender, recipient, command). Checksum = XOR of all preceding bytes.
- Start: SDCKA falls (SDCKB high); SDCKB goes low and high 4 times; SDCKA rises (SDCKB high).
- Bits: the lines take turns. Frame bits 0, 2, 4, ...: SDCKA is clock, SDCKB carries the bit; bits
  1, 3, 5, ...: SDCKB is clock, SDCKA carries the bit. The bit is the data line's level at the clock
  line's falling edge. A hold time after each fall, the line that fell takes the next bit's level and
  the other line goes high, ready to be the next clock. No other falls occur in a frame, except that
  SDCKB may fall (first bit 0) between the start pattern and the first SDCKA fall.
- End, after the checksum's last bit (an SDCKB fall): SDCKB stays low, SDCKA goes high, SDCKA falls
  and rises twice, then SDCKB rises. Between frames both lines are high.

**Timing the sender may use** (maplewire.html gives ~2 Mbit/s and no tolerance; these limits are
what real senders do, chosen for this test):
- Bit time (clock fall to next clock fall, either line): 480 to 1000 ns (24-50 clocks). Each frame
  has its own nominal bit time in that range; single bits vary up to ±10 % from it (within range).
- Hold: lines change 25-50 % of the bit time after a clock fall (shortest level 120 ns = 6 clocks).
- Start/end pattern: each low and high level lasts half a bit time (240-500 ns).
- Idle between frames (SDCKB rise to next SDCKA fall): 2 µs to 200 µs.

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
