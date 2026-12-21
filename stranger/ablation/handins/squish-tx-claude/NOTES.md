# squish-tx: notes

**Claimed grade: pass.** The host sends the byte count and the message's bytes
(two per word, a plain packing). The firmware makes everything else: the
number of bits, the reference symbol, bit to length +1/-1, the walls and
snaps, all timing, the closing flip and the idle gap.

**Instruction count:** `squish_tx.pasm`, 27 instructions, engine 0, CLKDIV 0.
Engines 1 and 2 are unused.

## How it works

- Y holds the current length - 8, ISR the bits left, OSR the data, and the
  wire's own level is the only record of which way to flip (`mov pins, ~pins`).
- Flip to flip is `1 + 1 + 5*(Y+1) + 33 = 5*(Y+8)` clocks. The 33 clocks of
  decisions are padded to the same length on every path, so every symbol is
  exactly 5n clocks.
- Both walls are tested in one jump: `skip x!=y` / `set y, 0` folds 16 into 8,
  then `jmp !y`. The snap comes before the "bits left?" test, so a message
  whose last bit lands on a wall gets its closing snap.
- The gap after a message is at least 328 clocks (the spec asks for 250).
- Host words: 1 + ceil(bytes / 2), always within the limit of bytes + 4.
- The first data word is pulled before the first flip. Later words are needed
  at the earliest 760 clocks apart (16 bits of lengths 9, 10, 9, 10...); a
  STATUS read plus a write over SPI is about 440. That is why two bytes go in
  one word: at one byte per word the margin would be negative (380 clocks).

## How I checked the waveform

`check.py` is my own decoder of TASK.md's normative receiver, made stricter:
it accepts only exact 5n spacings, none of the +-1 tolerance.

- Through `run_tx.py --trace`, with `ablation_check.py`: 263 messages (both
  spec examples, `[176,0,255]`, `[7]`, 16 x 0, 16 x 255, the fastest message,
  and all 256 one-byte messages). All decoded in order; host rule OK;
  ABLATION RULE: OK. `[240]` gives exactly the spec's flip times
  0, 60, 125, 195, 270, 350, 410, 465, 515, 560, 600, 660.
- `check.py --slow N 5`: 5 random tests of 8 to 14 messages, each beginning
  with two back-to-back fastest 16-byte messages, with every host access padded
  to N = 1, 220 (SPI) and 440 clocks. All decoded, and the smallest gap was
  always 328.
- Not checked: the RTL (it is not available here). The padded accesses stand
  in for SPI on the model only.

## Unavailable features

None was essential. With them I would have put the whole message in the
**packet RAM and used DMA**, so no host delay could stretch a symbol. Instead
the message goes through the 4-word TX FIFO, two bytes per word, with the
margin worked out above. I would not have used the CRC unit (no checksum),
timeouts, the line decoder or late writes. The CRC register as a spare
register was not needed either.

## The manual: hard, missing or unclear

- isa.md, section 1 / MOV: there is no "toggle a pin" recipe. `mov pins, ~pins`
  works, but PINS reads the *input*. I decided to turn on `CTRL.LOOPBACK`, so
  the read-back is the chip's own output, with no dependence on the pad or the
  synchronizer. programming.md presents loopback only as a self-test feature,
  and its table of bench calls does not show `start(mask, loopback=True)`; I
  found that in `hostapi.py`.
- isa.md 2.4: an explicit `pull` in a program that also uses autopull is
  described only in pieces (a `pull` replaces the OSR whatever its count, and
  autopull acts only at an `OUT`). Together these make the header `pull` safe
  after an odd-length message, whose unused low byte is thrown away.
- programming.md: "MOV ISR clears the count" and `in null, 3` as a shift left by
  3 have to be worked out from isa.md; a short list of arithmetic idioms would
  help.
- Decided: DATA idles at 0 after setup, and later rests at whichever level the
  last message left, which the spec allows.
