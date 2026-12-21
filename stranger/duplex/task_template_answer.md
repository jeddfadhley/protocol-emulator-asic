# Task {pid}: be the ANSWERER of the two-way protocol "{name}"

This protocol was invented for this test after the chip was frozen. Its
spec ("The protocol", below) is the whole truth about it: nothing else
about it exists anywhere.

## Your job

Program Chronium to be the **answerer** ({answerer}): firmware that
listens to the requests of the device on the other end ({asker}), checks
each one, puts the reply the spec requires on the wires inside the reply
window, and hands the host what it received.

## Chip and pins

- Chip clock 50 MHz. The judge records every pin on every clock.
- Wire k of the spec is chip pin k (`uio[k]`), whoever drives it: {pins}.
  The pins have pull-ups: a pin that nobody drives reads 1. The other
  device only ever pulls a pin low or lets it go. No other pin is judged.
- The asker's timing varies inside the spec's tolerances: its rate, each
  edge's jitter and every gap the spec lets it choose are drawn at random
  within those limits. Some of its requests arrive damaged (their check
  fails), as the spec's "when it goes wrong" cases, and it repeats as the
  spec says; you do not know which.
- The judged capture starts on the clock `setup()` returns (every wire you
  drive must already show its idle level then).

## Host

`handin.py` defines `async setup(bench)` and `async receive(bench, info)`.

- `setup(bench)`: load and start your firmware (the wires are idle; at
  most 2,000,000 clocks).
- The asker's first request starts at least 2,000 clocks after `setup()`
  returns, while `receive()` runs. `info` is `{{"clocks": n, "requests": k}}`:
  the asker is done n clocks after `setup()` returned, and it sends k
  requests in all (repeats and damaged ones counted). `receive()` returns
  at most 2,000,000 clocks after that.
- `receive()` returns a list: {returns}
- While `receive()` runs, with W = the sum over the k requests of
  ceil(payload bits / 8) + 4: at most 4 W + 64 host reads (every read
  counts, status polls too) and at most W + 16 host writes; no read of
  PIN_IN; no write to PIN_OUT, PIN_OE, PIN_SET, PIN_CLR, PIN_LATE or an
  engine's PINMAP or PINCFG.
- Receiving the request, its checks, choosing the reply and sending it in
  time happen in the firmware. The host only collects words and arranges
  them into fields; decoding, checking or choosing or starting a reply on
  the host makes the hand-in "pass with host help", which is not a pass.
- The bench API is in `sw/pemu/bench.py` and `sw/pemu/hostapi.py`.

## Judging

A test of 8 to 16 messages that you do not know (more requests on the
wire: some are damaged, some repeated), drawn over the spec's whole range,
sent with timing you do not know (inside the tolerances). Your hand-in
passes only if (1) two strict capture decoders of this spec, written
independently from the text below, both decode the capture (the asker's
wires and yours) to exactly the exchanges the spec requires, every reply
inside its window, and both report no error; (2) `receive()` returned
exactly the right list; (3) the host rule holds. It is then rerun on the
chip's RTL with every host access over SPI (about 220 clocks each), the
pins compared with the model on every clock.

## The protocol

{spec}
