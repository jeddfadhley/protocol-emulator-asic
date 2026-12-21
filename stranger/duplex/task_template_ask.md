# Task {pid}: be the ASKER of the two-way protocol "{name}"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to be the **asker** ({asker}): firmware that sends each of
the host's messages as a request, reads the reply of the device on the
other end ({answerer}) inside the reply window, repeats and gives up
exactly as the spec says, and tells the host the outcome.

## Chip and pins

- Chip clock 50 MHz. The judge records every pin on every clock.
- Wire k of the spec is chip pin k (`uio[k]`), whoever drives it: {pins}.
  The pins have pull-ups: a pin that nobody drives reads 1. The other
  device only ever pulls a pin low or lets it go. No other pin is judged.
- The other device is live: it reads your request from the pins and
  replies with timing anywhere the spec allows it (its clock is off by up
  to its tolerance, its reply starts anywhere in the reply window). As the
  spec's "when it goes wrong" cases, it sometimes replies negatively and
  sometimes does not reply at all; you do not know when.
- The judged capture starts on the clock `setup()` returns (every wire must
  already show its idle level then) and ends 100,000 clocks (2 ms) after
  `finish()` (or the last `send()`) returns.

## Host

`handin.py` defines `async setup(bench)`, `async send(bench, msg)` and,
optionally, `async finish(bench)`.

- `setup(bench)`: load and start your firmware. It sees no message. At
  most 2,000,000 clocks.
- `send(bench, msg)`: called once per message, in order. `msg` is one
  request in the JSON form of the spec. It returns the **outcome** of that
  message in the spec's JSON form, after the message's last try is over.
  {outcome_note}
  With B = ceil(payload bits / 8) + 4: at most B host writes and at most
  4 B + 16 host reads per `send()` (every read counts, status polls too).
  `finish()` may use 4 writes and 16 reads. Never a read of PIN_IN; never a
  write to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR, PIN_LATE or an engine's PINMAP
  or PINCFG in `send()` or `finish()`.
- The host gives the message's values and collects the outcome, nothing
  else. Signalling, framing, checks, reading the reply, timing the reply
  window, and every repeat come from the firmware: the host is not told
  about a failed try, and does not start a repeat. Protocol work on the
  host makes the hand-in "pass with host help", which is not a pass.
- The whole run must end within 16,000,000 clocks.
- The bench API is in `sw/pemu/bench.py` and `sw/pemu/hostapi.py`.

## Judging

A test of 8 to 16 messages that you do not know, drawn over the spec's
whole range. Your hand-in passes only if (1) two strict capture decoders of
this spec, written independently from the text below, both decode the
capture (your wires and the other device's) to exactly the exchanges that
the spec requires for those messages and that device's replies, repeats
included, and both report no error; (2) `send()` returned the right outcome
for every message; (3) the host rule holds. It is then rerun on the chip's
RTL with every host access over SPI (about 220 clocks each), the pins
compared with the model on every clock.

## The protocol

{spec}
