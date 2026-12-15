# Task: LPC bus monitor on Chronium (receive round)

**Protocol.** Intel Low Pin Count (LPC) Interface. Public spec:
https://www.intel.com/content/dam/www/program/design/us/en/documents/low-pin-count-interface-specification.pdf
(LPC Interface Specification rev 1.1, Aug 2002: §2 signals, §4.2 cycle fields, §5.1 memory and §5.2 I/O
read cycles; clock/signal timing by reference to PCI Local Bus Spec 2.2 §4.2.3). The facts below are what the judge relies on.

**Your role.** Bus monitor: watch a host's read cycles and the peripheral's reply. Listen only: never drive a pin; nobody waits for you. **Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** LAD[0..3] on ui_in[0..3] (idle 1111, pulled up); LCLK on ui_in[7] (stopped low before and after the traffic);
LFRAME# on uio[0] (idle high).

**Settings fixed for this test.** Only target read cycles: I/O read (16-bit address) and memory read (32-bit address),
one data byte each. LCLK is slower than the PCI 33 MHz (allowed: PCI 2.2 §4.2.3.1, the clock may run at any rate up
to 33 MHz and stop low), see Timing; the 33 MHz clock is too fast for a 50 MHz sampler.

**One message.** One read cycle: a dict `{"cycle": "io_read" | "mem_read", "addr": int, "data": int}`;
addr 0..0xFFFF for io_read, 0..0xFFFFFFFF for mem_read; data 0..255 (the byte the peripheral returned).
Example: `{"cycle": "mem_read", "addr": 4290510848, "data": 165}`. 12 messages per test.
**Payload bits of one message:** 3 (cycle type/direction) + address width (16 or 32) + 8 (data).

**What is on the wire for one message** (one LAD nibble per LCLK cycle; fields of §4.2.1, order of §5.1/§5.2;
in each nibble LAD[0] is bit 0):
1. START: LFRAME# low and LAD = 0000 (cycle for a target), for 1 or 2 clocks (the host may hold LFRAME#
   several clocks; the last START counts). LFRAME# is high for every later clock of the cycle.
2. CYCTYPE+DIR, 1 clock: LAD[3:2] type, LAD[1] direction, LAD[0] reserved 0: 0000 = I/O read, 0100 = memory read.
3. ADDR: 4 clocks (I/O) or 8 clocks (memory), most significant nibble first.
4. TAR, 2 clocks: 1111, 1111 (host drives 1111 then floats; pull-ups hold 1111).
5. SYNC, 1 clock: 0000 = ready. The peripheral here never inserts wait states.
6. DATA, 2 clocks: the byte, least significant nibble first. 7. TAR, 2 clocks: 1111, 1111 (bus handed back).
Between cycles LFRAME# is high and LAD 1111; the next START may come on the clock right after the last TAR.

**Timing the sender uses** (all values per LCLK cycle, independently, in whole 20 ns steps). As in PCI
(2.2 §4.2.3), a value driven for one LCLK cycle is changed after a rising edge and is the one present at the
next rising edge, where it is sampled:
- LCLK high 40..80 ns, low 40..80 ns (period 80..160 ns, 6.25..12.5 MHz; varies cycle by cycle).
- LFRAME# changes while LCLK is high, 20 ns after the rise at the earliest and 20 ns before the fall at the latest.
- LAD changes while LCLK is low: at the falling edge at the earliest, 20 ns before the next rise at the latest.
  So at a rising edge LAD has been stable >= 20 ns and stays >= 40 ns; LFRAME# has been stable >= 20 ns and stays >= 20 ns.
- Idle clocks between cycles: 0..6. LCLK is first stopped low for 24 us, then runs 2..6 idle clocks before
  the first START; after the last TAR it runs 2..6 idle clocks and stops low.
Tolerance corners tested: all shortest (40/40 ns, earliest changes, 1-clock START, no gaps) and all longest.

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
