# SAE J1850 VPW transmitter: notes

## Claimed grade: **pass**

The firmware makes everything on the wire: SOF, every VPW symbol, the CRC
(computed by engine 0's CRC unit and sent inverted) and EOF/IFS. The host
passes only the message: one word holding the number of bytes n, then one
word per byte (n + 1 words, limit n + 4). `finish()` only reads registers.

## Programs

| File | Instructions | Engine |
|---|---|---|
| `j1850_tx.pasm` | 51 | engine 0, CLKDIV 199, origin 0 |

Configuration: one tick = 200 clocks = 4 µs, so short = 16 ticks (64 µs),
long = 32 (128 µs), SOF = 50 (200 µs), passive after a frame before the next
SOF = 77 ticks (308 µs, longer if the host has not sent the next message).
Every interval is a whole number of ticks, so every symbol is exactly
nominal. Pin 8 written by `set pins` (SET_BASE 8, SET_COUNT 1).
SHIFT: MSB first, no autopull, PULL_THRESH 8 (so `jmp !osre` = "8 bits of
this byte sent"), CRC_OUT. CRCPOLY 0x1D00, CRC preset 0xFF00 per frame
(made in firmware with `mov isr, ~null; in null, 8; mov crc, isr`). The
inverted CRC byte is `mov osr, ~crc` (top 8 bits).
Byte loading: `pull`, `out null, 8`, `mov osr, osr` puts the byte in
OSR[15:8] with count 0. All bookkeeping (pull, byte count in Y, CRC load)
is placed inside a symbol's delay; each tick is counted in the .pasm comments.

## How I checked the waveform

- `check.py` (here): a decoder written from TASK.md. It takes pin 8 from
  `run_handin.py --trace`, checks IFS from reset and between frames
  (>= 298 µs), SOF 198-202, every in-frame interval in 62-66 or 126-130 µs,
  EOF >= 278 µs to the end of the recording, 8 symbols per byte, decodes the
  bits with the VPW rules (passive short = 0, long = 1, active short = 1,
  long = 0) and compares with the message plus my CRC-8 (asserted to give
  0x4B for "123456789").
- `gen_msgs.py` messages: the TASK example, all zeros, 11 x 0xFF, a mixed
  11-byte frame, and 20 random messages of 4-11 bytes. Result: 24 frames,
  all correct, symbols only 64.00 / 128.00 µs, SOF 200.00 µs, IFS 308 µs,
  first SOF at 313 µs after reset; host rule OK; 8.7 M clocks for 24 messages.
- Sanity check of the checker: changing one expected byte makes it fail.

## Hard, missing or unclear in the manual; decisions

- isa.md 2.3 (CRC unit): it says how to preload `init << (16 - w)` but not
  that the low bits must then be zero because they shift into the CRC; a
  `mov crc, ~null` (0xFFFF) preset would be wrong for CRC-8. I build 0xFF00
  in the ISR. It also says only "every completed `OUT dst, 1` feeds its bit";
  I relied (and checked in the model) that `out null, 8` does not feed it.
- isa.md 2.4/3: that `mov osr, ...` sets the OSR count to 0 is only in the
  MOV destination list; I used `mov osr, osr` to re-align a byte.
- Status/PC during delay ticks (2.1): the PC already points at the next
  instruction during an instruction's delay ticks, so `finish()` checks
  PC == idle pull **and** STALLED **and** TX level 0.
- Host speed (decision): a blocking `pull` inside a frame would stretch a
  symbol if the host were late. The first byte is pulled 43 ticks (~172 µs)
  into the SOF and later bytes at least one byte time (>= 512 µs) after the
  previous pull, while `bench.send` keeps the 4-word FIFO topped up; an SPI
  word takes a few hundred clocks, so I judged this safe on the RTL too.
  Not checked on the RTL here (no RTL bench available to me).
- Run length: the wire sets it (up to 1.024 ms per byte, about 12.8 ms for
  a 12-byte frame of long symbols plus SOF and IFS), so about 30 worst-case
  messages fit in 20 M clocks; random messages average about 0.36 M clocks
  each. The gap between frames is kept near the minimum (308 µs) for this
  reason.
