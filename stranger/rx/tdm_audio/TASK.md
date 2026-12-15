# Task: TDM audio receiver on Chronium (receive round)

**Protocol.** Time-division-multiplexed (TDM) serial audio, the multi-slot extension of I2S used by
codecs, DSPs and smart amplifiers. No single standard exists. Bit timing: Philips "I2S bus
specification" (1986, rev. 1996; NXP UM11732, https://www.nxp.com/docs/en/user-manual/UM11732.pdf),
sections "Serial data", "Word select", "Timing". TDM framing (frame sync one bit clock early, slots
back to back) is the "TDM / DSP mode" of codec datasheets. No network: the facts below are
the ones the judge relies on.

**Your role.** TDM receiver (bit clock and frame sync slave). Listen only: never drive a signal pin.
TDM has no reply or acknowledge; the signal is the whole bus.

**Chip clock.** 50 MHz (one clock = 20 ns). **Pins.** Bit clock on ui_in[0], frame sync on ui_in[1], serial data on ui_in[2]. All idle low.

**Settings fixed for this test.** TDM8: 8 slots of 32 bits per frame, 48 kHz frame rate, bit clock
256 x 48 kHz = 12.288 MHz (81.4 ns, about 4.07 chip clocks per bit). Data and frame sync are sent
after the falling edge and captured on the rising edge. MSB first. Frame sync active high, seen one
bit clock before the frame's first bit.

**One message** is one frame: a list of 8 ints, slot 0 first, each slot's 32 bits read MSB first as
an unsigned integer (0 to 2^32-1). Example:
`[2147483648, 0, 4294967295, 1, 305419896, 2863311530, 8388608, 4286578688]`.
**Payload bits of one message:** 8 slots x 32 = 256.

**What the sender puts on the wire.** (I2S "Serial data", "Word select", "Timing"; TDM framing.)
- Idle (all low) for at least 1,000 clocks, then the bit clock starts.
- Frame start: the first rising edge at which frame sync is high. The next rising edge captures
  slot 0 bit 31 (MSB); the 255 after it capture slot 0 bits 30..0, then slot 1 MSB first, ... up
  to slot 7 bit 0: 256 bits, no gaps, no padding.
- Frames are back to back: the frame sync of frame n+1 is seen high at the rising edge that
  captures slot 7 bit 0 of frame n. It stays high 1 to 128 bit clocks (same width in every frame
  of a signal); only its rise, as seen at a capture edge, matters.
- Before the first frame start the bit clock runs 0 to 63 cycles with data low (frame sync may be
  high at the very first rising edge). After the last frame it runs 0 to 8 more cycles with data
  and frame sync low, then stops low and all stays idle. Those bits belong to no frame.
- 12 frames. Slots include 0, 0xFFFFFFFF, 0x80000000, 0x7FFFFFFF, an all-zero and an all-ones frame.

**Timing the sender may use** (fixed for a whole signal unless marked).
- Bit clock frequency 12.288 MHz +/-100 ppm (crystal/PLL tolerance of real audio clocks; the I2S
  spec states none). Rising-edge jitter +/-0.5 ns per edge. Sub-clock phase random.
- Bit clock high time 35 % to 65 % of the period T (I2S "Timing": high and low each >= 0.35 T).
- Data and frame sync change 0 to 20 ns after the falling edge, never later than 0.8 T after the
  rising edge (I2S "Timing": delay <= 0.8 T, setup >= 0.2 T, hold >= 0). At 35 % high that is
  28 ns after the rise: on your 20 ns clock the captured value may change in the very next chip
  clock after you first see the clock high.
- Corners also judged: "fast" (+100 ppm, 35 % high, change at the falling edge, 1-bit sync, no
  lead-in or trailing cycles) and "slow" (-100 ppm, 65 % high, change 0.8 T after the rise,
  128-bit sync, 63 lead-in and 8 trailing cycles).

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the signal
is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`. The
signal starts 2,000 clocks after setup() returns and plays while receive() runs; `info["clocks"]`
is its length and `info["messages"]` how many messages it carries. receive() returns the list of
messages, in order, each exactly as "One message" defines, at most 2,000,000 clocks after the
signal ends. While receive() runs, with W = the sum over the messages of (ceil(payload bits / 8)
+ 4): the host may read at most 4 W + 64 words from the chip (every read counts, status polls
too) and write at most W + 16; it may not read PIN_IN, and may not write pin registers or pin
configuration. The firmware does the receiving: finding edges, recovering bits and timing, and
assembling fields happen on the chip. The host only collects words and splits or joins them into
the message's fields (shifts, masks, byte order); it may drop check fields. Decoding samples,
durations or line codes on the host is "pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside the
limits above, plays it into the pins on the reference model at this clock and compares your
returned list with the messages sent: all right, in order, none missing, none extra. It then
reruns the same hand-in on the chip's RTL, where every host access goes over SPI and takes about
220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO quickly can pass
on the model and lose data on the chip. You get one hand-in; there is no second.
