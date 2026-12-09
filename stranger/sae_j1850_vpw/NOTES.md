# SAE J1850 VPW on PEMU

**Claimed grade: pass** (no host help: the checksum is computed on chip).

Judge's last output line:

    sae_j1850_vpw: PASS  (2985006 clocks, decoder sae_j1850_vpw)

The real sigrok-cli is not installed in this sandbox (`which sigrok-cli`
finds nothing), so I could not run the second judge here. The trace is a
clean single-channel signal, all edges on 1 µs ticks, and every pulse is far
from the decoder's limits (see below), so I expect the same verdict.

## Firmware

`j1850_vpw_tx.pasm`: **37 instructions**, one engine (engine 0), one pin
(pin 8 = `uo_out[0]`; it resets low, which is the passive/idle level).

- 1x VPW (10.4 kbit/s). CLKDIV = 49, so 1 tick = 1 µs at 50 MHz.
- SOF: 200 µs active (high). Then the bits alternate passive and active
  (low and high), each 64 µs (short) or 128 µs (long): passive 0 and active
  1 are short. EOF/IFS: 531 µs or more of passive after every frame.
- Checksum: the SAE J1850 CRC-8 (poly 0x1D, preset 0xFF, final xor 0xFF).
  The CRC unit has `CRC_OUT` set and `CRCPOLY = 0x1D00`, and every `out x, 1`
  of a data bit feeds it. The preset 0xFF00 is built on chip
  (`mov isr, ~null` / `in null, 8` / `mov crc, isr`). After the last data
  byte the firmware sends `mov osr, ~crc` through the same bit loop.
- Measured pulse widths (µs): 64, 128, 200 (SOF). The last symbol of a byte
  is longer because of the byte bookkeeping: 66 or 130 after a data byte,
  71 or 135 before the checksum, 67 or 131 before EOF. The decoder accepts
  24–96 µs for short and 97–169 µs for long. J1850 itself allows 34–96 and
  96–163, so these are also inside the spec.

## What the host does

Only feeds data. For each frame it pushes (byte count − 1) and then each
header or data byte as `byte << 8`, and sets up and starts the engine. It
does not send the checksum. `attempt.py` computes the CRC-8 only to write
the expected text; it checks to 0x4B on "123456789", the standard check
value.

Messages: 6 frames, each with 4 random header bytes (priority, target,
source, mode) and 0–7 random data bytes, from `rng`. The longest frame is
12 bytes with the checksum, J1850's limit. I checked with seeds "s1", "s2"
and "s3" as well as the judge's own: all PASS.

## Decisions and unclear points

- **ANNOTATION.** The judge compares the annotation *name* (`d[0]`, see
  `sigrok.texts`), not the row. The decoder's `fields` is a row, made of
  `prio`/`dest`/`src`/`mode`/`data`/`csum`. I chose `byte` because it shows
  every byte of every frame, the checksum included, one text per byte.
- **Speed.** I chose 1x (the standard 10.4 kbit/s) and not 4x. The
  decoder's 4x thresholds are the same values divided by 4, so 4x would only
  need CLKDIV changed to ~11.5. That is not a whole number at 50 MHz, so 4x
  would need a different tick split. Not needed.
- **Polarity.** The decoder's `active = 0` means "the pulse that *ends* with
  a falling edge was active", so the active level is high and the idle level
  is low. This is the usual J1850 bus.
- **Manual (isa.md 2.3, CRC unit).** It does not say outright that the low
  bits of `CRC` under a left-justified 8-bit CRC must be zero. They shift
  into the top byte, so a preset of `~null` (0xFFFF) would be wrong. You have
  to work out from the LFSR formula that the preset must be exactly 0xFF00,
  and there is no immediate wider than 5 bits to load it. The ISR trick
  above solves this. An example of a CRC with a non-zero preset would help.
- **Manual (isa.md 2.5 / JMP conditions).** `jmp !osre` with
  `PULL_THRESH = 8` and no autopull, used as an "8 bits left" counter, works
  as the table describes. `mov osr` setting the count to 0 (MOV destinations
  section) is what makes the checksum byte go through the same loop.
- Nothing missing: the protocol fits easily, in speed, pins and memory.
