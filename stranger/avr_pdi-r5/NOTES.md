# AVR PDI programmer on Chronium: notes

## Claimed grade: **pass**

The host passes only the message's fields: one header word that packs the
opcode number (the `op` name mapped to its PDI opcode, 0-7) and the small
fields as given (asize, dsize, ptr, reg, items/number of values), then one
word per operand byte (addr, value, ST values, REPEAT count and KEY split into
little-endian bytes). The firmware does all the protocol work:

- builds the instruction byte from the fields (opcode, `asize-1`, `dsize-1`,
  ptr, reg);
- counts the operand bytes it sends (a, a+d, n*d with the MAC, 1, d, 8) and
  the reply bytes it has to clock (d, n*d, 1);
- frames every byte: start bit, 8 data bits LSB first, even parity (made by
  the CRC unit as a 1-bit CRC, poly 0x8000), two stop bits;
- runs PDI_CLK at exactly 1 MHz (25 + 25 clocks) without a break from start
  to end, whatever the host does;
- sends 20 idle cycles with DATA high before the first frame;
- releases PDI_DATA after a load, clocks through the guard time and the
  reply, re-drives DATA high in the bit after the reply's last stop bit.

The host never computes parity, bit timing, the instruction byte or reply
lengths. finish() only reads (STATUS and PC0) until the FIFO is empty and the
data engine is back in its idle loop.

## Programs and instruction counts

| File | Engine | Words | Notes |
|---|---|---|---|
| `pdi_clk.pasm` | 1 | 4 | PDI_CLK by side-set on pin 8, sets flag 0 at every falling edge |
| `pdi_data.pasm` | 0 | 170 (161 instructions + 9 `nop` pads so the jump table starts page 1) | two pages, ORIGIN 0 |

Data engine structure: every bit starts with `wait 1 flag 0` (the clock
engine's falling-edge flag); the pin write is always the next instruction,
so DATA changes 2 clocks (40 ns) after the falling edge, while PDI_CLK is
low. All work between two waits takes well under 50 clocks (worst: header
decode of LD/ST with the MAC multiply, about 30 clocks), so no edge is ever
missed. If the TX FIFO is empty at a frame boundary the engine sends idle
(high) bits and keeps the clock running (allowed between frames).

Reply handling: instead of tracking G, the firmware waits for each reply
start bit, sampling DATA 34 clocks after the falling edge (in the high
phase, input synchronizer delay included), then clocks the other 11 bits of
the frame, for as many frames as the message expects. It gives up after 248
high bits (G is at most 128), so a silent target cannot hang the engine.

Header word layout ([2:0] = opcode): LDS/STS [5:3] asize, [8:6] dsize;
LD/ST [4:3] ptr, [7:5] dsize, [14:8] n; LDCS/STCS [6:3] reg; REPEAT [5:3]
dsize; KEY none. Host words per message = 1 + operand bytes = payload
bytes, under the limit of payload bytes + 4.

## How I checked the waveform

`.tmp/check.py` (my own, written from TASK.md): it runs the hand-in through
`stranger/kit/r5common.run` (the judge's host-word rule) with my own PDI
target model on the pins (samples on PDI_CLK rising edges, checks parity
and stop bits and goes silent on an error, follows REPEAT and STCS-to-CTRL
guard times, replies after G idle bits with random bytes, changing DATA
one clock after the falling edge). It records every pin on every clock and
checks:

1. >= 16 PDI_CLK cycles with DATA high before the first start bit;
2. every rise-to-rise and fall-to-fall period <= 5000 clocks to the end;
3. every high/low phase >= 3 clocks (they are all 25);
4. DATA changes only while PDI_CLK is low (both clocks around the change);
5. decodes every frame (start, 8 bits, parity, 2 stops) from both sides and
   compares the host bytes with the bytes TASK.md says each message puts on
   the wire, and the reply frames with what the target sent, in count and
   value.

Runs: a fixed list (the TASK.md example; LDS 4/4; STCS CTRL=7 so G=2 then
LDCS; REPEAT 63 + ST 64x4 bytes; REPEAT 63 + LD 64 items x 4 = 256 reply
bytes; STCS CTRL=0 back to G=128; KEY) plus random sequences of all eight
instructions, 10 seeds and over 300 messages, all clean. Also with a slow
host (150, 210, 900 and 37 extra clocks before each host access, to imitate
the RTL's SPI), all clean. A mutant with wrong parity is caught (target
frame error, decoder parity errors). `stranger/kit/run_handin.py` also
reports host rule OK and the word counts; from its trace, every DATA change
is exactly 2 clocks after a PDI_CLK falling edge.

## Hard, missing or unclear in the manual, and decisions

- **REPEAT operand size** (not in the manual; TASK.md says "then count"):
  I send the count as `dsize` bytes, little-endian, as the PDI REPEAT
  instruction does (its size field gives the operand size). If the judge
  expects a single count byte for every dsize, REPEAT with dsize > 1 would
  be wrong.
- **Pages** (isa.md "Program memory and pages", programming.md): it is
  clear that a `jmp` stays in its page, but I only found out by the
  assembler error that a jump table reached by `mov pc`/`out pc` must sit in
  one page with every target reachable; I used `page 1` + `mov pc, isr`
  into a table of `ljmp`s (2 words each, so the opcode is doubled in ISR).
  PC running on from page 1 into page 2 is allowed, so handlers straddle the
  boundary.
- **Input pins 8-14** read `ui_in`, not our own `uo_out`, so an engine cannot
  watch PDI_CLK on pin 8 (isa.md section 1 table); I used a flag from the
  clock engine instead. The flag timing ("engines see flags as they were
  before the clock", section 3 "Event flags") was enough to count the 2-clock
  data delay.
- **CRC for parity** (2.3): "every completed OUT dst, 1 feeds its bit" — I
  rely on it only feeding 1-bit OUTs, so the multi-bit `out x, 3` header
  extraction does not disturb it (the CRC is cleared at each frame anyway).
- **Engine 0 vs 1 priority on flags**: if the clock engine sets flag 0 in the
  clock the data engine's wait clears it, engine 1's set wins; this never
  happens in normal timing because every path is < 50 clocks.
- **Host op mapping**: the `op` string has to be encoded somehow; I encode
  it as its PDI opcode number. I consider that passing a field, not
  protocol work.
- The enabling sequence: idle DATA high is driven (OE on), and PDI_CLK
  starts from high (PIN_OUT set in setup) so its first edge is a falling
  edge. 20 idle cycles are sent, not 16, as margin.
