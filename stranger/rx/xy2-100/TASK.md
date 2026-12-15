# Task: XY2-100 receiver on Chronium (receive round)

**Protocol.** XY2-100, the digital galvanometer (laser scanner) interface of General Scanning / GSI
Lumonics. Public spec: http://www.newson.be/doc.php?id=XY2-100 ("XY2-100 interface": signal list, data
frame format, timing diagram). You have no network; the facts below are the ones the judge relies on.

**Your role.** The galvo side: a receiver of one axis channel. Listen only: the chip must never drive a
signal pin, and the sender does not wait for any reply. The STATUS line (galvo to controller) is not used.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** CLOCK on ui_in[0], SYNC on ui_in[1], X-axis DATA on ui_in[2] (single-ended logic levels of the
RS-422 pairs, positive polarity). Idle (before the first and after the last frame): CLOCK high, SYNC low,
DATA low.

**Settings fixed for this test.** Standard XY2-100 (not the 18-bit "-E" variant): 2 MHz nominal clock,
20-bit frames, 16-bit position frames only.

**One message.** One frame's 16-bit position value, a Python `int` 0..65535: the 16 position bits read as
an unsigned number, first position bit = most significant (D15). Example: `32768` (0x8000, scanner
centre). receive() returns one int per frame, in the order sent.
**Payload bits of one message:** 16.

**What the sender puts on the wire** (spec: data frame format and timing diagram).
- The sender changes DATA and SYNC on the rising CLOCK edge; the receiver latches DATA and SYNC on the
  falling edge. One bit = one clock period.
- A frame is 20 bits, in this order: 3 control bits C2 C1 C0 = 0 0 1 (position frame); 16 position bits,
  D15 first ... D0 last; 1 parity bit making the number of ones in the 20 bits even (even parity over
  the 19 bits before it).
- SYNC is high while bits 1-19 are latched and low while the parity bit (bit 20) is latched; the falling
  edge with SYNC low ends the frame.
- Frames follow each other back to back with no gap: the rising edge after a parity bit starts bit 1 of
  the next frame (100 kHz frame rate).
- Start: from idle the sender pulls CLOCK low for one low phase, then the first rising edge starts bit 1
  of the first frame. That first falling edge precedes any rising edge and carries no bit.
- End: one more rising edge after the last parity bit; then CLOCK stays high, SYNC and DATA go low (idle).
  There are 12 to 16 frames, all valid (control 0 0 1, correct parity).

**Timing the sender may use.** The spec gives a 2 MHz square clock but no tolerance; this test uses what
real controllers produce (crystal/FPGA or microcontroller-generated clocks):
- clock frequency 1.9 to 2.1 MHz (period 476 to 526 ns, 23.8 to 26.3 chip clocks), fixed for one signal;
- clock high time 45 % to 55 % of the period, fixed for one signal;
- every clock edge jitters by up to +/-10 ns and the signal is sampled at 50 MHz, so every high phase and
  every low phase lasts 9 to 15 chip clocks (180 to 300 ns), any one period 22 to 28 chip clocks;
- DATA and SYNC change 0 to 30 ns (at most 2 chip clocks) after the rising edge and stay stable until
  after the next falling edge;
- idle before the first frame: 1,000 to 1,500 chip clocks; after the last frame: 100 to 500 chip clocks.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal is idle
until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal starts 2,000
clocks after setup() returns and plays while receive() runs; `info["clocks"]` is its length and
`info["messages"]` how many messages it carries. receive() returns the list of messages, in order, each
exactly as "One message" defines, at most 2,000,000 clocks after the signal ends. While receive() runs,
with W = the sum over the messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64
words from the chip (every read counts, status polls too) and write at most W + 16; it may not read
PIN_IN, and may not write pin registers or pin configuration. The firmware does the receiving: finding
edges, recovering bits and timing, and assembling fields happen on the chip. The host only collects words
and splits or joins them into the message's fields (shifts, masks, byte order); it may drop check fields.
Decoding samples, durations or line codes on the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the limits
above, plays it into the pins on the reference model at this clock and compares your returned list with
the messages sent: all right, in order, none missing, none extra. It then reruns the same hand-in on the
chip's RTL, where every host access goes over SPI and takes about 220 clocks (1 to 3 on the model):
firmware that needs the host to empty a FIFO quickly can pass on the model and lose data on the chip.
You get one hand-in; there is no second.
