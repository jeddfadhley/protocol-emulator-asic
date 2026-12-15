# Task: DSI receiver on Chronium (receive round)

**Protocol.** DSI, Digital Serial Interface (Tridonic lighting control, the forerunner of DALI). DSI has no open standard: the sources are Tridonic's DSI product documentation (https://www.tridonic.com, "DSI Digital Serial Interface": frame, coding, data rate). Where it says nothing, the DALI forward frame rules are used (IEC 62386-101, "Physical layer": bit timing, stop condition, settling time). DSI is DALI's frame with 8 data bits at half the rate. You have no network; the facts below are the ones the judge relies on.

**Your role.** Receiver (bus monitor) of a DSI controller's frames. Listen only: the chip must never drive a signal pin. DSI is one-way: no device replies, so the signal carries only the controller's frames.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** The DSI line on ui_in[0], as a logic level: high = bus idle (bus voltage present), low = bus pulled low by the sender. It idles high.

**Settings fixed for this test.** 1200 half-bits/s (600 bit/s), so the nominal half-bit time TE = 833.3 us = 41,667 clocks. Biphase (Manchester) coding, MSB first, one 8-bit frame type.

**One message.** One received frame: a Python `int` 0..255, the 8 data bits (the dimming level) read MSB first. Example: `200`. receive() returns a list of them, one per frame, in order.
**Payload bits of one message:** 8 (the data byte; start bit and stop not counted).

**What the sender puts on the wire for one message.** (DSI documentation; IEC 62386-101 forward frame.) Each bit lasts 2 TE and has a level change in its middle: a **1** is low for the first half, then high (rising edge in the middle); a **0** is high for the first half, then low (falling edge in the middle). One frame, in order:
- 1 start bit, a **0**: its first half is high like the idle line, so the frame starts with the line's first falling edge, in the middle of the start bit;
- 8 data bits, MSB (bit 7) first;
- then the line stays high: the stop condition (at least 4 TE high) and the settling time before the next frame. The line is high after a frame whatever the last bit was.

Between two bits of the same value there is also an edge at the bit boundary; between different values there is none (2 TE without an edge). Every test sends 9 frames; any value 0..255 can appear (0x00 and 0xFF included).

**Timing the sender may use.** (IEC 62386-101 transmitter bit timing, ±10 % on every half-bit; DSI gives no tighter figure.)
- Every half-bit lasts 0.9 TE to 1.1 TE (37,500 to 45,833 clocks). Each frame has its own rate somewhere in that range. On top of that, each half-bit varies by up to ±2 % of TE, always staying in 0.9 to 1.1 TE. A 2 TE stretch without an edge lasts 1.8 to 2.2 TE.
- Line high from the end of a frame's last data bit to the next frame's start bit: 22 TE to 30 TE (18.3 ms to 25 ms; 22 TE is the shortest settling time between forward frames, IEC 62386-101). The signal starts with at least 2,000 clocks of idle line and ends with 22 to 30 TE of idle.
- The test plays the signal at random timing and also at each end: every half-bit at 0.9 TE with 22 TE gaps, and every half-bit at 1.1 TE with 30 TE gaps.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal starts 2,000 clocks after setup() returns and plays while receive() runs; `info["clocks"]` is its length and `info["messages"]` how many messages it carries. receive() returns the list of messages, in order, each exactly as "One message" defines, at most 2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN, and may not write pin registers or pin configuration. The firmware does the receiving: finding edges, recovering bits and timing, and assembling fields happen on the chip. The host only collects words and splits or joins them into the message's fields; it may drop check fields. Decoding samples, durations or line codes on the host is "pass with host help".

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the limits above, plays it into the pins on the reference model at this clock and compares your returned list with the messages sent: all right, in order, none missing, none extra. It then reruns the same hand-in on the chip's RTL, where every host access goes over SPI and takes about 220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO quickly can pass on the model and lose data on the chip. You get one hand-in; there is no second. 