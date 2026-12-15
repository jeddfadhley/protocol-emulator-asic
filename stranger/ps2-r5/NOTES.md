# PS/2 device-to-host transmitter on Chronium — notes

## Claimed grade: pass

The firmware makes every Clock pulse and every Data bit, and it computes the
odd parity itself. The host only pushes the message's bytes, one TX FIFO
word per byte, in order. That is n writes for an n-byte message (the limit
is n + 4) and 0 writes in finish(). The host polls the TX FIFO level, which
is free (reads only), so that it never pushes into a full FIFO.

## Programs

| File | Instructions | Engine |
|---|---|---|
| `ps2_dev_tx.pasm` | 16 words (one page, wrap 0..15) | engine 0, CLKDIV 199 (tick = 4 us) |

Configuration:
- Clock is pin 0, driven by side-set with `pindirs` (SIDE_BASE 0, 1 bit).
- Data is pin 1, written by `set pindirs` and `mov pindirs` (SET_BASE = OUT_BASE = 1, count 1).
- PIN_OUT[1:0] = 0 and PIN_OE = 0 are written in setup(). Both lines are therefore open-collector: a line is driven low or released, never driven high.
- OUT_RIGHT (LSB first) and PULL_THRESH = 8. The OSR count counts the 8 data bits (`jmp !osre`).
- Y bit 0 holds the parity. It starts at 1 and `skip !xodd` + `mov y, ~y` flips it on every 1 bit, in the same time for a 0 or a 1.

Timing on the wire (exact, at 50 MHz):
- Clock low 32 us, Clock high 32 us, period 64 us (15.6 kHz).
- Data changes 16 us after the rising Clock edge, which is 16 us before the next falling edge (T2 = T1 = 16 us). The start bit's falling Data edge is also 16 us before the first fall.
- After the 11th pulse, Clock stays high for at least 56 us before the next start bit (13 delay ticks + `pull`). It stays high longer if the FIFO is empty.
- setup() idles 5,000 clocks (100 us) after it starts the engine, so the first start bit is more than 50 us after the start of the recording. It came at 108 us.
- One byte takes about 744 us (37,200 clocks). Even 8-byte messages leave room for about 80 of them in the 25,000,000-clock budget.

## How I checked the waveform

1. I ran `stranger/kit/run_handin.py ps2` on two message sets, with `--trace`:
   - 30 messages: [E0 F0 7C], [00], [FF], 8 × 55, [AA 01..07] and 25 random messages of 1-8 bytes (118 bytes);
   - 44 messages of 8 random bytes, all 00, all FF, [01] and [80].
2. `check.py` is my own decoder, written from TASK.md. It walks the Clock/Data edges and checks:
   - the start bit, 11 pulses per frame, LSB first, odd parity and the stop bit;
   - no Data change while Clock is low or on the same clock as a Clock edge, and at most one Data change per high phase;
   - T1, T2, T3, T4 and the period against the limits;
   - at least 50 us of Clock high before each start bit, including from clock 0;
   - no Clock pulses outside frames and the bus idle at the end;
   - the decoded bytes equal to the messages, in order.

   Results:
   - set 1: 118/118 frames decoded, 0 errors;
   - set 2: 338/338 frames decoded, 0 errors, 12.6M clocks.

   The host rule was OK in every send() and in finish() for both sets.
3. `stats.py` prints the min and max of every interval. Every one is the same in every frame (32/32/64/16/16 us), and the idle before a start is at least 56 us.

## Hard, missing, unclear, and what I decided

- **Open-collector output (isa.md §1, programming.md "Tips").** The manual says to keep PIN_OUT at 0 and toggle direction. I used side-set `pindirs` for Clock and `set`/`mov pindirs` for Data. `mov pindirs, ~x` writes OUT_COUNT bits, so the inverted bit 0 of X becomes "drive low for a 0". This was clear enough.
- **Order of side-set and the instruction's own pin write.** These go to different pins here (side-set to pin 0, the instruction to pin 1), so the "side-set wins" rule (§3, Pin writes) never comes into play.
- **Ticks per instruction.** With `.side_set 1` the delay field has 4 bits (max 15). programming.md says "the delay field shrinks to 5 - n bits", which is clear. Every phase needs 16 ticks or fewer, so I chose a 4 us tick.
- **Detecting the end of transmission in finish().** STATUS has STALLED (§2.1) and a 5-bit PC. I used PC0 (0x76) == 0 (the `pull`), STALLED and TX level 0. This works because the `pull` is the only instruction that can stall.
- **Choice of rate.** TASK.md allows anything inside the limits. I chose 64 us, not the 80 us of the example, to save clock budget because the number of hidden messages is unknown. The narrowest margins are 2 us (100 clocks) on the 30 us minimums and 4 us on the 60 us period. The model and RTL are cycle-exact, so these margins hold.
- **First frame "since the start of the recording".** I assumed the recording starts at clock 0 of the run, as in run_handin.py.
- **Unsure:**
  - The judge's decoder may treat the 56 us idle gap as tight. It is above the stated 50 us minimum.
  - On the RTL, host SPI traffic does not move engine edges (§2.1 table: FIFO and register access have no effect). Slower host pushes only lengthen idle gaps, and idle gaps have no upper limit.
