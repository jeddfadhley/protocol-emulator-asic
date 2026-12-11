# ir_sirc — Sony SIRC transmitter on Chronium

## Claimed grade: **pass**

The firmware does all of the protocol work. It picks the field widths from `bits`,
sends each field LSB first and times every mark, space and frame gap. The host pushes the
message's fields as they are given, one field per word: `bits`, `command`,
`address` and, for 20-bit frames, `extended`. That is 3 or 4 words per
message (the limit is 6 or 7). The host computes nothing.
In finish() the host only reads registers (0 writes).

## Programs

| File | Instructions |
|------|-------------|
| `sirc_tx.pasm` (engine 0) | 47 words (one page, origin 0) |

Configuration: CLKDIV = 2999, so one tick is 3000 clocks (60 µs) and T = 600 µs is
exactly 10 ticks. SET_BASE = 8, SET_COUNT = 1, OUT_RIGHT (LSB first), and no
autopull or autopush. Pin 8 is written only by `set pins`.

How it works: `pull` reads the bits word. The firmware works out the address width
(5 or 8 bits) and stores it in CRC; CRC_IN and CRC_OUT are off, so CRC is just a
spare register. It stores `bits` in ISR (no autopush). It then pulls the command
word and sends the start burst (40 ticks low, 10 ticks high). Each field has its own
bit loop: mark = 10 ticks, plus 10 more for a 1; space = 10 ticks on every path.
The code between fields (pulling the next word, the 20-bit test) runs inside the
10-tick space of the field's last bit. The loop path has a "head" `nop` with
the same tick count as that code, so the space length is the same either way.
After the frame, a 500-tick (30 ms) gap stays high. The shortest frame
(12 bits, all zeros) then gives a start-to-start period of 48.4 ms
(≥ 45 ms).

Host: setup() first writes PIN_OUT bit 8 high (the reset-low run lasted 1 clock on
the model), then loads the program, configures and starts engine 0. send() waits,
by reading STATUS, until the TX FIFO is empty, then pushes the message's 3–4 words.
These always fit in the 4-word FIFO. finish() polls until the engine is back
at PC 0, stalled on `pull`, with an empty FIFO. So the last frame and its gap
are complete, and the line is high.

## How I checked the waveform

`check_sirc.py` (in this folder) is a decoder and limit checker I wrote from
TASK.md. It reads the `run_handin.py --trace` file and checks:
- pin 8 starts low at clock 0, the reset-low run is ≤ 1 ms, and the line is high at the end;
- each start mark is 2.4 ms ±10%, and each start space and bit space is 0.6 ms ±10%;
- each bit mark is 0.6 or 1.2 ms ±10%, and the decoded bits match the
  expected bits (command 7, address 5/8, extended 8, LSB first);
- frame count and order are correct, and start-to-start is ≥ 40.5 ms.

Test set (`.tmp/msgs.json`): 11 messages covering all three lengths and the extremes
(all zeros, all ones, 0x55/0xA5 patterns, single high bits at field edges).
Result: ALL OK. Start mark = 120000 clocks, every space = 30000, and bit marks =
30000/60000, all exact. Periods were 48.4–69.8 ms. The run took 32.1 M clocks
(limit 52 M), and the host rule was OK. Worst case: 11 all-ones 20-bit frames
need about 38.5 M clocks.

I did not run it on the RTL (none here). The design does not depend on fine
host timing. The first field word is pulled 10 ticks (30000 clocks) after the
bits word, and the other words follow even later. That should cover SPI write
latency many times over.

## Manual: what was hard, missing or unclear, and what I decided

- **TASK.md, "Host"**: "fields as given (split into bytes or words as you like)".
  I chose one field per word and did not pack command and address into one word,
  so the host plainly does no protocol work. Sending `bits` as a word counts as
  passing a field (it is a field of the message).
- **isa.md 2.1 / programming.md**: there is no call or return. Each field
  therefore has its own copy of the bit loop. The manual does not say how to share
  a loop between fields.
- **isa.md 2.5 (skip)**: I used `skip` to choose the address width. The manual is
  clear on this; I relied on the cancelled instruction still taking its tick.
- **isa.md register map**: STATUS has TX level at [7:5] and STALLED at [11], and
  PC0 is 0x76. finish() relies on these.
- **Pins 8–14 (isa.md 1)**: "always driven". I assumed that no PIN_OE write is
  needed for pin 8, and the model agrees (`periph.resolve`).
- **Unsure / decided**: the 10% tolerance in TASK.md is wide, and I made the timing
  exact anyway. The frame gap is fixed (30 ms after the last mark), not timed
  start-to-start. This is simpler and always ≥ 45 ms. Each message is sent once
  (no 45 ms repeats), as TASK.md says.
