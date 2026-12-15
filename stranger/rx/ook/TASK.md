# Task: OOK (Oregon Scientific v3.0 sensor) receiver on Chronium (receive round)

**Protocol.** On-off keyed (OOK) 433.92 MHz weather-sensor link, Oregon Scientific protocol version 3.0,
Manchester coded. Public spec: "Oregon Scientific RF Protocol Description",
http://wmrx00.sourceforge.net/Arduino/OregonScientific-RF-Protocols.pdf (sections "Version 3.0 Protocol",
"Version 2.1 Protocol" for the Manchester polarity, "Message Formats"). You have no network; the facts below
are the ones the judge relies on.

**Your role.** Receiver (the base station's decoder after the RF demodulator). Listen only: the chip must
never drive a signal pin. A sensor never waits for or gets any reply; the signal is the sensor alone.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** Demodulated data on ui_in[0]: high = carrier on, low = carrier off. Idle low.

**Settings fixed for this test.** 1024 bit/s nominal, Manchester, no bit doubling (v3.0), preamble 24 bits,
sync nibble, nibbles LSB first.

**One message.** A dict with exactly these keys, all ints: `{"id": 0-65535, "channel": 0-15, "rolling":
0-255, "flags": 0-15, "data": [list of 1-12 ints, each 0-15]}`. Fields carry any value in range; do not
validate them. Example: `{"id": 63524, "channel": 1, "rolling": 167, "flags": 4, "data": [5, 2, 0, 8, 3, 6,
0]}`.
**Payload bits of one message:** 16 + 4 + 8 + 4 + 4 x len(data). The checksum is not part of the message.

**What the sender puts on the wire for one message** (Version 3.0, Message Formats). In order: 24 bits of 1
(preamble); the sync bits 0, 1, 0, 1 (in sending order); then nibbles n0, n1, ... each sent least
significant bit first: n0-n3 = sensor id, `id = n0<<12 | n1<<8 | n2<<4 | n3`; n4 = channel; n5, n6 = rolling
code, `rolling = n5<<4 | n6`; n7 = flags; then the data nibbles in order (`data = [n8, n9, ...]`); then two
checksum nibbles: the 8-bit sum (mod 256) of n0 through the last data nibble, low nibble first. Nothing
follows the checksum: the carrier stays off until the next message, so the number of data nibbles is known
only from where the message ends (total nibbles after sync = 10 + len(data)). Manchester (Version 2.1/3.0):
every bit period has a transition at its middle; a 1 is carrier on for the first half and off for the second
(on-to-off), a 0 is off then on (off-to-on). The preamble of 1s is thus a train of half-bit pulses. The test
sends 6 messages.

**Timing the sender may use.** The spec gives the nominal rate only (1024 Hz, Version 3.0); these are the
tolerances of real sensors as seen through an OOK receiver, and the receiver must work over all of them:
- bit rate 1024 bit/s +-2 % (1003.5 to 1044.5), constant within a message, may differ between messages;
- on/off skew: every carrier-on run is longer or shorter by up to 10 % of a half bit (the off runs change by
the opposite amount), constant within a message;
- edge jitter: every edge independently up to +-1 % of a bit period;
- gap between messages (carrier off, from the end of the last bit period to the first preamble edge): 5 ms
to 10 ms. The signal also ends with such a gap. Inside a message the line never stays still for more than
about 1.15 bit periods.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal is idle
until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal starts 2,000
clocks after setup() returns and plays while receive() runs; `info["clocks"]` is its length and
`info["messages"]` how many messages it carries. receive() returns the list of messages, in order, each
exactly as "One message" defines, at most 2,000,000 clocks after the signal ends. While receive() runs, with
W = the sum over the messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from
the chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN, and may not
write pin registers or pin configuration. The firmware does the receiving: finding edges, recovering bits
and timing, and assembling fields happen on the chip. The host only collects words and splits or joins them
into the message's fields (shifts, masks, byte order); it may drop check fields. Decoding samples, durations
or line codes on the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the limits
above, plays it into the pins on the reference model at this clock and compares your returned list with the
messages sent: all right, in order, none missing, none extra. It then reruns the same hand-in on the chip's
RTL, where every host access goes over SPI and takes about 220 clocks (1 to 3 on the model): firmware that
needs the host to empty a FIFO quickly can pass on the model and lose data on the chip. You get one hand-in;
there is no second.
