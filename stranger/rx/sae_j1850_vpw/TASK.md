# Task: SAE J1850 VPW receiver on Chronium (receive round)

**Protocol.** SAE J1850 Class B Data Communications Network Interface, Variable Pulse Width (VPW) variant, 1X speed. Public spec: https://www.sae.org/standards/content/j1850_201510/ (SAE J1850: frame format, header byte, CRC, VPW symbol definitions and the VPW symbol timing table Tv1..Tv6). OBD-II use of this frame format: SAE J1979. You have no network; the facts below are the ones the judge relies on.

**Your role.** Bus monitor (receiver). Listen only: the chip must never drive a signal pin, and the sender does not wait for any reply.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** The J1850 bus line on ui_in[0], as a logic level: passive = 0 (low, the idle level), active = 1 (high).

**Settings fixed for this test.** VPW 1X (10.4 kbit/s average), active high, three-byte (consolidated) header, no in-frame response (IFR).

**One message.** A dict `{"header": [h0, h1, h2], "data": [d0, ...]}`: the three header bytes and the 1 to 8 data bytes as ints 0..255, in wire order; the CRC byte is not part of the message. h0 is the J1850 header byte: priority in bits 7-5 (0..7, any), H (bit 4) = 0 (three-byte header), K (bit 3) = 1 (no IFR), Y (bit 2) and ZZ (bits 1-0) any. h1 (target) and h2 (source) are any byte. Example: `{"header": [104, 106, 241], "data": [1, 0]}`.
**Payload bits of one message:** 8 x (3 + number of data bytes).

**What the sender puts on the wire for one message** (J1850 frame format and VPW symbols). The bus idles passive. A frame is: SOF, then the bytes h0 h1 h2, d0..dn, CRC, each byte most significant bit first, then EOF. Every symbol starts at a level change and lasts until the next; the levels alternate. SOF is active; the first data bit after SOF is passive, the next active, and so on (so each byte ends on an active symbol, and the line falls to passive at the end of the frame). Bit values: passive short = 0, passive long = 1, active short = 1, active long = 0. The CRC is the J1850 CRC-8 (polynomial x^8+x^4+x^3+x^2+1, preset 0xFF, result inverted) over header and data; e.g. 68 6A F1 01 00 gives CRC 17 (hex). A frame holds at most 12 bytes header through CRC. After the last bit the line stays passive (EOF, then inter-frame separation IFS) until the next frame's SOF.

**Timing the sender may use** (J1850 VPW 1X symbol timing table, transmitter limits). Each symbol's width is drawn independently, anywhere in its window, for every symbol:
- short symbol (Tv1): 49 to 79 us (nominal 64);
- long symbol (Tv2): 112 to 145 us (nominal 128);
- SOF (Tv3): 182 to 218 us (nominal 200);
- passive time from the end of a frame to the next SOF: at least the IFS transmitter minimum, 300 us (Tv6), at most 600 us in this test (the spec sets no maximum; 600 us is the examiner's choice). The signal also starts with 300 to 600 us of idle before the first SOF.

Active and passive symbols may differ (e.g. active widths at the top of their window, passive at the bottom). A frame is over once the line has been passive for more than 239 us (receiver EOF threshold, Tv4).

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal starts 2,000 clocks after setup() returns and plays while receive() runs; `info["clocks"]` is its length and `info["messages"]` how many messages it carries. receive() returns the list of messages, in order, each exactly as "One message" defines, at most 2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN, and may not write pin registers or pin configuration. The firmware does the receiving: finding edges, recovering bits and timing, and assembling fields happen on the chip. The host only collects words and splits or joins them into the message's fields (shifts, masks, byte order); it may drop check fields. Decoding samples, durations or line codes on the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the limits above, plays it into the pins on the reference model at this clock and compares your returned list with the messages sent: all right, in order, none missing, none extra. It then reruns the same hand-in on the chip's RTL, where every host access goes over SPI and takes about 220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO quickly can pass on the model and lose data on the chip. You get one hand-in; there is no second.
