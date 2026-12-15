# Task: Philips RC-5 (extended) IR remote receiver on Chronium (receive round)

**Protocol.** Philips RC-5 infrared remote control code, extended form (RC-5X, 128 commands). Public
spec: Philips SAA3010 "RC-5 infrared transmitter" datasheet (sections: transmission/code format, bit
coding, code repetition); summary at https://www.sbprojects.net/knowledge/ir/rc5.php ("Protocol",
"Extended RC-5"). Pin-level pulse distortion: Vishay IR receiver module datasheets (TSOP3xxx series,
output pulse width). You have no network; the facts below are the ones the judge relies on.

**Your role.** Receiver (the TV side). Listen only: the chip must never drive a signal pin. RC-5 is
one-way; there is no reply of any kind.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** The demodulated output of a 36 kHz IR receiver module on ui_in[0]: active low, i.e. **low
while a carrier burst is received, high when idle**.

**Settings fixed for this test.** 36 kHz carrier (already removed by the module), nominal bit time
1.778 ms (64 carrier periods), 14-bit frames, extended RC-5 (second start bit used as command bit 6,
inverted).

**One message** = one received frame, a dict `{"address": a, "command": c, "toggle": t}` with a in
0..31, c in 0..127, t in 0 or 1. Example: `{"address": 5, "command": 70, "toggle": 1}`. Every frame
is a message: a held key repeats an identical frame, and each repeat must be returned too, in order.
The signal carries 7 frames. **Payload bits of one message:** 13 (5 address + 7 command + 1 toggle).

**What the sender puts on the wire for one frame** (SAA3010 code format). 14 bits, sent first to
last: S1, S2, T, A4 A3 A2 A1 A0, C5 C4 C3 C2 C1 C0 (address and command MSB first). S1 is always 1.
S2 (the "field" bit) is command bit 6 inverted: c = (1 - S2) * 64 + C5..C0, so commands 0..63 have
S2 = 1 (identical to classic RC-5). T is the toggle bit: it flips on each new key press and stays
the same while a key is held. Bi-phase (Manchester) coding, each bit two equal halves: a **1 is half
idle then half burst** (pin high, then low), a **0 is half burst then half idle** (pin low, then
high); every bit has a transition at its middle. So a frame starts with half a bit of idle
(invisible) and its first visible edge is the falling edge in the middle of S1. No check field.
Between frames the line is idle.

**Timing the sender may use.** All of it can occur in one signal.
- Bit time 1.778 ms +-10 % (1.600 to 1.956 ms; remote oscillator tolerance), chosen afresh for each
  frame and constant within it.
- Burst lengthening by the receiver module: each low pulse may end up to 6 carrier periods late or
  up to 5 early (carrier period = bit time / 64, 25.0 to 30.6 us), varying burst to burst; the
  falling edges stay on the half-bit grid, so the following high time shrinks or grows by the same
  amount. Result on the pin: a one-half run (low or high) lasts 650 to 1162 us, a two-half run 1450
  to 2140 us.
- Frames start 64 bit times (of that frame) apart: 102.4 to 125.2 ms start to start (SAA3010 code
  repetition), so the idle between the end of one frame and the next is at least about 80 ms. The
  first frame begins 0.2 to 10 ms after the signal starts. After the last frame the line stays idle.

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
