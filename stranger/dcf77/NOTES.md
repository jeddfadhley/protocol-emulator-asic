# DCF77 on PEMU: notes

**Claimed grade: pass.** The host does not compute anything the protocol
needs. The firmware computes the parity bits.

Judge's last output line (stand-in decoder):

    dcf77: PASS  (1810000 clocks, decoder dcf77)

I could not run the second judge (the real sigrok-cli). `judge.py --export`
worked, but `python3 -m pemu.sigrok_cli compare` failed with
`FileNotFoundError: 'sigrok-cli'` because sigrok-cli is not installed in
this sandbox. The trace uses nothing unusual: one channel, edges on whole
10 ms ticks, and an integer samplerate. I expect the real decoder to give
the same result, but I have not checked it.

## Firmware

`dcf77_tx.pasm`: **58 instructions**, one engine (engine 0), one page.

- One tick is 10 ms. One bit is 100 ticks: the line is high for 10 ticks
  (`set pins, 1`), then carries the data bit for 10 ticks (`out pins, 1`),
  then is low. So a 0 is a 100 ms pulse and a 1 is a 200 ms pulse, and
  rising edges are exactly 1 s apart. Bit 59 has no pulse, which gives the
  2 s gap that marks the minute.
- Parity: `SHIFT.CRC_OUT` with `CRCPOLY = 0x8000` makes the CRC unit a
  1-bit CRC (x + 1). After each `out pins, 1`, CRC[15] holds the XOR of
  every bit sent since the last `mov crc, null`. `mov pins, ::crc` (bit
  reverse, OUT_COUNT = 1) sends CRC[15] as parity bits 28, 35 and 58.
- Every path through the program takes exactly 100 ticks per bit. The
  `jmp x--` that loops sits at tick 85. When the loop continues, it goes
  to a `jmp back [14]` pad. When the loop ends, the next segment's setup
  (`mov crc, null`, `set x, n`) fills the same 15 ticks.
- Before the first minute, the line is held low for 200 ticks (2 s). The
  decoder measures its first rising edge from sample 0, sees a 2 s gap, and
  treats it as a minute mark. So the first frame is decoded with known bit
  numbers.

## Host

- Setup:
  - Load the program.
  - Configure out/set base = pin 8 (uo_out[0], which idles low), with
    LSB-first autopull, CRC_OUT, CRCPOLY 0x8000, X = 20, and
    CLKDIV = clk/100 - 1.
  - Start engine 0.
- Data: per minute, the host packs the 56 data bits (DCF77 bits 0-27
  without 28, 29-34 and 36-57) into 4 words, and the firmware discards the
  last 8 bits. These bits include the two fixed bits (bit 0 = 0,
  bit 20 = 1). The host computes no parity, checksum or timing.
- Messages: each minute is a random valid date and time from rng:
  - year 2000-2099; a valid day of a random month; the matching day of
    the week; a random hour and minute
  - 14 random special bits; random call, summer-time-announcement and
    leap-second bits
  - exactly one of CEST or CET
- The attempt sends 3 minutes.
- Expected texts: annotation class `raw-bit`, i.e. "Bit n: v" for bits
  0-58 of each minute. This class covers every bit of the frame, parity
  included. `attempt.py` computes the expected parity bits itself, from
  the rng data, independently of the firmware. I also checked the field
  annotations myself: Minutes, Hours, Day, Day of week, Month, Year, and
  all three parities decoded as "OK", with no warnings.

## Decisions (unsure)

- **Chip clock = 10 kHz (SAMPLERATE = 10e3).** A DCF77 minute is 60 s. At
  50 MHz that is 3e9 clocks, which the Python model cannot simulate in a
  session (3 minutes at 10 kHz already takes about 1 minute). The firmware
  only counts 10 ms ticks, so the clock only sets CLKDIV:
  - CLKDIV = clk/100 - 1 for a 10 ms tick.
  - CLKDIV is 16 bits, so a 10 ms tick works up to 6.55 MHz.
  - At 50 MHz, CLKDIV = 49999 gives a 1 ms tick. With the 31-tick delay
    limit that needs longer delay chains (or Y loops), but the structure is
    the same. I did not run that variant.
  - I took "SAMPLERATE = samples (clocks) per second" in judge.py to mean
    that I may choose the chip's clock. A Tiny Tapeout design can be
    clocked slowly.
- **Annotation class:** the judge checks one class. I chose `raw-bit`
  because it checks every transmitted bit, rather than one field such as
  `minute`.
- **Messages are unrelated random minutes**, not consecutive minutes. The
  decoder does not check continuity.

## Manual: hard, missing or unclear

- isa.md 2.3 (CRC unit) says "every completed `OUT dst, 1` feeds its bit".
  That `OUT dst, 8` does *not* feed the CRC is only implied by "1". I
  confirmed it in model.py (`n == 1`). It matters here only after the CRC
  is no longer used.
- isa.md 2.1/3 say what `skip`, `wake` and `page` do, but there is no
  call/return. A loop shared by four segments would need `out pc` or
  `mov pc` tricks, so I wrote the loop out four times (memory is not
  short).
- The documents do not say what clock frequencies are allowed (only "at
  50 MHz" in examples), nor the maximum CLKDIV in words. The CLKDIV
  register is 16 bits, so a tick is at most 65536 clocks (1.31 ms at
  50 MHz). Long protocols like DCF77 need software delay loops at 50 MHz.
  It would help if programming.md said so.
- Nothing was missing for this protocol.
