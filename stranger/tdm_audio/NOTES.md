# tdm_audio on PEMU — notes

## Grade claimed: **pass**

Judge's last output line (`python3 stranger/judge.py tdm_audio`):

    tdm_audio: PASS  (5767 clocks, decoder tdm_audio)

The second judge (real sigrok-cli) could not be run here. `--export` worked,
but `python3 -m pemu.sigrok_cli compare` failed with
`FileNotFoundError: 'sigrok-cli'` because sigrok-cli is not installed in this
sandbox. The trace has nothing a real libsigrokdecode should read differently
from the stand-in: the trace starts with BCLK low, DATA and FS never change in
the same sample as a BCLK rising edge, and the options are plain
`bps=16:edge=rising`.

## Firmware

`tdm_tx.pasm`: **5 instructions**, engine 0, `.side_set 2`, CLKDIV 3.

- Pins: DATA = 8 (OUT), BCLK = 9 (side-set bit 0), FS = 10 (side-set bit 1).
  All three are `uo_out`, which are always driven, so no PIN_OE setup is needed.
- Each bit is 2 ticks: DATA changes with BCLK low, then BCLK rises. That is
  8 clocks per bit, so BCLK runs at 6.25 MHz.
- A frame is one sync period (FS high at a BCLK rising edge), then 16 data
  bits, MSB first.
- With the FIFO empty, the engine waits at `pull` with BCLK and FS low.

## Host

The host only does setup and feeds data. It loads the program, configures the
engine, enables it, and pushes the 16-bit samples into the TX FIFO with
`bench.send`. It does no protocol work: no idle levels, checksums or timing.

## Decisions (unsure points)

- **Frame-sync timing.** The decoder handles the frame-sync edge *after*
  shifting in the bit sampled on the same BCLK edge, then clears its data.
  So the bit sampled when FS rises is thrown away. I therefore raise FS one
  bit before the slot (DSP/TDM "mode A", 1-bit delay). The sync bit carries
  no data.
- **One slot per frame.** The judge checks one annotation class. The decoder
  puts slot k in class `chk` for k = 1..7, and slot 8 and later in `ch0`.
  The `channels` option is declared but never read (`self.channels` is always
  8). I send one 16-bit slot per frame, so every sample lands in `ch1` as
  `Channel 1: xxxx` (lowercase hex, from `'%04x'`).
  - The firmware could send N slots per frame with a different loop count.
    I didn't do that because the extra slots would land in classes the judge
    does not check.
- **Timing gaps.** I checked the decoder, which uses only BCLK edges and not
  timing. So when the host is slower than the line and BCLK pauses between
  frames, the result is still valid. In this run the FIFO stays mostly full.
- **Testing.** Beyond the judge, I tested 30 other rng seeds and a set of
  edge values (0000, ffff, 8000, 0001, aaaa, 5555). All decoded exactly,
  with no extra annotations of any class.

## What was hard or unclear in the manual

- **isa.md §3 "Instruction encoding" / programming.md "Syntax".** The manual
  does not say which side-set value bit goes to which pin. The examples only
  use 1 side-set bit. I took it that bit k drives pin `SIDE_BASE + k`, from
  the general "Pin writes" rule in isa.md §3, and the trace confirmed it.
- **isa.md order.** The sections run 2.1, 2.2, 2.3, 2.6, 2.4, 2.5, which made
  some things hard to find. Also, the §2 state table says PC is 6 bits, while
  the v5 text says 9 bits.
- **programming.md.** It does not say how pins 12-14 behave when used as
  outputs. The example uses pin 12 for output, but I avoided 12-14 anyway.
