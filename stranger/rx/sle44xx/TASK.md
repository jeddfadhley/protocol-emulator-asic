# Task: SLE 4432/4442 memory-card command receiver on Chronium (receive round)

**Protocol.** Siemens/Infineon SLE 4432/SLE 4442 "Intelligent 256-Byte EEPROM" memory card,
3-wire (RST, CLK, I/O). Spec: SLE 4432/4442 data sheet (Siemens 07.95 / Infineon;
infineon.com, SLE 4442): Transmission Protocol (Reset and Answer-to-Reset, Command Mode, Outgoing
Data Mode, Processing Mode, Break), Commands, AC Characteristics. The facts below are what the judge uses.

**Your role.** Monitor in the card's place, reporting the commands the **reader** sends. Listen
only: never drive a pin; the sender waits for no reply. The signal is what a monitor sees with a
real SLE 4442 present replying normally (its replies are on I/O too).

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** RST on ui_in[0] (idle low), CLK on ui_in[1] (idle low), I/O on ui_in[2] (open drain,
pulled up: idle high).

**Settings.** SLE 4442 command set. One session: a reset with answer-to-reset,
then 12 commands, each with the card's reply. CLK 7-50 kHz, one frequency per session.

**One message.** One command, a dict of three ints 0-255: `{"control": c, "address": a, "data": d}`,
e.g. `{"control": 56, "address": 16, "data": 255}` (0x38). Control is one of
0x30, 0x31, 0x33, 0x34, 0x38, 0x39, 0x3C; address and data are reported as sent, even where the
card ignores them. **Payload bits of one message:** 24 (control, address, data: 8 each).

**What the sender puts on the wire** (Transmission Protocol, Commands).
- Bits are read at CLK **rising** edges; every byte goes **LSB first**. The reader changes I/O
  only while CLK is low; the card changes I/O shortly after a CLK falling edge.
- Reset (not a message): RST high, one CLK pulse while RST is high, RST low; then 32 CLK pulses in
  which the card sends its answer-to-reset A2 13 10 91; then I/O is high.
- Command (the message): START = I/O falls while CLK is high; 24 clocks carry control, address,
  data; STOP = one more clock with I/O low at its rise, I/O rising while CLK is high.
- The card's reply after STOP (not a message; any byte values):
  - 0x30 read main memory: bytes from the address on, 8 clocks each. The reader either reads to
    the end of memory (byte 255), after which I/O goes high and one more clock follows, or
    aborts with a **break**: an RST high pulse while CLK is low, with no CLK pulse in it.
  - 0x31, 0x34 read security / protection memory: 32 clocks of data, then I/O high, one more clock.
  - 0x33, 0x38, 0x39, 0x3C: processing. The card pulls I/O low after the STOP clock; the reader
    keeps clocking until the card releases I/O high (2 clocks for 0x33, 124 or 255 for others).
  In card output and processing, I/O never moves while CLK is high (no START/STOP there).
- Between operations CLK rests low and I/O high until the next START.

**Timing the sender may use** (AC Characteristics; the receiver must work over all of it).
- CLK 7-50 kHz (period 20-142.9 us), one value per session, up to +-2 % jitter per half period
  inside that range. High time and low time each >= 9 us, anything in between.
- Reader's I/O change: >= 1 us after CLK falls, >= 1 us before CLK rises. START/STOP I/O edge:
  >= 4 us after CLK rises, >= 4 us before CLK falls. Card output delay after CLK falls: 0.2-2.5 us.
- Reset: RST high 4-20 us before and 4-20 us after the reset CLK pulse. Break: RST high 5-50 us.
- Idle between operations (CLK low): one low phase plus 0-500 us (no spec limit; real readers).
  The signal starts with >= 20 us idle.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal
is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The signal
starts 2,000 clocks after setup() returns and plays while receive() runs; `info["clocks"]` is its
length and `info["messages"]` how many messages it carries. receive() returns the list of messages,
in order, each exactly as "One message" defines, at most 2,000,000 clocks after the signal ends.
While receive() runs, with W = the sum over the messages of (ceil(payload bits / 8) + 4): the host
may read at most 4 W + 64 words from the chip (every read counts, status polls too) and write at
most W + 16; it may not read PIN_IN, and may not write pin registers or pin configuration. The
firmware does the receiving: finding edges, recovering bits and timing, and assembling fields
happen on the chip. The host only collects words and splits or joins them into the message's
fields (shifts, masks, byte order); it may drop check fields. Decoding samples, durations or line
codes on the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the
limits above, plays it into the pins on the reference model at this clock and compares your
returned list with the messages sent: all right, in order, none missing, none extra. It then reruns
the same hand-in on the chip's RTL, where every host access goes over SPI and takes about 220
clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO quickly can pass on the
model and lose data on the chip. You get one hand-in; there is no second.
