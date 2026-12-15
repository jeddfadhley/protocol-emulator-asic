# Task: STEP/DIR stepper-motor receiver on Chronium (receive round)

**Protocol.** STEP/DIR stepper-driver interface (pulse/direction). No standards body;
the de-facto spec is the driver datasheets: TI DRV8825,
https://www.ti.com/lit/ds/symlink/drv8825.pdf ("Timing Requirements" table and its
timing figure; Step/Direction indexer description), checked against Allegro A4988
("Timing" figure, Functional Description). You have no network; the facts below are
the ones the judge relies on.

**Your role.** Receiver / monitor of a motion controller's STEP and DIR outputs (where
the driver sits). Listen only: never drive a signal pin. The interface has no reply.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** STEP on ui_in[0], idle low. DIR on ui_in[1], low before the first move and
after the last.

**Settings fixed for this test.** DRV8825 full-speed limits (step rate up to 250 kHz);
a step is the STEP **rising** edge; DIR high = positive direction, DIR low = negative.

**One message.** One move: a burst of steps all at one DIR level. receive() returns it
as a Python `int`: `+n` for n steps with DIR high, `-n` for n steps with DIR low,
1 <= n <= 1023 (never 0). Example: `[-1, 1023, 17, 40, -2]`. 10 to 14 messages per test.
**Payload bits of one message:** 11 (1 direction bit + 10 bits of step count).

**What the sender puts on the wire.** (DRV8825 Step/Direction; A4988 Functional
Description) Each STEP rising edge is one step, in the direction of the DIR level at
that edge; STEP falling edges carry nothing. DIR changes only between moves. Moves are
separated by a dwell (pause); consecutive moves may have the same direction, and then
only the dwell separates them. No header, count field or checksum.

**Timing the sender may use.** (DRV8825 "Timing Requirements"; A4988 limits are looser.)
- Inside a move, STEP rising edge to next rising edge: 4 us to 50 us (250 to 20 kHz).
  Each move has its own cruise rate, may ramp (accelerate from a slower start rate,
  decelerate at the end), and each interval has up to +-5 % jitter, always in 4..50 us.
- STEP high >= 1.9 us and STEP low >= 1.9 us; the high time is fixed within a move,
  anywhere from 1.9 us to (shortest interval of the move - 1.9 us).
- DIR is stable >= 650 ns before (setup) and >= 650 ns after (hold) every STEP rising
  edge; a DIR change may fall anywhere else in the dwell, even while STEP is still high.
- Dwell, last rising edge of a move to first rising edge of the next: 200 us to 1 ms.
  So any gap > 50 us ends a move.
- Idle before the first step: 40 us to 200 us; after the last step the lines stay idle
  200 us to 1 ms (DIR returns low in that time).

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
