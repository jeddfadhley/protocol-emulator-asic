# Task: SDQ receiver on Chronium (receive round)

**Protocol.** SDQ, Texas Instruments' single-wire serial bus, also used by
Apple (Lightning / MagSafe accessories, batteries). Public spec: TI bq26100
datasheet, https://www.ti.com/lit/ds/symlink/bq26100.pdf (sections
"SDQ communication" and the SDQ timing table). Bit rate and pulse widths
are those of the Apple variant (about 98.4 kbit/s), which publishes no
tolerance; the ranges below are the test's, chosen from real senders.
You have no network; the facts below are the ones the judge relies on.

**Your role.** Receiver / bus monitor. Listen only: the chip must never
drive a signal pin, and the sender does not wait for any reply. The signal
carries no reply from any device (SDQ has no per-byte acknowledge).

**Chip clock.** 50 MHz (one clock = 20 ns).
**Pins.** SDQ data on ui_in[0]. Open-drain line with pull-up: idles high.
**Settings fixed for this test.** Nominal bit cell 10.16 us (98.4 kbit/s),
pulse-width coding, 8-bit bytes, least significant bit first.

**One message.** One transfer: the list of its bytes in wire order, each an
int 0..255, 1 to 32 bytes long. Example: `[116, 0, 2, 31]`.
**Payload bits of one message:** 8 x number of bytes.

**What the sender puts on the wire for one message** (datasheet, SDQ
communication):
- A break: a long low, then a short high recovery. Every message starts
  with exactly one break; a break ends the previous message.
- Then the bytes, each as 8 bit cells, LSB first. Every bit cell begins with
  a falling edge. A 1 is a short low then high for the rest of the cell; a
  0 is a long low then high for the rest of the cell. The next cell's
  falling edge follows right after.
- Only whole bytes. After the last bit cell the line idles high until the
  next message's break or the end of the signal.

**Timing the sender may use** (per message unless said; every pulse is
also moved by up to +-0.1 us of random edge jitter, within these limits):
- bit cell (falling edge to next falling edge): 9.2 to 11.2 us;
- low time of a 1: 12 % to 25 % of the cell, 1.10 to 2.80 us overall;
- low time of a 0: 62 % to 80 % of the cell, 5.70 to 8.96 us overall;
- break low time: 13.0 to 16.0 us;
- recovery (high after the break, before the first bit): 2.5 to 5.0 us;
- idle high from a message's last cell to the next break: 15 to 60 us.
So: low < 3 us is a 1, low 5.7..9 us is a 0, low >= 13 us is a break.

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
