# Task: TLC5620 DAC serial-interface receiver on Chronium (receive round)

**Protocol.** Serial interface of the TI TLC5620 quadruple 8-bit DAC. Public spec:
https://www.ti.com/lit/ds/symlink/tlc5620.pdf (data sheet SLAS081: principles of operation
"data interface", serial input decode table, range bit; timing requirements; recommended
operating conditions; timing figures "LOAD-controlled update (LDAC = low)" and the same "using
8-bit serial word"). You have no network; the facts below are the ones the judge relies on.

**Your role.** The DAC's serial port: a listener. Listen only: the chip must never drive a
signal pin. The interface has no reply of any kind; the sender never waits for anything.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** CLK on ui_in[0] (idles low); DATA on ui_in[1] (low at start and end, else holds its
last bit); LOAD on ui_in[2] (idles high); LDAC on ui_in[3], held low throughout.

**Settings fixed for this test.** LDAC tied low (LOAD-controlled update); DATA taken on CLK
falling edges, MSB first; CLK at most 1 MHz.

**One message.** One DAC word, a dict of three ints: `{"dac": 0-3, "rng": 0 or 1, "value":
0-255}`: dac = bits A1 A0 as a number (0 = DAC A ... 3 = DAC D, serial input decode table),
rng = the RNG bit (0: range 1 x REF, 1: 2 x REF), value = D7..D0. Example: `{"dac": 2,
"rng": 1, "value": 200}` is the bits 1 0 1 1 1 0 0 1 0 0 0. Return them in LOAD-pulse order.
**Payload bits of one message:** 11 (2 address + 1 range + 8 data).

**What the sender puts on the wire for one message** (data interface). With LOAD high, one bit
is presented on DATA per CLK pulse (CLK goes high, then low); the DAC takes DATA on each falling
edge of CLK. The word is A1, A0, RNG, D7 ... D0 in that order. Then LOAD is pulsed low; its
falling edge latches the word (the last 11 bits clocked in). Framing, chosen per message:
- 11 CLK pulses: exactly the 11 bits; or
- 16 CLK pulses (two 8-bit bytes, for 8-bit serial ports): 5 don't-care bits (any values),
  then the 11 bits, with a possible pause between the 8th and 9th pulse.
CLK stays low while LOAD is low and between messages.

**Timing the sender may use** (timing requirements; spec minimums rounded up to whole 20 ns
clocks). It varies per message, per cycle and per edge; the receiver must handle all of it.
- CLK at most 1 MHz: consecutive CLK falling edges, and consecutive rising edges, are >= 1.0 us
  apart, also across LOAD pulses. Within a message each cycle is 1.0 to 12 us (nominal 1 to
  10 us per message, each cycle stretched 0-20 %, as bit-banged senders do).
- CLK high >= 60 ns and low >= 60 ns (spec 50 ns): any duty, down to a 60 ns high or low.
- 16-pulse framing: an extra 0 to 10 us between the 8th and 9th falling edges.
- DATA changes >= 60 ns after a CLK falling edge and >= 60 ns before the next one (hold and
  setup, spec 50 ns), anywhere between, with CLK high or low.
- Last CLK falling edge to LOAD falling edge: 60 ns to 10 us (spec >= 50 ns).
- LOAD low: 260 ns to 2 us (spec >= 250 ns).
- LOAD rising edge to the next message's first CLK rising edge: 60 ns to 20 us.
- 20 to 40 us idle before the first message. The spec gives minimums only; the maximums are
  the examiner's choice of what real senders do.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the
signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench,
info)`. The signal starts 2,000 clocks after setup() returns and plays while receive() runs;
`info["clocks"]` is its length and `info["messages"]` how many messages it carries. receive()
returns the list of messages, in order, each exactly as "One message" defines, at most
2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the
messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the
chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN,
and may not write pin registers or pin configuration. The firmware does the receiving: finding
edges, recovering bits and timing, and assembling fields happen on the chip. The host only
collects words and splits or joins them into the message's fields (shifts, masks, byte order);
it may drop check fields. Decoding samples, durations or line codes on the host is "pass with
host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside
the limits above, plays it into the pins on the reference model at this clock and compares your
returned list with the messages sent: all right, in order, none missing, none extra. It then
reruns the same hand-in on the chip's RTL, where every host access goes over SPI and takes
about 220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO quickly
can pass on the model and lose data on the chip. You get one hand-in; there is no second.
