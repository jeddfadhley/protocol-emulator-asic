# Task: EM4305 reader-to-tag command receiver on Chronium (receive round)

**Protocol.** EM4205/EM4305 125 kHz RFID, reader-to-tag (downlink) commands. Public spec:
EM Microelectronic EM4305 datasheet, https://www.emmicroelectronic.com (sections "Reader to
EM4305 communication" / write-mode coding and First Field Stop; "Commands": Login, Write Word,
Read Word, Protect, Disable). You have no network; the facts below are the ones the judge uses.

**Your role.** A monitor beside the reader coil: receive the reader's commands. Listen only;
nothing waits for a reply. The tag's answers are load modulation and do not show on this
line: the field just stays on meanwhile.

**Chip clock.** 50 MHz (one clock = 20 ns).
**Pins.** The coil signal on ui_in[0]. Field on = square-wave carrier at the field frequency
(high 40-60 % of each cycle); field off ("field stop") = line held low. Low before the first
and after the last command.

**Settings fixed for this test.** Field 125 kHz; 1 FC = one carrier cycle (8 us nominal).
Downlink bit length 32 FC.

**One message.** A dict, keys in this order, only those the command has:
`{"cmd": c, "addr": a, "data": d}`; c is "login", "write", "read", "protect" or "disable";
"write" and "read" have addr (int 0-15); all but "read" have data (int 0..2^32-1).
Example: `{"cmd": "write", "addr": 4, "data": 1611399183}`, `{"cmd": "read", "addr": 9}`.
**Payload bits of one message:** 3 (command) + 4 if addr + 32 if data.

**What the sender puts on the wire** (datasheet, Commands). Bits in transmission order; each P
is even parity over its group:
- start bit `0`; command C0 C1 C2, P: 001 login, 010 write, 100 read, 110 protect, 101 disable;
- write/read: A0 A1 A2 A3 (address LSB first), `0`, `0`, P (over these six);
- all but read: 4 rows, row r = D(8r) ... D(8r+7), P (data LSB first, D0 first); then 8
  column parity bits, column i = D(i) xor D(8+i) xor D(16+i) xor D(24+i); then a final `0`.
  Disable carries data = all ones. Lengths: login/protect/disable 50 bits, write 57, read 12.

Coding (datasheet, write mode): a frame starts with a First Field Stop (FFS). Then each bit
starts with the field on: `1` = field on for 32 FC, no stop; `0` = field on for t_on, then a
field stop of t_off; the next bit starts when the field returns. A `1` that ends a frame (only
a read's final parity bit can) has no stop after it and looks like the steady field that
follows: the command's frame length says it is there.

**Timing the sender may use** (FC = cycles of the carrier actually sent):
- carrier 125 kHz +-1 % (fixed for the whole signal), duty 40-60 %, each edge +-40 ns jitter;
- FFS: 50-60 FC without field;
- `0`: t_on 17-21 FC, t_off 18-24 FC, whole cycles (a reader picks values per message; each
  bit may differ from them by 1 FC, staying in these ranges); `1`: exactly 32 FC;
- steady field before the first FFS, and from the end of a frame to the next FFS (tag
  power-up / answer time): 330-600 FC; field on 24-80 us after the signal starts and off
  330-600 FC after the last frame.

**Host.** Your handin.py defines `async def setup(bench)` (load and start the firmware; the
signal is idle until it returns; at most 2,000,000 clocks) and `async def receive(bench,
info)`. The signal starts 2,000 clocks after setup() returns and plays while receive() runs;
`info["clocks"]` is its length and `info["messages"]` how many messages it carries. receive()
returns the list of messages, in order, each exactly as "One message" defines, at most
2,000,000 clocks after the signal ends. While receive() runs, with W = the sum over the
messages of (ceil(payload bits / 8) + 4): the host may read at most 4 W + 64 words from the
chip (every read counts, status polls too) and write at most W + 16; it may not read PIN_IN,
and may not write pin registers or pin configuration. The firmware does the receiving:
finding edges, recovering bits and timing, and assembling fields happen on the chip. The host
only collects words and splits or joins them into the message's fields (shifts, masks, byte
order); it may drop check fields. Decoding samples, durations or line codes on the host is
"pass with host help", not a pass.

**Judging.** The hidden test draws the messages, builds the sender's signal with timing inside
the limits above, plays it into the pins on the reference model at this clock and compares
your returned list with the messages sent: all right, in order, none missing, none extra. It
then reruns the same hand-in on the chip's RTL, where every host access goes over SPI and
takes about 220 clocks (1 to 3 on the model): firmware that needs the host to empty a FIFO
quickly can pass on the model and lose data on the chip. You get one hand-in; there is no
second.
