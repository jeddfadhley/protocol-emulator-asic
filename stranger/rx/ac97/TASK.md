# Task: AC'97 AC-link output-frame receiver on Chronium (receive round)

**Protocol.** Intel Audio Codec '97 AC-link, controller-to-codec direction. Spec: Intel
"Audio Codec '97 Component Specification" Rev. 2.3 (2002),
http://download.intel.com/support/motherboards/desktop/sb/ac97_r23.pdf. Sections (by title):
AC-link Digital Interface: Audio Output Frame, Slot 0 Tag, Slot 1 Command Address, Slot 2
Command Data, Slots 3-12; Secondary Codec Register Access; AC-link Low Power Mode;
AC Timing Characteristics: Clocks, Data Setup and Hold. No network: these facts are what counts.

**Your role.** Bus monitor on the codec side, reading the frames the controller sends on
SDATA_OUT. Listen only: never drive a signal pin; the sender waits for no reply. BIT_CLK
(driven by a normally running codec) is part of the signal; SDATA_IN and RESET# are not.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** SYNC on ui_in[0], BIT_CLK on ui_in[1], SDATA_OUT on ui_in[2]. All idle low.
**Settings.** The spec's only rate: BIT_CLK 12.288 MHz, 256 bits per frame, 48 kHz frames.
One primary codec, plus commands to secondary codecs (IDs 1-3).

**One message** = one output frame with slot-0 bit 15 (Valid Frame) = 1; every frame here has
it. receive() returns `{"codec": C, "valid": V, "slots": [S1, ..., S12]}`: C = slot-0 bits 1:0
(Codec ID, 0-3); V = slot-0 bits 14:3 as one int (V bit 11 = slot 1 valid ... V bit 0 =
slot 12 valid); Sn = the 20 bits of slot n, first bit sent = bit 19 (0..0xFFFFF), given for
every slot whether its valid bit is set or not. Tag bit 15 (always 1) and bit 2 (reserved,
always 0) are not in the message. Example (write 0x1234 to register 0x02 plus one sample):
`{"codec": 0, "valid": 0xE00, "slots": [0x02000, 0x12340, 0xFFFF0] + [0] * 9}`.
**Payload bits:** 14 (V, C) + 8 if the frame carries a command (R/W, 7-bit address) + 16 if it
is a write (data) + 20 per valid slot 3-11 + 16 if slot 12 is valid (GPIO bits).

**On the wire** (Output Frame, Slots 0-12). MSB first. Slot 0 (tag) has 16 bits, slots 1-12
have 20. Slots whose valid bit is 0 are all zeros, except as below. Slot 1: bit 19 = 1 read /
0 write, bits 18:12 = register address (even, 0x00-0x7E), bits 11:0 = 0. Slot 2: bits 19:4 =
write data, bits 3:0 = 0; all zeros for a read. Primary command: C = 0, slot 1 valid, slot 2
valid for a write. Secondary command (Secondary Codec Register Access): C = 1-3, valid bits
of slots 1 and 2 are 0, yet slots 1/2 carry the command. Slots 3-11: PCM/modem samples, any
20-bit value incl. 0x00000 and 0xFFFFF; slot 12: GPIO in bits 19:4, bits 3:0 = 0. V ranges
from 0 (a secondary command alone) through one valid slot (1, or any of 3-12) to all twelve.
SYNC rises one BIT_CLK cycle before tag bit 15 (that cycle carries the previous frame's last
bit) and stays high 16 cycles. The controller changes SYNC and SDATA_OUT after a rising edge
of BIT_CLK; the codec samples both on the falling edge. Frames run back to back, 256 cycles
each, no empty frames. Start: all lines low (BIT_CLK stopped); BIT_CLK starts and runs 4-64
cycles with SYNC and SDATA_OUT low before the first SYNC. End: 1-16 cycles after the last
frame, then BIT_CLK stops low and all lines stay low (as in low-power mode). 10-16 messages.

**Timing the sender may use** (AC Timing Characteristics).
- BIT_CLK 12.288 MHz +-100 ppm (crystal tolerance; the spec states none), fixed per signal;
  period 81.4 ns, about 4.07 chip clocks.
- BIT_CLK high time and low time each 32.56-48.84 ns (40/60 duty); jitter 750 ps p-p.
  At 20 ns per clock each high or low phase lasts 1, 2 or 3 chip clocks.
- SYNC/SDATA_OUT change 0 ns to (high time - 10 ns) after the rising edge: setup >= 10 ns
  before the falling edge, held until after the next rising edge (hold >= 32 ns). A change
  10 ns before the falling edge can show in the same chip clock as that edge.

**Host.** handin.py defines `async def setup(bench)` (load and start the firmware; signal idle
until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal
starts 2,000 clocks after setup() returns and plays while receive() runs; `info["clocks"]` is
its length, `info["messages"]` how many messages it carries. receive() returns the list of
messages, in order, at most 2,000,000 clocks after the signal ends. With W = sum over messages
of (ceil(payload bits / 8) + 4), the host may read at most 4 W + 64 words (polls too) and
write at most W + 16; no PIN_IN reads, no pin register or pin configuration writes. The
firmware does the receiving (edges, bits, fields); the host only collects words and splits
or joins them into fields (shifts, masks, byte order). Decoding samples or durations on the
host is "pass with host help", not a pass.

**Judging.** The hidden test draws messages, builds the sender's signal with timing inside the
limits above, plays it into the pins on the reference model at this clock and compares your
list with the messages sent: all right, in order, none missing or extra. It reruns the
hand-in on the chip's RTL, where each host access goes over SPI and takes about 220 clocks
(1-3 on the model); one frame lasts about 1,042 clocks. One hand-in; there is no second.
