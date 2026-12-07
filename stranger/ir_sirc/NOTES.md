# ir_sirc on PEMU

**Claimed grade: pass**

The judge's last output line (dry-run seed):

    ir_sirc: PASS  (14821952 clocks, decoder ir_sirc)

The real sigrok-cli is not installed in this sandbox, so I could not run the
second judge (`--export` + `pemu.sigrok_cli compare`). The trace uses exact
nominal timing (600/1200/2400 us), so it sits in the middle of the decoder's
±30 % window. I expect sigrok-cli to give the same result, but I have not
checked it.

## Programs

| File | Instructions |
|------|--------------|
| `sirc_tx.pasm` | 15 (one engine, engine 0) |

Tick = 20 us (CLKDIV = 999 at 50 MHz). The SIRC unit of 600 us is 30 ticks.
The firmware makes every level change: the 2400 us AGC mark, each 600 us
space, the 600/1200 us mark for a 0/1, and a gap of about 10 ms between frames.
The output is active-low (idle high, marks low), on pin 8 (uo_out[0]). This is
the decoder's default polarity.

## What the host does

- Sets the pin's idle level high with PIN_SET before starting (as in the example).
- For each frame it queues 2 or 3 words: the bit count minus 1, then the
  frame's bits packed as command | address << 7 | extended << 12, LSB
  first (a third word holds bits 16-19 of a 20-bit frame). Packing the fields
  into one word is the host's only work. It computes nothing that the protocol
  needs (SIRC has no checksum).
- It polls STATUS for FIFO space in steps of 20,000 clocks and waits for the
  FIFO to empty at the end.

Messages: 7 frames. For each one, rng picks the format (12, 15 or 20 bits),
then a random command (7 bits), address (5 or 8 bits) and extended byte
(8 bits, 20-bit frames only).

## Judged class and self-check

Each annotation class holds one field, and the judge compares a single
class. I chose `command`: it shows the exact number for every frame. The
`remote` class only shows names from the decoder's table, which reads
"Unknown Device: Unknown" for random values. Because the judge does not
check the other fields, `check_fields.py` runs the same scenario and compares
`command`, `address` and `extended` together, in order. It also checks for
warnings. Seeds a, b and c all came back OK (16-18 fields each).

## What was hard, missing or unclear in the manual

- Nothing about the chip blocked me. Section 2.4 (FIFOs and shift registers)
  does not say whether an explicit `pull` resets the OSR count so that a
  following OUT does not autopull. I assumed it does: section 3, PUSH/PULL
  says "The OSR count is cleared". I relied on that to discard a 12/15-bit
  frame's leftover bits at the next frame's `pull`, and it held.
- The `CLKDIV` width is not stated in the engine block table (section 4).
  I assumed 16 bits from the 16-bit register words, and 999 worked.
- The time cost was in the simulation, not the chip. About 15 M clocks per
  run take about 4 minutes in the Python model, and `HostApi.send`'s default
  poll limit gives up before an IR frame finishes. So the attempt polls
  STATUS itself in large steps. I shortened the inter-frame gap from SIRC's
  usual 45 ms frame period to about 10 ms. The decoder only needs more than
  780 us of idle to end a frame.
- Decision: no repeat frames (real remotes send each code at least 3 times).
  The decoder treats every frame on its own, so a repeat would just be
  another message.
