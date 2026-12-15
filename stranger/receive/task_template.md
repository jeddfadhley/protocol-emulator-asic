# Task: <protocol name> receiver on Chronium (receive round)

<!-- Examiner: fill every <...>. One page: at most 70 lines. Facts from the
public spec only, each with its section. No code, no waveform drawings of
decoder output, no names or texts from the sigrok decoder. -->

**Protocol.** <full name>. Public spec: <URL> (<document, version, sections used>).
You have no network; the facts below are the ones the judge relies on.

**Your role.** <the receiving side: receiver / listener / monitor>. Listen
only: the chip must never drive a signal pin, and the sender does not wait
for any reply.

**Chip clock.** <50 MHz> (one clock = 20 ns).

**Pins.** <signal> on <pin, e.g. ui_in[0]>; ... <idle level of each>

**Settings fixed for this test.** <nominal bit rate, mode, polarity, word size ...>

**One message.** <what receive() must return for each message: its Python
type and fields, value ranges> Example: `<example msg>`.
**Payload bits of one message:** <how counted, e.g. 8 x number of bytes>.

**What the sender puts on the wire for one message.** <framing, field
order, bit order, check fields, idle between messages, from the spec, with
sections>

**Timing the sender may use.** <every tolerance the signal varies within:
bit-rate range, duty, jitter, shortest and longest gap between messages,
each with its spec section. The receiver must work over all of it.>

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
