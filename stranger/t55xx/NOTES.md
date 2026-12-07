# t55xx on PEMU — notes

**Claimed grade: pass.**

Judge's last output line (stand-in decoder):

    t55xx: PASS  (15484044 clocks, decoder t55xx)

I also ran the same scenario with a different seed (`other-seed-7`) through the
same stand-in decoder, and all 8 frames matched. sigrok-cli is not installed in
this sandbox, so I could not run the second judge (`pemu.sigrok_cli compare`)
myself.

## What is sent

The decoder reads one line, `data`, as the reader's RF field: a 125 kHz
carrier, with **gaps** where the carrier stops. A bit is the stretch of carrier
between two gaps, measured from the first edge after one gap to the last edge
before the next. `t55xx_write.pasm` (engine 0, side-set pin 8 = `uo_out[0]`,
CLKDIV 199, so one tick = 200 clocks = half a carrier period at 50 MHz)
produces:

- the carrier: the pin toggles every tick, at exactly 125 kHz,
- gaps: the pin stays low for 50–51 ticks (25 FC; the decoder needs more than 20),
- bit 0: 47 ticks of carrier (23.5 FC; the window is 16–31),
  bit 1: 109 ticks (54.5 FC; the window is 48–63),
- after the frame's last gap, at least 124 FC of carrier (the decoder ends a
  frame after 64 FC without a gap). After that, idle carrier continues until
  the next frame.

The frames come from rng and are a random mix of the following. All fields
are random: page bit, lock bit, data, address, password.
- standard write: opcode `1p`, lock, 32 data bits, 3 address bits (38 bits)
- password write: opcode `1p`, 32-bit password, lock, data, address (70 bits)

The annotation class is `data`. Each frame should give `Data: %X` of its data
word, and the scenario returns that text for each frame.

## Instruction count

- `t55xx_write.pasm`: 26 instructions (one program, one engine).

## What the host does

It feeds data and nothing else. For each frame it pushes one word holding
(bit count − 1), then the frame's bits MSB first, 16 per word (autopull),
with the last word zero-padded. The host splits the frame's fields into bits,
which is plain data packing. The firmware makes all the signalling: the
carrier, the gaps, the bit lengths and the frame-ending trailer. The host
waits on STATUS for TX FIFO space. It does this itself, because
`bench.send`'s 100 000 polls ran out after about 0.34 M clocks (7 ms) in my
first run, which is shorter than one frame (up to about 2 M clocks).

## Hard, missing or unclear

- The decoder, not the manual, was the hard part. It does not care about
  polarity and treats any interval longer than 20 FC between edges as a gap.
  So the `data` line has to carry the carrier itself, not a steady
  "field on" level. Otherwise a 1 bit (more than 48 FC with no edge) would
  itself be read as a gap. I decided to output a real 125 kHz square wave.
- isa.md §3, SET: the immediate is only 5 bits (0–31), and with `.side_set 1`
  the delay field is only 4 bits. The 55-period count for a 1 and the 124-period
  trailer are therefore built with `set x, n` and then `mov x, x + x` (isa.md
  §2.5). The manual gives `mov x, x + src` with `src = x` nowhere as a doubling
  idiom, but the source table allows it and it works.
- isa.md register table: the width of `CLKDIV` is not stated. I used 199 and
  the model accepts it, so the field is at least 8 bits.
- `bench.send` (sw/pemu/hostapi.py) is not covered by the manual. Its poll
  limit counts polls, not time, so it fails for slow protocols. I wrote my
  own wait loop instead (`b.status` + `b.run`).
- Unsure (decided): the engine starts in its idle loop, which drives the
  carrier at once. If host setup took more than 20 FC since the trace began,
  the decoder may annotate one spurious "Start gap" at the start of the
  trace. That gap has no bits, so `put_fields` puts no fields, and it does
  not affect the `data` texts. I left it in.
