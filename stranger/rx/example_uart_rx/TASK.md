# Task: UART receiver on Chronium (receive round, the harness's example)

**Protocol.** Asynchronous serial (UART), 8N1. Public spec: TIA-232-F for
the levels; the frame format is the de-facto standard (one start bit, eight
data bits LSB first, one stop bit, idle high).
You have no network; the facts below are the ones the judge relies on.

**Your role.** The receiver. Listen only: the chip must never drive a
signal pin, and the sender does not wait for any reply.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** The sender's data line on ui_in[0]; idle high.

**Settings fixed for this test.** 115,200 baud nominal, 8 data bits, no
parity, one stop bit.

**One message.** One byte, an int 0-255. Example: `165`.
**Payload bits of one message:** 8.

**What the sender puts on the wire for one message.** A start bit (low,
one bit time), the eight data bits, least significant first (high = 1), a
stop bit (high, one bit time).

**Timing the sender may use.** Baud rate within +-2 % of 115,200, constant
within one signal. Each edge up to +-1 % of a bit time from its ideal
place. Between the stop bit and the next start bit: 0 to 3 bit times idle.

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
