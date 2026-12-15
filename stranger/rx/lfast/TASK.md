# Task: LFAST receiver on Chronium (receive round)

**Protocol.** LFAST (LVDS Fast Asynchronous Serial Transmission), the physical layer of NXP Zipwire;
Infineon calls it HSCT. Public spec: NXP AN5134 "Introduction to the Zipwire Interface"
(https://www.nxp.com/docs/en/application-note/AN5134.pdf, LFAST frame format, speed modes) and
Infineon TC27x D-step User's Manual v2.2, ch. 20 HSCT (frame format Fig. 20-47, payload size codes
Table 20-10, logical channel types Table 20-11). You have no network; the facts below are the ones
the judge relies on.

**Your role.** Receiver (RX side of one link direction). Listen only: the chip must never drive a
signal pin, and the sender does not wait for any reply. The test sends data frames only, with no
reply on this line (LFAST answers travel on the other, separate direction).

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** TXP, the positive leg of the sender's LVDS pair, as a logic level (1 = TXP high), on
ui_in[0]. Idle level between frames: 0 (low).

**Settings fixed for this test.** Low-speed mode, 5 Mbit/s (AN5134 speed modes; HSCT low-speed 5
MBaud): 10 chip clocks per bit, NRZ, not inverted, most significant bit first in every field.

**One message.** One frame, as a dict `{"channel": c, "cts": k, "payload": [b0, b1, ...]}`: `c` the
4-bit logical channel type from the header (only data channels appear: 4..11), `k` the header's
1-bit clear-to-send flag (0 or 1), `payload` the payload bytes in the order sent, ints 0..255,
length 1, 4, 8, 12, 16, 32, 36 or 64. Example: `{"channel": 5, "cts": 1, "payload": [222, 173, 190,
239]}`. **Payload bits of one message:** 8 x number of payload bytes + 4 + 1.

**What the sender puts on the wire for one message** (Fig. 20-47; AN5134):
1. Sync, 16 bits: 0xA84B (1010 1000 0100 1011, left bit first). The line rises from idle at the
   start of its first bit.
2. Header, 8 bits, MSB first: bits 7-5 payload size code, bits 4-1 logical channel type, bit 0 CTS.
   Size codes (Table 20-10): 000 = 1 byte, 001 = 4, 010 = 8, 011 = 12, 100 = 16, 101 = 32, 110 = 64,
   111 = 36 bytes. Types 0100..1011 are data channels A..H (Table 20-11).
3. Payload: the bytes, first byte first, each MSB first. No line coding, no bit stuffing, no check
   field: a run of equal bits can be hundreds of bits long (e.g. many 0x00 or 0xFF bytes).
4. One stop/sleep bit, always 0 here (no LVDS sleep request). Then idle low.

**Timing the sender may use.** The receiver must work over all of it.
- Bit rate 5 Mbit/s +-100 ppm (sender's reference crystal; the spec ties the rate to the reference
  clock and gives no tolerance of its own), fixed for the whole signal: bit time 9.999..10.001
  clocks.
- Every edge independently +-1 ns from its ideal time (a 1-pulse may be up to 2 ns wider or
  narrower). The sender's clock has any phase relative to the chip clock, so a sampled edge may land
  one clock either way.
- Idle between frames (after the stop bit, before the next sync): 16 to 40 bit times, varied per
  frame (the spec sets no minimum gap). At least 1,000 idle clocks before the first frame, 16 bit
  times after the last.
- A signal carries 10 to 14 frames, at most about 45,000 clocks.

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
