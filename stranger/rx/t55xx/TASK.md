# Task: T55xx downlink (reader-to-tag write) receiver on Chronium (receive round)

**Protocol.** T55xx 125 kHz RFID downlink: the reader writes to a T5557/ATA5577 tag by switching its
field off in short gaps. Spec: ATA5577C datasheet, https://www.microchip.com/en-us/product/ATA5577C
("Downlink Data Protocols / Fixed-Bit-Length Protocol", "Opcode Format", "Write Data Protocol"); the
T5557 datasheet ("Writing Data into the T5557") agrees. No network; these facts are what the judge
uses. **Your role.** Listen as the tag would, as a monitor on the reader's carrier. Never drive a
signal pin; the reader waits for no reply.

**Chip clock.** 50 MHz (one clock = 20 ns). **Settings.** Carrier 125 kHz, so one field clock (FC)
is 8 us = 400 clocks nominal. Fixed-bit-length downlink (the tag default).

**Pins.** The reader's carrier as a logic line on ui_in[0]: a square wave at the carrier frequency
while the field is on, held low while it is off. Idle (field off) is low; the signal starts and ends
with the field off.

**One message.** One downlink frame: a Python `str` of its bits, `'0'`/`'1'`, in the order sent.
Frames in this test have 2, 6, 34, 38 or 70 bits. Example (reset command): `"00"`. **Payload bits:**
the length of the string.

**What the sender puts on the wire** (datasheet, opcode format / write data protocol). Layouts,
opcode first, fields MSB first (for context only: return the bits received, do not check them):
- 2 bits: opcode only: `00` reset, `1p` regular read of page p;
- 6 bits: `1p`, `0`, block address (3 bits) - direct access read;
- 34 bits: `10`, password (32) - AOR wake-up;
- 38 bits: `1p`, lock bit, data (32), block address (3) - standard write;
- 70 bits: `1p`, password (32), lock, data (32), address (3) - protected write.

The frame: field on (the tag is powered), then a **start gap** (field off), then for each bit: the
field on for a time that encodes the bit, then a **write gap** (field off). The bit is the field-on
time between two gaps, counted in field clocks: 16-31 FC is a `0` (typ. 24), 48-63 FC is a `1` (typ.
56). More than 64 FC of field without a gap ends the frame. The field then stays on until the next
frame's start gap.

**Timing the sender may use** (all inside the datasheet limits; the receiver must work over the
whole range, any mix, any frame):
- Carrier: 125 kHz +-0.5 % (period 398-402 clocks), constant in one signal; high for 45-55 % of each
  cycle; every edge has up to +-4 clocks of jitter. Each field-on time is a whole number of carrier
  cycles, starting with a rising edge and ending with a falling edge.
- Bit `0`: 17-31 cycles on; bit `1`: 49-63 cycles on (spec windows 16-31 / 48-63 FC), drawn for each
  bit independently.
- Sgap 10-50 FC off, Wgap 8-30 FC off, drawn for each gap (the datasheet's start/write gap
  limits), counted from the end of the last whole cycle (so the line is low a bit longer). Gap
  lengths are not whole cycles.
- Before the first frame: field off 1,000-2,000 clocks, then on 2.5-4 ms.
- After a 38- or 70-bit frame (a write; programming time ~5.6 ms) the field stays on 5.6-7.0 ms;
  after any other frame 0.6-1.0 ms. After the last frame the field goes off for 1,000-2,000 clocks,
  then the signal ends.
- About 10 frames per signal; the whole signal is 7-14 million clocks.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal
is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal
starts 2,000 clocks after setup() returns and plays while receive() runs; `info["clocks"]` is its
length and `info["messages"]` how many messages it carries. receive() returns the list of messages,
in order, each exactly as "One message" defines, at most 2,000,000 clocks after the signal ends.
While receive() runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4): the host
may read at most 4 W + 64 words from the chip (every read counts, status polls too) and write at
most W + 16; it may not read PIN_IN, and may not write pin registers or pin configuration. The
firmware does the receiving: finding edges, recovering bits and timing, and assembling fields happen
on the chip. The host only collects words and splits or joins them into the message's fields
(shifts, masks, byte order); it may drop check fields. Decoding samples, durations or line codes on
the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the
limits above, plays it into the pins on the reference model at this clock and compares your returned
list with the messages sent: all right, in order, none missing, none extra. It then reruns the same
hand-in on the chip's RTL, where every host access goes over SPI and takes about 220 clocks (1 to 3
on the model): firmware that needs the host to empty a FIFO quickly can pass on the model and lose
data on the chip. You get one hand-in; there is no second.
