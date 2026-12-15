# Task: SDA 2506-5 serial EEPROM bus monitor on Chronium (receive round)

**Protocol.** Siemens SDA 2506-5, 1-Kbit (128 x 8) nonvolatile memory with a 3-line serial
interface (CLK, DATA, CE#). Public spec: Siemens data sheet "SDA 2506-5 Nonvolatile Memory
1-Kbit E2PROM" (e.g. via https://www.alldatasheet.com/view.jsp?Searchword=SDA2506), sections
"Pin description", "Functional description" (read / write / erase) and the timing diagrams.
You have no network; the facts below are the ones the judge relies on.

**Your role.** A bus monitor between a controller and the memory. Listen only: the chip must
never drive a signal pin, and nothing waits for a reply. For a read, the signal carries the
memory's normal reply (the data byte it drives on DATA), as a monitor on the bus sees it.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** CLK on ui_in[0] (idles low); DATA on ui_in[1] (idles high, released, pull-up);
CE# on ui_in[2] (idles high).

**Settings fixed for this test.** 7-bit address (128 bytes), 8-bit data, bits sent LSB first,
one byte per read.

**One message.** One command, as a dict: `{"op": "read", "addr": a, "data": d}`,
`{"op": "write", "addr": a, "data": d}` or `{"op": "erase", "addr": a}`, `a` in 0..127, `d` in
0..255 (for a read, `d` is the byte the memory put out). Example:
`{"op": "write", "addr": 127, "data": 0}`.
**Payload bits of one message:** control bit (1) + address (7) + data (8) = 16 for a read;
+ 1 write/erase selector = 17 for a write; 1 + 1 + 7 = 9 for an erase.

**What the sender puts on the wire** (Functional description, timing diagrams).
- Shift-in, CE# high: the controller sets DATA while CLK is low; the bit is taken at the rising
  CLK edge. Write: 16 bits D0..D7, A0..A6, C. Read and erase: 8 bits A0..A6, C. C (the last
  bit) = 0 read, 1 program. Then CE# falls (CLK low) to execute.
- C = 1: the DATA level at the falling CE# edge selects write (DATA low) or erase (DATA high);
  DATA keeps that level and CE# stays low for the programming time, then CE# rises.
- C = 0 (read): the memory puts D0..D7 (LSB first) on DATA, one bit per CLK pulse: it drives
  the bit shortly after the rising CLK edge and holds it until after the falling edge (sample
  at the falling edge). After 8 pulses CE# rises.
- Between commands: CE# high, CLK low, DATA released high (it may change to the next command's
  first bit while CE# is high and CLK is low).

**Timing the sender may use** (drawn per pulse / per command, within the data sheet's limits
as real controllers, which bit-bang this bus, use them):
- CLK high time 5 to 20 us; CLK low time 5 to 20 us (about 25 to 100 kHz).
- DATA (controller) changes at least 1 us after a falling CLK edge and at least 1 us before
  the next rising edge. Read: memory output delay 0.5 to 2 us after the rising CLK edge.
- CE# to first rising CLK edge, and last falling CLK edge to CE#: 5 to 20 us (read).
- CE# high between commands: 5 to 100 us. Write/erase programming time (CE# low): 5 to 10 ms.
- Every edge is clean (no glitches); all variation is within the ranges above.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the
signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench, info)`.
The signal starts 2,000 clocks after setup() returns and plays while receive() runs;
`info["clocks"]` is its length and `info["messages"]` how many messages it carries. receive()
returns the list of messages, in order, each exactly as "One message" defines, at most
2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the
messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the
chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN,
and may not write pin registers or pin configuration. The firmware does the receiving: finding
edges, recovering bits and timing, and assembling fields happen on the chip. The host only
collects words and splits or joins them into the message's fields (shifts, masks, byte order);
it may drop check fields. Decoding samples, durations or line codes on the host is "pass with
host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside
the limits above, plays it into the pins on the reference model at this clock and compares
your returned list with the messages sent: all right, in order, none missing, none extra. It
then reruns the same hand-in on the chip's RTL, where every host access goes over SPI and
takes about 220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO
quickly can pass on the model and lose data on the chip. You get one hand-in; there is no
second.
