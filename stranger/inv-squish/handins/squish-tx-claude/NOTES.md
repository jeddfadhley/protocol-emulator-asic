# squish-tx: notes

## Claimed grade: **pass**

The firmware does all of the signalling: the reference symbol, the ±1 unit
per bit, MSB first, the snap after any symbol of length 8 or 16 (including
after the last data symbol), the closing flip, and the idle gap of at least
5 µs. The host only copies the message's values into the packet RAM: its
byte count N, then the N bytes unchanged, one per word. It then starts DMA
channel 0 to feed them to engine 0's TX FIFO. The host computes no timing,
no line code and no check.

Host words per message: RAM_ADDR (1) + N + 1 data words + DMA0 (1) = N + 3.
The limit is N + 4. `finish()` makes no writes and only polls STATUS until
the engine is back at its idle `pull`. `send()` and `finish()` make no
pin-register writes.

## Programs

| File | Instructions | Engine | CLKDIV |
|---|---|---|---|
| `squish_tx.pasm` | 37 words (one page) | 0 | 0 |

CLKDIV 0 means 1 tick = 1 clock = 1 sample, and 1 unit = 5 ticks. Each
symbol is the same loop: the flip, then a delay loop of `jmp x--, dl [4]`
(5 clocks per pass) on X = Y, where Y = p − 6, then 22 clocks of fixed
decision work. That gives 3 + 5(Y+1) + 22 = 5Y + 30 = 5p clocks. All five
paths through the decision take exactly 22 clocks:

- a wall at 8 goes to the snap;
- a wall at 16 goes to the snap;
- a next bit from the current byte;
- a next bit after pulling a new byte;
- no bits left, which leads to the closing flip.

`skip` plus `jmp` and padding delays keep them equal; the timing is counted
in the comments in the .pasm file. The bit update is branch-free:
`jmp y--` (p − 1), then `mov y, y + x` twice (+2·bit).

Registers used:

- Y holds p − 6.
- ISR holds the inverse of the wire level, so `mov pins, isr` flips the wire.
- CRC holds the number of bytes still to pull. It is used as a spare
  register, with the CRC unit's feeds off.
- OSR holds the current byte; its count tells how many bits are left.
- X is scratch.

## How I checked the waveform

- `check.py` is a strict decoder I wrote from TASK.md's "Receiver
  (normative)" steps 1–5. It checks the flip list, the 250-sample start
  rule, the 82..249 spacing error, n = round(d/5) with |d − 5n| ≤ 1 and
  n in 8..16, symbol 1 = 12, the snap rule, the ending-on-a-wall error,
  the bit count being a multiple of 8 within 8..128, and the 250-sample
  tail. It decodes from the `run_tx.py --trace` output starting at the
  clock where `setup()` returned.
- `gen.py` writes the test files:
  - `msgs1.json` has 16 edge cases: [240], [180], [0], [255], 16×0x00,
    16×0xFF, 16×0x55, 16×0xF0, 16×0x0F, 0x80, 0x01, 0xFE, 0x7F, and so on.
    These hit both walls repeatedly and end a message on a wall.
  - `msgs2.json` has 16 random messages of 1–16 bytes.
  - `msgs3.json` has 8 random messages.
- Results: all three decode exactly to the messages sent, with no errors.
  - Every spacing is exactly 40, 45, …, 80 samples, so none of the ±1
    tolerance is used.
  - The minimum gap between messages is 327 samples.
  - The host rule is reported OK in every run.
- The first message's flips match TASK.md's example for [240] exactly:
  t + 0, 60, 125, 195, 270, 350, 410, 465, 515, 560, 600, 660.
- The spacings for [180] are 60 | 65 60 65 70 65 70 65 60, as in the spec.
- DATA is driven 0 from before `setup()` returns: PIN_OUT is written 0
  first, then PIN_OE, so the wire shows its idle level at the start of the
  capture.

On the RTL, host accesses take about 220 clocks each. That can only make
the gaps between messages longer. The symbols inside a message never
depend on host timing, because the whole message is in the packet RAM
before the DMA starts, and the DMA refills the FIFO within clocks of each
`pull`. I did not run the RTL here; this point is reasoned from isa.md 3a,
not tested.

## Decisions taken without being sure

- **Feeding through DMA instead of host pushes.** With host pushes over SPI
  (a STATUS read plus a push is about 440 clocks), the host could fall
  behind the engine's rate (one byte per 320–640 clocks). An empty FIFO
  would stall a `pull` in the middle of a message and break the timing. The
  DMA removes that risk. `send()` first waits, by reading DMA0 only, until
  the previous message's words have all left the RAM, then overwrites it.
- **Sending N.** Sending the byte count N as the first word counts as "the
  message's values" in my reading: it is the length of the JSON list,
  unchanged. Each byte goes as its raw value 0..255; the firmware drops the
  empty high byte with `out null, 8`.
- **No ±1 jitter.** I aimed for exactly nominal timing rather than using any
  of the tolerance.

## Manual: hard, missing or unclear

- **isa.md 2.5 "skip":** it was not obvious at first that a cancelled
  instruction still takes its delay ticks. The text says so ("still takes
  its 1 + delay ticks"), and I relied on it for the `jmp snap8`/`jmp snap16`
  padding.
- **isa.md 3, "OUT destinations / MOV destinations":** I could not find a
  stated way to toggle a pin. The manual has no XOR or toggle, and reading
  the output back through `PINS` goes through the input synchronizer
  (section 1). I kept the inverse of the level in ISR instead, which is
  legal because `mov isr` sets the count to 0 and autopush is off.
- **programming.md "Test bench":** the RTL host timing (204 or 220 clocks
  per access) is given, but nothing says how fast a FIFO-fed transmitter
  must be fed to stay safe. I worked that out myself and chose the DMA.
- **isa.md 3a / register map, DMA0:** the short-form read gives COUNT, but
  the manual does not say whether a COUNT of 0 means the last word has left
  the RAM or has landed in the FIFO. For my use either is safe, because I
  only overwrite the RAM after COUNT is 0.
