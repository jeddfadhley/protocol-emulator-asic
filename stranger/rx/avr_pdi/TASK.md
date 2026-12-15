# Task: AVR XMEGA PDI receiver on Chronium (receive round)

**Protocol.** Atmel (Microchip) Program and Debug Interface, PDI. Spec: Atmel XMEGA AU Manual
(Atmel-8331, www.microchip.com), chapter "PDI - Program and Debug Interface": PDI Physical (Enabling, Disabling, Frame Format and
Characters, Serial Transmission and Reception, Direction Change), PDI Controller (Instruction Set,
NVM Programming Key), register description (STATUS, RESET, CTRL). The judge uses the facts below.

**Your role.** A bus monitor on the PDI link. Listen only; nobody waits for you.

**Chip clock.** 50 MHz (one clock = 20 ns).

**Pins.** PDI_CLK (the target's RESET pin) on ui_in[0]; PDI_DATA on ui_in[1]. Both idle high.

**Settings.** PDI_CLK about 1 MHz (see timing). Frames: 1 start, 8 data, even parity, 2 stop bits.

**One message** = one PDI instruction, a dict with `"op"` (one of `"LDS" "LD" "STS" "ST" "LDCS"
"REPEAT" "STCS" "KEY"`), `"data"` (list of ints) and, by op: LDS/STS: `"asize"` (1-4) and `"dsize"`
(1-4) from the instruction byte, `"addr"` (int); LD/ST: `"ptr"` (0-2) and `"dsize"`; LDCS/STCS: `"reg"`
(0-2); REPEAT: `"dsize"`. `data`: the data items in wire order, each `dsize` bytes (1 for
LDCS/STCS, 8 for KEY) as one little-endian int. One item, except LD/ST right after REPEAT n: n+1
items; REPEAT's item is n. For LDS, LD, LDCS the items are the device's reply. 12-17 messages. E.g.
`{"op": "STS", "asize": 4, "dsize": 2, "addr": 16777674, "data": [65535]}`.
**Payload bits:** 8 (instruction byte) + 8 x asize + 8 x (bytes in all data items).

**On the wire** (PDI Physical; Instruction Set). Character: start bit 0, 8 data bits LSB first, even
parity bit, 2 stop bits 1. Idle bits are 1. The sender changes PDI_DATA after a falling PDI_CLK edge;
it is sampled on the rising edge; PDI_CLK runs all the time between the first and last bit.
Instruction byte: bits 7-5 opcode (LDS 0, LD 1, STS 2, ST 3, LDCS 4, REPEAT 5, STCS 6, KEY 7).
LDS/STS: bits 3-2 = address bytes-1, bits 1-0 = data bytes-1. LD/ST: bits 3-2 pointer mode (0 *(ptr),
1 *(ptr++), 2 ptr), bits 1-0 data bytes-1. LDCS/STCS: bits 3-0 register (0 STATUS, 1 RESET, 2 CTRL).
REPEAT: bits 1-0 count bytes-1. KEY: 0xE0. Unused bits are 0. Multi-byte fields little-endian.
Programmer sends: instruction byte, then address (LDS/STS), then data (STS, ST, STCS, REPEAT count,
KEY's 8 bytes, the NVM key 0x1289AB45CDD888FF). REPEAT count n makes the next instruction (always LD
or ST here) carry n+1 data items. For LDS, LD, LDCS the device answers on the same PDI_DATA wire
(you see the normal reply): after the programmer's last stop bit, the guard time of idle bits (128
after enable; then 2-128 per the last STCS to CTRL, GUARDTIME bits 2-0: 0=128, 1=64, 2=32,
3=16, 4=8, 5=4, 6/7=2), then its data characters back to back, clocked by the same PDI_CLK.
Session: PDI_DATA high (both lines high) 20-40 us, then 16-24 PDI_CLK cycles of idle (Enabling),
the instructions, 2-12 idle bits, then PDI_CLK stops high (PDI disables itself, Disabling).

**Timing the sender may use** (the spec fixes no PDI_CLK rate: the programmer drives it; below
~10 kHz the PDI disables). Session rate 0.9-1.1 MHz, each period +-5 % more: any period
864-1167 ns; high phase 40-60 % of each period; PDI_DATA changes 0-100 ns after the falling edge; 0-12 idle bits between instructions,
0-2 idle bits between the programmer's characters within one instruction, none between the
device's characters. No BREAK is sent; parity is always right.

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
