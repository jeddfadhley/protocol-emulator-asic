# Microwire controller on PEMU

**Claimed grade: pass**

Judge's last output line:

    microwire: PASS  (22431 clocks, decoder microwire)

I also ran the same scenario with 40 other rng seeds through the stand-in
decoder, using a throwaway script in $TMPDIR that copies the judge's rule.
All 40 passed. The second judge (`python3 -m pemu.sigrok_cli compare`) could
not run here because `sigrok-cli` is not installed on this machine
(FileNotFoundError). The `--export` step itself worked. So only the stand-in
verdict has been checked.

## Firmware

`microwire_tx.pasm` has **8 instructions** (one engine, engine 0, side-set 1).

- Pins: CS = 8, SK = 9, SI = 10 (uo_out[0..2], always driven). SO is traced on
  pin 11, which stays low. Nothing answers, so there is no reply stimulus.
- The firmware produces all of the signalling:
  - It raises CS together with the start bit (`set pins, 5` over CS/SK/SI,
    with SK kept low by side-set).
  - It clocks the start bit, then N data bits MSB first. SI changes only while
    SK is low, and the device samples on the SK rising edge.
  - It brings SK low and then drops CS. The decoder needs `cs == 0 and
    sk == 0` at the CS falling edge to emit the last bit.
- SK period: 8 ticks at CLKDIV 4, which is 40 clocks, or 1.25 MHz at 50 MHz.
- Annotation class judged: `si-bit`, one text `SI bit: b` per bit after the
  start bit.

## What the host does

The host only sets things up and feeds data. Before starting the engine it
clears PIN_OUT for the pins so they idle low. Then, for each packet, it pushes:

- one word holding N - 1 (the bit count)
- the bits packed left-aligned into 16-bit words

It computes nothing the protocol needs. The firmware's explicit `pull` at the
start of each packet throws away the padding bits left in the last data word.

Messages: 12 packets per run. Each packet's length is either random (1-48
bits) or one of the usual Microwire shapes (opcode + address [+ data]), and
every bit comes from rng.

## Unclear or decided

- **Which annotation class to judge.** The decoder has no "word" annotation,
  only per-bit ones, so I judged `si-bit`. The start bit has its own class
  (`start-bit`) and is not in the expected list.
- **SO.** The decoder needs an SO channel (it also waits on SO edges). I tied
  it to an output that stays low. With no SO edges the packet is still
  decoded as bit communication, because the start bit is high on the first
  SK rise.
- **Manual:**
  - Section 3, "SET destinations", with `set_count` covering a pin that
    side-set also drives: section 3 "Pin writes" says that within one engine
    side-set wins. I relied on that so one `set` writes CS and SI while SK
    stays under side-set. It worked as described.
  - Section 2.4, autopull together with an explicit `pull` at the start of a
    packet: the manual says PULL always reloads (without if-empty). That
    held.
  - The register map does not say what the bench's reset strap level is.
    I cleared the pins with `PIN_CLR` rather than depend on it.
