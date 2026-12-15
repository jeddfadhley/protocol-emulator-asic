# Task: AUD (branch trace) receiver on Chronium (receive round)

**Protocol.** Renesas/Hitachi AUD (Advanced User Debugger), branch trace mode. Public spec:
Renesas "SH7058 Group Hardware Manual", document REJ09B0046 (renesas.com), section "Advanced
User Debugger (AUD)": pin description, branch trace mode, output format. You have no network;
the facts below are the ones the judge relies on.

**Your role.** Trace monitor (the emulator side). Listen only: the chip must never drive a
signal pin. Branch trace output has no reply: the MCU sends and never waits.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** AUDATA0..3 on ui_in[0..3] (ui_in[0] = AUDATA0); AUDCK on ui_in[7]; AUDSYNC# on
uio[0] (input only; the bench pull-up makes an undriven pin 1). Before and after the trace:
AUDCK low, AUDSYNC# high, AUDATA = 0011.

**Settings fixed for this test.** Branch trace mode, 4-bit data bus, AUDCK nominal 5 MHz.

**One message.** One branch: a dict `{"dest": D, "bits": B}`, D the full 32-bit branch
destination address (0..0xFFFFFFFF; any value, odd ones too), B the number of address bits
the MCU output for it (4, 8, 16 or 32). Example: `{"dest": 0xFFFF0A3C, "bits": 16}`.
**Payload bits of one message:** B (the address bits on the wire).

**What the sender puts on the wire for one message** (AUD section, branch trace mode).
AUDCK runs while the trace runs. Every AUDCK cycle carries one nibble, AUDATA3 its most
significant bit. Outputs change after the AUDCK falling edge; take them on the rising edge.
- Idle cycle (nothing to output): AUDSYNC# = 1, AUDATA = 0011.
- A branch: one command cycle with AUDSYNC# = 1 and AUDATA = 1000 (4 bits follow), 1001 (8),
  1010 (16) or 1011 (32); then B/4 cycles with AUDSYNC# = 0, each one nibble of the
  destination, least significant nibble first (bits 3..0, then 7..4, ...).
- Only the low B bits are sent; the upper 32 - B bits are those of the previous branch's
  destination. The MCU picks the smallest B for which that gives D (B = 4 also when D equals
  the previous destination). The first branch after the trace starts is always B = 32.
- The next cycle with AUDSYNC# = 1 (idle or the next command) ends the message. After the
  last message there is at least one idle cycle.

**Timing the sender may use.** AUDCK is the MCU's own clock; the manual gives no frequency
tolerance, so the limits are those of real crystal/PLL-clocked parts (AUD section, AC
characteristics, for the edge relations):
- AUDCK period 196-204 ns (5 MHz +-2 %, 9.8-10.2 chip clocks), fixed for one trace, plus
  +-2 ns jitter on every edge. Edges fall at any point between your clock samples.
- AUDCK high time 40-60 % of the period, varying cycle to cycle.
- AUDSYNC#/AUDATA change 0-40 ns after the AUDCK falling edge: stable from at least 36 ns
  before to at least 76 ns after each rising edge.
- 0-8 idle cycles between messages (0: the next command follows the last address nibble at
  once). 1-16 idle cycles after AUDCK starts and 1-8 before it stops; AUDCK stays low before
  the start and after the stop.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the
signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench,
info)`. The signal starts 2,000 clocks after setup() returns and plays while receive() runs;
`info["clocks"]` is its length and `info["messages"]` how many messages it carries.
receive() returns the list of messages, in order, each exactly as "One message" defines, at
most 2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the
messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the
chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN,
and may not write pin registers or pin configuration. The firmware does the receiving:
finding edges, recovering bits and timing, and assembling fields happen on the chip. The
host only collects words and splits or joins them into the message's fields (shifts, masks,
byte order); it may drop check fields. Decoding samples, durations or line codes on the host
is "pass with host help", not a pass.

**Judging.** The hidden test draws 10-16 messages, builds the sender's signal with timing
inside the limits above, plays it into the pins on the reference model at this clock and
compares your returned list with the messages sent: all right, in order, none missing, none
extra. It then reruns the same hand-in on the chip's RTL, where every host access goes over
SPI and takes about 220 clocks (1 to 3 on the model): firmware that needs the host to empty
a FIFO quickly can pass on the model and lose data on the chip. You get one hand-in; there
is no second.
