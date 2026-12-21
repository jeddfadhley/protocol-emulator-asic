# Task squish-tx: SEND the protocol "SQUISH"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to **send** this protocol: firmware that puts the host's
messages on the wires, with the spec's signalling, framing, checks and
timing.

## Chip and pins

- Chip clock 50 MHz. The judge records every pin on every clock.
- Wire k of the spec is chip pin k (`uio[k]`): wire 0 (DATA) on pin 0 (uio[0]). Drive them as
  outputs. No other pin is judged.
- The judged capture starts on the clock `setup()` returns (every wire must
  already show its idle level then) and ends 100,000 clocks (2 ms) after
  `finish()` (or the last `send()`) returns.

## Host

`handin.py` defines `async setup(bench)`, `async send(bench, msg)` and,
optionally, `async finish(bench)`.

- `setup(bench)`: load and start your firmware. It sees no message.
- `send(bench, msg)`: called once per message, in order. `msg` is one
  message in the JSON form of the spec's "Message" section. During
  `send()` every host write counts one word: at most ceil(payload bits /
  8) + 4 words per message (payload bits as the spec counts them).
  `finish()` may use 4. No writes to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR,
  PIN_LATE or an engine's PINMAP or PINCFG in `send()` or `finish()`.
- The host gives the message's values only. The signalling (bits,
  symbols, their timing), framing and checks must come from the firmware;
  line coding, timing or checks computed on the host make the hand-in
  "pass with host help", which is not a pass.
- The whole run must end within 16,000,000 clocks.
- The bench API is in `sw/pemu/bench.py` and `sw/pemu/hostapi.py`.

## Judging

A test of 8 to 16 messages that you do not know, drawn over the spec's
whole range. Your capture passes only if two strict decoders of this spec,
written independently by two different people from the text below, both
decode exactly those messages, in order, and both report no error. It is
then rerun on the chip's RTL with every host access over SPI (about 220
clocks each), the pins compared with the model on every clock.

## The protocol

### SQUISH: one wire; each bit makes the next symbol one unit longer or shorter

Invented by a person (the chip's owner) on 20 Dec 2026. A symbol is the time between two
flips of the wire. A 1 bit makes the next symbol one unit longer, a 0 bit one unit shorter.

## Wires

Wire 0: DATA, driven by the sender only. Only flips (changes of level) carry meaning; the
wire may rest at 0 or at 1, and either direction of flip is the same.

## Message

One message is a JSON list of 1 to 16 integers, each 0..255 (bytes, any values), e.g.
`[176, 0, 255]`. Payload bits = 8 x the number of bytes. A receiver returns the messages
of a capture in order as a list, e.g. `[[176, 0, 255], [7]]`; an all-still capture gives `[]`.

## Signalling

Unit u = 100 ns = 5 samples at 50 MHz. A symbol of length n lasts n units; n is 8..16
(0.8 to 1.6 us). The wire flips at the start of the first symbol and at the end of every
symbol, so a message of N symbols has N + 1 flips and symbol k is the time from flip k to
flip k + 1.
- Symbol 1 is the reference: length 12, no data.
- Then the bits, bytes in order, most significant bit of each byte first. With p the
  length of the symbol before: bit 1 gives the next symbol length p + 1, bit 0 gives p - 1.
- Walls: right after a symbol of length 8 or 16, the next symbol is a snap: length 12, no
  data. Bits then continue from 12. This holds after the last data symbol too: a message
  whose last bit lands on 8 or 16 ends with a snap.

## Framing

Idle is the wire not changing for at least 5 us (250 samples). A message starts at the
first flip after idle; before the first flip of a capture the wire counts as idle. After a
message's closing flip (the end of its last symbol) the wire stays still for at least 5 us
before the next message. There is no checksum: errors show up through the timing alone.

Receiver (normative):
1. List the flips (samples i >= 1 that differ from sample i - 1). A flip starts a message
   if it is the capture's first flip or comes 250 or more samples after the flip before.
   The later flips of a message follow at most 81 samples after the flip before; a
   spacing of 82..249 samples is an error.
2. Each spacing d between two flips of a message is one symbol. Its length is n = d / 5
   rounded to the nearest whole number; d must be 5n - 1, 5n or 5n + 1 with n in 8..16.
   Anything else is a timing error.
3. Symbol 1 must be 12. For each later symbol, with p the length before it: if p is 8 or
   16, it must be 12 (a snap, skipped); otherwise length p + 1 is bit 1 and p - 1 is bit
   0, and any other length is an error. The last symbol must not be 8 or 16.
4. The number of bits must be a multiple of 8, from 8 to 128. Bytes are formed MSB first.
5. The capture must hold at least 250 samples from its last flip to its end, the flip's
   own sample counted (as if a flip came 250 later); else the last message is cut off.

## Timing tolerance

Each symbol may be off its nominal length by up to +-20 ns (+-1 sample), decided per
symbol, not accumulated: a receiver accepts exactly 5n - 1 .. 5n + 1 samples for a symbol
of length n. Gaps between messages: any length of 250 samples (5 us) or more.

## Errors

A receiver reports an error (and the capture is invalid) when: a spacing inside a message
is not within +-1 sample of 40, 45, ..., 80 samples (this covers 82..249); the first symbol
is not 12; a symbol after 8 or 16 is not 12; a symbol after any other length is not one
unit longer or shorter; a message ends on 8 or 16; a message has no symbol (one lone flip)
or its bit count is not a multiple of 8 or is outside 8..128; the capture holds fewer than
250 samples from its last flip to its end (a message cut off). The capture is invalid if any message
has an error.

## Example

`[240]` (0xF0, bits 1 1 1 1 0 0 0 0). Lengths: 12 | 13 14 15 16 | snap 12 | 11 10 9 8 |
snap 12. Eleven symbols, twelve flips. At nominal timing the spacings in samples are
60 | 65 70 75 80 | 60 | 55 50 45 40 | 60, so with the first flip at sample t the flips
are at t + 0, 60, 125, 195, 270, 350, 410, 465, 515, 560, 600, 660, then the wire is still.
Another: `[180]` (0xB4, 1 0 1 1 0 1 0 0): 12 | 13 12 13 14 13 14 13 12, nine symbols, ten
flips, no snap.
