# Task: EV1527 remote-control code receiver on Chronium (receive round)

**Protocol.** EV1527-type remote encoder (OTP encoder in 433 MHz fobs; also
RT/FP/HS1527), baseband output. Spec: EV1527 datasheet, Silvan Chip Electronics
(https://www.alldatasheet.com/view.jsp?Searchword=EV1527), sections "Code word",
"Code bits" (bit and sync waveforms), "Oscillator" (bit unit from Rosc).
You have no network; the facts below are the ones the judge relies on.

**Your role.** Receiver (the decoder side, like an RF receiver's MCU). Listen
only: the chip must never drive a signal pin. EV1527 has no reply of any kind.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** Encoder data output (DOUT) on ui_in[0]; idle low, high = carrier on.

**Settings fixed for this test.** EV1527 coding, nominal bit unit T = 350 us
(the common Rosc setting), 24-bit code word, active-high data line.

**One message.** One code word: a dict `{"address": A, "data": D}` of ints,
A = 20-bit address 0..0xFFFFF, bit i = C_i (the i-th address bit sent, C0
first); D = 4-bit data 0..15, bit i = D_i (D0 sent first; D0..D3 = key inputs
K0..K3). Example: `{"address": 0x3C5F1, "data": 9}`. Any A and D may occur,
all-0 and all-1 too. Return one message per code word on the wire, in order;
a word repeated back to back (key held) is returned each time.
**Payload bits of one message:** 24 (20 address + 4 data).

**What the sender puts on the wire for one message** (datasheet "Code word",
"Code bits"). Times in bit units T:
- bit 0: high 1 T then low 3 T; bit 1: high 3 T then low 1 T.
- 24 bits in order C0, C1, ..., C19, D0, D1, D2, D3.
- then the sync (preamble) pulse: high 1 T, low 31 T.
Words repeat while a key is held, so each sits between sync pulses. Here the
line idles low, the first word starts with its first data bit (no leading
sync), every word is followed by its sync, and the next word starts right
after the sync low (key held) or a little later (new press). Ends low.

**Timing the sender may use** (bit unit from an RC oscillator, "Oscillator";
ranges from real senders). Your receiver must work over all of it:
- T: 300 to 400 us (350 +-14 %), fixed within a word, may change per word.
- Each high pulse +-0.05 T wider/narrower, the low after it the opposite.
- Each edge can also jitter by up to +-0.5 us.
- Between words: the sync low (31 T), plus 0 to 4 ms more idle low.
- Idle low before the first word: 20 us to 1 ms (at least 1,000 clocks).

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
