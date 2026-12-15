# Task: STM8 SWIM receiver on Chronium (receive round)

**Protocol.** STM8 Single Wire Interface Module (SWIM). Public spec: ST UM0470 "STM8 SWIM
communication protocol and debug module", https://www.st.com/resource/en/user_manual/um0470-stm8-swim-communication-protocol-and-debug-module-stmicroelectronics.pdf
(sections: SWIM entry sequence; synchronization frame; low-speed bit format; frame
format, parity, ACK; commands SRST/ROTF/WOTF). No network: the facts below are the ones the judge relies on.

**Your role.** Bus monitor on the SWIM line of one debug session: you see the host (debugger) and the target (STM8). Listen only: never drive the pin; nobody waits for you.

**Chip clock.** 50 MHz (one clock = 20 ns). **Pins.** SWIM on ui_in[0]; open drain with pull-up, idles high.

**Settings fixed for this test.** Low-speed mode (the mode after entry; the test never
switches to high speed). SWIM clock = target HSI/2, nominal 8 MHz. No NACKs, no retries.

**One message** = one SWIM command, a dict: `{"cmd": "SRST"}`, or
`{"cmd": "ROTF" or "WOTF", "addr": int 0..0xFFFFFF, "data": [int 0..255, ...]}` with
1..255 bytes. ROTF: the bytes the target sent; WOTF: the bytes the host wrote. The
count on the wire is len(data). Example: `{"cmd": "WOTF", "addr": 32640, "data": [160]}`.
receive() returns about 11-14 such dicts in wire order (SRST, ROTF and WOTF all occur). **Payload bits of one message:** 3 for SRST; 3 + 8 + 24 + 8 x len(data) otherwise.

**What is on the wire** (UM0470). Idle high, then the session start. Entry (host): a low
of 50-500 us, then 4 pulses at 1 kHz (each 0.5 ms high then 0.5 ms low), then 4 at 2 kHz
(0.25 ms high, 0.25 ms low), then released high. Synchronization frame (target), 1-8 us
later: low for 128 SWIM clocks (about 16 us). Then the commands. A low longer than one bit is never a bit.

Bit (low speed): starts with a falling edge, lasts 22 SWIM clocks. '0' = 20 clocks low
+ 2 high; '1' = 2 low + 20 high. Bits of one frame follow back to back.
Frame: start bit ('0' when the host sends, '1' when the target sends), data bits MSB
first (3 for a command, 8 otherwise), parity bit (XOR of the data bits), then, 0-2 SWIM
clocks later, one ACK bit = '1' sent by the other side (always ACK in this test).
Commands (codes MSB first): SRST = 000, alone. ROTF = 001 and WOTF = 010 are followed by
host frames N (byte count, 1..255), then the address high, middle and low bytes
(24-bit address, MSB byte first), then N data frames: for WOTF sent by the host,
for ROTF sent by the target (each acknowledged by the host).

**Timing the sender may use** (the receiver must work over all of it):
- Target SWIM clock 7.6-8.4 MHz (8 MHz +-5 %, HSI RC tolerance), fixed for the
  session; the sync frame is 128 of its clocks. Bit = 22 clocks = 2.62-2.89 us.
- Host frames are timed at the target's clock within +-1 % (host syncs on the sync
  frame; drawn per command). Each frame's ACK uses the acknowledging side's clock.
- Every edge +-10 ns of jitter, on top of the 20 ns sample grid.
- Gap from the end of an ACK bit to the next start bit: 0-2 us within one command;
  2-10 us between commands and after the sync frame. Gaps are high. Signal: ~0.85-1.1 M clocks.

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
