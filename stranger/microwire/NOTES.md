# Microwire controller on PEMU

**Claimed grade: pass**

Judge's last output line (`python3 stranger/judge.py microwire`):

    microwire: PASS  (13478 clocks, decoder microwire)

I also ran 40 other rng seeds through `judge.judge()` from a script in $TMPDIR,
and all 40 passed. The second judge (the real sigrok-cli) could **not** be run:
`sigrok-cli` is not installed on this machine. `--export` works, but
`python3 -m pemu.sigrok_cli compare` stops with FileNotFoundError. So only the
stand-in decoder's verdict has been checked.

## Firmware

`microwire_tx.pasm`: **5 instructions**, one engine (engine 0), `.side_set 2`.

- Pins: CS = 8, SK = 9 (side-set bits 0 and 1), SI = 10 (OUT pin). SO is
  mapped to pin 11, which nothing drives (always 0).
- CS is active high, as the decoder expects. CS rises while SK is low. SI
  changes while SK is low. SK is high for 2 ticks, so the device samples SI on
  the rising edge. CS falls one tick after the last falling SK edge, then
  stays low for at least 4 ticks between frames.
- CLKDIV = 6, so one tick is 7 clocks and one bit is 28 clocks (1.79 MHz at
  50 MHz, under the 2 MHz limit of common 93Cxx parts).
- Frame format sent by the host: the word `N-1` (N = number of clocks in the
  frame, start bit included), then the bits MSB first, left-aligned in 16-bit
  words. Autopull refills the OSR every 16 bits. The blocking `pull` that
  starts each frame throws away the unused tail of the last word.

## Host

The host does only setup and feeding: it loads the program, sets the
configuration, and pushes the words. It computes no checksum and toggles no
signal. Every CS, SK and SI edge comes from the firmware.

## Messages

The scenario sends 10 to 15 random 93C46 commands (x16 organization, 6-bit
address), all made from rng: READ (plus 16 read clocks with SI low), WRITE
(with 16 data bits), ERASE, EWEN, EWDS, ERAL, and WRAL (with 16 data bits).
Don't-care bits are random. The expected texts are the decoder's `si-bit`
annotations, `SI bit: <b>`, one for every bit after the start bit.

## Decisions and unclear points

- **Which annotation class to use.** The decoder has no "word" or "command"
  annotation. It shows only single bits. `si-bit` is the class that carries
  what the controller sends, so I used it. The start bit is checked
  separately: it shows up as `start-bit`, and there is one per frame.
- **No replies from the device.** The decoder decides between "status check"
  and "bit communication" from SI alone, and SO is not part of the judged
  class. So I did not model a device driving SO for READ. The SO
  annotations all show 0.
- **The manual**: it was enough for this protocol. Small points:
  - isa.md section 2.4 does not say directly whether a plain blocking `pull`
    replaces a partly used OSR. Section 3 (PUSH/PULL) implies it ("OSR count
    is cleared"), and I relied on that. It works in the model.
  - programming.md's syntax table does not mention that side-set eats into
    the delay bits for *every* instruction. That is stated only in the text
    below the table ("the delay field shrinks to 5 - n bits").
- If the TX FIFO runs dry in the middle of a frame, `out pins` stalls with SK
  low and CS high. That only stretches the clock, which Microwire allows.
  In this scenario the host keeps the FIFO fed, so it does not happen.
