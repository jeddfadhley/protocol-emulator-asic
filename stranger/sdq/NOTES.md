# SDQ on PEMU: notes

**Claimed grade: pass**

Judge's last output line (stand-in decoder):
`sdq: PASS  (165709 clocks, decoder sdq)`

I could not run the second judge (real sigrok-cli) here: `sigrok-cli` is not
installed in this sandbox (`FileNotFoundError: 'sigrok-cli'`). The export with
`--export` works. The trace uses only plain edges and integer-clock pulse
widths, so I expect sigrok-cli to give the same result, but I have not checked it.

I also checked 25 other rng seeds with the stand-in decoder, using a separate
script in $TMPDIR that is not part of the attempt. All 25 passed.

## Firmware

`sdq_tx.pasm`: one program on engine 0, **14 instructions**.

- CLKDIV 24, so a tick is 25 clocks. A bit is 20 ticks (500 clocks, which is 100 kbit/s at
  50 MHz). The decoder option `bitrate` is set to 100000. I did not use the default
  98425 because then a bit would not be a whole number of clocks.
- Bit 1: the line is low for 5 ticks (125 clocks, under the decoder's half-bit
  threshold of 250). Bit 0: low for 15 ticks (375 clocks, between 250 and the
  1.2-bit break threshold of 600). Both kinds of bit take 20 ticks.
- Break: low for 64 ticks (1600 clocks), then 16 ticks high.
- Bytes go out LSB first, which is what the decoder's `bitpack` expects.

## What the host does

- It sets up engine 0 and drives the line's idle-high level with `PIN_SET`, as
  the UART example does.
- It packs each byte as `(byte << 1) | break_flag` and pushes it to the TX
  FIFO. The flag is 1 on the first byte of each message, and the firmware then
  sends a break before that byte. The firmware reads 9 bits per word: autopull
  with PULL_THRESH = 9, shifting right.
- It computes nothing that the protocol needs. SDQ as this decoder reads it has no CRC.

The scenario sends 3 to 6 messages of 1 to 8 random bytes each. It expects one
`byte` annotation `Byte: 0xNN` per byte. Breaks have their own annotation class
(`break`), so they do not appear in the expected list.

## Unclear or hard parts, and decisions

- The decoder accepts any bit period, because it only measures low pulses. I still
  kept both kinds of bit at a constant 20 ticks.
- Section 2.1 of isa.md (with the `skip` text in 2.5) says a cancelled
  instruction still takes its delay ticks. So `skip` cannot shorten a pulse, and
  I used `jmp !x` to choose between pulse lengths.
- The manual and the example don't say how long the host must keep running
  after the last `send`. I chose a fixed run that covers the worst case: 4
  queued words plus the OSR, each possibly with a break.
- The manual did not leave anything missing for this protocol.
