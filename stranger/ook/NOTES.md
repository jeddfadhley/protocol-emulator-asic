# ook on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py ook`):

    ook: PASS  (21945 clocks, decoder ook)

I also ran it with 40 other rng seeds (40/40 PASS). A forced edge-case run
also passed: frames of 1 bit (0 and 1), 2, 16, 17, 32 and 64 bits, all zeros
or all ones. sigrok-cli is not installed in this sandbox, so I could not run
the second judge (the real sigrok-cli) here.

## What is sent

- Decoder options: `decodeas=Manchester`, `preamble=1010`, `preamlen=7`.
  Annotation class `1010`: one text, '0' or '1', for each decoded bit.
- Line: pin 8 (uo_out[0]), idle low. Half bit = 8 ticks with CLKDIV=1, so
  16 clocks. One bit = 32 clocks (0.64 µs at 50 MHz).
- Manchester as this decoder reads it: a bit's value is the level of its
  first half (1 = high then low).
- A frame on the wire has:
  - the preamble 0 1 0 1 0 1 0 1. All its pulses are one full bit long, which
    is what the 1010 lock expects.
  - the data bits from rng (1-64 per frame, 8 frames).
  - a stop bit 1.
  - at least 8 bit times of idle low. The decoder ends a frame after 5
    reference periods with no edges.
- Expected texts for each frame: `1010101` (preamble bits 1-7) + the data
  bits + `1`.
  - The decoder never shows preamble bit 0. Its first half is the idle line,
    and the 1010 mode skips the first pulse.
  - The decoder shows the stop bit through its "final half bit buried in the
    timeout pulse" rule.

  I chose the stop bit 1 on purpose. If a frame ends on a 0, its last high
  half ends exactly on a bit boundary, and the timeout rule would then add a
  '1' that was never sent. A trailing 1 puts the frame's last low half into
  the idle line, which is what the decoder expects.

## Programs

- `ook_tx.pasm`: 16 instructions, engine 0.
  - The firmware makes the preamble, the Manchester halves, the stop bit and
    the idle gap.
  - It uses autopull (threshold 16, MSB first) for the data words.
  - It starts each frame with an explicit `pull`, which throws away any
    padding bits left over from the previous frame.

## What the host does besides feeding data

Nothing that the protocol needs. For each frame it pushes a header word
(number of bits - 1) and the data bits packed 16 per word, MSB first. It
also loads and configures the engine.

## Hard, missing or unclear in the manual

- isa.md §2.4 / §3 "MOV destinations": the manual doesn't say outright that
  `mov pins, ~y` with OUT_COUNT = 1 writes bit 0 of ~Y. I assumed it does
  ("OUT_COUNT bits at OUT_BASE"), and the run confirmed it.
- isa.md §3 PUSH/PULL: an unconditional blocking `pull` reloads the OSR
  even if it still holds bits. I read it that way and rely on it to drop a
  frame's padding bits. The leftover-bit cases (17- and 64-bit frames)
  passed.
- isa.md §2.4: the manual doesn't say plainly that an autopull on `out`
  takes no extra tick. I assumed none ("in the same instruction"), and the
  timing passed.
- Not a manual issue: I chose the stop bit, the class `1010` and the
  preamble length 7 by reading the decoder, as explained above.
