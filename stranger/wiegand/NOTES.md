# Wiegand on PEMU: notes

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py wiegand`):

    wiegand: PASS  (3933064 clocks, decoder wiegand)

I also ran the same scenario with four other rng seeds ("a" to "d", via a
scratch script that calls `sigrok.decode` the same way the judge does). All
four passed, with 26-bit and 34-bit frames mixed. I could not run the second
judge: `--export` works, but `python3 -m pemu.sigrok_cli compare` fails
because `sigrok-cli` is not installed in this sandbox (FileNotFoundError).

## What it does

- `wiegand_tx.pasm`: **46 instructions**, engine 0, one 64-word page.
- Lines: D0 = GPIO pin 0, D1 = GPIO pin 1, open collector as in real
  Wiegand. PIN_OUT stays 0 and the firmware drives `pindirs` (`set pindirs`,
  SET_BASE 0, SET_COUNT 2). A released GPIO reads high (pull-up), so both
  lines are idle-high from clock 0 and the host never writes a pin.
- Frame: P_even, k data bits, k data bits, P_odd. This is the 26-bit H10301
  layout with k = 12, or the 34-bit one with k = 16. Each message is a random
  format (26 or 34) with random data bits, drawn from rng.
- **The firmware computes both parity bits.** It uses the CRC unit as a 1-bit
  CRC: CRCPOLY = 0x8000 with SHIFT.CRC_OUT, so every `out _, 1` xors its bit
  into CRC[15]. The leading even parity needs a pre-scan: the first half is
  copied to the ISR, shifted through `out null, 1`, and then restored with
  `mov osr, isr`. The trailing odd parity is `mov y, ::crc` after the second
  half has gone out.
- Timing: CLKDIV 249, so a tick is 5 µs at 50 MHz. Each pulse is 55 µs and
  the bit period is about 225 µs. The firmware leaves at least 2.6 ms idle
  after each frame, so the decoder (bitwidth_ms = 1) closes the frame.
  The firmware times everything, including the gap between frames.

## What the host does besides feeding data

It computes no part of the protocol. Per frame it pushes `k-1, half1, k-1,
k-1, half2`. The halves are the raw card bits, MSB-aligned. `k-1` is the
half-length loop count, repeated because the engine has no spare register
to keep it in while X is the loop counter, Y the bit and ISR the saved half.
`attempt.py` computes the parity bits only to build the expected texts.
`b.send` gets `polls=2_000_000` because a frame lasts about 0.5 M clocks and
the default poll budget ran out while waiting for FIFO space.

## Hard, missing or unclear in the manual

- **programming.md "Syntax"**: it does not say whether `.define` values can
  be used in expressions. `[GAP-1]` fails ("bad number or unknown symbol"),
  so I used a second define.
- **isa.md §1 / §4**: the manual says pins 0-7 "float until configured" but
  does not say what an external observer sees then. I found the answer in
  `sw/pemu/periph.py` `resolve()`: a released GPIO reads high (pulled up),
  which is what makes the open-collector approach clean. The manual only
  says this in the loopback paragraph ("a released pin reads as pulled
  up").
- **isa.md §2.3 (CRC)**: the manual does not mention using it as a 1-bit
  parity accumulator, but the formula makes it clear that it works.
- **isa.md MOV destinations**: `mov osr, isr` "count = 0" means a full OSR
  (16 bits available), since the OSR count counts bits shifted out. That
  was my reading, and the result confirms it.
- Decision: I used SAMPLERATE 50e6, the real clock, with the decoder's
  smallest bitwidth of 1 ms. Real-time Wiegand makes the run long (about
  4 M clocks, about 80 s for 8 frames), but the timing is honest.
- Decision: the decoder shows only bit strings, so the expected text is
  `"<n> bits <bits>"` (the first text of the "state" annotation), with the
  parity bits included.
