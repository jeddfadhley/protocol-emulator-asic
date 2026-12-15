# Task: Wiegand receiver on Chronium (receive round)

**Protocol.** Wiegand reader interface (card/keypad reader to access controller).
Public spec: SIA AC-01-1996.10, "Access Control Standard Protocol for the 26-Bit
Wiegand Reader Interface" (Security Industry Association, https://www.securityindustry.org):
its signal description, timing table (Tpw, Tpi) and 26-bit format; overview at
https://en.wikipedia.org/wiki/Wiegand_interface. No network: the judge relies on the facts below.

**Your role.** The controller's receiver. Listen only: the chip must never drive a
signal pin. Wiegand has no reply line; the reader never waits for anything.

**Chip clock.** 5 MHz (one clock = 200 ns). Lowered from 50 MHz because at the slowest
legal pulse interval (20 ms) the ten frames take about 5.6 s.

**Pins.** DATA0 on ui_in[0], DATA1 on ui_in[1]. Both idle high (pulled up).
**Settings fixed for this test.** Active-low pulses; timing anywhere in the spec's range.

**One message.** One frame as a Python `str` of `'0'` and `'1'`, one character per bit,
in the order sent (first bit first), parity bits included; length 4 to 37. Example
(26-bit, facility 1, card 2): `'10000000100000000000000100'`. This test sends ten
frames: four 26-bit (H10301: even parity, 8-bit facility, 16-bit card, odd parity),
two 34-bit (parity, 16-bit facility, 16-bit card, parity), two 37-bit (H10304: parity,
16-bit facility, 19-bit card, parity), one 4-bit keypad burst (key 0-9, `*` = 10,
`#` = 11) and one 8-bit keypad burst (complement nibble, then key). Fields include
all-zero and all-ones values. Return every bit as sent (here the parity bits are part
of the message); do not check parity or interpret formats.
**Payload bits of one message:** its length (the number of bits in the frame).

**What the sender puts on the wire for one message.** Each bit is one low pulse: a 0
pulls DATA0 low, a 1 pulls DATA1 low; the other line stays high and the two lines are
never low together (SIA AC-01 signal description). Bits go first to last, MSB of each
field first, with no start, stop or length field: a frame ends when both lines stay
idle. Between frames both lines are high.

**Timing the sender may use.** (Tpw, Tpi: SIA AC-01 timing table.)
- Pulse width Tpw 20 to 100 us; pulse interval Tpi (falling edge to next falling edge
  within a frame) 200 us to 20 ms. Each frame has its own nominal Tpw and Tpi; each
  pulse varies by up to +-5 % from them, always inside these ranges.
- Between frames (last falling edge of one frame to first falling edge of the next,
  and after the last frame to the end of the signal): 40 to 60 ms of idle. The spec
  gives no value (real readers leave far more), so: idle for longer than 20 ms after
  a falling edge means the frame has ended.
- Idle before the first frame: 1 to 5 ms.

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
