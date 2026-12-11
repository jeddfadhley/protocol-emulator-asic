# EM4305 reader-to-tag transmitter on Chronium — notes

## Claimed grade: **pass**

The firmware makes every bit and every edge on pin 8 (uo_out[0]). It also
computes every check bit: the command pattern and its parity, the address
parity, the four row parities and the eight column parities. The host only
passes the message's fields, 3 words per message (limit 9):
`cmd_index | addr << 2` (login 0, write 1, protect 2; addr 0 when there is
none), then `word[15:0]` and `word[31:16]`. The host does no bit, parity or
timing work. finish() uses no writes. send() and finish() only read FLAGS and
STATUS, to wait until engine 1 is idle.

## Design

- **Engine 0, `carrier.pasm`, 4 instructions, CLKDIV 99** (one tick = 100
  clocks). Its loop is exactly one RF period (400 clocks): `skip flag 1`,
  `set pins 1`, `set flag 0`, `set pins 0`. The pin is high for 200 clocks and
  low for 200. When flag 1 is set, the skip cancels the rising edge, so that
  whole period stays low. A field stop is therefore always a whole number of
  periods, counted from the end of a complete low half, and the next burst
  starts with a rising edge. Flag 0 is a once-per-period tick.
- **Engine 1, `sequencer.pasm`, CLKDIV 0, never drives a pin.** It waits on
  flag 0, so it counts periods, and sets or clears flag 1 within about 12
  clocks of each tick. Engine 0 reads flag 1 200 clocks after the tick. Each
  bit is subroutine SB: 16 periods on, then 16 more periods either on (a 1)
  or off (a 0). The First Field Stop is 55 periods off. After each command the
  field runs for 400 counted periods plus at least 1 resync period before the
  engine goes idle. The row and address parity is flag 2, toggled by each 1
  sent; it returns to 0 after every parity bit. The column parity uses the CRC
  unit as an x^8+1 fold (CRCPOLY 0x0100, CRC_OUT on `out y, 1`). After the 32
  data bits, CRC[15-j] = Pj, and `mov osr, ::crc` gives P0..P7 LSB first,
  followed by a 0 bit that serves as the stop bit.
- The result is exact: high halves are 200 clocks, cycles 400, the FFS
  22,000 clocks off, each write gap 6,400 clocks off, and 401 periods of
  field before every FFS and after every command. The field keeps running
  after finish().

## Instruction counts

- `carrier.pasm`: 4 words.
- `sequencer.pasm`: 125 words in two pages. 101 of them are real
  instructions (each `ljmp` is 2 words); the other 24 are `nop`s that pad
  page 0 so that page 1 starts at word 64. Page 0 holds every call site, so
  every return address is in page 0. Page 1 holds the start/idle/header/FFS
  code and SB.

## How I checked the waveform

`check_em4305.py` (in this folder) is my own checker, written from TASK.md.
It reads the `run_handin.py --trace` file and measures every carrier cycle,
high half, field stop and burst length. It checks each limit TASK.md lists:
cycle 396..404, high 180..220, FFS 21.6k..22.4k, gaps 6.0k..6.8k, bursts of
16 + 32k cycles, at least 400 periods before each FFS and after each frame,
and no other field stops. It then decodes the bits and compares each frame
with an encoder written separately from TASK.md's command format.

- 12 messages: the TASK.md example, all-ones and all-zero words, addresses 0
  and 15, and random messages of all three commands. Result: all frames
  match and all limits are met (with the earlier 416-period idle).
- 6 messages, rerun with the final 400 + 1 period idle: OK.
- I checked frame 0 (write, addr 5, 0x12345678) by hand:
  `0 0101 1010000 000111100 …`.

The host-word rule was OK in every run (3 writes per send, 0 in finish).

## Manual: what was hard, missing or unclear

- **`skip` + `ljmp`** (isa.md 2.5 and "Program memory and pages"): `ljmp` is
  two words, so a `skip` cancels only the `page` and the `jmp` still runs, in
  the current page. Neither section warns about this. I write
  `skip` + `jmp` + `ljmp` instead.
- **No label values as immediates** (programming.md, Syntax): `set y, label`
  is rejected, so a computed return address (`mov pc, isr`) needs constants.
  I wrote them as `.define`s, and handin.py asserts that each one equals its
  label.
- **Flag syntax** (programming.md, Instructions): it is `set flag, n` with a
  comma, but `wait 1 flag n` and `skip flag n` take none. My first try
  without the comma got the error "clr only applies to flags".
- **CRC bit positions** (isa.md 2.3): the manual says the register is
  left-justified, but not where a short polynomial's result lands. I derived
  that the x^8+1 fold puts Pj at bit 15-j, and the checker confirms it.
- **Flags across engines** (isa.md "Event flags"): clear. The one-clock
  visibility delay and the sticky flags are what I rely on for the period
  tick. Before the FFS, engine 1 clears flag 0 and then waits, so that it
  never acts on a stale tick.
- **Wrap across pages** (isa.md 2.1 / register table): wrap is 9-bit, with
  the page bits in TRAP. `config_writes` handles this. I use wrap to fall
  from page 0 to page 1 for free.

## Decisions I was unsure about

- **Command index:** the host sends the command as a small index (0/1/2).
  The C0..C2 pattern and its parity come from a table in the firmware. I
  read "fields as given" as allowing this encoding of the `cmd` string.
- **Field time margin:** 401 periods of field between commands is a margin
  of one period over the 400 minimum. I chose it to keep many messages well
  inside 30 M clocks: a 57-bit command plus its idle field is about 0.91 M
  clocks, a 50-bit one about 0.82 M.
- **When send() pushes:** send() waits until the previous command, and its
  field time after, has finished. Only then does it push the next message,
  so the 4-word TX FIFO never overflows. This also matches how slowly the
  RTL's SPI delivers words.
- **Start-up:** the field starts at setup(), with the pin cleared first, and
  then runs continuously. A field stop happens only inside a command.
