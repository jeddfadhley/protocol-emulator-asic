# miller (ISO/IEC 14443 Type A PCD->PICC, modified Miller) on Chronium

## Claimed grade: **pass**

Everything in the signalling comes from the firmware (`miller_tx.pasm`, engine 0):
the modified-Miller coding (X/Y/Z, including "0 after 1 = Y"), S, E, the odd
parity bit of each byte, all bit/half-bit timing, pause length and the gaps
between frames. The host only pushes the message's fields into the TX FIFO:

- standard frame: `[n, b0, b1, ..., b(n-1)]`, one byte per word: n + 1 words (limit n + 4);
- short frame: `[0, v]`: 2 words (limit 5).

The header is the byte count n (1..256); 0 marks a short frame. finish() uses no writes
(it only reads STATUS and PC0).

## Programs and instruction counts

| File | Words | Notes |
|---|---|---|
| `miller_tx.pasm` | 64 (one full page; 52 executed words + 12 never-executed `nop`s that place the two state words at 62/63) | engine 0, CLKDIV 1 |

`handin.py` (host), `check.py` (my decoder/checker), `slowhost.py` (slow-host runner) are tools, not firmware.

## Timing chosen

- CLKDIV = 1, so 1 tick = 2 clocks = 40 ns.
- Half bit (64/fc) = 118 ticks = **236 clocks**, bit = 472 clocks. That is fc = 3200/236 MHz
  = 13.5593 MHz, 0.7 kHz from 13.56 MHz (tolerance +/- 7 kHz; the exact 64/fc is 235.99 clocks).
  Every pause in a frame is at an exact multiple of 236 clocks from S: no drift at all.
- Pause (t1) = 63 ticks = **126 clocks = 2.52 us** (allowed 2.07-2.99 us).
- Gap: after E's bit the engine pulls the next header, then waits 1024 ticks (2048 clocks)
  before S. Measured last pause -> next S: 5.2 bits (last pause Z) / 5.7 bits (last pause X),
  required 4 / 4.5. Before the first S: 2161 clocks of carrier (required 944).

## How it works

Per bit (T0 = first-half slot): first half pin = x in state A (previous bit 0 or S), stays high in
state B (previous bit 1); at T0+63 ticks high; at T0+118 pin = ~x (pause iff bit 1); at T0+181 high.
Then a fetch takes the next bit, every path exactly 52 ticks (data bit from the OSR; parity; next
byte via a blocking `pull`; E; end). The previous bit is kept in ISR as `0xFFFE | bit`
(`mov isr, ~null` + `in x, 1`), and `mov pc, isr` dispatches to word 62 (state A: `jmp emA`) or
word 63 (state B: `set pins, 1`, then wrap to the shared emitter). Parity: the CRC unit set as a
1-bit CRC (CRCPOLY 0x8000, CRC_OUT) is a running XOR of the bits shifted out; `mov x, ~crc`,
`mov osr, ::x`, `out x, 1` gives the odd-parity bit. Flag 0 marks "parity still to send". The
OSR count (PULL_THRESH 8) counts the 8 data bits; for the short frame the 7-bit value is
pre-shifted so the OSR count starts at 1.

## How I checked the waveform

1. `python3 stranger/kit/run_handin.py miller MSGS.json --trace ...` (the judge's runner and
   host-word rule; "host rule: OK" in every run).
2. `stranger/miller/check.py`, written from TASK.md only: takes pin 8 from the trace; checks
   every low period against 28/fc..40.5/fc (+/- 1 clock); splits frames; for each frame searches
   for one fc in 13.56 MHz +/- 7 kHz such that every pause start is n x 64/fc after S within
   +/- 1 clock; checks the carrier before the first S, the gap rule (4 bits after a Z, 4.5 after
   an X), the final level; decodes Miller (X = 1, Z = 0, Y after 1 = 0, Y after 0 = end, the 0
   before it is E) and compares with the messages (LSB first, odd parity per byte, short frame
   7 bits without parity).
   I checked that it does catch errors: with one flipped bit in the expected messages it
   reports those frames; and my first firmware build (a 1-tick slip) failed its grid and pause
   checks (pauses of 124 clocks, bit of 470) before I fixed it.
3. Measured directly from the trace: all pause offsets mod 236 = 0 in every frame.
4. Messages: 0x26/0x52 short frames, short 0 and 127, [0x93, 0x20], [0x00], [0xFF], 256-byte
   random frames, 25-message random sets (4 seeds) mixing short and 1..256-byte frames.
5. `slowhost.py` re-runs the hand-in with 250-400 idle clocks added to every host access
   (roughly an SPI word on the RTL bench): still passes, so the FIFO stays ahead of the
   firmware. Byte 0 of a frame has > 2000 clocks to arrive after its header (the gap
   is spent after the header pull); later bytes have ~4200 clocks each.

## Manual: what was hard, missing or unclear

- isa.md 2.1 / 3 (Next PC, wrap): it is clear that wrap only applies to a non-jumping
  instruction at WRAP_TOP, which I rely on (word 63 wraps to the emitter). Good.
- isa.md 3, "OUT destinations / MOV destinations": `mov pc, src` "uses the low 6 bits of the value as
  the word in the page"; it is not said explicitly whether that word is relative to ORIGIN. I used
  ORIGIN 0, so it does not matter here (the model adds ORIGIN at fetch).
- isa.md 2.3 does not say outright that a 1-bit CRC (parity) works; I derived it from the LFSR
  formula (with CRC in {0, 0x8000}, CRC<<1 is 0, so CRC[15] is the XOR of the bits fed).
  CRC_OUT feeds every `out dst, 1` whatever dst is (also `out null, 1`); the text says "every
  completed OUT dst, 1", which I read that way, and the model agrees.
- The delay field is only 5 bits (max 32 ticks per instruction), and a 236-clock half bit at
  CLKDIV 0 would not fit the 64-word page with this design; CLKDIV 1 halved the padding.
  programming.md does not discuss choosing CLKDIV for half-clock-free even timings; nothing was
  missing, it is just a design choice.
- The reset strap (isa.md 1): on the reference bench `ui_in[7]` is low, so pin 8 is low on clock 0
  and goes high on clock 1 (my first host write, PIN_SET). It is a rising edge, not a pause
  (TASK.md: a pause begins on a falling edge). I cannot avoid that one clock from firmware.
- `--timing` (programming.md, Assembler) needs `pemu/timing.py`, which is not in sw/pemu here; I
  counted ticks by hand and verified on the model instead.

## Decisions I was unsure about

- 236 clocks per half bit instead of an exact 64/fc (235.99): TASK.md allows one fc within
  +/- 7 kHz per frame; 236 gives 13.5593 MHz, well inside, and makes the grid exact.
- Pause length 126 clocks (2.52 us), near the middle of 2.07-2.99 us.
- Host word layout (header n or 0, one byte per word) is my own split of the message's fields;
  the header is only the length / frame type, no protocol work.
- Gap: I keep ~4.3 bits of carrier between the end of E's bit and the next S (more than the
  minimum 3) and between setup and the first S.
- finish() waits until the engine is stalled on the next header pull with an empty FIFO, then
  1500 more clocks (E's Y plus two Y), so the recording ends on carrier.
