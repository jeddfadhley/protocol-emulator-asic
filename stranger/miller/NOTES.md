# miller (modified Miller, ISO 14443A reader-to-card coding)

**Claimed grade: pass**

Judge's last output line: `miller: PASS  (382493 clocks, decoder miller)`

## Firmware

- `miller_tx.pasm`: 22 instructions, one engine (engine 0), one pin (12, `uo_out[4]`).

The firmware does all of the line coding: SOF (Z), the Miller rule for each bit
(it depends on the previous bit, which is held in the program counter as two
states), the low "pauses", EOF (a logic 0: Z after a 0, Y after a 1), and an
idle gap of 6 or more bit times so the decoder ends the message. One bit is
16 ticks. A pause is 4 ticks low. The pause of an X falls at mid-bit. With
CLKDIV = 28 a bit is 464 clocks (107.76 kbit/s). The decoder option `baudrate`
is set to that rate, 107759.

## What the host does

The host loads and configures the engine and drives the line high before it
starts (the idle level, like the UART example). For each message it pushes a
word N (the number of data bits) and then the bits, 16 per word, first bit in
bit 0. It computes no part of the protocol.

The expected text is the decoder's `bitstring` annotation:
`0` (SOF) + data bits + `0` (EOF), in line order, with a space after every 4th
bit (and so a trailing space when the count is a multiple of 4). That format
comes from the decoder's own code.

## Decisions and things that were unclear

- **The ending zero.** The decoder adds a 0 at the end of a message only if
  the last bit was a 1. I always send a protocol EOF (logic 0). Then the
  decoded string is SOF + data + `0` in both cases: after a 1 the EOF is
  edgeless, and after a 0 it is a Z pause.
- **The gap between messages.** If the next falling edge comes 2 to 3 units
  after the last one, the decoder ends the message on that edge and uses it
  up, and the next SOF would be lost. The idle gap is therefore longer than
  3 units: about 6 bit times.
- **Message lengths.** Each message has 1 to 64 random bits, which is 2 to 5
  FIFO words. `bench.send` polls for FIFO space. Each 16-bit word lasts
  7424 clocks, so autopull never runs dry in the middle of a message.
- **The manual.** I found nothing missing for this task. One small point: in
  isa.md, section 2.6 comes before 2.4, and an `isa.md` section 8 follows the
  clarifications. The order is a little confusing, but nothing is wrong.
  isa.md §2.4 says autopull happens "before an OUT, if the OSR count is at
  least PULL_THRESH". I relied on that holding after `out y, 16` empties the
  OSR (count 16), and the run confirmed it.
- **Other seeds.** Besides the judge's dry-run seed, I ran the attempt with 25
  other rng seeds by calling `judge.judge` with `beacon_for` replaced. All 25
  passed.
- **The second judge was not run.** `judge.py --export` worked, but
  `python3 -m pemu.sigrok_cli compare` failed: `sigrok-cli` is not installed in
  this sandbox (FileNotFoundError). I have no result from the real sigrok-cli.
  The stand-in runs the same, unmodified decoder source, so I expect the same
  result there, but it is unchecked.
